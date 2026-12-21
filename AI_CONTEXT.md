# Project context for AI agents (P2)

Read this file before changing anything. `CLAUDE.md` and `AGENTS.md` point
here, so Claude Code, Codex and Copilot all get the same instructions.

## What this repo is

The S1 JPEG exercises live at the repo root (`first_seminar.py`,
`ex9_battle.py`, `tests/`). **Everything else is the "Monster API" in
`practice1/`**: a FastAPI service plus an FFmpeg worker, built in P1, S2
and P2. Run every command from `practice1/`.

| Path | What it holds |
| --- | --- |
| `app/main.py` | FastAPI app: P1 image routes, S2 video routes, mounts P2 |
| `app/p2.py` | P2 routes: `/video/convert`, `/video/codec-wars`, `/video/ladder`, `/jobs` |
| `app/jobs.py` | Background jobs + progress (read from FFmpeg `-progress` files) |
| `app/ffmpeg_client.py` | The ONLY way the API talks to FFmpeg |
| `services/` | Pure logic: build FFmpeg argument lists, parse results |
| `services/transcoding.py` | Encoder classes (inheritance), `EncodingLadder` (composition), Codec Wars |
| `ffmpeg/ffmpeg_server.py` | The worker: tiny HTTP server that runs ffmpeg/ffprobe in `/data` |
| `ffmpeg/Dockerfile` | Worker image: static BtbN FFmpeg build (has libvmaf, SVT-AV1, libvpx, x265) |
| `frontend/index.html` | The GUI (plain HTML + JS + hls.js), served at `/ui/` |
| `tests/` | pytest suites; `test_p2.py` for P2 |

## How the API calls FFmpeg (never break this)

1. The API never runs `ffmpeg` itself. It writes inputs into the shared
   volume `/data/<job-id>/` and calls the worker over HTTP.
2. `ffmpeg_client.run_ffmpeg(args)` sends an argument LIST (no shell).
   Paths are relative to `/data`: `"<job>/in.mp4"`. The worker rejects
   absolute paths and `..`.
3. `ffmpeg_client.probe_mp4(job, mode=...)` runs one of the worker's fixed
   ffprobe queries on `<job>/in.mp4`.
4. Short requests (P1/S2) use `ffmpeg_client.job_folder()`, which deletes
   the folder at the end. Long P2 work uses `app.jobs.jobs`: create a job,
   run `job.run_step(args, seconds)` inside `jobs.start(job, work)`.
   `run_step` adds `-progress` so the GUI can show a percentage.
5. Map FFmpeg errors to HTTP: `InvalidVideoError` -> 400,
   `FFmpegError` -> 503.

## Project rules

- **Python only for the backend**, PEP8, short comments that explain WHY.
- **Logic in `services/`, HTTP in `app/`.** New codec = new `VideoEncoder`
  subclass in `services/transcoding.py`; never copy FFmpeg options around.
- **Never commit media.** `.gitignore` blocks videos; generated files go to
  the Docker volume, not the repo.
- **Validate every input** (codec names, bitrates, sizes) and return 400
  with a clear message. Uploads have per-route `max_body_size`.
- **Don't assume the FFmpeg version.** Docker has the BtbN build; a laptop
  may have another one. Check filters/encoders exist instead of guessing.
- **Every change comes with tests** in the existing style: unit tests with
  a fake runner, plus `needs_ffmpeg` integration tests that check the real
  output with ffprobe (codec, size), not only the HTTP status.
- Keep `pytest.ini`'s 70% coverage gate green.
- Don't touch the S1 files at the repo root unless asked.

## How to run and test

```sh
docker compose up --build -d --wait          # API on http://localhost:8000
docker compose run --rm --build api pytest   # all tests inside Docker
```

Without Docker (needs ffmpeg/ffprobe on PATH):

```sh
mkdir -p /tmp/data
(cd ffmpeg && DATA_DIR=/tmp/data PORT=9000 python ffmpeg_server.py) &
DATA_DIR=/tmp/data FFMPEG_URL=http://localhost:9000 python -m pytest -q
```

## Definition of done

1. Tests pass (`docker compose run --rm --build api pytest`).
2. You ran the feature on a real clip and checked the output with ffprobe.
3. README/report updated: what you did, what you verified, what failed.
4. You said clearly what you did NOT verify.
