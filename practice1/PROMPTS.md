# AI prompts - P1

AI assistant used: Claude (Anthropic).
For each prompt: what we asked, what the AI produced, and what we had to
check or fix by hand.

---

## Prompt 1 - Understanding the assignment

> Here are the guidelines for our P1 lab ("Ship it! JPEG as a Service").
> Explain what the practice is about, break it down exercise by exercise,
> and tell us what you need from us (theory, previous seminars...) to help
> us build it.

**Result:** a summary of the 10 exercises and the list of things it needed:
our S1 repo and the S1 slides.

**Our check:** we compared the summary with the slides. We kept in mind that
the justification of exercise 5 must be written by us, without AI.

---

## Prompt 2 - Exercises 1 and 2

> This is our S1 repo (https://github.com/marcbarredo/JPEG-Encoder-S1) and
> the S1 slides. Starting from that repo, create a `practice1` project with:
> (1) a FastAPI app with a `GET /health` endpoint that returns
> `{"status": "ok"}` and a Dockerfile to run it in a container, and
> (2) a separate container whose only job is running FFmpeg.
> Keep the folder layout ready for exercise 3 (`app/`, `services/`,
> `tests/`), comment the code, and write the prompts in PROMPTS.md.

**Result:** `app/main.py`, `tests/test_health.py`, `Dockerfile`,
`.dockerignore`, `ffmpeg/Dockerfile` and the README section for exercises
1 and 2.

**Our check / what we fixed by hand:**

- Ran `pytest` locally and inside the container: 2 tests pass.
- Checked that the S1 tests still pass (6 passed).
- Built both images and checked `/docs` and `ffmpeg -version`.
- Nothing changed by hand: both images built and worked on the first try.
