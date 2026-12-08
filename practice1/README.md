# P1 - Ship it! JPEG as a Service

Our S1 JPEG encoder, now behind an HTTP API (FastAPI) and running in Docker.
This folder continues the S1 repo: the S1 code is still in the repo root.

Authors: Marc Barredo (U209162) and Aran Bori (U232829)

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

Build and run it (from the `practice1/` folder):

```bash
docker build -t p1-api .
docker run --rm -p 8000:8000 p1-api
```

Then open http://localhost:8000/docs, or:

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

Run the tests inside the container:

```bash
docker run --rm p1-api pytest -q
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

OpenCV and Pillow are used for image processing. FFmpeg container integration will be implemented in exercise 5.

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

Start everything (from `practice1/`):

```bash
docker compose up --build
```

Check that both containers talk:

```bash
curl http://localhost:8000/ffmpeg/version
# {"ffmpeg":"ffmpeg version 7.1..."}
```

Some details:

- Port 9000 of the FFmpeg server is **not published**: only the API can
  reach it, inside the compose network.
- The server only accepts arguments that stay inside `/data` (no
  absolute paths, no `..`) and never uses a shell.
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

```bash
curl -F "file=@../images/original.png" -F "target_size=15000" \
     http://localhost:8000/battle
```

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

Run them inside Docker (the FFmpeg container starts automatically):

```bash
docker compose run --rm api pytest
```

`pytest.ini` adds `--cov=app --cov=services` and
`--cov-fail-under=70`, so the coverage table is always printed and the
run fails if coverage drops under 70%. Our result: 36 tests, 93%
coverage.

- The binary search of `/battle` is tested with a fake FFmpeg, so it is
  fast and doesn't need the FFmpeg container.
- 3 integration tests use the real FFmpeg container; without it (e.g.
  `pytest` on a laptop) they are skipped instead of failing.
- `services/resize.py` is the S1 version that calls FFmpeg locally; the
  API doesn't use it, so it is not covered.

Screenshot: `screenshots/ex7_coverage.png`

