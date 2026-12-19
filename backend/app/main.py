import logging
import shutil
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .api import router
from .config import settings
from .services.media import MediaError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("studio")


@asynccontextmanager
async def lifespan(app):
    for folder in ["uploads", "audio", "outputs", "benchmarks", "temp", "diagnostics"]:
        (settings.storage_root / folder).mkdir(parents=True, exist_ok=True)
    for executable in ["ffmpeg", "ffprobe"]:
        if not shutil.which(executable):
            raise RuntimeError(f"{executable} is required")
    yield


app = FastAPI(title="AI Video Studio", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.allowed_origin],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def security(request: Request, call_next):
    start = time.monotonic()
    origin = request.headers.get("origin")
    if request.method in {"POST", "PATCH", "DELETE"} and origin and origin != settings.allowed_origin:
        return JSONResponse({"error": {"code": "ORIGIN_DENIED", "message": "Origin is not allowed"}}, 403)
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > (settings.max_upload_mb + 1) * 1024**2:
        return JSONResponse(
            {"error": {"code": "UPLOAD_TOO_LARGE", "message": "Upload exceeds size limit"}}, 413
        )
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    logger.info(
        "%s %s %s %.3fs", request.method, request.url.path, response.status_code, time.monotonic() - start
    )
    return response


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    detail = (
        exc.detail if isinstance(exc.detail, dict) else {"code": "HTTP_ERROR", "message": str(exc.detail)}
    )
    return JSONResponse({"error": detail}, exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Do not echo submitted text, provider keys or arbitrary uploaded content.
    return JSONResponse(
        {
            "error": {
                "code": "VALIDATION_ERROR",
                "message": "Dữ liệu không hợp lệ",
                "fields": [".".join(map(str, e["loc"])) for e in exc.errors()],
            }
        },
        422,
    )


@app.exception_handler(MediaError)
async def media_error(request, exc):
    return JSONResponse({"error": {"code": "INVALID_MEDIA", "message": str(exc)}}, 422)


@app.exception_handler(Exception)
async def server_error(request, exc):
    logger.error("Unhandled request failure: %s", type(exc).__name__)
    return JSONResponse({"error": {"code": "INTERNAL_ERROR", "message": "Có lỗi xử lý. Xem log nội bộ"}}, 500)


app.include_router(router)
