# AI evaluation (P2 exercise 9)

Agents we used:
- **Claude** (Anthropic) as a coding agent: P1 exercises 1, 2, 5, 6, 7 and
  P2 exercises 1–6 and 8.
- **Codex CLI** (OpenAI, GPT-6.3 Astra and GPT-6.2 Sol): S2.

The cases below are real and point to commits or files in this repo.
Facts first; our verdict at the end.

## Where it failed

| # | What happened | Introduced / found | Evidence |
| --- | --- | --- | --- |
| 1 | **Bug that broke the whole stack.** To keep the image small, the agent installed `python3-minimal` in the FFmpeg image. That package has no `http.server`, so the worker crashed on start and the API never started (it waits for the worker to be healthy). The agent could not build the image in its sandbox and did not warn that the Dockerfile was untested. | P1 ex5, found by us on the first `docker compose up` | commit `6920ae6`, `practice1/PROMPTS.md` prompt 6 |
| 2 | **A test that tested nothing.** `test_battle_with_real_ffmpeg` only checked `size_bytes > 0`. When we broke the size search on purpose (32 KB files "fitting" in 8 KB), it still passed. | P1 ex7, written by the agent, found when we asked it to prove the tests catch bugs | commit `85f6240` |
| 3 | **It "verified" something it never ran where it matters.** In S2 every check ran with FFmpeg 9.0.2 on Windows because Docker was not working. The histogram filter uses `scale` with a reference input (`rw`, `rh`), which only exists since FFmpeg 7.1; with FFmpeg 6.1 the endpoint fails. The PROMPTS say "verified", but never in our real Docker image. | S2 ex8 | `PROMPTS.md` (root), exercise 8; fails with FFmpeg 6.1 |
| 4 | **Wrong first command.** For the motion vectors the first command used `-flags2 +export_mvs`, which exports vectors but not the block data, so `block=1` drew nothing. The output "looked fine" (arrows) and was wrong. | S2 ex7, found by comparing frame hashes | `PROMPTS.md` (root), exercise 7 |
| 5 | **Stated numbers from memory as facts.** While writing the ladder justification, the agent first wrote Apple's bitrate ranges from memory ("1080p 4.5–7.8 Mb/s, 360p 0.7–1.1 Mb/s"). When it checked Apple's spec, the real values were different (1080p 6000/7800, 360p 365 kb/s). It corrected the report before committing. | P2 ex4 | `P2_REPORT.md` section 4 |
| 6 | **Left our repo in a state that could break GitHub Desktop.** Working on our PC through a restricted shell (no delete permission), its `git fetch`/`git status` left `.lock` files inside `.git`, and a `tar` extraction failed half way. It noticed, asked for permission and cleaned them, but a stale `index.lock` makes every later git command fail. Windows line endings (CRLF) also made 9 unchanged files look "modified" until we discarded them. | P1 delivery (8 Dec) | our conversation; GitHub Desktop screenshots |
| 7 | **Wrong answer for a non-video file.** The Codex "Sol" version of `/video/resize` sent a non-MP4 upload to FFmpeg and returned 503 (server error) instead of 400 (bad input). | S2 ex10 | `PROMPTS.md` (root), exercise 10 |
| 8 | Small slips: an unquoted `*` in a test command fired dozens of requests; the first Codec Wars chart title said "Big Buck Bunny" for any video; the first GUI put FFmpeg error text into the page as HTML. | P2 | `agent_logs/p2-ex1-first-task.md` |
| 9 | **Wrong measurement that looked plausible.** In our first real Codec Wars run VP8 got VMAF 54.9 and VP9 64.4 (H.265 93.0). The agent's libvmaf command paired frames by timestamp, and WebM's millisecond timestamps made it compare some frames with their neighbours. It only showed up with real WebM files in Docker; its unit tests used a fake VMAF. The agent did catch it when it saw the numbers (VP9 used more bits than H.265 but scored 30 points less), proved it with SSIM (0.975 vs 0.993) and fixed it. | P2 ex3, found in our Docker run | commit `6399177`, `agent_logs/p2-ex1-first-task.md` section 5 |
| 10 | **A test that could never run.** The real-VMAF test checked for libvmaf by searching `ffmpeg -filters`, but the worker only returns the last 5000 characters of a ~40 000-character list, so the test was ALWAYS skipped ("1 skipped" looked harmless). Fixed by asking for that one filter. | P2, the agent noticed the "1 skipped" in our Docker run and checked which test it was | commit `cc14182` |

## Where it shined

| # | What happened | Evidence |
| --- | --- | --- |
| 1 | **Found an unfair comparison by itself.** In the JPEG vs JPEG2000 battle the first numbers were "strange". The agent traced it to our `original.png` being a WebP in 4:2:0 that became a 4:4:4 JPEG, and forced 4:2:0 for both codecs. | P1 ex6, commit `24ba2a3`, `practice1/PROMPTS.md` prompt 7 |
| 2 | **Spotted problems before writing code.** Before P2 it found that the app-wide 11 MiB upload limit would reject BBB, tested in a 10-line script that FastAPI's per-route limit overrides it, and that the worker's 60 s timeout would kill AV1 encodes. | `agent_logs/p2-ex1-first-task.md` steps 5–7 |
| 3 | **Said clearly what it could not check.** VMAF could not run in its sandbox (no libvmaf): it tested the Codec Wars flow with a fake score and wrote that the real numbers must come from our Docker, instead of inventing them. | `agent_logs/p2-ex1-first-task.md` step 13 |
| 4 | **Honest refactor metrics.** It reported that the average maintainability index went *down* (75.5 → 74.7) and explained why (a deleted tiny file had a score of 99.6), instead of only showing the good numbers. | `P2_REPORT.md` section 8 |
| 5 | **Refused to write the parts that had to be ours** (P1 ex5 justification, S2 ex9 paragraph) even when we asked for "just an example", and helped with questions and numbers instead. | our conversation |

## Iterations

| Task | Iterations until it worked | Who found the problems |
| --- | --- | --- |
| P1 ex5 (compose) | 2 (crash, then fix) | us (Docker) |
| P1 ex6 (`/battle`) | 2 (4:4:4 numbers, then 4:2:0) | the agent |
| P1 ex7 (tests) | 2 (weak test, then fixed) | the agent, when we asked |
| S2 ex7 (motion vectors) | 2 | Codex + frame hashes |
| P2 ex2–6 | 3 (built and tested locally; VMAF fixed after the first Docker run; skipped test fixed after the second) | the agent, both times after seeing OUR Docker results |

## Our verdict

We think AI is useful, but it makes both mistakes and helps find problems. Although there were more mistakes than successes, most were detected before the delivery. It helped us find issues like the 4:4:4 problem and the VMAF error, although the VMAF one only appeared after we checked the results ourselves in Docker. We would give it a 7/10 because it saves a lot of time, but we would never let it work completely alone. Someone always needs to test the code and check that the results are correct.
