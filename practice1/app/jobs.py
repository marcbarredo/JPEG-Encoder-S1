"""
P2: background jobs with progress.

Converting BBB to AV1 or building a ladder takes minutes, too long for one
HTTP request. So the API answers at once with a job id, does the work in a
background thread, and the GUI asks GET /jobs/<id> for the progress.

How the progress works: every FFmpeg command gets
`-progress <job>/progress.txt`, so FFmpeg itself writes how far it is
(out_time_us) into the SHARED VOLUME. The API reads that file and divides
by the video duration. No extra channel between the containers is needed.

Jobs live in memory: if the API restarts, the list is lost (fine for a
lab; a real service would use a database and a queue like Celery).
"""

import os
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from app import ffmpeg_client

# One job at a time: Codec Wars measures encoding TIME, so two jobs
# running together would make the numbers unfair (and a laptop has few cores)
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="p2-job")


class Job:
    """One unit of background work and everything the GUI needs to show it."""

    def __init__(self, kind, params):
        self.id = uuid.uuid4().hex          # also the folder name in /data
        self.kind = kind
        self.params = params
        self.status = "queued"              # queued -> running -> done/failed
        self.error = None
        self.result = None
        self.created = time.time()
        self.finished = None
        # Progress = finished steps + how far FFmpeg is in the current one
        self.steps_total = 1
        self.steps_done = 0
        self.step_seconds = None            # media duration of current step
        self.source = None                  # ffprobe summary of the upload

    @property
    def path(self):
        return os.path.join(ffmpeg_client.DATA_DIR, self.id)

    def run_step(self, args, seconds, runner=None):
        """
        Run one FFmpeg command through the worker and count it as a step.
        `seconds` is the media duration this command processes.
        """
        runner = runner or ffmpeg_client.run_ffmpeg
        progress_file = os.path.join(self.path, "progress.txt")
        if os.path.exists(progress_file):
            os.remove(progress_file)
        self.step_seconds = seconds
        output = runner(["-progress", f"{self.id}/progress.txt", "-nostats",
                         *args])
        self.steps_done += 1
        return output

    def progress(self):
        """0-100. Reads FFmpeg's own progress file from the shared volume."""
        if self.status == "done":
            return 100.0
        if self.status != "running":
            return 0.0
        current = 0.0
        if self.step_seconds:
            current = min(1.0, _read_out_time(
                os.path.join(self.path, "progress.txt")) / self.step_seconds)
        done = (self.steps_done + current) / max(1, self.steps_total)
        return round(min(99.0, 100 * done), 1)

    def files(self):
        """Every file the job produced (relative paths), for the GUI."""
        if not os.path.isdir(self.path):
            return []
        found = []
        for folder, _, names in os.walk(self.path):
            for name in names:
                if name in ("in.mp4", "progress.txt"):
                    continue
                full = os.path.join(folder, name)
                found.append(os.path.relpath(full, self.path).replace(os.sep, "/"))
        return sorted(found)

    def to_dict(self):
        return {
            "id": self.id,
            "kind": self.kind,
            "params": self.params,
            "source": self.source,
            "status": self.status,
            "progress": self.progress(),
            "error": self.error,
            "result": self.result,
            "files": self.files() if self.status == "done" else [],
        }


def _read_out_time(path):
    """Last `out_time_us=` written by FFmpeg -progress, in seconds."""
    try:
        with open(path, encoding="utf-8", errors="ignore") as progress:
            lines = progress.read().splitlines()
    except OSError:
        return 0.0
    for line in reversed(lines):
        if line.startswith("out_time_us="):
            try:
                return max(0, int(line.split("=", 1)[1])) / 1_000_000
            except ValueError:
                return 0.0
    return 0.0


class JobManager:
    """Keeps the jobs and runs them in the background."""

    def __init__(self, executor=None):
        self._jobs = {}
        self._lock = threading.Lock()
        self._executor = executor or _executor

    def create(self, kind, params):
        job = Job(kind, params)
        os.makedirs(job.path)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def get(self, job_id):
        with self._lock:
            return self._jobs.get(job_id)

    def all(self):
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.created,
                          reverse=True)

    def delete(self, job_id):
        with self._lock:
            job = self._jobs.pop(job_id, None)
        if job:
            shutil.rmtree(job.path, ignore_errors=True)
        return job

    def start(self, job, work):
        """Run work(job) in the background; it returns the job result."""
        def wrapper():
            job.status = "running"
            try:
                job.result = work(job)
                job.status = "done"
            except Exception as error:   # report ANY failure to the GUI
                job.error = str(error) or error.__class__.__name__
                job.status = "failed"
            finally:
                job.finished = time.time()
        return self._executor.submit(wrapper)


jobs = JobManager()
