"""
EXERCISE 5: how the API talks to the FFmpeg container.

1. The API creates a job folder inside the shared volume (/data/<random>/)
   and writes the input image there.
2. It asks the FFmpeg container (HTTP, POST /run) to run a command with
   paths relative to /data, e.g. ["-i", "<job>/in.png", "<job>/out.jpg"].
3. When the answer arrives, the output is already in the shared volume.
4. The job folder is deleted at the end.

Both settings come from environment variables (set in docker-compose.yml).
"""

import json
import os
import shutil
import uuid
import urllib.error
import urllib.request
from contextlib import contextmanager

DATA_DIR = os.environ.get("DATA_DIR", "/data")
FFMPEG_URL = os.environ.get("FFMPEG_URL", "http://ffmpeg:9000")
# Wait a bit longer than the worker's own FFmpeg timeout (P2 long encodes)
TIMEOUT = int(os.environ.get("FFMPEG_TIMEOUT", "3600")) + 60


class FFmpegError(Exception):
    """FFmpeg failed, or the FFmpeg container could not be reached."""


class InvalidVideoError(FFmpegError):
    """ffprobe could not read the uploaded video."""


def _post(path, payload):
    body = json.dumps(payload).encode()
    request = urllib.request.Request(
        f"{FFMPEG_URL}{path}", data=body,
        headers={"Content-Type": "application/json"})

    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            answer = json.loads(response.read())
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise FFmpegError(f"FFmpeg container not available: {error}")

    return answer


def _call(args):
    """Send `ffmpeg <args>` to the FFmpeg container and return its answer."""
    answer = _post("/run", {"args": [str(a) for a in args]})
    if answer.get("returncode") != 0:
        # Last line of stderr is usually the real FFmpeg error
        last_line = answer.get("stderr", "").strip().splitlines()[-1:]
        raise FFmpegError(f"FFmpeg failed: {' '.join(last_line)}")

    return answer


def run_ffmpeg(args):
    """
    Run `ffmpeg <args>` in the FFmpeg container and return its stderr
    (where FFmpeg prints the PSNR / SSIM results).
    """
    return _call(args)["stderr"]


def ffmpeg_version():
    """First line of `ffmpeg -version` (it is printed on stdout)."""
    return _call(["-version"])["stdout"].splitlines()[0]


def probe_mp4(job, *, mode="video"):
    """Return ffprobe metadata for the uploaded MP4 in a shared job folder."""
    answer = _post("/probe", {"path": f"{job}/in.mp4", "mode": mode})
    returncode = answer.get("returncode")
    if returncode == -1:
        raise FFmpegError(answer["stderr"])
    if returncode != 0:
        raise InvalidVideoError("Could not read MP4 video")

    try:
        metadata = json.loads(answer["stdout"])
    except (KeyError, ValueError) as error:
        raise FFmpegError("ffprobe returned invalid JSON") from error
    entries = "frames" if mode == "frames" else "streams"
    if (not isinstance(metadata, dict)
            or not isinstance(metadata.get(entries), list)
            or (mode == "video" and not isinstance(metadata.get("format"), dict))):
        raise FFmpegError("ffprobe returned incomplete metadata")
    return metadata


@contextmanager
def job_folder():
    """
    Create /data/<random-id>/ and delete it when the request ends.

    The name is a random UUID chosen by us, never the uploaded file
    name, so a name like '../../etc/passwd' can't escape /data.
    Yields (relative path for FFmpeg, absolute path for the API).
    """
    name = uuid.uuid4().hex
    path = os.path.join(DATA_DIR, name)
    os.makedirs(path)
    try:
        yield name, path
    finally:
        shutil.rmtree(path, ignore_errors=True)
