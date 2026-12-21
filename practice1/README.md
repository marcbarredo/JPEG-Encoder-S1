# P1 - Ship it! JPEG as a Service

Our S1 JPEG encoder, now behind an HTTP API (FastAPI) and running in Docker.
This folder continues the S1 repo: the S1 code is still in the repo root.

Authors: Marc Barredo (U209162) and Aran Bori (U232829)

## Run with Docker Compose

Start Docker Desktop (or Docker Engine with the Compose plugin). Run these
commands from the root of the cloned repository.

```bash
cd practice1
docker compose up --build -d --wait
```

Open [Swagger UI](http://localhost:8000/docs) to try the API. Run the
[curl examples](#api-examples) and the [tests](#exercise-7--tests) from
`practice1/`. When finished, stop and remove the containers with
`docker compose down`.

## Architecture

```mermaid
flowchart LR
    Client["Client (curl or browser)"]
    subgraph Compose["Docker Compose"]
        subgraph API["api container"]
            FastAPI["FastAPI / Uvicorn"]
            Local["S1 modules, OpenCV and Pillow"]
            FastAPI -->|"RGB to YUV, resize, chroma and Mini-JPEG"| Local
        end
        subgraph Worker["ffmpeg container"]
            WorkerHTTP["Internal Python HTTP server"]
            FFmpeg["FFmpeg process"]
            WorkerHTTP -->|"Runs command"| FFmpeg
        end
        Data[("shared-data volume mounted at /data")]
        FastAPI <-->|"HTTP POST /run at ffmpeg:9000 for /battle and /ffmpeg/version"| WorkerHTTP
        FastAPI <-->|"Writes input PNG and reads encoded file sizes"| Data
        FFmpeg <-->|"Reads input and writes JPEG / JPEG2000 files"| Data
    end
    Client <-->|"HTTP on localhost:8000"| FastAPI
```

Compose publishes API port 8000 and waits for the FFmpeg server's internal
health check before starting the API. The API has its own `/health` check,
which Compose uses with `--wait`. Each `/battle` request uses its own
subdirectory in `/data`, which the API removes when the request ends.

## API examples

Run these commands from `practice1/` while Compose is running. On Windows
PowerShell, use `curl.exe` in place of `curl`. The upload examples use
`../images/original.png` from the repository.

Uploads accept an image file up to 10 MiB and 4,000,000 pixels. The
entire HTTP request has an 11 MiB limit, including multipart fields.
`/battle` requires both dimensions to be at least 15 pixels so FFmpeg
can measure SSIM in each 4:2:0 channel.

| Method and path | Request | Response |
|---|---|---|
| `GET /health` | None | JSON with `status: ok` |
| `GET /ffmpeg/version` | None | JSON with the version reported by the FFmpeg container |
| `POST /color/rgb-to-yuv` | JSON integers `r`, `g`, `b` from 0 to 255 | JSON with `Y`, `U` and `V` |
| `POST /image/resize` | Multipart `file`, `width` and `height` | Resized PNG |
| `POST /video/resize` | Multipart MP4 `file`, integer `width` and `height` | Resized MP4 (`video/mp4`) |
| `POST /video/chroma` | Multipart MP4 `file` and optional `chroma` (`4:4:4`, `4:2:2` or `4:2:0`, the default) | H.264 MP4 with the requested chroma subsampling |
| `POST /video/info` | Multipart MP4 `file` | JSON metadata for the first video stream and the MP4 container |
| `POST /video/package` | Multipart MP4 `file` with at least 20 seconds of video and an audio track | 20-second MP4 with H.264 video, AAC mono, MP3 stereo, and AC3 stereo |
| `POST /video/tracks` | Multipart MP4 `file` | JSON track count and the index, type, and codec of each track |
| `POST /video/motion-vectors` | Multipart H.264 MP4 `file` | MP4 with macroblock boundaries and motion vectors overlaid |
| `POST /video/histogram` | Multipart MP4 `file` | MP4 with a per-frame YUV histogram in the upper right |
| `POST /video/gop` | Multipart MP4 `file` | JSON frame sequence with picture types and encoded packet sizes |
| `POST /image/chroma` | Multipart `file` and optional `chroma` (`4:4:4`, `4:2:2` or `4:2:0`, the default) | JPEG with the requested chroma subsampling |
| `POST /jpeg/encode` | Multipart `file` and optional `quality` from 1 to 100 (default 50) | JSON with the estimated Mini-JPEG size and PSNR |
| `POST /battle` | Multipart `file` and optional `target_size` in bytes (1,000 to 10,485,760, default 15,000) | JSON with actual size, PSNR, SSIM and whether each codec fits the target |

```bash
curl --fail-with-body --silent --show-error http://localhost:8000/health
curl --fail-with-body --silent --show-error http://localhost:8000/ffmpeg/version
echo '{"r":255,"g":0,"b":0}' | curl --fail-with-body --silent --show-error -H 'Content-Type: application/json' --data-binary '@-' http://localhost:8000/color/rgb-to-yuv
curl --fail-with-body --silent --show-error -F 'file=@../images/original.png' -F 'width=320' -F 'height=180' -o resized.png http://localhost:8000/image/resize
curl --fail-with-body --silent --show-error -F 'file=@../images/original.png' -F 'chroma=4:2:2' -o chroma.jpg http://localhost:8000/image/chroma
curl --fail-with-body --silent --show-error -F 'file=@../images/original.png' -F 'quality=50' http://localhost:8000/jpeg/encode
curl --fail-with-body --silent --show-error -F 'file=@../images/original.png' -F 'target_size=15000' http://localhost:8000/battle
```

FastAPI also serves Swagger UI, ReDoc and the OpenAPI schema. The OAuth2
redirect is a Swagger UI helper page.

```bash
curl --fail-with-body --silent --show-error -o swagger.html http://localhost:8000/docs
curl --fail-with-body --silent --show-error -o redoc.html http://localhost:8000/redoc
curl --fail-with-body --silent --show-error -o openapi.json http://localhost:8000/openapi.json
curl --fail-with-body --silent --show-error -o oauth2-redirect.html http://localhost:8000/docs/oauth2-redirect
```

## Resize and verify a local video

`POST /video/resize` accepts an MP4 up to 10 MiB. The existing 11 MiB
request limit also applies. Output dimensions must be positive, at most
4096 pixels per side and at most 4,000,000 pixels per frame. The worker
scales directly to the requested dimensions with square pixels, so changing
the aspect ratio stretches the image. It encodes H.264 video and includes
the first audio track as AAC when present. Odd dimensions use 4:4:4 chroma,
which may have more limited player support.

From `practice1/`, start Compose and run the complete regression suite.
The video integration test generates a one-second 160x90 clip locally in
the worker, uploads it through FastAPI and decodes all ten returned frames
with OpenCV at both 80x60 and 81x61. Temporary clips are cleaned up.

```bash
docker compose up --build -d --wait
docker compose run --rm --build api pytest -v -rs
```

Check that both `test_video_resize_with_local_clip` cases pass. They skip
when the FFmpeg worker is unavailable.

For a manual HTTP check with FFmpeg and ffprobe installed on the host,
run these commands in a temporary directory while Compose is running.
Use `curl.exe` in PowerShell.

```bash
ffmpeg -f lavfi -i testsrc2=size=160x90:rate=10 -t 1 -c:v libx264 -pix_fmt yuv420p clip.mp4
curl --fail --show-error -F 'file=@clip.mp4' -F 'width=80' -F 'height=60' -o resized.mp4 http://localhost:8000/video/resize
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,nb_frames -of json resized.mp4
```

Expected video properties are H.264, width 80, height 60 and 10 frames.

## Change video chroma subsampling

`POST /video/chroma` accepts an MP4 up to 10 MiB. It keeps the input
dimensions and copies the first audio track, when present. It encodes the
video with libx264 at CRF 23 using the `veryfast` preset for all three
formats. For libx264, 4:2:2 needs an even width and 4:2:0 needs both
dimensions even.

```bash
curl --fail --show-error -F 'file=@clip.mp4;type=video/mp4' -F 'chroma=4:2:2' -o chroma-422.mp4 http://localhost:8000/video/chroma
ffprobe -v error -select_streams v:0 -show_entries stream=pix_fmt,width,height:format=size -of json chroma-422.mp4
```

## Inspect video metadata

`POST /video/info` accepts an MP4 up to 10 MiB. The worker runs ffprobe
and returns the codec, profile, level, width, height, pixel format,
average frame rate, and video bitrate under `video`, plus container
format, duration, size, and bitrate under `format`. It keeps ffprobe's
JSON types, including a rational frame-rate string such as `24/1`.
Fields that ffprobe cannot determine may be absent.

```bash
curl --fail --show-error -F 'file=@clip.mp4;type=video/mp4' http://localhost:8000/video/info
```

## Package a clip with three audio tracks

`POST /video/package` accepts an MP4 up to 10 MiB. It takes the first
20 seconds of video and encodes the first source audio track three ways.
The default track is AAC mono at 128 kb/s. The other tracks are MP3
stereo at 96 kb/s and AC3 stereo at 192 kb/s.

```bash
curl --fail --show-error -F 'file=@bbb-source.mp4;type=video/mp4' -o bbb-packaged.mp4 http://localhost:8000/video/package
ffprobe -v error -show_entries stream=index,codec_type,codec_name,channels,bit_rate:format=duration -of json bbb-packaged.mp4
```

## Count MP4 tracks

`POST /video/tracks` accepts an MP4 up to 10 MiB. It returns
`track_count` and a `tracks` list. Each entry contains the ffprobe
`index`, `codec_type`, and `codec_name`. A type or codec that ffprobe
cannot identify is returned as `unknown`.

```bash
curl --fail --show-error -F 'file=@bbb-packaged.mp4;type=video/mp4' http://localhost:8000/video/tracks
```

## Visualize macroblocks and motion vectors

`POST /video/motion-vectors` accepts an H.264 MP4 up to 10 MiB. FFmpeg
draws macroblock boundaries and P- and B-frame motion vectors from the
input decoder on the video. The worker copies the input audio tracks.

```bash
curl --fail --show-error -F 'file=@bbb-packaged.mp4;type=video/mp4' -o macroblocks-motion.mp4 http://localhost:8000/video/motion-vectors
```

## Overlay a YUV histogram

`POST /video/histogram` accepts an MP4 up to 10 MiB. The upper-right
panel shows the Y, U, and V histograms from left to right at each frame.
The output keeps the source dimensions and copies its audio tracks.

```bash
curl --fail --show-error -F 'file=@bbb-packaged.mp4;type=video/mp4' -o yuv-histogram.mp4 http://localhost:8000/video/histogram
```

## Inspect video frames and GOP structure

`POST /video/gop` accepts an MP4 up to 10 MiB. It returns `frame_count`
and an array of frames from the first video stream in ffprobe's decoded
order. Each entry has a zero-based `index`, `frame_type` (such as
`I`, `P`, or `B`), and `size_bytes` from ffprobe's `pkt_size`.
Unavailable sizes are returned as `null`.

```bash
curl --fail --show-error -F 'file=@bbb-packaged.mp4;type=video/mp4' http://localhost:8000/video/gop
```

## Structure

```
practice1/
├── app/
│   ├── main.py            # the API (FastAPI): all endpoints
│   └── ffmpeg_client.py   # how the API calls the FFmpeg container (ex. 5)
├── services/              # our S1 classes (exercise 3)
├── tests/                 # pytest tests (exercises 3 and 7)
├── ffmpeg/
│   ├── Dockerfile         # container that only runs FFmpeg (exercise 2)
│   └── ffmpeg_server.py   # tiny HTTP server that runs FFmpeg (ex. 5)
├── Dockerfile             # API container (exercise 1)
├── docker-compose.yml     # API + FFmpeg together (exercise 5)
├── pytest.ini             # tests + coverage settings (exercise 7)
├── requirements.txt
└── PROMPTS.md             # AI prompts used in this practice
```

## Exercise 1 - FastAPI + Docker

The API has a `GET /health` endpoint that returns `{"status": "ok"}`.

To run the API container by itself, use these commands from `practice1/`.
Use Compose for endpoints that call FFmpeg.

```bash
docker build -t p1-api .
docker run --rm -p 8000:8000 p1-api
```

Some decisions in the Dockerfile:

- `python:3.12-slim` instead of `python:3.12`: same Python, without
  compilers and docs we don't need, so the image is much smaller.
- `requirements.txt` is copied and installed **before** the code, so when we
  only change the code Docker reuses the cached layer with the dependencies.
- The API runs with a normal user (`appuser`), not as root.
- `--host 0.0.0.0`: if uvicorn listens only on `127.0.0.1`, the API is not
  reachable from outside the container.

Screenshot: `screenshots/ex1_docs.png`

## Exercise 2 - FFmpeg in its own container

`ffmpeg/Dockerfile` installs FFmpeg from Debian 13 (trixie) on top of
`debian:trixie-slim`. The `ENTRYPOINT` is `ffmpeg`, so the container works
like the command itself: everything after the image name is passed to
FFmpeg.

```bash
docker build -t p1-ffmpeg ffmpeg/
docker run --rm p1-ffmpeg -version
```

We built our own image instead of using a community one (there is no
official FFmpeg image on Docker Hub) because it is short, we know what is
inside, and Debian's FFmpeg already includes the S1 libraries
(libx264, libx265, libaom, libsvtav1, libopenjpeg). Check the
`configuration:` line of `-version` to see them.

The working directory is `/data`: in exercise 5 that will be the shared
volume with the API. For example, converting an image from the host:

```bash
docker run --rm -v "$PWD/../images:/data" p1-ffmpeg -i original.png -q:v 5 out.jpg
```

Output of `-version`: `screenshots/ex2_ffmpeg_version.png`


## Exercise 3 – Migrate S1

We migrated our S1 code from `first_seminar.py` into separate modules inside the `services/` folder to make the project easier to organize and reuse in the API.

Each class was moved into its own file:

- `color.py`: RGB ↔ YUV conversion
- `resize.py`: Image resizing with FFmpeg
- `zigzag.py`: Zigzag scanning
- `dct.py`: DCT and quantization
- `rle.py`: Run-length encoding
- `mini_jpeg.py`: Mini-JPEG compression and PSNR
- `dwt.py`: Discrete Wavelet Transform
- `battle.py`: JPEG vs JPEG2000 comparison helpers

The original algorithms were preserved, including our manually implemented DCT.

**Tests:** We ran `python -m pytest tests/ -v` locally and `docker run --rm jpeg-api pytest tests/ -v` inside Docker. Both executions passed all 8 tests (6 S1 migration tests and 2 FastAPI tests).

**Conclusion:** The S1 code is now organized into independent modules that can be reused by the FastAPI endpoints. The migration works both locally and inside Docker.

## Exercise 4 – Four Endpoints

We implemented four FastAPI endpoints using our migrated S1 code:

- `POST /color/rgb-to-yuv`: Converts RGB values to YUV
- `POST /image/resize`: Resizes an uploaded image and returns a PNG
- `POST /image/chroma`: Converts an image to JPEG using 4:4:4, 4:2:2 or 4:2:0 chroma subsampling
- `POST /jpeg/encode`: Compresses an image using Mini-JPEG and returns the estimated size and PSNR

OpenCV handles resizing and Pillow writes the subsampled JPEG inside the API.
The FFmpeg container handles `/battle` and `/ffmpeg/version`.

All four endpoints were tested through FastAPI Swagger UI running inside Docker and returned HTTP 200.

The Mini-JPEG endpoint was tested at quality 50, obtaining 40,065 RLE pairs, an estimated size of 160,260 bytes and a PSNR of 34.57 dB.

**Conclusion:** The migrated S1 algorithms are now accessible through a working HTTP API.


## Exercise 5 – docker-compose

`docker-compose.yml` starts both containers. The API calls the FFmpeg
container like this:

1. The API saves the uploaded image in the **shared volume** `/data`,
   inside a folder with a random name (one per request).
2. It sends the FFmpeg arguments to a **tiny HTTP server** inside the
   FFmpeg container (`POST http://ffmpeg:9000/run`, see
   `ffmpeg/ffmpeg_server.py`).
3. The server runs FFmpeg and answers when it has finished, so the
   result is already in `/data`.
4. The API reads the result and deletes the folder.

Use [the Compose instructions](#run-with-docker-compose) to start both
containers and the `/ffmpeg/version` example to verify communication.

Some details:

- Port 9000 of the FFmpeg server is available on the Compose network.
- The server rejects arguments that start with `/` or contain `..` and
  runs FFmpeg with `/data` as its working directory, without a shell.
- Both containers run with the same user ID (1000), so both can read and
  write the files of the shared volume.
- The API waits until the FFmpeg server is healthy (`healthcheck` +
  `depends_on`).

**Why we chose this method:**

We decided to use a shared volume together with a small HTTP server. This will allow us to exchange large files through the shared folder and use HTTP to send commands to FFmpeg and receive its response. 
Using only the shared volume would be less practical because the API would have to constantly check whether the process has finished and detect possible errors. On the other hand, using only HTTP would mean sending large files through requests, which is less efficient. We also decided not to use Redis or RabbitMQ because they would add more complexity to the project, and we don't think they are necessary for our needs. One disadvantage of our solution is that both containers and the HTTP server need to be working correctly for the whole process to work.

Screenshots: `screenshots/ex5_compose.png` (the API answers with the version
of the FFmpeg container) and `screenshots/ex5_logs.png` (the API only starts
when the FFmpeg container is healthy).

## Exercise 6 – POST /battle

Our S1 JPEG vs JPEG2000 battle as a service. Input: an image and a target
file size in bytes. For each codec the API searches (binary search) the
best quality whose file is not bigger than the target, and measures PSNR
and SSIM with FFmpeg. All the FFmpeg work runs in the FFmpeg container.

The 15,000-byte request above returns a response like this.

```json
{
  "target_size_bytes": 15000,
  "jpeg":     {"q": 16, "size_bytes": 14394, "fits_target": true,
               "psnr_db": 32.58, "ssim": 0.886},
  "jpeg2000": {"q": 20, "size_bytes": 14686, "fits_target": true,
               "psnr_db": 34.31, "ssim": 0.906},
  "winner": "jpeg2000"
}
```

Both codecs use 4:2:0 chroma, like a normal JPEG (see PROMPTS.md, prompt
7: without it the JPEG was 4:4:4 and the battle was unfair). If even the
strongest compression is bigger than the target, the result says
`"fits_target": false`. The winner is decided by SSIM, because it is
closer to what the eye sees than PSNR.

| Target | JPEG PSNR / SSIM | JPEG2000 PSNR / SSIM | Winner |
|---:|---|---|---|
| 8,000 B | 30.10 dB / 0.8198 (9,263 B, doesn't fit) | 31.14 dB / 0.8408 | JPEG2000 |
| 15,000 B | 32.58 dB / 0.8860 | 34.31 dB / 0.9060 | JPEG2000 |
| 30,000 B | 36.36 dB / 0.9443 | 38.22 dB / 0.9539 | JPEG2000 |

Screenshot: `screenshots/ex6_battle.png`

## Exercise 7 – Tests

`tests/test_endpoints.py` tests every endpoint with FastAPI's
`TestClient`: valid inputs and errors (corrupt or empty images, wrong
sizes, wrong chroma format, wrong quality, FFmpeg container down...).

From `practice1/`, build the images and run the test suite. Compose starts
FFmpeg automatically if needed.

```bash
docker compose run --rm --build api pytest
```

`pytest.ini` adds `--cov=app --cov=services` and
`--cov-fail-under=70`, so the coverage table is always printed and the
run fails if coverage drops under 70%. After the exercise 10 regressions,
44 tests passed with 92.56% coverage.

- The binary search of `/battle` is tested with a fake FFmpeg, so it is
  fast and doesn't need the FFmpeg container.
- 4 integration tests use the real FFmpeg container; without it (e.g.
  `pytest` on a laptop) they are skipped instead of failing.
- `services/resize.py` is the S1 version that calls FFmpeg locally; the
  API doesn't use it, so it is not covered.

Exercise 7 screenshot: `screenshots/ex7_coverage.png`


## P2 – Codec Wars & the Monster API

Full report (one section per exercise): [`../P2_REPORT.md`](../P2_REPORT.md).

```bash
docker compose up --build -d --wait   # GUI: http://localhost:8000/
```

| Route | What it does |
| --- | --- |
| `POST /video/convert` | Any video -> VP8 / VP9 / H.265 / AV1 at a bitrate (background job) |
| `POST /video/codec-wars` | 4 codecs, same bitrate: encoding time, size, VMAF + chart |
| `POST /video/ladder` | Encoding ladder 1080p/720p/480p/360p packaged as HLS |
| `GET /jobs`, `GET /jobs/{id}` | Job list, status and progress (%) |
| `GET /jobs/{id}/files/{path}` | Files produced by a job (video, HLS playlists, chart) |
| `DELETE /jobs/{id}` | Delete a finished job and its files |
| `GET /` | The web GUI (`frontend/index.html`) |

Long work runs in the background: the POST answers `202` with a job id and
FFmpeg writes its progress (`-progress`) into the shared volume, where the
API reads it. The worker image uses a static FFmpeg build with `libvmaf`.
