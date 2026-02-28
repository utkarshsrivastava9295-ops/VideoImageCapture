"""
YouTube Frame Capture API
Uses yt-dlp + OpenCV to extract the clearest frames from a YouTube video and zip them.
"""
import asyncio
import io
import logging
import os
import queue
from pathlib import Path

from dotenv import load_dotenv

# Load API keys from backend/.env (or backend/api_keys.env) so you don't need to set env vars
_env_dir = Path(__file__).resolve().parent
load_dotenv(_env_dir / ".env")
load_dotenv(_env_dir / "api_keys.env")
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
import cv2
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

# Shared progress state (updated during capture; read by GET /api/capture/status)
progress_state = {"step": None, "message": None}


def set_progress(step: str, message: str):
    progress_state["step"] = step
    progress_state["message"] = message
    logger.info("%s | %s", step, message)


app = FastAPI(title="YouTube Frame Capture API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def is_youtube_url(url: str) -> bool:
    patterns = [
        r"(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/embed/)([a-zA-Z0-9_-]{11})",
    ]
    return any(re.search(p, url) for p in patterns)


# Download timeout (seconds); prevents indefinite hang
DOWNLOAD_TIMEOUT = 300


def download_video(url: str, out_dir: Path) -> Path:
    """Download YouTube video to temp directory. Returns path to video file.
    Uses yt-dlp via subprocess (same Python) with video-only format and timeout.
    """
    set_progress("downloading", "Starting download…")
    out_tmpl = str(out_dir / "video.%(ext)s")
    # Use current Python so yt-dlp from pip is found without needing CLI on PATH
    cmd = [
        sys.executable, "-m", "yt_dlp",
        "--no-warnings",
        "--quiet",
        "--no-playlist",
        "-f", "bestvideo[ext=mp4]/bestvideo[ext=webm]/bestvideo/best",
        "-o", out_tmpl,
        url,
    ]
    logger.info("Starting yt-dlp (video-only, timeout=%ds) for %s", DOWNLOAD_TIMEOUT, url[:60])
    try:
        subprocess.run(
            cmd,
            capture_output=True,
            timeout=DOWNLOAD_TIMEOUT,
            check=True,
        )
    except subprocess.TimeoutExpired:
        set_progress(None, None)
        raise HTTPException(
            status_code=504,
            detail="Download timed out. Try a shorter video or check your connection.",
        )
    except subprocess.CalledProcessError as e:
        set_progress(None, None)
        raise HTTPException(
            status_code=400,
            detail="Download failed. Try another video or check the URL.",
        )
    except FileNotFoundError:
        set_progress(None, None)
        raise HTTPException(
            status_code=500,
            detail="yt-dlp not found. Install: pip install yt-dlp",
        )

    logger.info("yt-dlp finished, locating video file…")
    set_progress("extracting", "Opening video…")
    for f in out_dir.iterdir():
        if f.suffix in (".mp4", ".mkv", ".webm"):
            logger.info("Downloaded video: %s (%s bytes)", f.name, f.stat().st_size)
            return f
    raise HTTPException(status_code=400, detail="Could not download video.")


def sharpness_score(frame) -> float:
    """Laplacian variance: higher = sharper (less blur)."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return cv2.Laplacian(gray, cv2.CV_64F).var()


# Face detector (OpenCV Haar) for "prioritize clear face frames"
_face_cascade = None


def _get_face_cascade():
    global _face_cascade
    if _face_cascade is None:
        _face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
    return _face_cascade


def face_score(frame) -> float:
    """Return 0-1 score: higher if frame has clear, reasonably large face(s)."""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    cascade = _get_face_cascade()
    faces = cascade.detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30)
    )
    if len(faces) == 0:
        return 0.0
    h, w = frame.shape[:2]
    area = h * w
    total_face_area = sum(int(fw * fh) for (_, _, fw, fh) in faces)
    ratio = min(1.0, total_face_area / (area * 0.15))
    return ratio * (1.0 + 0.3 * (len(faces) - 1))


def extract_and_select_frames(
    video_path: Path,
    num_frames: int,
    frames_dir: Path,
    prioritize_faces: bool = False,
) -> list[Path]:
    """Extract frames: divide into N segments, pick best frame per segment.
    If prioritize_faces, score = sharpness * (1 + face_score) to favor clear face frames.
    """
    set_progress("extracting", "Opening video and reading frame count…")
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise HTTPException(status_code=500, detail="Could not open video file.")
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 1
    logger.info("Video: %d frames, %.1f fps, prioritize_faces=%s", total, fps, prioritize_faces)
    if total < 2:
        cap.release()
        raise HTTPException(status_code=400, detail="Video too short to extract frames.")
    step = max(1, int(fps / 4))
    scored = []
    idx = 0
    last_log = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if idx % step == 0:
            sharp = sharpness_score(frame)
            if prioritize_faces:
                fscore = face_score(frame)
                combined = sharp * (1.0 + 0.8 * fscore)
                scored.append((idx, combined, frame.copy()))
            else:
                scored.append((idx, sharp, frame.copy()))
            if len(scored) - last_log >= 50:
                set_progress("extracting", f"Scoring frames… {len(scored)} sampled so far")
                last_log = len(scored)
        idx += 1
    cap.release()
    logger.info("Scored %d frames, selecting %d", len(scored), min(num_frames, len(scored)))
    if not scored:
        raise HTTPException(status_code=400, detail="No frames could be extracted.")
    set_progress("selecting", "Choosing clearest frame per segment…")
    n = min(num_frames, len(scored))
    segment_size = len(scored) / n
    selected = []
    for i in range(n):
        start = int(i * segment_size)
        end = int((i + 1) * segment_size) if i < n - 1 else len(scored)
        segment = scored[start:end]
        if segment:
            segment.sort(key=lambda x: x[1], reverse=True)
            selected.append(segment[0])
    set_progress("writing", f"Writing {len(selected)} images…")
    out_paths = []
    for i, (_, _, frame) in enumerate(selected):
        path = frames_dir / f"frame_{i:04d}.jpg"
        cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 95])
        out_paths.append(path)
    logger.info("Wrote %d frames to %s", len(out_paths), frames_dir)
    return out_paths


STYLE_PROMPT = (
    "Minimalist Digital Illustration with a Textured Paper or Vintage Parchment aesthetic"
)


def _apply_style_replicate(image_path: Path, api_token: str) -> bytes:
    """Call Replicate img2img to convert image to the preset style. Returns PNG bytes."""
    import urllib.request

    import replicate

    client = replicate.Client(api_token=api_token)
    with open(image_path, "rb") as f:
        output = client.run(
            "stability-ai/stable-diffusion-img2img",
            input={
                "image": f,
                "prompt": STYLE_PROMPT,
                "prompt_strength": 0.75,
                "num_inference_steps": 25,
            },
        )
    if isinstance(output, list):
        output = output[0] if output else None
    if not output:
        raise HTTPException(status_code=502, detail="Style conversion returned no image.")
    out_url = str(output)
    with urllib.request.urlopen(out_url, timeout=60) as resp:
        return resp.read()


def _apply_style_gemini(image_path: Path, api_key: str) -> bytes:
    """Call Gemini image editing to convert image to the preset style. Returns PNG bytes."""
    from google import genai
    from google.genai.types import GenerateContentConfig, Part

    client = genai.Client(api_key=api_key)
    image_bytes = image_path.read_bytes()
    prompt = (
        f"Edit this image so it looks like: {STYLE_PROMPT}. "
        "Keep the same composition and subjects but apply this aesthetic. Output only the image."
    )
    response = client.models.generate_content(
        model="gemini-2.5-flash-image",
        contents=[Part.from_bytes(data=image_bytes, mime_type="image/jpeg"), prompt],
        config=GenerateContentConfig(
            response_modalities=["TEXT", "IMAGE"],
        ),
    )
    parts = getattr(response, "parts", None) or (
        response.candidates[0].content.parts if response.candidates else []
    )
    for part in parts:
        if getattr(part, "inline_data", None) and getattr(part.inline_data, "data", None):
            return bytes(part.inline_data.data)
    raise HTTPException(status_code=502, detail="Gemini style conversion returned no image.")


def _apply_style_to_frames(
    frames_dir: Path,
    style_provider: str,
    api_token: str | None,
    api_key: str | None,
) -> None:
    """Overwrite each frame in frames_dir with the styled version using Replicate or Gemini."""
    paths = sorted(frames_dir.glob("frame_*.jpg"))
    for i, p in enumerate(paths):
        set_progress("style", f"Applying style ({style_provider})… {i + 1}/{len(paths)}")
        try:
            if style_provider == "gemini" and api_key:
                png_bytes = _apply_style_gemini(p, api_key)
            else:
                png_bytes = _apply_style_replicate(p, api_token or "")
            out_path = p.with_suffix(".png")
            out_path.write_bytes(png_bytes)
            p.unlink()
        except Exception as e:
            logger.warning("Style conversion failed for %s: %s", p.name, e)


class CaptureRequest(BaseModel):
    url: str = Field(..., description="YouTube video URL")
    num_images: int = Field(5, ge=1, le=50, description="Number of clear images to capture")
    prioritize_faces: bool = Field(False, description="Prefer frames with clear, visible faces")
    apply_style: bool = Field(
        False,
        description="Convert images to Minimalist Digital Illustration with Textured Paper / Vintage Parchment aesthetic",
    )
    style_provider: str = Field(
        "replicate",
        description="AI provider for style conversion: 'replicate' or 'gemini'",
    )


def _run_capture(
    url: str, num: int, prioritize_faces: bool, apply_style: bool, style_provider: str
):
    """Synchronous capture logic; updates progress_state as it runs."""
    set_progress("validating", "Validating URL…")
    tmp = Path(tempfile.mkdtemp())
    try:
        video_path = download_video(url, tmp)
        frames_dir = tmp / "frames"
        frames_dir.mkdir()
        extract_and_select_frames(video_path, num, frames_dir, prioritize_faces=prioritize_faces)
        if apply_style:
            provider = (style_provider or "replicate").strip().lower()
            if provider not in ("replicate", "gemini"):
                provider = "replicate"
            api_token = os.environ.get("REPLICATE_API_TOKEN", "").strip() if provider == "replicate" else None
            api_key = os.environ.get("GEMINI_API_KEY", "").strip() if provider == "gemini" else None
            if provider == "replicate" and not api_token:
                set_progress(None, None)
                raise HTTPException(
                    status_code=400,
                    detail="Style provider is Replicate but REPLICATE_API_TOKEN is not set. Set it in the environment and restart the server.",
                )
            if provider == "gemini" and not api_key:
                set_progress(None, None)
                raise HTTPException(
                    status_code=400,
                    detail="Style provider is Gemini but GEMINI_API_KEY is not set. Set it in the environment and restart the server.",
                )
            _apply_style_to_frames(frames_dir, provider, api_token, api_key)
        set_progress("zipping", "Creating ZIP archive…")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(frames_dir.iterdir()):
                zf.write(p, p.name)
        buf.seek(0)
        logger.info("ZIP ready, %d bytes", buf.getbuffer().nbytes)
        return buf.getvalue()
    except HTTPException:
        set_progress(None, None)
        raise
    except Exception:
        set_progress(None, None)
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        set_progress(None, None)


@app.get("/api/capture/status")
def capture_status():
    """Return current progress of the running capture (for UI polling)."""
    return {
        "step": progress_state["step"],
        "message": progress_state["message"],
        "running": progress_state["step"] is not None,
    }


def _capture_worker(
    url: str,
    num: int,
    prioritize_faces: bool,
    apply_style: bool,
    style_provider: str,
    result_queue: queue.Queue,
):
    """Run capture and put (None, zip_bytes) or (exception, None) in queue. Daemon thread."""
    try:
        data = _run_capture(url, num, prioritize_faces, apply_style, style_provider)
        result_queue.put((None, data))
    except Exception as e:
        result_queue.put((e, None))


@app.post("/api/capture")
async def capture_frames(request: CaptureRequest):
    if not is_youtube_url(request.url):
        raise HTTPException(status_code=400, detail="Please provide a valid YouTube URL.")
    num = request.num_images
    result_queue = queue.Queue()
    thread = threading.Thread(
        target=_capture_worker,
        args=(
            request.url.strip(),
            num,
            request.prioritize_faces,
            request.apply_style,
            request.style_provider or "replicate",
            result_queue,
        ),
        daemon=True,
    )
    thread.start()
    try:
        while True:
            try:
                err, zip_bytes = result_queue.get_nowait()
                break
            except queue.Empty:
                await asyncio.sleep(0.25)
        if err is not None:
            set_progress(None, None)
            if isinstance(err, HTTPException):
                raise err
            logger.exception("Capture failed")
            raise HTTPException(status_code=500, detail=str(err))
        return StreamingResponse(
            io.BytesIO(zip_bytes),
            media_type="application/zip",
            headers={"Content-Disposition": "attachment; filename=youtube_frames.zip"},
        )
    except HTTPException:
        set_progress(None, None)
        raise


@app.get("/health")
def health():
    return {"status": "ok"}
