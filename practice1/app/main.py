
"""
P1 - Ship it! JPEG as a Service
Entry point of the API.

Run it locally with:
    uvicorn app.main:app --reload
and open http://localhost:8000/docs

FastAPI docs used as reference:
https://fastapi.tiangolo.com/tutorial/first-steps/
"""

import io
import math
from contextlib import contextmanager
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Import our classes from the migrated S1 services
from services.battle import battle
from services.color import ColorTranslator
from services.mini_jpeg import MiniJPEG, calculate_psnr
from services.video import (
    PACKAGE_DURATION_SECONDS,
    VIDEO_CHROMA_FORMATS,
    change_video_chroma_mp4,
    overlay_yuv_histogram_mp4,
    package_video_mp4,
    resize_video_mp4,
    visualize_motion_vectors_mp4,
)

# Exercise 5: talking to the FFmpeg container
from app import ffmpeg_client
from app.p2 import router as p2_router


MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_REQUEST_BYTES = MAX_UPLOAD_BYTES + 1024 * 1024  # Allow space for multipart fields.
MAX_IMAGE_PIXELS = 4_000_000


app = FastAPI(
    title="The Monster API",
    description="S1 JPEG encoder, S2 MPEG-4 tools and P2 transcoding "
                "(codec converter, Codec Wars, encoding ladder + HLS).",
    version="1.0.0",
    max_body_size=MAX_REQUEST_BYTES,
)


# P2: transcoding endpoints (app/p2.py) and the web GUI (frontend/)
app.include_router(p2_router)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount("/ui", StaticFiles(directory=FRONTEND_DIR, html=True), name="ui")


@app.get("/", include_in_schema=False)
def home():
    """Open the GUI when someone visits http://localhost:8000/"""
    return RedirectResponse("/ui/")


# EXERCISE 1: Health check
@app.get("/health", tags=["health"])
def health():
    """Simple check to know that the API is alive (used by Docker too)."""
    return {"status": "ok"}


# EXERCISE 4: Four endpoints

# Define the input data for RGB conversion
class RGBInput(BaseModel):
    r: int
    g: int
    b: int


def load_image(file: UploadFile, grayscale=False):
    """
    Load an uploaded image and check that it is valid.
    """

    # Read one extra byte to distinguish an upload at the limit from a larger one.
    data = file.file.read(MAX_UPLOAD_BYTES + 1)

    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=400,
            detail="Image must be between 1 byte and 10 MiB"
        )

    # Pillow reads the dimensions without decoding the pixels for common formats.
    # Keep OpenCV as the decoder, including formats Pillow does not recognize.
    try:
        with Image.open(io.BytesIO(data)) as header:
            if header.width * header.height > MAX_IMAGE_PIXELS:
                raise HTTPException(400, "Image dimensions are too large")
    except Image.DecompressionBombError:
        raise HTTPException(400, "Image dimensions are too large")
    except OSError:
        pass

    # Convert the uploaded bytes into an image
    array = np.frombuffer(data, dtype=np.uint8)

    if grayscale:
        flag = cv2.IMREAD_GRAYSCALE
    else:
        flag = cv2.IMREAD_COLOR

    try:
        image = cv2.imdecode(array, flag)
    except cv2.error:
        raise HTTPException(400, "Invalid image")

    if image is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid image"
        )

    # Avoid processing excessively large images
    if image.shape[0] * image.shape[1] > MAX_IMAGE_PIXELS:
        raise HTTPException(
            status_code=400,
            detail="Image dimensions are too large"
        )

    return image


# ENDPOINT 1: RGB to YUV
@app.post("/color/rgb-to-yuv", tags=["color"])
def rgb_to_yuv(color: RGBInput):
    """
    Convert RGB values to YUV using our S1 ColorTranslator.
    """

    # Check that RGB values are between 0 and 255
    if any(v < 0 or v > 255 for v in (color.r, color.g, color.b)):
        raise HTTPException(
            status_code=400,
            detail="RGB values must be between 0 and 255"
        )

    translator = ColorTranslator()

    # Convert RGB into YUV
    y, u, v = translator.rgb_to_yuv(
        color.r, color.g, color.b
    )

    return {
        "Y": float(y),
        "U": float(u),
        "V": float(v)
    }


# ENDPOINT 2: Resize image
@app.post("/image/resize", tags=["image"])
def resize_image(
    file: UploadFile = File(...),
    width: int = Form(...),
    height: int = Form(...)
):
    """
    Resize an uploaded image and return a PNG.
    """

    # Validate the output dimensions
    if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
        raise HTTPException(
            status_code=400,
            detail="Invalid output dimensions"
        )

    # Load the uploaded image
    image = load_image(file)

    # Resize using bicubic interpolation
    resized = cv2.resize(
        image,
        (width, height),
        interpolation=cv2.INTER_CUBIC
    )

    # Encode the resized image as PNG
    success, buffer = cv2.imencode(".png", resized)

    if not success:
        raise HTTPException(
            status_code=500,
            detail="Could not encode image"
        )

    return Response(
        content=buffer.tobytes(),
        media_type="image/png"
    )


# ENDPOINT 3: Chroma subsampling
@app.post("/image/chroma", tags=["image"])
def chroma_subsampling(
    file: UploadFile = File(...),
    chroma: str = Form("4:2:0")
):
    """
    Convert an uploaded image to JPEG using
    the selected chroma subsampling format.
    """

    # Pillow uses 0, 1 and 2 for chroma subsampling
    formats = {
        "4:4:4": 0,
        "4:2:2": 1,
        "4:2:0": 2
    }

    if chroma not in formats:
        raise HTTPException(
            status_code=400,
            detail="Choose 4:4:4, 4:2:2 or 4:2:0"
        )

    # Load image and convert BGR into RGB
    image = load_image(file)
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

    # Convert the image to Pillow format
    pil_image = Image.fromarray(rgb)

    # Save the image as JPEG with the selected chroma format
    output = io.BytesIO()

    pil_image.save(
        output,
        format="JPEG",
        quality=90,
        subsampling=formats[chroma]
    )

    return Response(
        content=output.getvalue(),
        media_type="image/jpeg",
        headers={"X-Chroma-Format": chroma}
    )


# ENDPOINT 4: Mini-JPEG compression
@app.post("/jpeg/encode", tags=["jpeg"])
def jpeg_encode(
    file: UploadFile = File(...),
    quality: int = Form(50)
):
    """
    Compress an image using our S1 Mini-JPEG
    and return the estimated size and PSNR.
    """

    # Validate the quality factor
    if quality < 1 or quality > 100:
        raise HTTPException(
            status_code=400,
            detail="Quality must be between 1 and 100"
        )

    # Load the image in grayscale
    image = load_image(file, grayscale=True)

    # Create our Mini-JPEG encoder
    codec = MiniJPEG()

    # Compress and reconstruct the image
    encoded, shape = codec.encode(image, quality)
    reconstructed = codec.decode(encoded, shape, quality)

    # Calculate the PSNR
    psnr = float(calculate_psnr(image, reconstructed))

    # Count the number of RLE pairs
    rle_pairs = sum(len(block) for block in encoded)

    # Estimate storage using 4 bytes per RLE pair
    estimated_size = rle_pairs * 4

    return {
        "quality": quality,
        "image_width": shape[1],
        "image_height": shape[0],
        "blocks": len(encoded),
        "rle_pairs": rle_pairs,
        "estimated_size_bytes": estimated_size,
        "psnr_db": round(psnr, 2) if math.isfinite(psnr) else None
    }


# EXERCISE 5: the API calls the FFmpeg container

@app.get("/ffmpeg/version", tags=["ffmpeg"])
async def ffmpeg_version():
    """
    Ask the FFmpeg container for its version.
    Quick way to check that both containers can talk.
    """
    try:
        version = await run_in_threadpool(ffmpeg_client.ffmpeg_version)
    except ffmpeg_client.FFmpegError as error:
        raise HTTPException(status_code=503, detail=str(error))

    return {"ffmpeg": version}


@contextmanager
def uploaded_mp4(file):
    """Make a validated upload available to the worker for the current job."""
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(400, "Video must be between 1 byte and 10 MiB")

    # Check the container signature independently of the supplied filename.
    if len(data) < 16 or data[4:8] != b"ftyp" or data[8:12] == b"qt  ":
        raise HTTPException(400, "Expected an MP4 video")

    with ffmpeg_client.job_folder() as (job, job_path):
        folder = Path(job_path)
        (folder / "in.mp4").write_bytes(data)
        yield job, folder


def transcode_mp4(file, encode):
    """Run the worker job and read the video before cleanup."""
    with uploaded_mp4(file) as (job, folder):
        try:
            encode(job, ffmpeg_client.run_ffmpeg)
        except ffmpeg_client.InvalidVideoError as error:
            raise HTTPException(400, detail=str(error)) from error
        except ffmpeg_client.FFmpegError as error:
            raise HTTPException(503, detail=str(error)) from error

        output = folder / "out.mp4"
        if not output.is_file() or output.stat().st_size == 0:
            raise HTTPException(503, "FFmpeg produced no video")
        return output.read_bytes()


@app.post("/video/resize", tags=["video"], response_class=Response,
          responses={200: {"content": {"video/mp4": {
              "schema": {"type": "string", "format": "binary"}
          }}}})
def resize_video(
    file: UploadFile = File(...),
    width: int = Form(...),
    height: int = Form(...)
):
    """Resize an MP4 up to 10 MiB to the exact requested dimensions."""
    if (width <= 0 or height <= 0 or max(width, height) > 4096
            or width * height > MAX_IMAGE_PIXELS):
        raise HTTPException(400, "Invalid output dimensions")

    content = transcode_mp4(
        file, lambda job, runner: resize_video_mp4(job, width, height, runner)
    )
    return Response(
        content=content,
        media_type="video/mp4",
        headers={"Content-Disposition": 'attachment; filename="resized.mp4"'}
    )


@app.post("/video/chroma", tags=["video"], response_class=Response,
          responses={200: {"content": {"video/mp4": {
              "schema": {"type": "string", "format": "binary"}
          }}}})
def video_chroma_subsampling(
    file: UploadFile = File(...),
    chroma: str = Form("4:2:0"),
):
    """Encode an MP4 with 4:4:4, 4:2:2, or 4:2:0 chroma subsampling."""
    pixel_format = VIDEO_CHROMA_FORMATS.get(chroma)
    if pixel_format is None:
        raise HTTPException(400, "Chroma must be 4:4:4, 4:2:2, or 4:2:0")

    content = transcode_mp4(
        file, lambda job, runner: change_video_chroma_mp4(job, pixel_format, runner)
    )
    return Response(
        content=content,
        media_type="video/mp4",
        headers={
            "Content-Disposition": f'attachment; filename="chroma-{pixel_format}.mp4"',
            "X-Chroma-Format": chroma,
        },
    )


def probe_uploaded_mp4(file, *, mode):
    """Probe an uploaded MP4 while its shared job folder is available."""
    with uploaded_mp4(file) as (job, _):
        try:
            return ffmpeg_client.probe_mp4(job, mode=mode)
        except ffmpeg_client.InvalidVideoError as error:
            raise HTTPException(400, detail=str(error)) from error
        except ffmpeg_client.FFmpegError as error:
            raise HTTPException(503, detail=str(error)) from error


@app.post("/video/info", tags=["video"])
def video_info(file: UploadFile = File(...)):
    """Inspect the first video stream and the MP4 container with ffprobe."""
    metadata = probe_uploaded_mp4(file, mode="video")
    if not metadata["streams"]:
        raise HTTPException(400, "MP4 has no video stream")
    video = metadata["streams"][0]
    video.pop("duration", None)
    return {"video": video, "format": metadata["format"]}


@app.post("/video/package", tags=["video"], response_class=Response,
          responses={200: {"content": {"video/mp4": {
              "schema": {"type": "string", "format": "binary"}
          }}}})
def package_video(file: UploadFile = File(...)):
    """Package a 20-second MP4 with AAC mono, MP3 stereo, and AC3 stereo."""
    def encode(job, runner):
        metadata = ffmpeg_client.probe_mp4(job)
        streams = metadata["streams"]
        if not streams or float(streams[0].get("duration", 0)) < PACKAGE_DURATION_SECONDS:
            raise HTTPException(400, "Upload an MP4 with at least 20 seconds of video")
        package_video_mp4(job, runner)

    content = transcode_mp4(file, encode)
    return Response(
        content=content,
        media_type="video/mp4",
        headers={"Content-Disposition": 'attachment; filename="packaged.mp4"'},
    )


@app.post("/video/tracks", tags=["video"])
def video_tracks(file: UploadFile = File(...)):
    """Count all MP4 streams and report each stream's type and codec."""
    metadata = probe_uploaded_mp4(file, mode="tracks")
    tracks = [
        {
            "index": stream["index"],
            "codec_type": stream.get("codec_type", "unknown"),
            "codec_name": stream.get("codec_name", "unknown"),
        }
        for stream in metadata["streams"]
    ]
    return {"track_count": len(tracks), "tracks": tracks}


@app.post("/video/motion-vectors", tags=["video"], response_class=Response,
          responses={200: {"content": {"video/mp4": {
              "schema": {"type": "string", "format": "binary"}
          }}}})
def video_motion_vectors(file: UploadFile = File(...)):
    """Show H.264 macroblocks and motion vectors on the uploaded video."""
    def encode(job, runner):
        streams = ffmpeg_client.probe_mp4(job)["streams"]
        if not streams or streams[0].get("codec_name") != "h264":
            raise HTTPException(400, "Upload an MP4 with H.264 video")
        visualize_motion_vectors_mp4(job, runner)

    content = transcode_mp4(file, encode)
    return Response(
        content=content,
        media_type="video/mp4",
        headers={"Content-Disposition": 'attachment; filename="macroblocks-motion.mp4"'},
    )


@app.post("/video/histogram", tags=["video"], response_class=Response,
          responses={200: {"content": {"video/mp4": {
              "schema": {"type": "string", "format": "binary"}
          }}}})
def video_histogram(file: UploadFile = File(...)):
    """Overlay a per-frame YUV histogram on the uploaded video."""
    content = transcode_mp4(file, overlay_yuv_histogram_mp4)
    return Response(
        content=content,
        media_type="video/mp4",
        headers={"Content-Disposition": 'attachment; filename="yuv-histogram.mp4"'},
    )


@app.post("/video/gop", tags=["video"])
def video_gop(file: UploadFile = File(...)):
    """Report each frame's picture type and encoded packet size."""
    metadata = probe_uploaded_mp4(file, mode="frames")
    if not metadata["frames"]:
        raise HTTPException(400, "MP4 has no video frames")

    frames = []
    for index, frame in enumerate(metadata["frames"]):
        size = frame.get("pkt_size")
        frames.append({
            "index": index,
            "frame_type": frame.get("pict_type", "unknown"),
            "size_bytes": int(size) if size not in (None, "N/A") else None,
        })
    return {"frame_count": len(frames), "frames": frames}


# EXERCISE 6: JPEG vs JPEG2000 battle

# Limits for the target size: below 1 KB not even JPEG2000 can make a
# useful image, and above 10 MB there is nothing to compress
MIN_TARGET_SIZE = 1_000
MAX_TARGET_SIZE = 10 * 1024 * 1024
# SSIM needs an 8x8 window in each plane. A 15-pixel edge gives
# 8 samples after rounding up the 4:2:0 chroma dimensions.
MIN_BATTLE_EDGE = 15


@app.post("/battle", tags=["battle"])
def jpeg_battle(
    file: UploadFile = File(...),
    target_size: int = Form(15000)
):
    """
    Compress the image with JPEG and JPEG2000 to (at most) the same
    file size, in bytes, and return the PSNR and SSIM of each codec.
    The FFmpeg work is done by the FFmpeg container.
    """

    if not MIN_TARGET_SIZE <= target_size <= MAX_TARGET_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"target_size must be between {MIN_TARGET_SIZE} "
                   f"and {MAX_TARGET_SIZE} bytes"
        )

    image = load_image(file)
    if min(image.shape[:2]) < MIN_BATTLE_EDGE:
        raise HTTPException(
            status_code=400,
            detail=f"Battle images must be at least {MIN_BATTLE_EDGE} pixels wide and high"
        )

    # Save the input in the shared volume, in a folder only for this request
    with ffmpeg_client.job_folder() as (job, job_path):
        # Always re-encode as PNG: FFmpeg only sees a clean, known format
        cv2.imwrite(f"{job_path}/in.png", image)

        try:
            result = battle(job, job_path, target_size, ffmpeg_client.run_ffmpeg)
        except ffmpeg_client.FFmpegError as error:
            raise HTTPException(status_code=503, detail=str(error))

    return result
