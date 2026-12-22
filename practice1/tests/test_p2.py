"""
P2 tests: transcoding building blocks, background jobs and the new routes.

Unit tests (no FFmpeg needed) check the FFmpeg arguments we build, the
ladder logic, the Codec Wars measurements with a fake FFmpeg and the job
progress. Integration tests use the real FFmpeg container and are skipped
when it is not running (same pattern as tests/test_endpoints.py).

    docker compose run --rm --build api pytest
"""

import json
import os
import time
import urllib.request
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import ffmpeg_client, jobs as jobs_module
from app.main import app
from services import transcoding
from services.charts import codec_wars_chart
from services.video import thumbnail_args
from services.transcoding import (
    ALL_ENCODERS,
    CONVERTER_ENCODERS,
    EncodingLadder,
    Rendition,
)

client = TestClient(app)


def ffmpeg_container_running():
    try:
        urllib.request.urlopen(f"{ffmpeg_client.FFMPEG_URL}/health", timeout=2)
        return True
    except OSError:
        return False


FFMPEG_UP = ffmpeg_container_running()
needs_ffmpeg = pytest.mark.skipif(
    not FFMPEG_UP, reason="needs the FFmpeg container (run with docker compose)")


def worker_has_libvmaf():
    if not FFMPEG_UP:
        return False
    # Ask for this one filter: the full `-filters` list is ~40 000
    # characters and the worker only returns the last 5 000 of stdout,
    # so "libvmaf" (in the middle of the list) was never found and the
    # real VMAF test was always skipped.
    try:
        help_text = ffmpeg_client._call(["-h", "filter=libvmaf"])["stdout"]
        return "Filter libvmaf" in help_text
    except ffmpeg_client.FFmpegError:
        return False


# Encoders (inheritance)

def test_every_encoder_shares_the_base_arguments():
    for encoder in ALL_ENCODERS.values():
        args = encoder.video_args(1500)
        assert args[:4] == ["-c:v", encoder.ffmpeg_codec, "-b:v", "1500k"]
        assert args[-2:] == ["-pix_fmt", "yuv420p"]


def test_converter_offers_the_four_codecs():
    assert set(CONVERTER_ENCODERS) == {"vp8", "vp9", "h265", "av1"}
    assert CONVERTER_ENCODERS["vp8"].container == "webm"
    assert CONVERTER_ENCODERS["vp9"].container == "webm"
    assert CONVERTER_ENCODERS["h265"].output_name() == "out.mp4"
    assert CONVERTER_ENCODERS["av1"].ffmpeg_codec == "libsvtav1"


def test_vp9_reuses_vp8_options_and_adds_row_mt():
    vp8 = CONVERTER_ENCODERS["vp8"].speed_args()
    vp9 = CONVERTER_ENCODERS["vp9"].speed_args()
    assert vp9[:len(vp8)] == vp8
    assert vp9[-2:] == ["-row-mt", "1"]


def test_h265_is_tagged_hvc1_for_apple_players():
    assert "hvc1" in CONVERTER_ENCODERS["h265"].speed_args()


def test_indexed_arguments_for_one_stream_of_many():
    args = ALL_ENCODERS["h264"].video_args(800, index=2)
    assert args[:4] == ["-c:v:2", "libx264", "-b:v:2", "800k"]
    assert ALL_ENCODERS["vp9"].audio_args(index=1)[:2] == ["-c:a:1", "libopus"]


def test_convert_args_keep_paths_inside_the_job():
    args = transcoding.convert_args("abc", CONVERTER_ENCODERS["av1"], 900)
    assert args[args.index("-i") + 1] == "abc/in.mp4"
    assert args[-1] == "abc/out.mp4"
    assert "0:a:0?" in args          # audio is optional
    assert not any(a.startswith("/") or ".." in a for a in args)


# Ladder (composition)

def test_ladder_never_upscales():
    ladder = EncodingLadder()
    assert [r.name for r in ladder.renditions_for(1080)] == [
        "1080p", "720p", "480p", "360p"]
    assert [r.name for r in ladder.renditions_for(720)] == [
        "720p", "480p", "360p"]


def test_ladder_smaller_than_every_step_keeps_one_rendition():
    steps = EncodingLadder().renditions_for(181)
    assert len(steps) == 1
    assert steps[0].height == 180      # even height for 4:2:0


def test_rendition_keeps_aspect_ratio_and_even_width():
    assert Rendition("480p", 480, 1400).width_for(1920, 1080) == 854
    assert Rendition("360p", 360, 800).width_for(1920, 1080) == 640
    assert Rendition("x", 100, 1).width_for(333, 200) % 2 == 0


def test_ladder_uses_the_same_encoder_objects_as_the_converter():
    vp9 = CONVERTER_ENCODERS["vp9"]
    ladder = EncodingLadder(encoder=vp9)
    args, steps = ladder.hls_args("job", 1280, 720, 30, has_audio=True)
    assert args.count("libvpx-vp9") == len(steps) == 3


def test_hls_arguments():
    args, steps = EncodingLadder().hls_args("job", 1920, 1080, 24,
                                            has_audio=False)
    assert len(steps) == 4
    # keyframe every 2 s at 24 fps, aligned in every rendition
    assert args[args.index("-g") + 1] == "48"
    assert args[args.index("-sc_threshold") + 1] == "0"
    assert args[args.index("-var_stream_map") + 1] == (
        "v:0,name:1080p v:1,name:720p v:2,name:480p v:3,name:360p")
    assert args[-1] == "job/hls/%v/index.m3u8"
    assert "-b:v:3" in args and args[args.index("-b:v:3") + 1] == "800k"


# Codec Wars with a fake FFmpeg

def test_codec_wars_measures_time_size_and_vmaf(tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    scores = iter([60.0, 80.0, 85.0, 90.0])
    ticks = iter(range(100))
    commands = []

    def fake_step(args):
        commands.append(args)
        if "-lavfi" in args:      # VMAF step: write libvmaf's JSON log
            log = args[args.index("-lavfi") + 1].split("log_path=")[1].split(":")[0]
            (tmp_path / log).write_text(json.dumps(
                {"pooled_metrics": {"vmaf": {"mean": next(scores)}}}))
        else:                     # encode step: a 250000-byte "video"
            (tmp_path / args[-1]).write_bytes(b"x" * 250_000)

    table = transcoding.codec_wars("job", str(job), 1000, 2, fake_step,
                                   fps=30, clock=lambda: next(ticks))

    assert [row["codec"] for row in table] == ["VP8", "VP9", "H.265", "AV1"]
    assert [row["vmaf"] for row in table] == [60.0, 80.0, 85.0, 90.0]
    assert all(row["size_bytes"] == 250_000 for row in table)
    assert all(row["real_kbps"] == 1000 for row in table)   # 250 kB * 8 / 2 s
    assert all(row["encode_seconds"] == 1 for row in table)
    assert len(commands) == 8
    # Same target bitrate and same seconds for every codec: a fair war
    encodes = [c for c in commands if "-lavfi" not in c]
    assert all(c[c.index("-b:v") + 1] == "1000k" for c in encodes)
    assert all(c[c.index("-t") + 1] == "2" for c in encodes)
    # VMAF pairs frames by number (WebM's millisecond timestamps misalign)
    vmafs = [c for c in commands if "-lavfi" in c]
    assert all("setpts=N/30/TB" in c[c.index("-lavfi") + 1] for c in vmafs)


def test_codec_wars_chart_is_a_png(tmp_path):
    table = [{"codec": c, "encode_seconds": 1.5, "size_bytes": 10**6, "vmaf": 80}
             for c in ("VP8", "VP9", "H.265", "AV1")]
    out = tmp_path / "chart.png"
    codec_wars_chart(table, 1500, str(out))
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


# Jobs and progress

def test_progress_reads_ffmpeg_progress_file(tmp_path, monkeypatch):
    monkeypatch.setattr(ffmpeg_client, "DATA_DIR", str(tmp_path))
    job = jobs_module.Job("convert", {})
    os.makedirs(job.path)
    job.status, job.steps_total, job.steps_done = "running", 2, 1
    job.step_seconds = 10
    with open(os.path.join(job.path, "progress.txt"), "w") as f:
        f.write("frame=10\nout_time_us=2000000\nprogress=continue\n"
                "frame=20\nout_time_us=5000000\nprogress=continue\n")
    # 1 step done + half of the second one = 75 %
    assert job.progress() == 75.0
    job.status = "done"
    assert job.progress() == 100.0


def test_run_step_adds_progress_arguments(tmp_path, monkeypatch):
    monkeypatch.setattr(ffmpeg_client, "DATA_DIR", str(tmp_path))
    job = jobs_module.Job("convert", {})
    os.makedirs(job.path)
    seen = []
    job.run_step(["-i", "x"], 5, runner=lambda args: seen.append(args))
    assert seen[0][:3] == ["-progress", f"{job.id}/progress.txt", "-nostats"]
    assert job.steps_done == 1


def test_failed_job_reports_the_error(tmp_path, monkeypatch):
    monkeypatch.setattr(ffmpeg_client, "DATA_DIR", str(tmp_path))
    manager = jobs_module.JobManager()
    job = manager.create("convert", {})

    def broken(job):
        raise ffmpeg_client.FFmpegError("FFmpeg failed: boom")

    manager.start(job, broken).result(timeout=5)
    assert job.status == "failed"
    assert job.to_dict()["error"] == "FFmpeg failed: boom"


# Routes: validation (no FFmpeg needed)

def test_thumbnail_args_for_partial_row():
    args = thumbnail_args("abc", 10.0, 5)
    assert args[args.index("-i") + 1] == "abc/in.mp4"
    graph = args[args.index("-vf") + 1]
    assert "fps=5/10.0" in graph
    assert "scale=160:90" in graph
    assert "tile=3x2:nb_frames=5" in graph
    assert args[args.index("-frames:v") + 1] == "1"
    assert args[-1] == "abc/sheet.png"


@pytest.mark.parametrize("count", ["0", "26", "-1", "3.5", "abc"])
def test_thumbnails_reject_invalid_count(count):
    response = client.post("/video/thumbnails", data={"count": count},
                           files={"file": ("clip.mp4", b"test")})
    assert response.status_code == 400
    assert "count" in response.json()["detail"]


def test_thumbnails_clean_up_on_worker_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(ffmpeg_client, "DATA_DIR", str(tmp_path))

    def offline(job, **kwargs):
        raise ffmpeg_client.FFmpegError("worker unavailable")

    monkeypatch.setattr(ffmpeg_client, "probe_mp4", offline)
    response = client.post("/video/thumbnails", files={"file": ("a", b"x")})
    assert response.status_code == 503
    assert not list(tmp_path.iterdir())


def test_convert_rejects_unknown_codec():
    response = client.post("/video/convert",
                           files={"file": ("a.mp4", b"1234", "video/mp4")},
                           data={"codec": "divx"})
    assert response.status_code == 400
    assert "vp8" in response.json()["detail"]


@pytest.mark.parametrize("kbps", [10, 999999])
def test_convert_rejects_bad_bitrate(kbps):
    response = client.post("/video/convert",
                           files={"file": ("a.mp4", b"1234", "video/mp4")},
                           data={"codec": "vp9", "bitrate_kbps": kbps})
    assert response.status_code == 400


def test_codec_wars_rejects_bad_seconds():
    response = client.post("/video/codec-wars",
                           files={"file": ("a.mp4", b"1234", "video/mp4")},
                           data={"seconds": 0})
    assert response.status_code == 400


def test_unknown_job_is_404():
    assert client.get("/jobs/does-not-exist").status_code == 404
    assert client.delete("/jobs/does-not-exist").status_code == 404


def test_gui_is_served():
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    page = client.get("/ui/")
    assert page.status_code == 200
    assert "Monster API" in page.text


# Routes: real FFmpeg container

def make_clip(seconds=2, size="320x180", audio=True):
    """Generate a small test MP4 inside the shared volume and return it."""
    with ffmpeg_client.job_folder() as (job, path):
        args = ["-f", "lavfi", "-i", f"testsrc2=size={size}:rate=24"]
        if audio:
            args += ["-f", "lavfi", "-i", "sine=frequency=440"]
        args += ["-t", str(seconds), "-c:v", "libx264", "-pix_fmt", "yuv420p"]
        args += ["-c:a", "aac"] if audio else []
        ffmpeg_client.run_ffmpeg(args + [f"{job}/clip.mp4"])
        with open(os.path.join(path, "clip.mp4"), "rb") as clip:
            return clip.read()


def wait_for(job_id, timeout=300):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/jobs/{job_id}").json()
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.5)
    raise AssertionError("job did not finish in time")


@needs_ffmpeg
def test_thumbnails_reject_non_video():
    response = client.post("/video/thumbnails",
                           files={"file": ("fake.mp4", b"not a video")})
    assert response.status_code == 400


@needs_ffmpeg
@pytest.mark.parametrize("count, size", [
    (None, (480, 270)), (1, (160, 90)), (25, (800, 450)),
])
def test_thumbnail_png_size_and_codec(count, size):
    response = client.post(
        "/video/thumbnails", data={} if count is None else {"count": count},
        files={"file": ("video.mp4", make_clip(seconds=0.5))})
    assert response.status_code == 200, response.text[:200]
    assert response.headers["content-type"] == "image/png"
    with ffmpeg_client.job_folder() as (job, path):
        (Path(path) / "in.mp4").write_bytes(response.content)
        video = ffmpeg_client.probe_mp4(job)["streams"][0]
    assert video["codec_name"] == "png"
    assert (video["width"], video["height"]) == size


@needs_ffmpeg
def test_thumbnail_grid_samples_in_time_order():
    # Five seconds of increasing brightness. A repeated first frame or a
    # sixth sample in the spare cell would pass a dimensions-only test.
    with ffmpeg_client.job_folder() as (job, path):
        ffmpeg_client.run_ffmpeg([
            "-f", "lavfi", "-i", "color=black:s=160x90:r=10:d=5,"
            "geq=lum='40+40*floor(T)':cb=128:cr=128",
            "-c:v", "libx264", f"{job}/clip.mp4",
        ])
        clip = (Path(path) / "clip.mp4").read_bytes()
    response = client.post("/video/thumbnails", data={"count": 5},
                           files={"file": ("clip.mp4", clip)})
    assert response.status_code == 200, response.text[:200]
    with Image.open(BytesIO(response.content)) as png:
        assert png.size == (480, 180)
        gray = png.convert("L")
        centers = [gray.getpixel((x, y))
                   for y in (45, 135) for x in (80, 240, 400)]
    assert centers == pytest.approx([28, 75, 121, 168, 214, 0], abs=5)


@needs_ffmpeg
def test_rejects_a_file_that_is_not_a_video():
    response = client.post("/video/convert",
                           files={"file": ("a.mp4", b"not a video", "video/mp4")},
                           data={"codec": "vp9"})
    assert response.status_code == 400


@needs_ffmpeg
@pytest.mark.parametrize("codec, ffprobe_name, extension", [
    ("vp8", "vp8", "webm"), ("vp9", "vp9", "webm"),
    ("h265", "hevc", "mp4"), ("av1", "av1", "mp4")])
def test_convert_produces_the_requested_codec(codec, ffprobe_name, extension):
    response = client.post("/video/convert",
                           files={"file": ("clip.mp4", make_clip(), "video/mp4")},
                           data={"codec": codec, "bitrate_kbps": 500})
    assert response.status_code == 202
    job = wait_for(response.json()["job_id"])
    assert job["status"] == "done", job["error"]
    assert job["result"]["file"] == f"out.{extension}"

    video = client.get(f"/jobs/{job['id']}/files/out.{extension}")
    assert video.status_code == 200
    # Check the REAL codec of the output with ffprobe, not only the name
    with ffmpeg_client.job_folder() as (check, path):
        with open(os.path.join(path, "in.mp4"), "wb") as out:
            out.write(video.content)
        streams = ffmpeg_client.probe_mp4(check, mode="tracks")["streams"]
    assert streams[0]["codec_type"] == "video"
    assert streams[0]["codec_name"] == ffprobe_name
    assert client.delete(f"/jobs/{job['id']}").status_code == 200


@needs_ffmpeg
def test_ladder_builds_hls_without_upscaling():
    response = client.post("/video/ladder",
                           files={"file": ("clip.mp4", make_clip(size="854x480"),
                                           "video/mp4")})
    job = wait_for(response.json()["job_id"])
    assert job["status"] == "done", job["error"]
    assert [r["name"] for r in job["result"]["renditions"]] == ["480p", "360p"]

    master = client.get(f"/jobs/{job['id']}/files/hls/master.m3u8")
    assert master.status_code == 200
    assert "RESOLUTION=854x480" in master.text
    assert "RESOLUTION=640x360" in master.text
    assert "hls/480p/index.m3u8" in job["files"]
    assert any(f.startswith("hls/360p/segment_") for f in job["files"])
    # A file outside the job folder is never served
    outside = client.get(f"/jobs/{job['id']}/files/..%2F..%2Fetc%2Fpasswd")
    assert outside.status_code == 404


@needs_ffmpeg
@pytest.mark.skipif(not worker_has_libvmaf(),
                    reason="the FFmpeg worker has no libvmaf")
def test_codec_wars_with_real_vmaf():
    response = client.post("/video/codec-wars",
                           files={"file": ("clip.mp4", make_clip(audio=False),
                                           "video/mp4")},
                           data={"bitrate_kbps": 400, "seconds": 1})
    job = wait_for(response.json()["job_id"], timeout=600)
    assert job["status"] == "done", job["error"]
    table = job["result"]["table"]
    assert [row["codec"] for row in table] == ["VP8", "VP9", "H.265", "AV1"]
    assert all(0 <= row["vmaf"] <= 100 for row in table)
    assert "codec_wars.png" in job["files"]
