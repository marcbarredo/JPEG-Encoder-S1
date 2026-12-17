"""
EXERCISE 7: tests for every endpoint (FastAPI TestClient).

Run them inside Docker with:
    docker compose run --rm api pytest

The tests marked "needs the FFmpeg container" talk to the real FFmpeg
container. Inside docker compose it is always running; on a laptop
without it they are skipped instead of failing.
"""

import asyncio
import io
import os
import threading
import urllib.request

import cv2
import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import ffmpeg_client, main
from services import battle as battle_service

client = TestClient(main.app)


# Helpers and fixtures

def make_png(width=64, height=48):
    """Small synthetic test image (gradient + noise), encoded as PNG."""
    rng = np.random.default_rng(0)
    x = np.linspace(0, 255, width)
    y = np.linspace(0, 255, height)[:, None]
    image = np.zeros((height, width, 3), dtype=np.uint8)
    image[..., 0] = x
    image[..., 1] = y
    image[..., 2] = rng.integers(0, 256, (height, width))
    return cv2.imencode(".png", image)[1].tobytes()


def upload(data=None, name="test.png"):
    """Build the `files` argument for an image upload."""
    if data is None:
        data = make_png()
    return {"file": (name, data, "image/png")}


def ffmpeg_container_running():
    """True if the FFmpeg container answers its /health endpoint."""
    try:
        urllib.request.urlopen(f"{ffmpeg_client.FFMPEG_URL}/health",
                               timeout=2)
        return True
    except OSError:
        return False


needs_ffmpeg = pytest.mark.skipif(
    not ffmpeg_container_running(),
    reason="needs the FFmpeg container (run with docker compose)")


@pytest.fixture
def tmp_data_dir(tmp_path, monkeypatch):
    """Use a temporary folder instead of the shared volume /data."""
    monkeypatch.setattr(ffmpeg_client, "DATA_DIR", str(tmp_path))
    return tmp_path


# POST /color/rgb-to-yuv

def test_rgb_to_yuv_white():
    """White has full luma and no color: Y = 255, U = V = 0."""
    response = client.post("/color/rgb-to-yuv",
                           json={"r": 255, "g": 255, "b": 255})

    assert response.status_code == 200
    yuv = response.json()
    assert yuv["Y"] == pytest.approx(255, abs=0.01)
    assert yuv["U"] == pytest.approx(0, abs=0.01)
    assert yuv["V"] == pytest.approx(0, abs=0.01)


def test_rgb_to_yuv_out_of_range():
    response = client.post("/color/rgb-to-yuv",
                           json={"r": 300, "g": 0, "b": 0})
    assert response.status_code == 400


def test_rgb_to_yuv_missing_field():
    """Pydantic rejects the request before our code runs."""
    response = client.post("/color/rgb-to-yuv", json={"r": 10, "g": 20})
    assert response.status_code == 422


# POST /image/resize

def test_resize_returns_png_with_new_size():
    response = client.post("/image/resize", files=upload(),
                           data={"width": 32, "height": 24})

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    image = Image.open(io.BytesIO(response.content))
    assert image.size == (32, 24)


@pytest.mark.parametrize("width, height", [(0, 10), (10, -5),
                                           (5000, 5000)])
def test_resize_invalid_dimensions(width, height):
    response = client.post("/image/resize", files=upload(),
                           data={"width": width, "height": height})
    assert response.status_code == 400


def test_resize_corrupt_image():
    """Bytes that are not an image must give 400, not a crash."""
    response = client.post("/image/resize",
                           files=upload(b"this is not an image"),
                           data={"width": 10, "height": 10})
    assert response.status_code == 400


def test_resize_empty_file():
    response = client.post("/image/resize", files=upload(b""),
                           data={"width": 10, "height": 10})
    assert response.status_code == 400


def test_resize_rejects_file_over_upload_limit(monkeypatch):
    image = make_png()
    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", len(image) - 1)

    response = client.post("/image/resize", files=upload(image),
                           data={"width": 10, "height": 10})

    assert response.status_code == 400
    assert "10 MiB" in response.json()["detail"]


def test_resize_rejects_request_over_body_limit():
    response = client.post(
        "/image/resize",
        files=upload(b"\0" * main.MAX_REQUEST_BYTES),
        data={"width": 10, "height": 10},
    )

    assert response.status_code == 413


def test_resize_checks_oversized_png_before_decoding(monkeypatch):
    image = io.BytesIO()
    Image.new("RGB", (2001, 2000)).save(image, format="PNG")

    def unexpected_decode(*args):
        pytest.fail("The oversized PNG reached the decoder")

    monkeypatch.setattr(cv2, "imdecode", unexpected_decode)
    response = client.post("/image/resize", files=upload(image.getvalue()),
                           data={"width": 10, "height": 10})

    assert response.status_code == 400
    assert response.json()["detail"] == "Image dimensions are too large"


# POST /image/chroma

# Pillow's code for each subsampling: 0 = 4:4:4, 1 = 4:2:2, 2 = 4:2:0
@pytest.mark.parametrize("chroma, pillow_code", [("4:4:4", 0),
                                                 ("4:2:2", 1),
                                                 ("4:2:0", 2)])
def test_chroma_subsampling(chroma, pillow_code):
    """The returned JPEG really uses the chroma format we asked for."""
    from PIL import JpegImagePlugin

    response = client.post("/image/chroma", files=upload(),
                           data={"chroma": chroma})

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["x-chroma-format"] == chroma
    jpeg = Image.open(io.BytesIO(response.content))
    assert JpegImagePlugin.get_sampling(jpeg) == pillow_code


def test_chroma_invalid_format():
    response = client.post("/image/chroma", files=upload(),
                           data={"chroma": "4:1:1"})
    assert response.status_code == 400


# POST /jpeg/encode

def test_jpeg_encode_returns_size_and_psnr():
    response = client.post("/jpeg/encode", files=upload(),
                           data={"quality": 50})

    assert response.status_code == 200
    result = response.json()
    assert result["image_width"] == 64
    assert result["image_height"] == 48
    assert result["blocks"] == (64 // 8) * (48 // 8)
    assert result["estimated_size_bytes"] == result["rle_pairs"] * 4
    assert result["psnr_db"] > 20


def test_jpeg_encode_more_quality_more_psnr_and_size():
    """Higher quality factor: better PSNR but a bigger file."""
    low = client.post("/jpeg/encode", files=upload(),
                      data={"quality": 10}).json()
    high = client.post("/jpeg/encode", files=upload(),
                       data={"quality": 90}).json()

    assert high["psnr_db"] > low["psnr_db"]
    assert high["rle_pairs"] > low["rle_pairs"]


@pytest.mark.parametrize("quality", [0, 101])
def test_jpeg_encode_invalid_quality(quality):
    response = client.post("/jpeg/encode", files=upload(),
                           data={"quality": quality})
    assert response.status_code == 400


def test_health_responds_while_mini_jpeg_is_encoding(monkeypatch):
    started = threading.Event()
    release = threading.Event()
    encode = main.MiniJPEG.encode

    def paused_encode(codec, image, quality):
        started.set()
        assert release.wait(timeout=5), "Encoding did not leave the event loop free"
        return encode(codec, image, quality)

    monkeypatch.setattr(main.MiniJPEG, "encode", paused_encode)

    async def check_requests():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app), base_url="http://test",
        ) as async_client:
            encoding = asyncio.create_task(
                async_client.post("/jpeg/encode", files=upload())
            )
            try:
                assert await asyncio.to_thread(started.wait, 5)
                response = await asyncio.wait_for(async_client.get("/health"), 2)
                assert response.json() == {"status": "ok"}
                assert not encoding.done()
            finally:
                release.set()
                encoded_response = await encoding
            assert encoded_response.status_code == 200

    asyncio.run(check_requests())


# POST /battle (logic tested without FFmpeg)

def fake_runner_for(job_path):
    """
    Pretend to be FFmpeg: the output file gets 100000 / q bytes (bigger
    q = smaller file, like the real encoders) and the metrics are fixed
    numbers. This checks our binary search without running FFmpeg.
    """
    def runner(args):
        if "-q:v" in args:
            q = int(args[args.index("-q:v") + 1])
            name = os.path.basename(args[-1])
            with open(os.path.join(job_path, name), "wb") as f:
                f.write(b"x" * (100000 // q))
            return ""
        if "psnr" in args:
            return "PSNR y:30.0 average:31.5 min:31.5 max:31.5"
        return "SSIM Y:0.9 All:0.95 (13.0)"
    return runner


def test_compress_to_size_finds_best_quality(tmp_path):
    """Smallest q whose size fits: 100000 / q <= 15000 -> q = 7."""
    runner = fake_runner_for(tmp_path)
    q, size, fits = battle_service.compress_to_size(
        "jpeg", "job", tmp_path, 15000, runner)

    assert (q, size, fits) == (7, 100000 // 7, True)


def test_compress_to_size_target_too_small(tmp_path):
    """Not even the strongest compression fits: report it, don't crash."""
    runner = fake_runner_for(tmp_path)
    q, size, fits = battle_service.compress_to_size(
        "jpeg", "job", tmp_path, 100, runner)

    assert q == 31
    assert fits is False


def test_battle_result_format(tmp_path):
    runner = fake_runner_for(tmp_path)
    result = battle_service.battle("job", tmp_path, 15000, runner)

    assert result["target_size_bytes"] == 15000
    for codec in ("jpeg", "jpeg2000"):
        assert result[codec]["psnr_db"] == 31.5
        assert result[codec]["ssim"] == 0.95
        assert result[codec]["size_bytes"] <= 15000
    assert result["winner"] == "draw"


@pytest.mark.parametrize("target_size", [10, 999999999])
def test_battle_invalid_target_size(target_size):
    response = client.post("/battle", files=upload(),
                           data={"target_size": target_size})
    assert response.status_code == 400


@pytest.mark.parametrize("width, height", [(8, 8), (14, 32), (32, 14)])
def test_battle_rejects_images_too_small_for_ssim(width, height, tmp_data_dir):
    response = client.post("/battle", files=upload(make_png(width, height)))

    assert response.status_code == 400
    assert "at least 15 pixels" in response.json()["detail"]
    assert not list(tmp_data_dir.iterdir())


def test_battle_ffmpeg_down(tmp_data_dir, monkeypatch):
    """If the FFmpeg container fails, answer 503 and clean the job folder."""
    def broken_runner(args):
        raise ffmpeg_client.FFmpegError("FFmpeg container not available")

    monkeypatch.setattr(ffmpeg_client, "run_ffmpeg", broken_runner)

    response = client.post("/battle", files=upload(),
                           data={"target_size": 5000})

    assert response.status_code == 503
    assert os.listdir(tmp_data_dir) == []


# Exercise 5: talking to the FFmpeg container

def test_job_folder_is_deleted(tmp_data_dir):
    with ffmpeg_client.job_folder() as (job, job_path):
        assert os.path.isdir(job_path)
        assert ".." not in job and "/" not in job
    assert not os.path.exists(job_path)


def test_ffmpeg_unreachable(monkeypatch):
    """Nobody listens on port 1: we must get FFmpegError, not a crash."""
    monkeypatch.setattr(ffmpeg_client, "FFMPEG_URL", "http://127.0.0.1:1")

    with pytest.raises(ffmpeg_client.FFmpegError):
        ffmpeg_client.run_ffmpeg(["-version"])

    response = client.get("/ffmpeg/version")
    assert response.status_code == 503


# POST /video/resize

def video_upload(data):
    return {"file": ("clip.mp4", data, "video/mp4")}


@pytest.mark.parametrize("width, height", [
    (0, 100), (100, -1), (5000, 10), (3000, 2000)
])
def test_video_resize_invalid_dimensions(width, height, tmp_data_dir):
    response = client.post("/video/resize", files=video_upload(b"clip"),
                           data={"width": width, "height": height})
    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid output dimensions"
    assert not list(tmp_data_dir.iterdir())


@pytest.mark.parametrize("content", [b"", b"not an MP4", make_png()])
def test_video_resize_invalid_upload(content, tmp_data_dir):
    response = client.post("/video/resize", files=video_upload(content),
                           data={"width": 80, "height": 60})
    assert response.status_code == 400
    assert not list(tmp_data_dir.iterdir())


def test_video_resize_upload_limit(monkeypatch, tmp_data_dir):
    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", 16)
    response = client.post("/video/resize", files=video_upload(b"x" * 17),
                           data={"width": 80, "height": 60})
    assert response.status_code == 400
    assert "10 MiB" in response.json()["detail"]
    assert not list(tmp_data_dir.iterdir())


def test_video_resize_missing_height():
    response = client.post("/video/resize", files=video_upload(b"clip"),
                           data={"width": 80})
    assert response.status_code == 422


def test_video_resize_worker_failure(monkeypatch, tmp_data_dir):
    def broken_runner(args):
        raise ffmpeg_client.FFmpegError("FFmpeg container not available")

    monkeypatch.setattr(ffmpeg_client, "run_ffmpeg", broken_runner)
    header = b"\x00\x00\x00\x10ftypisom\x00\x00\x00\x00"
    response = client.post("/video/resize", files=video_upload(header),
                           data={"width": 80, "height": 60})
    assert response.status_code == 503
    assert not list(tmp_data_dir.iterdir())


def test_video_chroma_rejects_unsupported_format():
    response = client.post("/video/chroma", files=video_upload(b"clip"),
                           data={"chroma": "4:1:1"})
    assert response.status_code == 400
    assert "Chroma" in response.json()["detail"]


def test_video_info_worker_unavailable(monkeypatch, tmp_data_dir):
    monkeypatch.setattr(ffmpeg_client, "FFMPEG_URL", "http://127.0.0.1:1")
    header = b"\x00\x00\x00\x10ftypisom\x00\x00\x00\x00"
    response = client.post("/video/info", files=video_upload(header))

    assert response.status_code == 503
    assert not list(tmp_data_dir.iterdir())


def test_video_package_rejects_short_video(monkeypatch, tmp_data_dir):
    monkeypatch.setattr(ffmpeg_client, "probe_mp4", lambda job: {
        "streams": [{"duration": "19.0"}],
        "format": {"duration": "21.0"},
    })
    header = b"\x00\x00\x00\x10ftypisom\x00\x00\x00\x00"
    response = client.post("/video/package", files=video_upload(header))

    assert response.status_code == 400
    assert "at least 20 seconds of video" in response.json()["detail"]
    assert not list(tmp_data_dir.iterdir())


# Integration tests: the real FFmpeg container

@needs_ffmpeg
@pytest.mark.parametrize("width, height", [(80, 60), (81, 61)])
def test_video_resize_with_local_clip(tmp_path, width, height):
    """Generate a one-second local clip, upload it and decode the result."""
    with ffmpeg_client.job_folder() as (job, job_path):
        ffmpeg_client.run_ffmpeg([
            "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10",
            "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            f"{job}/clip.mp4",
        ])
        with open(os.path.join(job_path, "clip.mp4"), "rb") as clip:
            response = client.post(
                "/video/resize", files=video_upload(clip.read()),
                data={"width": width, "height": height},
            )

    assert response.status_code == 200, response.text[:300]
    assert response.headers["content-type"] == "video/mp4"
    assert response.content[4:8] == b"ftyp"
    output = tmp_path / "resized.mp4"
    output.write_bytes(response.content)
    capture = cv2.VideoCapture(str(output))
    try:
        assert capture.isOpened()
        frames = 0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            assert frame.shape[:2] == (height, width)
            frames += 1
        assert frames == 10
    finally:
        capture.release()


@needs_ffmpeg
@pytest.mark.parametrize("chroma,pixel_format", [
    ("4:4:4", "yuv444p"), ("4:2:2", "yuv422p"), ("4:2:0", "yuv420p")
])
def test_video_chroma_output_format(chroma, pixel_format):
    with ffmpeg_client.job_folder() as (job, job_path):
        ffmpeg_client.run_ffmpeg([
            "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10",
            "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            f"{job}/clip.mp4",
        ])
        with open(os.path.join(job_path, "clip.mp4"), "rb") as clip:
            response = client.post("/video/chroma", files=video_upload(clip.read()),
                                   data={"chroma": chroma})

        assert response.status_code == 200, response.text[:300]
        assert response.headers["content-type"] == "video/mp4"
        assert response.headers["x-chroma-format"] == chroma
        with open(os.path.join(job_path, "chroma.mp4"), "wb") as result:
            result.write(response.content)
        frame_info = ffmpeg_client.run_ffmpeg([
            "-i", f"{job}/chroma.mp4", "-an", "-vf", "showinfo",
            "-frames:v", "1", "-f", "null", "-",
        ])
        assert f"fmt:{pixel_format} " in frame_info
        assert "s:160x90 " in frame_info


@needs_ffmpeg
def test_video_info_returns_stream_and_container_metadata():
    with ffmpeg_client.job_folder() as (job, job_path):
        ffmpeg_client.run_ffmpeg([
            "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10",
            "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            f"{job}/clip.mp4",
        ])
        with open(os.path.join(job_path, "clip.mp4"), "rb") as clip:
            data = clip.read()
        response = client.post("/video/info", files=video_upload(data))

    assert response.status_code == 200
    metadata = response.json()
    video = metadata["video"]
    assert video["codec_name"] == "h264"
    assert video["width"] == 160
    assert video["height"] == 90
    assert video["pix_fmt"] == "yuv420p"
    assert video["avg_frame_rate"] == "10/1"
    assert float(metadata["format"]["duration"]) == 1
    assert int(metadata["format"]["size"]) == len(data)
    assert "filename" not in metadata["format"]


@needs_ffmpeg
@pytest.mark.parametrize("route", ["/video/info", "/video/tracks", "/video/gop"])
def test_video_probe_rejects_unreadable_mp4(route):
    header = b"\x00\x00\x00\x10ftypisom\x00\x00\x00\x00"
    response = client.post(route, files=video_upload(header))
    assert response.status_code == 400
    assert response.json()["detail"] == "Could not read MP4 video"


@needs_ffmpeg
def test_video_package_contains_four_streams():
    with ffmpeg_client.job_folder() as (job, job_path):
        ffmpeg_client.run_ffmpeg([
            "-f", "lavfi", "-i", "testsrc2=size=64x48:rate=10",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
            "-t", "21", "-c:v", "libx264", "-c:a", "aac",
            f"{job}/source.mp4",
        ])
        with open(os.path.join(job_path, "source.mp4"), "rb") as source:
            response = client.post("/video/package", files=video_upload(source.read()))

        assert response.status_code == 200
        assert response.headers["content-type"] == "video/mp4"
        with open(os.path.join(job_path, "in.mp4"), "wb") as packaged:
            packaged.write(response.content)
        metadata = ffmpeg_client.probe_mp4(job)
        assert float(metadata["streams"][0]["duration"]) == 20
        stream_info = ffmpeg_client.run_ffmpeg([
            "-i", f"{job}/in.mp4", "-map", "0", "-c", "copy", "-f", "null", "-",
        ]).split("Stream mapping:")[0]
        assert stream_info.count("Video: h264") == 1
        assert stream_info.count("Audio: ") == 3
        for codec in ("aac", "mp3", "ac3"):
            assert f"Audio: {codec}" in stream_info

        tracks_response = client.post("/video/tracks", files=video_upload(response.content))
        assert tracks_response.status_code == 200
        assert tracks_response.json() == {
            "track_count": 4,
            "tracks": [
                {"index": 0, "codec_type": "video", "codec_name": "h264"},
                {"index": 1, "codec_type": "audio", "codec_name": "aac"},
                {"index": 2, "codec_type": "audio", "codec_name": "mp3"},
                {"index": 3, "codec_type": "audio", "codec_name": "ac3"},
            ],
        }


@needs_ffmpeg
def test_video_motion_vectors_draws_macroblock_boundaries(tmp_path):
    with ffmpeg_client.job_folder() as (job, job_path):
        ffmpeg_client.run_ffmpeg([
            "-f", "lavfi", "-i", "color=c=black:s=64x48:r=10",
            "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            f"{job}/source.mp4",
        ])
        with open(os.path.join(job_path, "source.mp4"), "rb") as source:
            response = client.post("/video/motion-vectors", files=video_upload(source.read()))

    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    output = tmp_path / "overlay.mp4"
    output.write_bytes(response.content)
    capture = cv2.VideoCapture(str(output))
    try:
        ok, frame = capture.read()
        assert ok
        assert frame.shape[:2] == (48, 64)
        assert frame[16, 24].mean() > frame[24, 24].mean() + 30
    finally:
        capture.release()


@needs_ffmpeg
def test_video_histogram_overlays_panel_without_resizing(tmp_path):
    with ffmpeg_client.job_folder() as (job, job_path):
        ffmpeg_client.run_ffmpeg([
            "-f", "lavfi", "-i", "color=c=black:s=320x180:r=10",
            "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            f"{job}/source.mp4",
        ])
        with open(os.path.join(job_path, "source.mp4"), "rb") as source:
            response = client.post("/video/histogram", files=video_upload(source.read()))

    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    output = tmp_path / "histogram.mp4"
    output.write_bytes(response.content)
    capture = cv2.VideoCapture(str(output))
    try:
        ok, frame = capture.read()
        assert ok
        assert frame.shape[:2] == (180, 320)
        assert frame[4:68, 124:316].max() > 40
        assert frame[80:, :].max() < 15
    finally:
        capture.release()


@needs_ffmpeg
def test_video_gop_returns_the_complete_video_frame_sequence():
    with ffmpeg_client.job_folder() as (job, job_path):
        ffmpeg_client.run_ffmpeg([
            "-f", "lavfi", "-i", "testsrc2=size=64x48:rate=24",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
            "-t", "3", "-c:v", "libx264", "-g", "24", "-bf", "2",
            "-sc_threshold", "0", "-x264-params", "b-adapt=0", "-c:a", "aac",
            f"{job}/source.mp4",
        ])
        with open(os.path.join(job_path, "source.mp4"), "rb") as source:
            response = client.post("/video/gop", files=video_upload(source.read()))

    assert response.status_code == 200
    result = response.json()
    frames = result["frames"]
    assert result["frame_count"] == len(frames) == 72
    assert [frame["index"] for frame in frames] == list(range(72))
    assert frames[0]["frame_type"] == "I"
    assert {frame["frame_type"] for frame in frames} == {"I", "P", "B"}
    assert all(isinstance(frame["size_bytes"], int) and frame["size_bytes"] > 0
               for frame in frames)


@needs_ffmpeg
def test_video_gop_rejects_audio_only_mp4():
    with ffmpeg_client.job_folder() as (job, job_path):
        ffmpeg_client.run_ffmpeg([
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
            "-t", "1", "-c:a", "aac", f"{job}/source.mp4",
        ])
        with open(os.path.join(job_path, "source.mp4"), "rb") as source:
            response = client.post("/video/gop", files=video_upload(source.read()))

    assert response.status_code == 400
    assert response.json()["detail"] == "MP4 has no video frames"


@needs_ffmpeg
def test_ffmpeg_version_from_container():
    response = client.get("/ffmpeg/version")

    assert response.status_code == 200
    assert response.json()["ffmpeg"].startswith("ffmpeg version")


@needs_ffmpeg
def test_ffmpeg_error_is_reported():
    """A missing input file: FFmpeg fails and we get FFmpegError."""
    with pytest.raises(ffmpeg_client.FFmpegError):
        ffmpeg_client.run_ffmpeg(["-i", "does_not_exist.png", "out.jpg"])


@needs_ffmpeg
def test_battle_with_real_ffmpeg():
    """
    The real promise of /battle: both files fit in the target size and
    are close to it (we use the best quality that fits).

    Fixed by hand: the AI version only checked size_bytes > 0, so it
    still passed when we broke the search on purpose (files of 32 KB
    "fitting" in 8 KB).
    """
    image = make_png(256, 192)
    target = 8000
    response = client.post("/battle", files=upload(image),
                           data={"target_size": target})

    assert response.status_code == 200
    result = response.json()
    for codec in ("jpeg", "jpeg2000"):
        assert result[codec]["fits_target"] is True
        # Not bigger than the target, and not absurdly smaller either
        assert target * 0.7 <= result[codec]["size_bytes"] <= target
        assert 0 < result[codec]["ssim"] <= 1
    assert result["winner"] in ("jpeg", "jpeg2000", "draw")


@needs_ffmpeg
def test_battle_accepts_minimum_dimensions():
    response = client.post("/battle", files=upload(make_png(15, 15)))

    assert response.status_code == 200
    result = response.json()
    assert all(0 <= result[codec]["ssim"] <= 1 for codec in ("jpeg", "jpeg2000"))
