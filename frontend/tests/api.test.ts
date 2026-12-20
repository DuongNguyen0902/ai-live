import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../src/lib/api";

afterEach(() => vi.unstubAllGlobals());

describe("API connection failures", () => {
  it("explains an HTML response where JSON was expected", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response("<html>Unavailable</html>")),
    );
    await expect(api("/settings")).rejects.toMatchObject({
      code: "INVALID_RESPONSE",
    });
  });
  it("explains a lost tunnel and never automatically resubmits a render", async () => {
    const fetcher = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetcher);
    const result = api("/renders", { method: "POST", body: "{}" });
    await expect(result).rejects.toMatchObject({
      code: "CONNECTION_LOST",
      status: 0,
    });
    await expect(result).rejects.toThrow(/SSH tunnel/);
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("handles a non-JSON gateway error with an actionable message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response("Bad Gateway", { status: 502 })),
    );
    await expect(api("/settings")).rejects.toMatchObject({
      code: "HTTP_502",
      status: 502,
      message: expect.stringContaining("backend"),
    });
  });

  it("keeps a backend validation error and its field details", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: {
              code: "VALIDATION_ERROR",
              message: "Dữ liệu không hợp lệ",
              fields: ["voice"],
            },
          }),
          { status: 422 },
        ),
      ),
    );
    await expect(
      api("/tts/generate", { method: "POST" }),
    ).rejects.toMatchObject({
      code: "VALIDATION_ERROR",
      status: 422,
      message: "Dữ liệu không hợp lệ: voice",
    });
  });

  it("distinguishes a request timeout from an unreachable server", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockRejectedValue(
          Object.assign(new Error(), { name: "TimeoutError" }),
        ),
    );
    await expect(api("/renders", { method: "POST" })).rejects.toMatchObject({
      code: "REQUEST_TIMEOUT",
    });
  });

  it("leaves an explicit caller cancellation intact", async () => {
    const controller = new AbortController();
    controller.abort();
    const error = new DOMException("Cancelled", "AbortError");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(error));
    await expect(api("/settings", { signal: controller.signal })).rejects.toBe(
      error,
    );
    expect(error).not.toBeInstanceOf(ApiError);
  });
});
