---
description: Verify the Monster API end to end inside Docker
---
From `practice1/`:
1. `docker compose up --build -d --wait`
2. `docker compose run --rm --build api pytest` and report passed/failed/
   skipped and the coverage total. Skipped tests are NOT passed: say why.
3. For every endpoint touched in this change, call it on a real short clip
   and check the output with ffprobe (codec, resolution, duration).
4. Report exactly what you ran and what you saw. Never claim something
   works if you did not run it.
