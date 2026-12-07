# P1 - Ship it! JPEG as a Service

Our S1 JPEG encoder, now behind an HTTP API (FastAPI) and running in Docker.
This folder continues the S1 repo: the S1 code is still in the repo root.

Authors: Marc Barredo (U209162) and Aran Bori (U232829)

## Structure

```
practice1/
├── app/            # the API (FastAPI)
│   └── main.py     # GET /health
├── services/       # our S1 classes (exercise 3)
├── tests/          # pytest tests for the API
├── ffmpeg/
│   └── Dockerfile  # container that only runs FFmpeg (exercise 2)
├── Dockerfile      # API container (exercise 1)
├── requirements.txt
└── PROMPTS.md      # AI prompts used in this practice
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
