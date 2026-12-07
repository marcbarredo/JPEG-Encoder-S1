# AI prompts - P1

AI assistant used: Claude (Anthropic) and ChatGPT (OpenAI).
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


---

## Prompt 3 - Exercise 3: Migrate S1

> Continue migrating our S1 code into `practice1/services/`. First move
> `ColorTranslator` to `color.py`, preserving its behavior and keeping
> the code simple, with English comments. Show how to test the import.

**Result:** `services/color.py` was created and imported successfully.

**Our check:** The import was verified locally and the change committed.

---

## Prompt 4 - Exercise 3: Migrate all remaining services

> "segueix. fes-les totes de seguit"

**Context:** Continue migrating the remaining S1 classes and provide
all the modules together, including the PROMPTS.md record.

**Result:** The code was separated into modules in `services/`, and
`tests/test_s1_migration.py` plus `tests/test_services.py` were added.
The dependency list was updated for the migrated classes.

**Checks to run on our machine:**
- `python -m pip install -r requirements.txt`
- `python -m pytest tests/ -v`
- `docker build -t jpeg-api .`
- `docker run --rm jpeg-api pytest tests/ -v`

**Manual fixes / verification:** Update this section with the actual
results, any changes made by hand, and screenshots before submission.

# AI Prompts – P1

AI assistants used: Claude (Anthropic) and ChatGPT (OpenAI).

This document records the prompts used during the development of P1, the AI-generated solutions, and the changes or verifications performed manually.

---

## Prompt 3 – Exercise 3: Migrating S1

> Refactor our previous S1 implementation into a modular Python architecture suitable for integration with FastAPI. Move the existing classes from `first_seminar.py` into separate modules inside `practice1/services/`: `color.py`, `resize.py`, `zigzag.py`, `dct.py`, `rle.py`, `mini_jpeg.py`, `dwt.py`, and `battle.py`. Preserve the original functionality, including the manually implemented DCT, avoid unnecessary complexity, and maintain clear English comments. Update the imports between modules and provide pytest tests to verify that the migrated algorithms behave correctly. The migration must work both locally and inside Docker.

**Result:**
- Separated the S1 classes into independent service modules.
- Preserved the original compression algorithms.
- Updated the imports between modules.
- Added `tests/test_s1_migration.py` to verify the migrated services.
- Updated the required dependencies.

**Our check / manual changes:**
- Manually copied and organized the classes into their corresponding files.
- Verified the imports and module structure.
- Ran `python -m pytest tests/ -v` locally: 8 tests passed.
- Built the Docker image using `docker build -t jpeg-api .`.
- Ran `docker run --rm jpeg-api pytest tests/ -v`: 8 tests passed.
- Only non-blocking dependency and pytest cache warnings were reported.

**Conclusion:** The migrated S1 modules work correctly both locally and inside Docker.

---

## Prompt 4 – Exercise 4: Four API Endpoints

> Extend our existing FastAPI application in `practice1/app/main.py` by implementing the four endpoints required in exercise 4:
>
> - POST `/color/rgb-to-yuv`: accept RGB values as JSON and return the converted YUV components.
> - POST `/image/resize`: accept an uploaded image and target dimensions, resize the image, and return the resulting PNG.
> - POST `/image/chroma`: accept an uploaded image and a chroma subsampling format (4:4:4, 4:2:2, or 4:2:0), and return the processed image.
> - POST `/jpeg/encode`: accept an uploaded image and a quality factor, use our Mini-JPEG implementation, and return the estimated compressed size and PSNR.
>
> Reuse the migrated S1 classes whenever possible. Preserve the existing `/health` endpoint and FastAPI configuration. Keep the implementation simple, follow PEP8 conventions, add English comments, and include basic validation for uploaded files and input parameters. Ensure that all endpoints are accessible through Swagger UI (`/docs`) and work inside the Docker container. Explain how to test each endpoint.

**Result:**
- Updated `app/main.py` with the four required endpoints.
- Reused `ColorTranslator` and `MiniJPEG` from S1.
- Used OpenCV for image resizing and Pillow for chroma subsampling.
- Implemented image upload handling and basic input validation.
- Preserved the existing `/health` endpoint.
- Updated the application dependencies.

**Our check / manual changes:**
- Rebuilt and launched the FastAPI Docker container.
- Verified that all four endpoints appeared in Swagger UI.
- Tested each endpoint using `original.png`.
- `/color/rgb-to-yuv`: HTTP 200, correct YUV conversion.
- `/image/resize`: HTTP 200, successfully generated a 320 × 180 PNG.
- `/image/chroma`: HTTP 200, successfully generated a JPEG using 4:2:0 subsampling.
- `/jpeg/encode`: HTTP 200, obtained 40,065 RLE pairs, an estimated size of 160,260 bytes, and PSNR of 34.57 dB at quality 50.
- Saved screenshots of the four successful endpoint executions.

**Conclusion:** All four endpoints were successfully implemented and verified through Swagger UI running inside Docker.

---

