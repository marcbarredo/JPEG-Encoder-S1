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
"""

import json
import os
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DATA_DIR = os.environ.get("DATA_DIR", "/data")
PORT = int(os.environ.get("PORT", "9000"))
TIMEOUT = 60          # seconds: a stuck FFmpeg can't block us forever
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


def run_ffmpeg(args):
    """Run FFmpeg inside /data and return (returncode, stdout, stderr)."""
    # A list (no shell=True), so the arguments can't inject commands
    command = ["ffmpeg", "-hide_banner", "-nostdin", "-y"] + args
    try:
        result = subprocess.run(command, cwd=DATA_DIR, capture_output=True,
                                text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return -1, "", "FFmpeg timed out"
    return result.returncode, result.stdout, result.stderr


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
        if self.path != "/run":
            self.send_json(404, {"error": "not found"})
            return

        length = int(self.headers.get("Content-Length", 0))
        if length <= 0 or length > MAX_BODY:
            self.send_json(400, {"error": "invalid body size"})
            return

        try:
            args = json.loads(self.rfile.read(length))["args"]
        except (ValueError, KeyError, TypeError):
            self.send_json(400, {"error": "body must be {\"args\": [...]}"})
            return

        if not isinstance(args, list) or not all(map(is_safe_arg, args)):
            self.send_json(400, {"error": "arguments must stay in /data"})
            return

        returncode, stdout, stderr = run_ffmpeg(args)
        # The end of the output is enough (metrics and errors are last)
        self.send_json(200, {"returncode": returncode,
                             "stdout": stdout[-5000:],
                             "stderr": stderr[-5000:]})

    def log_message(self, fmt, *args):
        # One short line per request in `docker compose logs ffmpeg`
        print(f"[ffmpeg-server] {self.command} {self.path}", flush=True)


if __name__ == "__main__":
    print(f"FFmpeg server listening on port {PORT}", flush=True)
    # Threading: several API requests can run FFmpeg at the same time
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
