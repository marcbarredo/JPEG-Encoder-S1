# Project context for S2

This repository contains the original S1 JPEG exercises at the root and the
P1 FastAPI service in `practice1/`. Build S2 video endpoints on the P1
service. Run its commands from `practice1/`.

## Architecture and conventions

- `practice1/app/main.py` defines the FastAPI app and its routes. Use
  `UploadFile` and multipart form fields for file uploads with options.
  Return JSON for metadata and an appropriate media type for file output.
  Follow the existing route tags, input validation, and error handling.
- `practice1/services/` contains the migrated S1 algorithms and the JPEG
  comparison logic. Keep reusable processing there and HTTP handling in
  `app/`. Use Python and short, readable comments for decisions that need
  explanation.
- Existing upload limits are 10 MiB per image and 11 MiB for the whole
  request. The image loader also checks pixel dimensions and decodes still
  images. Check the request-size limit when adding a video upload.
- Keep media fixtures and generated videos out of Git.

## How the API calls FFmpeg

- `practice1/docker-compose.yml` runs the API on port 8000 and the FFmpeg
  worker at `http://ffmpeg:9000` on the Compose network. Both mount the same
  volume at `/data`.
- Use `practice1/app/ffmpeg_client.py`. Its `job_folder()` context manager
  creates a per-request directory and removes it on exit. It yields the
  relative job name for worker arguments and the absolute directory for API
  file I/O. Use server-chosen filenames and read output before cleanup, or
  keep the job alive until a streamed response finishes.
- Send a list of arguments through `run_ffmpeg(args)`. The worker runs FFmpeg
  from `/data` with paths such as `<job>/in.mp4` and `<job>/out.mp4`.
  `run_ffmpeg()` returns stderr. See `POST /battle` for job handling and
  `GET /ffmpeg/version` for a stdout example. These routes translate
  `FFmpegError` to HTTP 503.
- The worker currently invokes only `ffmpeg` and returns the last 5,000
  characters of each output stream. Tasks that need complete `ffprobe` JSON
  need explicit support in the worker and client.

## How to run and test

From `practice1/`, with Docker running:

```sh
docker compose up --build -d --wait
docker compose run --rm --build api pytest
```

Swagger UI is at `http://localhost:8000/docs`. Check `GET /health` for API
readiness and `GET /ffmpeg/version` for worker connectivity.

`tests/test_endpoints.py` uses FastAPI's `TestClient`, temporary directories,
and fakes for tests that do not need a worker. Tests marked `needs_ffmpeg`
skip when the worker is unavailable. Follow that pattern for S2 and verify
media results by inspecting actual output properties as well as HTTP status.
`pytest.ini` enforces 70% coverage across `app` and `services`. For a local
run, install `practice1/requirements.txt` in your Python environment and run
`python -m pytest` from `practice1/`.
