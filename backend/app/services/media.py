import json
import math
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

from ..config import settings


class MediaError(ValueError):
    pass


def run(command, timeout=180):
    try:
        return subprocess.run(command, check=True, capture_output=True, text=True, timeout=timeout).stdout
    except subprocess.TimeoutExpired as exc:
        raise MediaError("Media processing exceeded its time limit") from exc
    except subprocess.CalledProcessError as exc:
        raise MediaError("FFmpeg could not decode or process this media file") from exc


def ffmpeg(*args):
    return run(["ffmpeg", "-hide_banner", "-v", "error", "-nostdin", "-y", "-threads", "2", *map(str, args)])


def probe(path: Path):
    try:
        data = json.loads(
            run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-show_format",
                    "-show_streams",
                    "-of",
                    "json",
                    str(path),
                ],
                30,
            )
        )
        video = next(
            (
                s
                for s in data["streams"]
                if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
            ),
            None,
        )
        audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
        duration = float(data["format"].get("duration", 0))
        vduration = float(video.get("duration", duration)) if video else None
        aduration = float(audio.get("duration", duration)) if audio else None
        rate = video.get("avg_frame_rate", "0") if video else "0"
        fps = float(Fraction(rate)) if rate != "0/0" else 0
        rotation = next(
            (x.get("rotation", 0) for x in (video or {}).get("side_data_list", []) if "rotation" in x),
            int((video or {}).get("tags", {}).get("rotate", 0)),
        )
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("Invalid duration")
        return {
            "duration": duration,
            "video_duration": vduration,
            "audio_duration": aduration,
            "width": video["width"] if video else None,
            "height": video["height"] if video else None,
            "fps": fps,
            "video_codec": video["codec_name"] if video else None,
            "audio_codec": audio["codec_name"] if audio else None,
            "pixel_format": video.get("pix_fmt") if video else None,
            "rotation": rotation,
            "sample_rate": int(audio.get("sample_rate", 0)) if audio else None,
            "channels": audio.get("channels") if audio else None,
            "stream_count": len(data["streams"]),
            "has_audio": bool(audio),
            "has_video": bool(video),
            "format": data["format"]["format_name"],
        }
    except (KeyError, ValueError, StopIteration) as exc:
        raise MediaError("Invalid or unsupported media") from exc


def decode_check(path):
    # Full decode, warnings promoted to failure; local file protocols only.
    run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-nostdin",
            "-protocol_whitelist",
            "file,pipe",
            "-threads",
            "2",
            "-i",
            str(path),
            "-f",
            "null",
            "-",
        ],
        180,
    )


def validate_upload(path, kind):
    meta = probe(path)
    if kind == "video":
        if not meta["has_video"] or meta["video_codec"] not in {
            "h264",
            "hevc",
            "vp8",
            "vp9",
            "av1",
            "mpeg4",
            "prores",
        }:
            raise MediaError("Cần một video MP4, MOV hoặc WebM hợp lệ")
        if meta["width"] * meta["height"] > settings.max_pixels:
            raise MediaError("Video vượt giới hạn điểm ảnh; hãy dùng tối đa 1080p")
        if meta["duration"] > settings.max_reference_seconds:
            raise MediaError(f"Video mẫu tối đa {settings.max_reference_seconds} giây")
        if not 0 < meta["fps"] <= 120:
            raise MediaError("Frame rate không hợp lệ")
    elif not meta["has_audio"] or meta["has_video"]:
        raise MediaError("Cần file WAV, MP3 hoặc M4A chỉ có âm thanh")
    elif meta["duration"] > settings.max_clip_seconds:
        raise MediaError(f"Audio tối đa {settings.max_clip_seconds} giây")
    # Prevent playlists, images and network-backed containers disguised as media.
    if not set(meta["format"].split(",")) & {"mov", "mp4", "matroska", "webm", "wav", "mp3"}:
        raise MediaError("Unsupported media container")
    decode_check(path)
    return meta


def face_sample(path, samples=12):
    import cv2

    cap = cv2.VideoCapture(str(path))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    counts = []
    try:
        for i in range(min(samples, total)):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(i * total / min(samples, total)))
            ok, frame = cap.read()
            if not ok:
                continue
            ratio = min(1, 640 / max(frame.shape[:2]))
            frame = cv2.resize(frame, None, fx=ratio, fy=ratio)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            counts.append(len(detector.detectMultiScale(gray, 1.1, 5, minSize=(40, 40))))
    finally:
        cap.release()
    return {
        "method": "OpenCV Haar sampled precheck; GPU alignment checks every rendered frame",
        "sampled_frames": len(counts),
        "single_face_rate": counts.count(1) / len(counts) if counts else 0,
        "max_faces": max(counts, default=0),
        "status": "single_face_sampled"
        if counts and all(c == 1 for c in counts)
        else "multiple_faces"
        if any(c > 1 for c in counts)
        else "needs_gpu_verification",
    }


def normalize_audio(source, target):
    ffmpeg(
        "-protocol_whitelist",
        "file,pipe",
        "-i",
        source,
        "-map",
        "0:a:0",
        "-vn",
        "-ar",
        "16000",
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        target,
    )
    return probe(target)


def thumbnail(source, target):
    ffmpeg("-i", source, "-frames:v", "1", "-vf", "scale=360:-2", target)


def padded_duration(duration):
    # One extra group protects against feature2chunks endpoint rounding.
    return (math.ceil(duration * 25 / 16) + 1) * 16 / 25


def prepare_inputs(video, audio, temp, strategy):
    vm, am = probe(video), probe(audio)
    duration = am["audio_duration"]
    if duration > settings.max_clip_seconds:
        raise MediaError("Audio exceeds POC clip limit")
    short = vm["video_duration"] + 0.04 < duration
    if short and strategy != "loop":
        raise MediaError("Audio dài hơn video. Chọn lặp video hoặc tải video dài hơn")
    padded = padded_duration(duration)
    av, aa = temp / "reference.mp4", temp / "speech.wav"
    loop_args = ["-stream_loop", "-1"] if short else []
    ffmpeg(
        *loop_args,
        "-i",
        video,
        "-vf",
        f"fps=25,tpad=stop_mode=clone:stop_duration={padded},scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-t",
        padded,
        "-an",
        "-c:v",
        "libx264",
        "-crf",
        "18",
        av,
    )
    ffmpeg(
        "-i",
        audio,
        "-af",
        f"apad=whole_dur={padded}",
        "-t",
        padded,
        "-ar",
        "16000",
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        aa,
    )
    return av, aa, duration, short


def export_video(generated, speech, output, duration, preset, ai_label):
    filters = ["fps=25"]
    if preset == "720p":
        filters += [
            "scale=w='if(gte(iw,ih),1280,720)':h='if(gte(iw,ih),720,1280)':force_original_aspect_ratio=decrease:force_divisible_by=2"
        ]
    elif preset in {"1080p landscape", "1080p portrait"}:
        w, h = (1920, 1080) if preset == "1080p landscape" else (1080, 1920)
        filters += [
            f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2",
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2",
        ]
    else:
        filters += ["scale=trunc(iw/2)*2:trunc(ih/2)*2"]
    if ai_label:
        filters += [
            "drawtext=text='AI-generated':fontcolor=white:fontsize=24:box=1:boxcolor=black@0.5:x=w-tw-24:y=h-th-24"
        ]
    ffmpeg(
        "-i",
        generated,
        "-i",
        speech,
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-t",
        duration,
        "-vf",
        ",".join(filters),
        "-c:v",
        "libx264",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        output,
    )
    meta = probe(output)
    decode_check(output)
    if not meta["has_audio"] or not meta["has_video"] or abs(meta["duration"] - duration) > 0.15:
        raise MediaError("Generated output is incomplete or has incorrect duration")
    if meta["video_duration"] + 0.08 < duration:
        raise MediaError("Video frames do not cover the complete speech")
    technical = {
        "decodable": True,
        "duration_error_seconds": round(meta["duration"] - duration, 4),
        "av_duration_delta_seconds": abs(meta["video_duration"] - meta["audio_duration"]),
        "timestamp_check": "stream durations only; not semantic lip-sync verification",
        "syncnet": {
            "status": "unavailable",
            "reason": "SyncNet runtime not validated in this build",
            "confidence": None,
            "distance": None,
            "offset": None,
        },
        "face_processing_resolution": 512,
        "model_version": "1.6",
    }
    return meta, technical


def ensure_disk():
    settings.storage_root.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(settings.storage_root).free < settings.min_free_disk_mb * 1024**2:
        raise MediaError("Không đủ dung lượng đĩa trống")
