"""
EXERCISE 5: tiny HTTP server that runs FFmpeg for the API.

The API and this container share the volume /data. The API writes the
input image there and sends us the FFmpeg arguments; we run FFmpeg and
answer when it has finished. The output file is also left in /data.

Only Python's standard library is used (no pip in this image).
Reference: https://docs.python.org/3/library/http.server.html

Endpoints:
    GET  /health -> {"status": "ok"}
    POST /run    -> body {"args": ["-i", "job/in.png", ...]}
                    answer {"returncode": 0, "stdout": "...", "stderr": "..."}
    POST /probe  -> body {"path": "<job-id>/in.mp4", "mode": "video", "tracks", or "frames"}
                    same answer shape with complete ffprobe JSON on stdout
"""

import json
import os
import re
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DATA_DIR = os.environ.get("DATA_DIR", "/data")
PORT = int(os.environ.get("PORT", "9000"))
# seconds: a stuck FFmpeg can't block us forever. P2 encodes (AV1, VMAF,
# a whole ladder of a 10-minute film) need much more than the P1 images.
TIMEOUT = int(os.environ.get("FFMPEG_TIMEOUT", "3600"))
MAX_BODY = 64 * 1024  # the request is only a short list of arguments


def is_safe_arg(arg):
    """
    Only allow arguments that stay inside /data.

    All paths sent by the API are relative to /data (FFmpeg runs with
    cwd=/data), so an absolute path or '..' means someone is trying to
    read or write files outside the shared volume.
    """
    return (isinstance(arg, str)
            and not arg.startswith("/")
            and ".." not in arg)


def run_command(command, name):
    """Run a media command in the shared directory."""
    try:
        result = subprocess.run(command, cwd=DATA_DIR, capture_output=True,
                                text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return -1, "", f"{name} timed out"
    except OSError as error:
        return -1, "", f"Could not start {name}: {error}"
    return result.returncode, result.stdout, result.stderr


def run_ffmpeg(args):
    """Run FFmpeg inside /data and return (returncode, stdout, stderr)."""
    return run_command(["ffmpeg", "-hide_banner", "-nostdin", "-y"] + args,
                       "FFmpeg")


# The only ffprobe queries the worker accepts (the API can't send its own)
PROBE_PATH = re.compile(r"[0-9a-f]{32}/in\.mp4")
PROBE_MODES = {
    "video": ["-select_streams", "V:0", "-show_entries",
              "stream=codec_name,profile,level,width,height,pix_fmt,"
              "avg_frame_rate,bit_rate,duration:"
              "format=format_name,duration,size,bit_rate"],
    "tracks": ["-show_entries", "stream=index,codec_type,codec_name"],
    "frames": ["-select_streams", "V:0", "-show_frames",
               "-show_entries", "frame=pict_type,pkt_size"],
}


def run_ffprobe(path, mode):
    """Run one of the worker's fixed ffprobe queries."""
    return run_command([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file",
        *PROBE_MODES[mode], "-of", "json", "-i", path,
    ], "ffprobe")


def output(returncode, stdout, stderr, keep_stdout=False):
    """Answer body. The end of the output is enough (metrics and errors are
    printed last), except ffprobe's JSON, which must stay complete."""
    return {"returncode": returncode,
            "stdout": stdout if keep_stdout else stdout[-5000:],
            "stderr": stderr[-5000:]}


def handle_run(payload):
    """POST /run: {"args": [...]} -> run ffmpeg with those arguments."""
    args = payload.get("args")
    if not isinstance(args, list):
        return 400, {"error": "body must be {\"args\": [...]}"}
    if not all(map(is_safe_arg, args)):
        return 400, {"error": "arguments must stay in /data"}
    return 200, output(*run_ffmpeg(args))


def handle_probe(payload):
    """POST /probe: {"path": "<job>/in.mp4", "mode": ...} -> ffprobe JSON."""
    path = payload.get("path")
    if not isinstance(path, str) or not PROBE_PATH.fullmatch(path):
        return 400, {"error": "path must identify a shared MP4 job"}
    mode = payload.get("mode", "video")
    if mode not in PROBE_MODES:
        return 400, {"error": "mode must be video, tracks, or frames"}
    return 200, output(*run_ffprobe(path, mode), keep_stdout=True)


POST_ROUTES = {"/run": handle_run, "/probe": handle_probe}


class Handler(BaseHTTPRequestHandler):

    def send_json(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self.send_json(200, {"status": "ok"})
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        handler = POST_ROUTES.get(self.path)
        if handler is None:
            self.send_json(404, {"error": "not found"})
            return
        payload = self.read_payload()
        if payload is None:
            self.send_json(400, {"error": "invalid body size"})
            return
        self.send_json(*handler(payload))

    def read_payload(self):
        """The JSON body as a dict ({} if it is not valid JSON), or None
        if its size is out of range."""
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return None
        if length <= 0 or length > MAX_BODY:
            return None
        try:
            payload = json.loads(self.rfile.read(length))
        except ValueError:
            return {}
        return payload if isinstance(payload, dict) else {}

    def log_message(self, fmt, *args):
        # One short line per request in `docker compose logs ffmpeg`
        print(f"[ffmpeg-server] {self.command} {self.path}", flush=True)


if __name__ == "__main__":
    print(f"FFmpeg server listening on port {PORT}", flush=True)
    # Threading: several API requests can run FFmpeg at the same time
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
