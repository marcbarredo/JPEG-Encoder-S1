# Agent log: first real task with the improved setup (P2 exercise 1)

- **Agent:** Claude (Anthropic), working as a coding agent with a shell,
  a Python/FFmpeg sandbox and access to this repository.
- **Setup it received:** the improved `AI_CONTEXT.md` (+ `CLAUDE.md`,
  `AGENTS.md`, `.claude/commands/`) and the P2 assignment slides.
- **Task (our prompt, summarised):** "Here is the P2 statement. Build what
  you can: codec converter, Codec Wars, encoding ladder + HLS and a GUI on
  top of our existing API. Tell us what we have to do ourselves."
- **Date:** 21 December 2026.

This is a condensed log of what the agent actually did, in order, with
the real results. The raw conversation is kept by us (see the share link
in the report if the teacher wants it).

## 1. Explored before writing code

| Step | Command / action | Result |
| --- | --- | --- |
| 1 | `git log`, `git ls-files` | Found P1 + S2 code in `practice1/`, last commit `37e5307` |
| 2 | `ffmpeg -filters \| grep vmaf` | **Local FFmpeg 6.1 has no `libvmaf`** (only `vmafmotion`) |
| 3 | Read the worker's Dockerfile | **Docker's Debian FFmpeg has no `libvmaf` either** (P1 ex2 screenshot) |
| 4 | Tried to download a static FFmpeg with libvmaf into the sandbox | **Blocked by the agent's own safety policy** (no running downloaded binaries). Decided to do it inside the Docker build instead, with a checksum check |
| 5 | Read `app/main.py` | Found `max_body_size=11 MiB` for the whole app: **a 280 MB BBB upload would be rejected** |
| 6 | Tested FastAPI route limits in a tiny script | A route-level `max_body_size` overrides the app one (413/200/413), so P1's image limit can stay |
| 7 | Read the worker | `TIMEOUT = 60 s`: **too short** for AV1 + VMAF on a 20 s 1080p clip |

## 2. Built, tested each piece on real FFmpeg runs

| Step | What | Verification |
| --- | --- | --- |
| 8 | `services/transcoding.py`: encoder classes + ladder | Encoded a 6 s clip with VP8/VP9/H.265/AV1: all produced files |
| 9 | HLS ladder command | 1080p source -> 4 renditions, master playlist with 4 `EXT-X-STREAM-INF`, ffprobe confirmed 1920x1080 / 1280x720 / 854x480 / 640x360 |
| 10 | `app/jobs.py` (background jobs + progress from `-progress`) | Progress went 40.6 -> 70.8 -> 93.5 -> 100 %; second job waited in the queue |
| 11 | `app/p2.py` routes | AV1 convert: ffprobe says `av1 1280x720` + `aac`; ladder of a 720p clip skipped 1080p (no upscaling) |
| 12 | Path traversal checks | `in.mp4`, `../other-job/...` and `%2e%2e/%2e%2e/etc/passwd` -> 404 |
| 13 | Codec Wars | Real encodes OK; **VMAF could not be measured locally** (no libvmaf): tested the flow with a simulated score and marked the chart `SIMULATED`, never used it as a result |
| 14 | `tests/test_p2.py` (35 tests) | 97 passed, 1 skipped (real VMAF), 2 failed: the two S2 tests that already failed with FFmpeg 6.1 before this task |

## 3. Mistakes the agent made (and caught)

- A test command used an unquoted `*` in `curl --noproxy *`: the shell
  expanded it to file names and fired dozens of useless requests. Fixed by
  quoting it. No effect on the code.
- First chart title said "Big Buck Bunny" for any uploaded video. Fixed.
- First GUI version inserted FFmpeg error text as HTML. Changed to escaped
  text (an error message could contain `<`).

## 4. What the agent could NOT verify (left to us)

- Building the new worker image (Docker Hub is not reachable from the
  agent's sandbox): we have to run `docker compose up --build`.
- Real VMAF numbers and the `test_codec_wars_with_real_vmaf` test.
- That the static FFmpeg build still passes the S2 tests in Docker.
- Playing the HLS stream in a real browser and recording the quality switch.

## 5. After our first real run in Docker (22 December)

Codec Wars on BBB 1080p at 1500 kb/s gave VP8 VMAF 54.9 and VP9 64.4,
while H.265 got 93.0 and AV1 94.2, even though VP9 used MORE bits than
H.265 (1936 vs 1885 kb/s). The agent did not accept the numbers: it
suspected the measurement, not the codec. Test: SSIM of the same VP9 file
was 0.975 when frames were paired by timestamp and 0.993 when paired by
frame number (H.264/MP4: 0.9956 both ways). Cause: WebM stores times in
milliseconds (0, 33, 67, 100 ms at 30 fps), so libvmaf's timestamp
pairing sometimes compared a frame with its neighbour. Fix: renumber the
frames (`settb=AVTB,setpts=N/fps/TB`) on both inputs before libvmaf.

