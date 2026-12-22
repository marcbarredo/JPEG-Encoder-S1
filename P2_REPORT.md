# P2 – Codec Wars & the Monster API

Aran Bori (U232829) and Marc Barredo (U209162)

Everything runs from `practice1/`:

```sh
docker compose up --build -d --wait     # then open http://localhost:8000/
docker compose run --rm --build api pytest
```

| Ex | Deliverable | Where |
| --- | --- | --- |
| 1 | Improved agent setup + log of its first task | `AI_CONTEXT.md`, `CLAUDE.md`, `AGENTS.md`, `.claude/commands/`, `agent_logs/p2-ex1-first-task.md` |
| 2 | Codec converter | `POST /video/convert`, section 2 |
| 3 | Codec Wars table + chart + our analysis | `POST /video/codec-wars`, section 3 |
| 4 | Encoding ladder + justification | `POST /video/ladder`, section 4 |
| 5 | HLS + player switching quality | section 5, `screenshots/p2-ex5-hls-switch.gif` |
| 6 | GUI | http://localhost:8000/, section 6 |
| 7 | Issue -> agent PR -> AI review -> our decision | section 7 |
| 8 | Refactor with metrics | section 8 |
| 9 | Agent evaluation | `AI_EVALUATION.md` |
| 10 | Final video + reflection | section 10 |

---

## 1. Level up your agent

Starting point (S2): one `AI_CONTEXT.md` describing the P1 architecture.

What we improved:

- **`AI_CONTEXT.md` rewritten for P2:** file map of the whole API, the
  five rules of "how the API calls FFmpeg", **project rules** (logic in
  `services/`, never commit media, validate inputs, don't assume the
  FFmpeg version, tests must check real output with ffprobe) and a
  **definition of done** that forces the agent to say what it did NOT
  verify.
- **`CLAUDE.md` + `AGENTS.md`:** tiny entry points so Claude Code, Codex
  and Copilot all read the same `AI_CONTEXT.md`.
- **Reusable commands** in `.claude/commands/`: `/new-endpoint`,
  `/verify` and `/review`, the three prompts we kept retyping in S2.

First real task: building exercises 2–6 on top of the API. Log:
`agent_logs/p2-ex1-first-task.md` (what it explored, built, verified,
which mistakes it made and what it could not verify).

## 2. Codec converter

`POST /video/convert` (multipart: `file`, `codec` = `vp8 | vp9 | h265 |
av1`, `bitrate_kbps`). Any input FFmpeg can read (MP4, MOV, MKV, WebM…).
Answers `202` with a job id; the GUI polls `GET /jobs/{id}` and plays
`GET /jobs/{id}/files/out.webm|out.mp4`.

| Codec | Encoder | Container | Speed options |
| --- | --- | --- | --- |
| VP8 | `libvpx` | WebM + Opus | `-deadline good -cpu-used 4` |
| VP9 | `libvpx-vp9` | WebM + Opus | VP8's + `-row-mt 1` (inherits from VP8) |
| H.265 | `libx265` | MP4 + AAC | `-preset fast -tag:v hvc1` |
| AV1 | `libsvtav1` | MP4 + AAC | `-preset 8` |

**What the agent did:** encoder class hierarchy in
`services/transcoding.py`, background jobs with real progress
(`app/jobs.py`, read from FFmpeg's `-progress` file in the shared
volume), the route, and tests that check the **real codec of the output
with ffprobe** for all four codecs.

**What had to be fixed / changed:**
- The app had an 11 MiB upload limit for the whole API (P1 hardening):
  a BBB upload would get 413. Now only the video routes allow 1 GiB.
- The worker killed any FFmpeg after 60 s: too short for AV1. Now
  `FFMPEG_TIMEOUT` (1 h) in `docker-compose.yml`.
- In our Docker the converter worked at the first try: the four
  `test_convert_produces_the_requested_codec` tests (real FFmpeg +
  ffprobe check of the output codec) passed (100 passed, 0 skipped,
  95.87 % coverage). The problems we found in Docker were in Codec Wars
  (section 3) and in a test that was always skipped (see
  `AI_EVALUATION.md`).

## 3. Codec Wars

`POST /video/codec-wars` (`file`, `bitrate_kbps`, `seconds` = 20): encodes
the first 20 s of BBB with the four codecs at the **same target bitrate**
(video only), measures encoding time (wall clock around each FFmpeg run,
one job at a time so they don't compete), file size, the real bitrate
reached and **VMAF** with FFmpeg's `libvmaf` (encoded vs. the same 20 s of
the source). The worker image now uses a static FFmpeg build that
includes libvmaf (`ffmpeg/Dockerfile`).

Settings: BBB 1080p 30 fps (`bbb_sunflower_1080p_30fps_normal.mp4`), first
20 s (video only), target **1500 kb/s** for every codec. Run in our Docker
on a laptop with an Intel i7-10750H (6 cores), 22 December 2026.

| Codec | Encode time (s) | Size (MB) | Real bitrate (kb/s) | VMAF |
| --- | ---: | ---: | ---: | ---: |
| VP8 | 19.29 | 4.33 | 1732 | 75.18 |
| VP9 | 23.37 | 4.84 | 1936 | 92.49 |
| H.265 | 12.68 | 4.71 | 1885 | 92.97 |
| AV1 | **7.29** | **3.76** | **1504** | **94.21** |

Our first run gave VP8 VMAF 54.9 and VP9 64.4 with exactly the same
files: a measurement bug (libvmaf paired WebM frames by their
millisecond timestamps, so some frames were compared with their
neighbour). After pairing frames by number, only the VMAF of the two WebM
codecs changed; times and sizes were identical. Details in
`agent_logs/p2-ex1-first-task.md`, section 5.

![Codec Wars chart](screenshots/p2-ex3-codec-wars.png)

### When is AV1 worth it? (written by us, without AI)

AV1 is useful for platforms like YouTube or Netflix because it uses 20% fewer bits while keeping better quality. However, older phones may use more battery and CPU to decode it. H.265 and VP9 are still good options because of their compatibility. AV1 was faster in our test, but we used a fast preset, so it is not a fair comparison. Also, our test was limited to a 20-second cartoon, so the results could change with other videos or bitrates.

## 4. Encoding ladder

`POST /video/ladder` (`file`). One FFmpeg command decodes the source once,
`split`s it and scales/encodes every rendition (no rendition taller than
the source is made). Reuse: the ladder is **composed** of `Rendition`s and
the same `H264Encoder` object the converter hierarchy defines; it asks the
encoder for its arguments (`video_args(bitrate, index=i)`), so no FFmpeg
option is copied.

| Rendition | Resolution | Video | Audio |
| --- | --- | ---: | ---: |
| 1080p | 1920×1080 | 5000 kb/s | 128 kb/s AAC |
| 720p | 1280×720 | 2800 kb/s | 128 kb/s AAC |
| 480p | 854×480 | 1400 kb/s | 128 kb/s AAC |
| 360p | 640×360 | 800 kb/s | 128 kb/s AAC |

**Why these resolutions:** they are the standard 16:9 steps every player
and screen size expects (TV/desktop, laptop, tablet, small phone / bad
network). Each step has about half the pixels of the one above
(2.07 M → 0.92 M → 0.41 M → 0.23 M), so each jump is a similar visual
change and the player always has somewhere close to go.

**Why these bitrates:** we compared them with the example H.264 16:9
ladder in Apple's HLS authoring specification (360p 365 kb/s, 432p 730
and 1100, 540p 2000, 720p 3000 and 4500, 1080p 6000 and 7800 kb/s):

| Step | Apple example | Ours | Why we differ |
| --- | --- | --- | --- |
| 1080p | 6000 / 7800 | 5000 | BBB is animation (flat colors, clean edges): it needs fewer bits than live action |
| 720p | 3000 / 4500 | 2800 | ≈ Apple's lower 720p step |
| 480p | (432p 1100 / 540p 2000) | 1400 | between Apple's two neighbours, scaled to 480p's pixels |
| 360p | 365 | 800 | it is our LAST step (Apple has 5 more): 365 kb/s looks too blocky to be the floor |

We use 4 steps instead of 9 because it is a short demo. Each step needs
~1.8–2× the bandwidth of the one below (5000/2800/1400/800), so the
player can climb as soon as the measured bandwidth doubles, and the
bits per pixel go *up* as the resolution goes down (1080p 0.08, 720p
0.10, 480p 0.11, 360p 0.12 bits/pixel at 30 fps): small renditions
compress less efficiently and are watched on worse connections.

**Why H.264 for the ladder (and not AV1):** every browser plays it with
hardware decoding; Codec Wars shows the efficiency we give up for that.

Segments and keyframes: a keyframe every 2 s in every rendition, at the
same moments (`-g` = 2 × fps, `-sc_threshold 0`), as Apple recommends
(IDR every 2 s). Segments are 4 s (Apple suggests 6 s): with a 20 s demo,
shorter segments let the player switch quality more often.

## 5. Stream it

The ladder job writes HLS: `hls/master.m3u8` (one `EXT-X-STREAM-INF` per
rendition with its bandwidth, resolution and codecs) + one playlist and
`.ts` segments per rendition. The GUI plays it with hls.js and shows the
rendition being played ("Now playing: 720p · auto") every time hls.js
fires `LEVEL_SWITCHED`; buttons force a rendition.

![Player switching quality](screenshots/p2-ex5-hls-switch.gif)

In the GIF (BBB 1080p through our ladder, played in the GUI): the player
starts on **1080p** (1920×1080), we force **360p** and "Now playing"
changes to 640×360 and the picture gets softer, then we press **Auto**
and hls.js climbs back to 1080p on its own (local network = plenty of
bandwidth). "Now playing" shows the `BANDWIDTH` of the playlist (peak,
video + audio), so 1080p shows ~6800 kb/s although its average video
bitrate is 5000 kb/s.

## 6. GUI

`frontend/index.html`, served by the API at http://localhost:8000/
(plain HTML + JavaScript + hls.js, built with AI): drag & drop upload,
choose **Convert** (codec + bitrate), **Ladder + HLS** or **Codec Wars**,
live progress bar for every job (queue + percentage), and the result:
video player for conversions, HLS player with quality buttons for the
ladder, table + chart for Codec Wars, and download links.

![The GUI with a finished Codec Wars job](screenshots/p2-ex6-gui.png)

The GUI after running BBB 1080p through **Ladder + HLS** and **Codec
Wars**: the job list on the left (both done, with their progress bars),
the Codec Wars table and chart on the right and the links to every file
the job produced. The ladder job plays in the same panel (exercise 5 GIF).

## 7. AI pipeline

[Issue #1](https://github.com/marcbarredo/JPEG-Encoder-S1/issues/1) ·
[Pull request #2](https://github.com/marcbarredo/JPEG-Encoder-S1/pull/2) ·
[Implementation diff](https://github.com/marcbarredo/JPEG-Encoder-S1/pull/2/files)

**Implementation.** Codex used the issue draft below to implement the endpoint
on `codex/video-thumbnails`. The first local commit preceded publication of
the issue. Codex then published the branch and opened PR #2 against `main`.
The endpoint returns a single PNG in the HTTP response. With the default
`count=9` it produces a 480×270 image with three rows of three frames.
Each 160×90 cell preserves the source aspect ratio with black padding.
For five frames, the grid has three columns and two rows. The last cell
stays black. Very short clips can repeat frames.

**Issue text**

> **Title:** Add `POST /video/thumbnails` (contact sheet of a video)
>
> Add an endpoint to the Monster API (`practice1/`) that receives a video
> (multipart `file`) and an optional `count` (default 9, between 1 and 25)
> and returns ONE PNG image with `count` frames taken at evenly spaced
> times, arranged in a grid (FFmpeg `fps` + `scale` + `tile` filters).
>
> Requirements (see `AI_CONTEXT.md`):
> - FFmpeg argument building in `services/`, the route in `app/`, FFmpeg
>   called only through `app/ffmpeg_client.py` (never `subprocess`).
> - 400 for a file that is not a video and for `count` out of range.
> - Tests: a unit test of the FFmpeg arguments and a `needs_ffmpeg` test
>   that checks the PNG really is a grid of the expected size.
> - All tests pass with `docker compose run --rm --build api pytest`.

**Verification.** On Windows, the API ran against the project's HTTP worker
with local FFmpeg and ffprobe. All 112 tests passed (95.37% coverage),
including 12 new cases in `practice1/tests/test_p2.py`. The integration
tests probe the PNG codec and dimensions, then use a clip that gets brighter
once per second to check the five sample positions and the empty sixth cell.
A separate check with a portrait clip verified all 25 counts, including
unused cells. Audio-only and empty uploads returned HTTP 400. No job files
remained after this check.

The original Codec Wars test hit a Windows file lock on `progress.txt`
before the change and passed on the full rerun. Docker Compose verification
is pending because the test terminal could not access the Docker engine.

**AI review.** CodeRabbit was installed for this repository only. It required
an explicit trigger because the repository had fewer than ten stars. Codex
selected `Trigger review` and CodeRabbit then analysed the four files and
posted its [review](https://github.com/marcbarredo/JPEG-Encoder-S1/pull/2#pullrequestreview-6467241397).

**Decision — do not merge PR #2 as submitted.** The implementation follows
the separation between HTTP handling, filter construction and the FFmpeg
worker. The tests verify real output, but they do not establish isolation
between uploads. CodeRabbit flagged a [major privacy issue](https://github.com/marcbarredo/JPEG-Encoder-S1/pull/2#discussion_r5022916234).
An uploaded playlist could cause the worker to read frames from a different
job. The green GitHub check confirms that CodeRabbit finished its review.
It does not establish that the code is safe. We kept the feature off `main`.
Before reconsidering it, we would restrict both probing and decoding to
self-contained video containers and add regression tests for job isolation.

## 8. Refactor with AI

Commit `P2 ex8: refactor with AI` (right after the P2 features commit).
Measured on `app/`, `services/` and `ffmpeg/` (Python, tests excluded)
with the same commands before and after.

```
$ git diff --stat 89bd1e2 e9354de
 practice1/app/p2.py               |  18 +++++--
 practice1/ffmpeg/ffmpeg_server.py | 111 ++++++++++++++------------
 practice1/services/battle.py      |  50 +++--------------
 practice1/services/charts.py      |  13 +++--
 practice1/services/resize.py      |  41 --------------
 practice1/services/zigzag.py      |  85 ++++++++++-------------
 6 files changed, 113 insertions(+), 205 deletions(-)
```

| Metric | Before | After |
| --- | ---: | ---: |
| Python files (`cloc`) | 17 | 16 |
| Lines of code (`cloc`, no blanks/comments) | 1414 | 1364 (−50) |
| Average cyclomatic complexity (`radon cc -a`) | 2.67 (A) | 2.53 (A) |
| Functions with complexity C or worse | 3 | 0 |
| Worker `Handler.do_POST` complexity | 15 (C) | 3 (A) |
| `ZigzagEncoder.zigzag` / `inverse_zigzag` | 9 / 8 (B) | 5 / 4 (A) |
| Maintainability index, `ffmpeg_server.py` | 59.8 | 61.7 |
| Maintainability index, `zigzag.py` | 76.3 | 80.9 |
| Test coverage (`pytest --cov`, app + services) | 92.68 % | 93.97 % |
| Tests (local, same machine) | 97 passed | 97 passed |

What changed:
- **Dead code removed:** `services/resize.py` (S1 code nothing imported,
  0 % coverage) and the local `run_ffmpeg`/`save_zoom` in `battle.py`
  (the API always passes the worker runner; S1's copy stays in
  `ex9_battle.py`).
- **Worker:** `do_POST` was one long function with both routes inside;
  now a routing table (`POST_ROUTES`) with one small handler per route,
  and the ffprobe queries are a table instead of `if/elif`. Same
  answers for every valid and invalid request.
- **Zigzag:** both directions computed the same path twice; now
  `ZIGZAG_ORDER` is computed once and shared (checked equal to the old
  output on a full 8×8 block).
- `describe_source` and the chart lost their nested conditionals.

Honest note: the *average* maintainability index over all files went
from 75.5 to 74.7, only because the deleted `resize.py` was a tiny file
with a very high score (99.6); every file we touched improved or stayed
the same (`p2.py` 56.7 → 56.1).

## 9. Evaluate your agent

See `AI_EVALUATION.md`.

## 10. The final video

**Video (2:59):** https://drive.google.com/file/d/1Wak-gHuqcc8_rLQ9191PIMwOKEdxGa__/view?usp=sharing

A trailer + demo of the Monster API: architecture, `docker compose up`,
converting the whole film to AV1 (progress bar at 10× speed), Codec Wars
and the story of our VMAF bug, the encoding ladder switching quality in
the HLS player, the 100 tests and what the AI got wrong. Recorded by us
with a screen recorder; the AI cut the clips and added the titles and
captions with FFmpeg. Big Buck Bunny (c) Blender Foundation, CC BY 3.0.

**Reflection** (written by us, without AI): [`REFLECTION.md`](REFLECTION.md).
