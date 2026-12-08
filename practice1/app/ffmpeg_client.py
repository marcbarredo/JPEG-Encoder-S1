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


class FFmpegError(Exception):
    """FFmpeg failed, or the FFmpeg container could not be reached."""


def _call(args):
    """Send `ffmpeg <args>` to the FFmpeg container and return its answer."""
    body = json.dumps({"args": [str(a) for a in args]}).encode()
    request = urllib.request.Request(
        f"{FFMPEG_URL}/run", data=body,
        headers={"Content-Type": "application/json"})

    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            answer = json.loads(response.read())
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise FFmpegError(f"FFmpeg container not available: {error}")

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
