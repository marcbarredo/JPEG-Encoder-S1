"""
P2 - Codec Wars & the Monster API: the new endpoints.

    POST   /video/convert       exercise 2: VP8 / VP9 / H.265 / AV1
    POST   /video/codec-wars    exercise 3: same bitrate, time + size + VMAF
    POST   /video/ladder        exercises 4-5: encoding ladder packaged as HLS
    POST   /video/thumbnails    exercise 7: a single PNG contact sheet
    GET    /jobs                list of jobs (GUI)
    GET    /jobs/{id}           status, progress and result of a job
    GET    /jobs/{id}/files/... the files a job produced (video, HLS, chart)
    DELETE /jobs/{id}           delete a job and its files

Long work runs as a background job (app/jobs.py): the POST answers
202 + job id at once and the GUI polls GET /jobs/{id}.
"""

import math
import os
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from app import ffmpeg_client
from app.jobs import jobs
from services.charts import codec_wars_chart
from services.video import thumbnail_args
from services.transcoding import (
    CONVERTER_ENCODERS,
    EncodingLadder,
    codec_wars,
    convert_args,
)

router = APIRouter()

# Videos are much bigger than the P1 images: BBB 1080p is ~280 MB.
# This limit only applies to the P2 upload routes (max_body_size below);
# the image endpoints keep their 10 MiB limit.
MAX_VIDEO_BYTES = 1024 * 1024 * 1024
MIN_KBPS, MAX_KBPS = 100, 50_000
CODEC_WARS_SECONDS = 20

MEDIA_TYPES = {
    ".m3u8": "application/vnd.apple.mpegurl",
    ".ts": "video/mp2t",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".json": "application/json",
    ".png": "image/png",
}


# Helpers

def check_kbps(bitrate_kbps):
    if not MIN_KBPS <= bitrate_kbps <= MAX_KBPS:
        raise HTTPException(
            400, f"bitrate_kbps must be between {MIN_KBPS} and {MAX_KBPS}")


def save_upload(file, folder):
    """Stream the upload to <job>/in.mp4 (never all of it in memory)."""
    target = os.path.join(folder, "in.mp4")
    written = 0
    with open(target, "wb") as out:
        while chunk := file.file.read(1024 * 1024):
            written += len(chunk)
            if written > MAX_VIDEO_BYTES:
                raise HTTPException(413, "Video larger than 1 GiB")
            out.write(chunk)
    if written == 0:
        raise HTTPException(400, "Empty file")


def parse_fps(rate, default=25.0):
    """ffprobe gives the frame rate as a fraction ("30000/1001")."""
    num, _, den = str(rate or "").partition("/")
    try:
        fps = float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        return default
    return round(fps, 3) if fps > 0 else default


def video_metadata(job_id):
    """Probe the first video stream, falling back to the container duration."""
    try:
        info = ffmpeg_client.probe_mp4(job_id)
        if not info["streams"]:
            raise HTTPException(400, "The file has no video stream")
        video = info["streams"][0]
        duration = float(video.get("duration") or info["format"].get("duration") or 0)
    except (ffmpeg_client.InvalidVideoError, ValueError) as error:
        raise HTTPException(400, "Could not read the video") from error
    except ffmpeg_client.FFmpegError as error:
        raise HTTPException(503, str(error)) from error
    return video, duration


def describe_source(job):
    """
    Read the uploaded video with ffprobe (in the FFmpeg container).
    Any format FFmpeg can read is accepted (MP4, MOV, MKV, WebM...): the
    file is saved as in.mp4 but FFmpeg detects the real format itself.
    """
    video, duration = video_metadata(job.id)
    try:
        tracks = ffmpeg_client.probe_mp4(job.id, mode="tracks")
    except ffmpeg_client.InvalidVideoError as error:
        raise HTTPException(400, "Could not read the video") from error
    except ffmpeg_client.FFmpegError as error:
        raise HTTPException(503, str(error)) from error

    return {
        "width": int(video["width"]),
        "height": int(video["height"]),
        "fps": parse_fps(video.get("avg_frame_rate")),
        "duration": duration,
        "has_audio": any(t.get("codec_type") == "audio"
                         for t in tracks["streams"]),
    }


def new_job(kind, file, params):
    """Create the job folder, store the upload and read its properties."""
    job = jobs.create(kind, params)
    try:
        save_upload(file, job.path)
        job.source = describe_source(job)
    except HTTPException:
        jobs.delete(job.id)
        raise
    return job


def accepted(job):
    return {"job_id": job.id, "status": job.status,
            "status_url": f"/jobs/{job.id}"}


# Exercise 2: codec converter

@router.post("/video/convert", tags=["P2 transcoding"], status_code=202,
             max_body_size=MAX_VIDEO_BYTES + 1024 * 1024)
def convert_video(
    file: UploadFile = File(...),
    codec: str = Form("vp9"),
    bitrate_kbps: int = Form(2000),
):
    """
    Convert any input video to VP8, VP9, H.265 or AV1 at a target bitrate.
    Returns a job id; the result is GET /jobs/{id}/files/out.<ext>.
    """
    encoder = CONVERTER_ENCODERS.get(codec.lower())
    if encoder is None:
        raise HTTPException(
            400, f"codec must be one of {', '.join(CONVERTER_ENCODERS)}")
    check_kbps(bitrate_kbps)

    job = new_job("convert", file, {"codec": encoder.name,
                                    "bitrate_kbps": bitrate_kbps})

    def work(job):
        job.steps_total = 1
        job.run_step(convert_args(job.id, encoder, bitrate_kbps),
                     job.source["duration"])
        name = encoder.output_name()
        return {"codec": encoder.label, "file": name,
                "size_bytes": os.path.getsize(os.path.join(job.path, name)),
                "media_type": encoder.media_type}

    jobs.start(job, work)
    return accepted(job)


# Exercise 3: Codec Wars

@router.post("/video/codec-wars", tags=["P2 transcoding"], status_code=202,
             max_body_size=MAX_VIDEO_BYTES + 1024 * 1024)
def codec_wars_endpoint(
    file: UploadFile = File(...),
    bitrate_kbps: int = Form(1500),
    seconds: int = Form(CODEC_WARS_SECONDS),
):
    """
    Encode the first `seconds` (20 by default) with VP8, VP9, H.265 and AV1
    at the SAME bitrate and measure encoding time, file size and VMAF.
    The result has a table (JSON) and a chart (codec_wars.png).
    """
    check_kbps(bitrate_kbps)
    if not 1 <= seconds <= 60:
        raise HTTPException(400, "seconds must be between 1 and 60")

    job = new_job("codec-wars", file, {"bitrate_kbps": bitrate_kbps,
                                       "seconds": seconds})

    def work(job):
        clip = min(seconds, job.source["duration"])
        job.steps_total = 2 * len(CONVERTER_ENCODERS)   # encode + VMAF each

        def run_step(args):
            return job.run_step(args, clip)

        table = codec_wars(job.id, job.path, bitrate_kbps, clip, run_step,
                           fps=job.source["fps"])
        codec_wars_chart(table, bitrate_kbps,
                         os.path.join(job.path, "codec_wars.png"))
        return {"bitrate_kbps": bitrate_kbps, "seconds": clip,
                "source": job.source, "table": table,
                "chart": "codec_wars.png"}

    jobs.start(job, work)
    return accepted(job)


# Exercises 4 and 5: encoding ladder + HLS

@router.post("/video/ladder", tags=["P2 transcoding"], status_code=202,
             max_body_size=MAX_VIDEO_BYTES + 1024 * 1024)
def encoding_ladder(file: UploadFile = File(...)):
    """
    Build our encoding ladder (1080p 5000k, 720p 2800k, 480p 1400k,
    360p 800k; never upscaled) and package it as HLS.
    Play GET /jobs/{id}/files/hls/master.m3u8 in the GUI.
    """
    ladder = EncodingLadder()
    job = new_job("ladder", file, {"segment_seconds": ladder.segment_seconds})

    def work(job):
        src = job.source
        args, steps = ladder.hls_args(job.id, src["width"], src["height"],
                                      src["fps"], src["has_audio"])
        job.steps_total = 1
        job.run_step(args, src["duration"])
        return {
            "master_playlist": "hls/master.m3u8",
            "renditions": [
                {"name": s.name,
                 "width": s.width_for(src["width"], src["height"]),
                 "height": s.height, "video_kbps": s.video_kbps}
                for s in steps],
        }

    jobs.start(job, work)
    return accepted(job)


# Exercise 7: contact sheet

@router.post("/video/thumbnails", tags=["P2 transcoding"],
             max_body_size=MAX_VIDEO_BYTES + 1024 * 1024,
             response_class=Response,
             responses={200: {"content": {"image/png": {
                 "schema": {"type": "string", "format": "binary"}
             }}}})
def video_thumbnails(file: UploadFile = File(...), count: str = Form("9")):
    """Return one PNG with 1 to 25 evenly spaced frames (default 9)."""
    # Validate manually so invalid form values return 400 like other P2 errors.
    try:
        samples = int(count)
    except ValueError:
        samples = 0
    if not count.isdecimal() or not 1 <= samples <= 25:
        raise HTTPException(400, "count must be an integer between 1 and 25")

    with ffmpeg_client.job_folder() as (job, folder):
        save_upload(file, folder)
        _, duration = video_metadata(job)
        if not math.isfinite(duration) or duration <= 0:
            raise HTTPException(400, "Expected a video with a known duration")
        try:
            ffmpeg_client.run_ffmpeg(thumbnail_args(job, duration, samples))
        except ffmpeg_client.FFmpegError as error:
            raise HTTPException(503, str(error)) from error

        sheet = Path(folder) / "sheet.png"
        if not sheet.is_file() or not sheet.stat().st_size:
            raise HTTPException(400, "No video frames could be decoded")
        return Response(sheet.read_bytes(), media_type="image/png")


# Jobs

def get_job_or_404(job_id):
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


@router.get("/jobs", tags=["P2 jobs"])
def list_jobs():
    return [job.to_dict() for job in jobs.all()]


@router.get("/jobs/{job_id}", tags=["P2 jobs"])
def job_status(job_id: str):
    return get_job_or_404(job_id).to_dict()


@router.get("/jobs/{job_id}/files/{file_path:path}", tags=["P2 jobs"])
def job_file(job_id: str, file_path: str):
    """
    Serve a file produced by a job. The path is resolved and must stay
    inside the job folder (no '../../etc/passwd').
    """
    job = get_job_or_404(job_id)
    root = Path(job.path).resolve()
    target = (root / file_path).resolve()
    if root not in target.parents or not target.is_file() \
            or target.name in ("in.mp4", "progress.txt"):
        raise HTTPException(404, "File not found")
    return FileResponse(target, media_type=MEDIA_TYPES.get(
        target.suffix, "application/octet-stream"))


@router.delete("/jobs/{job_id}", tags=["P2 jobs"])
def delete_job(job_id: str):
    job = get_job_or_404(job_id)
    if job.status in ("queued", "running"):
        raise HTTPException(409, "The job is still running")
    jobs.delete(job_id)
    return {"deleted": job_id}

