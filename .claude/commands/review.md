---
description: Review the current diff like a strict senior reviewer
---
Review `git diff main...HEAD` (or the staged changes) against
`AI_CONTEXT.md`. Look for: FFmpeg called outside `ffmpeg_client`, paths
that could leave `/data`, missing input validation, copied FFmpeg options
instead of encoder classes, tests that only check the HTTP status, media
files added to Git, and anything that only works with one FFmpeg version.
For each finding: file:line, why it matters, a concrete fix. Say
"no blocking issues" only if you checked all of the above.
