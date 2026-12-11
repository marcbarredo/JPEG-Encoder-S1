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

## Prompt 5 – Review of exercises 3 and 4

> My teammate finished exercises 3 and 4 (they are in the repo). Review
> them: tell us if they are correct or if anything looks wrong. Then help
> me with exercises 5, 6 and 7, following the assignment slides: tell me
> what I have to do myself and do the rest.

**Result:** exercises 3 and 4 were correct (8 tests passing, the S1
tests still passing). Two small clean-ups were suggested and applied:
this file had the prompts of exercise 3 duplicated, and
`services/__init__.py` contained a leftover copy of `RLEEncoder`.

---

## Prompt 6 – Exercise 5: docker-compose

> For exercise 5 the communication method is our decision. Propose the
> options (shared volume as a job queue, or shared volume plus a tiny
> HTTP server in the FFmpeg container) and implement one with
> docker-compose, so that the API calls the FFmpeg container. Do NOT
> write the justification paragraph: we write it ourselves.

**Result:**
- `ffmpeg/ffmpeg_server.py`: a tiny HTTP server (Python standard
  library only) in the FFmpeg container. `POST /run` runs FFmpeg with
  the given arguments inside `/data`.
- `app/ffmpeg_client.py`: the API writes the input into a random folder
  of the shared volume, calls the server and deletes the folder at the
  end.
- `docker-compose.yml`: both services, the shared volume `shared-data`,
  a healthcheck, and port 9000 not published outside the compose
  network.
- `GET /ffmpeg/version`: quick endpoint to see both containers talking.

**Our check / what we fixed by hand:**
- Both containers must use the same user ID (1000), otherwise the API
  can't delete the files FFmpeg writes in the shared volume.
- The first `docker compose up` failed: the FFmpeg container crashed
  with `ModuleNotFoundError: No module named 'http'`, so the API never
  started (it waits for FFmpeg to be healthy). The AI had installed
  `python3-minimal` to keep the image small, but that package doesn't
  include `http.server`. We changed it to `python3` in
  `ffmpeg/Dockerfile`.
- After the fix, `docker compose up --build` works: the FFmpeg container
  becomes healthy, then the API starts, and `GET /ffmpeg/version`
  returns `ffmpeg version 7.1.6-0+deb13u1` from the FFmpeg container
  (screenshots `ex5_compose.png` and `ex5_logs.png`).
- `POST /battle` with `images/original.png` and `target_size=15000`
  inside Docker gave exactly the same numbers as in our local test
  (screenshot `ex6_battle.png`).

---

## Prompt 7 – Exercise 6: POST /battle

> Turn our S1 JPEG vs JPEG2000 battle (exercise 9) into `POST /battle`:
> input an image and a target file size, output JSON with the PSNR and
> SSIM of each codec. FFmpeg must run in the FFmpeg container. Reuse
> `services/battle.py`.

**Result:** `services/battle.py` now has `compress_to_size()` (binary
search of the `-q:v` that gives the biggest quality under the target
size) and `battle()`. The endpoint returns, for each codec, the `q`
used, the real size, whether it fits the target, PSNR, SSIM and the
winner (by SSIM).

**What had to be fixed:** the first version gave strange numbers (JPEG
at q=29 was 14.8 KB, but in S1 the same q gave about 10 KB). The cause:
our `images/original.png` is really a WebP file in YUV 4:2:0, but the
API saves the upload as an RGB PNG, and from RGB FFmpeg makes a 4:4:4
JPEG (no chroma subsampling). We forced `-pix_fmt yuvj420p` (JPEG) and
`yuv420p` (JPEG2000), so both codecs compete in 4:2:0, like a normal
JPEG.

**Results with `images/original.png`:**

| Target | JPEG size / PSNR / SSIM | JPEG2000 size / PSNR / SSIM | Winner |
|---:|---|---|---|
| 8,000 B | 9,263 B (doesn't fit) / 30.10 dB / 0.8198 | 7,969 B / 31.14 dB / 0.8408 | JPEG2000 |
| 15,000 B | 14,394 B / 32.58 dB / 0.8860 | 14,686 B / 34.31 dB / 0.9060 | JPEG2000 |
| 30,000 B | 26,968 B / 36.36 dB / 0.9443 | 28,517 B / 38.22 dB / 0.9539 | JPEG2000 |

At 8 KB not even the strongest JPEG compression (q=31) reaches the
target, and the API reports it with `"fits_target": false`.

---

## Prompt 8 – Exercise 7: tests

> Generate pytest tests with FastAPI's TestClient for every endpoint
> (valid input and error cases). They must run inside Docker with
> `docker compose run api pytest` and reach at least 70% coverage with
> pytest-cov.

**Result:** `tests/test_endpoints.py` (28 tests) and `pytest.ini`, so
`pytest` alone measures the coverage of `app/` and `services/` and
fails under 70%.

- The `/battle` search logic is tested with a fake FFmpeg (the file
  size depends on `q`), so it runs without the FFmpeg container.
- Three integration tests use the real FFmpeg container. They are
  skipped if it is not running (e.g. on a laptop without compose).
- Locally with the FFmpeg server running: 36 passed, 93% coverage.

**AI test that was wrong and how we fixed it:**
In Docker all 36 tests passed (93% coverage, screenshot
`ex7_coverage.png`), so no test failed. But passing is not the same as
being right, so we checked if the tests would catch a real bug: we
broke `compress_to_size()` on purpose so it always used the best quality
and ignored the target size.

`test_battle_with_real_ffmpeg` **still passed**: the API said that files
of 32 KB "fit" in a target of 8 KB, and the AI test only checked
`size_bytes > 0` and that the SSIM was between 0 and 1. It tested that
the answer had numbers, not the real promise of `/battle`.

**Fix:** the test now checks `fits_target` and that each file is
between 70% and 100% of the target size. With the broken search it now
fails (`assert 32605 <= 8000`), and with the correct code all 36 tests
pass again.

---

## Prompt 9 – Exercise 8: README and architecture

**Actual prompt**

```text
Ara fes l’exercici 8. Actualitza el README de practice1 en anglès amb el diagrama Mermaid, les instruccions de Docker Compose i tests, i exemples curl verificats per a tots els endpoints. Respecta el paràgraf de l’exercici 5. Actualitza tambe el fitxer Prompts.md amb el promt que creus que t haura de fer per implementar el exercici 8 que no tingui mes de 3 linies.
```

**Suggested prompt**

> Update the P1 README in English with a Mermaid diagram that matches the code.
> Document Docker Compose startup and tests, and verify curl examples for every endpoint.
> Preserve our exercise 5 justification word for word.

**AI contribution and verification:** Updated the README and checked the
diagram against the API, FFmpeg server and Compose configuration. Ran all
11 curl examples against the Compose stack and checked the output images and
OpenAPI schema. All 36 tests passed with 92.77% coverage.

**Manual verification and corrections:** Pending student review.

---

## Prompt 10 – Exercise 9: Docker infrastructure review

```text
Ara fes l’exercici 9. Revisa els Dockerfiles i el Compose, mesura la mida de les dues imatges abans i després, aplica les millores justificades i torna a passar els tests. Documenta els resultats a AI_REVIEW\.md i afegeix el prompt a PROMPTS.md.
```

**AI contribution:** Reviewed and updated the Dockerfiles and Compose, measured
both images before and after the changes, and recorded the decisions and
verification in [AI_REVIEW.md](AI_REVIEW.md).

**Manual verification and corrections:** Pending student review.

---

## Prompt 11 – Exercise 10: API robustness testing

```text
Ara fes l’exercici 10. Prova l’API amb fitxers grans, imatges corruptes, paràmetres invàlids i peticions concurrents. Corregeix els problemes confirmats, passa els tests i documenta els resultats a AI_ATTACKS.md i el prompt a PROMPTS.md.
```

**AI contribution:** Tested the local Compose stack, fixed the observed
problems and added regression tests. The before-and-after observations are
recorded in [AI_ATTACKS.md](AI_ATTACKS.md).

**Manual verification and corrections:** Pending student review.
