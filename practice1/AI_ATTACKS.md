# Exercise 10 – API robustness testing

The API and FFmpeg ran locally in Docker Compose before and after the fixes.
The checks used generated PNGs and groups of up to three concurrent requests.
The [actual prompt](PROMPTS.md#prompt-11--exercise-10-api-robustness-testing)
is in `PROMPTS.md`.

| Case | Before | Fix and verified result |
|---|---|---|
| PNG upload of 11,057,198 bytes | HTTP 400. Code inspection showed that the handler read the entire uploaded file before checking its length. | The handler reads at most 10 MiB plus one byte. Repeating the upload returned HTTP 400. |
| PNG upload of 11,748,325 bytes | HTTP 400 from the handler's file limit. | FastAPI now caps the complete request body at 11 MiB. Curl using `Expect: 100-continue` received HTTP 413, and the ASGI regression checks the same status. HTTPX on Windows reported a connection abort in one run when it sent the body without waiting for the early response. |
| Valid PNG of 2,001 × 2,000 pixels | HTTP 400 after the OpenCV decode, as shown by the original call order. | The header is checked first for formats Pillow recognizes. The live request returned HTTP 400, and the regression confirmed that the PNG never reached `cv2.imdecode`. The post-decode pixel limit also covers formats Pillow cannot identify. |
| Truncated PNG | HTTP 400 with `Invalid image`. | Repeated with HTTP 400. The decoder also maps OpenCV decode exceptions to HTTP 400. |
| Invalid form values | Width `0`, chroma `4:1:1`, quality `101` and target size `999` each returned HTTP 400. | All four still returned HTTP 400. The existing parameter checks were kept. |
| Tiny valid PNGs sent to `/battle` | 8 × 8, 14 × 32 and 32 × 14 returned HTTP 500 after FFmpeg failed to report usable SSIM. A 1 × 1 image returned HTTP 200 with zero SSIM for both codecs. | Require at least 15 pixels on each edge. All four smaller cases returned HTTP 400. The 15 × 15, 15 × 32 and 32 × 15 cases returned HTTP 200 with SSIM for both codecs. |
| Three concurrent resize requests | All returned HTTP 200 and produced the requested dimensions. | All three still returned HTTP 200 with dimensions of 20 × 24, 32 × 24 and 40 × 24. |
| `/health` during Mini-JPEG encoding of a 1,200 × 900 PNG | HTTP 200 after 2.665 s, by which time encoding had finished. | FastAPI dispatches the synchronous image handlers to its thread pool. On the repeated run, `/health` returned HTTP 200 after 0.037 s while encoding was still running. Encoding also returned HTTP 200. A regression checks this ordering without depending on the measured latencies. |

The concurrency timings are individual observations on the local setup.

## Fix references

The [exercise 10 fix commit](https://github.com/marcbarredo/JPEG-Encoder-S1/commit/1a3d33787ad37136378c834cf4d9f8fca8d305d9) contains the code changes and regression tests.

- [Request size limits and image decoding checks](https://github.com/marcbarredo/JPEG-Encoder-S1/blob/1a3d33787ad37136378c834cf4d9f8fca8d305d9/practice1/app/main.py#L35-L116)
- [Mini-JPEG processing in FastAPI's thread pool](https://github.com/marcbarredo/JPEG-Encoder-S1/blob/1a3d33787ad37136378c834cf4d9f8fca8d305d9/practice1/app/main.py#L238-L284)
- [Minimum image dimensions for SSIM](https://github.com/marcbarredo/JPEG-Encoder-S1/blob/1a3d33787ad37136378c834cf4d9f8fca8d305d9/practice1/app/main.py#L305-L339)
- [Regression tests](https://github.com/marcbarredo/JPEG-Encoder-S1/blob/1a3d33787ad37136378c834cf4d9f8fca8d305d9/practice1/tests/test_endpoints.py)

## Verification

```bash
docker compose up --build -d --wait
docker compose run --rm --build api pytest
```

The final suite passed **44 tests** with **92.56% coverage** (minimum 70%).
All 11 curl examples in the README also passed, including the original
Mini-JPEG and JPEG versus JPEG2000 examples.
