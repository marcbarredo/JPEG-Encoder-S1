---
description: Add a new FFmpeg-backed endpoint to the Monster API following the project rules
argument-hint: <what the endpoint must do>
---
Add this feature to the Monster API in `practice1/`: $ARGUMENTS

Follow `AI_CONTEXT.md` strictly:
1. Put the FFmpeg argument building in `services/` (reuse the encoder
   classes in `services/transcoding.py` if it encodes video).
2. Add the route in `app/` (long work: a background job with
   `jobs.start` + `job.run_step`). Validate every input (400 on bad input).
3. Add tests in `tests/`: unit tests with a fake runner AND a
   `needs_ffmpeg` test that checks the real output with ffprobe.
4. Run `docker compose run --rm --build api pytest` and paste the result.
5. Update the README with a usage example.
Finish with a list of what you verified and what you could NOT verify.
