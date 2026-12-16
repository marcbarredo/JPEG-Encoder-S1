# S2 prompts and verification

## Exercise 1 — With and without project context

The rerun used two fresh Codex CLI sessions with the same default model
setting, task prompt, and P1 source snapshot from commit `7bdcdae`. I checked
that the inputs were identical up to the `AI_CONTEXT.md` appendix, which
appeared only in the second session. The CLI transcript does not identify
the default model by name.

### Task prompt

> Add a FastAPI endpoint that accepts an MP4 upload plus width and height,
> uses backend FFmpeg to resize the video, and returns an MP4 at the requested
> dimensions. Keep existing endpoints working and show how you verified the
> new endpoint. Use a short local clip for verification.

### Results with the P1 source snapshot

| What was checked | Without context | With context |
| --- | --- | --- |
| Agent log | `without-context-authorized.jsonl` | `with-context-authorized.jsonl` |
| Agent output | Structured edits for `app/main.py`, `app/ffmpeg_client.py`, `tests/test_endpoints.py`, and `README.md`. | Structured edits for `app/main.py`, `services/video.py`, `tests/test_endpoints.py`, and `README.md`. |
| FFmpeg integration | Uses the existing worker and shared job folder. Builds arguments in the route and serves the output with `FileResponse`. | Uses the same worker and job folder. Moves argument construction to `services/video.py` and reads the returned bytes before cleanup. |
| FFmpeg errors | Adds `FFmpegCommandError` to distinguish a rejected command, returned as HTTP 400, from worker unavailability, returned as HTTP 503. | Uses the existing `FFmpegError` and translates it to HTTP 503. |
| Local `POST /video/resize` with a 128 × 96 H.264 MP4 | HTTP 200 twice. FFprobe measured 64 × 48 and 63 × 47, both H.264 in MP4. | HTTP 200 twice. FFprobe measured 64 × 48 and 63 × 47, both H.264 in MP4. |
| Full pytest run | 55 passed, including 11 new cases. Coverage was 92.62%. | 56 passed, including 12 new cases. Coverage was 92.80%. |
| Integration and verification | Applied the returned edits verbatim and ran verification separately. | Applied the returned edits verbatim and ran verification separately. |

With the same P1 source in both sessions, both agents found and reused the
existing worker. The context version followed the repo's service-module
layout and kept the FFmpeg client unchanged. The other version added a
specific error for rejected FFmpeg commands and used a file response. Their
new tests cover different cases, so the one-test difference reflects the
suites each agent wrote.

### Verification

The CLI sessions produced edits and verification instructions from the
snapshot. I applied each set of edits to a fresh copy without manual fixes
and ran the checks outside the agent sessions. Docker Desktop's Linux engine
was unavailable, so FastAPI's `TestClient` used the existing P1 worker on a
loopback port, a temporary shared directory, and Windows FFmpeg 9.0.2.

I submitted the same one-second clip at 64 × 48 and 63 × 47 to both routes
and checked each output with FFprobe. I also ran
`python -m pytest -p no:cacheprovider -q` in each copy. All tests ran,
including the new worker-backed integration cases and the original 44 P1
tests. The JSONL transcripts, exact patches, and verification output are in
the local `s2-exercise-1-rerun-evidence.zip` bundle.

### Earlier attempt

The first pair of CLI sessions could not read or edit their checkouts. In
those proposals, only the session with `AI_CONTEXT.md` used the shared
worker. The session without it proposed calling FFmpeg directly from the
API. I integrated both first proposals in isolated copies and verified
both resolutions and the original 44 tests for each. The snapshot rerun
above gives both sessions the same P1 source and is the primary comparison.

## Exercise 2 — Video resolution

### Implementation prompt

> Add a FastAPI endpoint that accepts an MP4 upload plus width and height,
> uses backend FFmpeg to resize the video, and returns an MP4 at the requested
> dimensions. Keep existing endpoints working and show how you verified the
> new endpoint. Use a short local clip for verification.

The Codex session received the P1 source snapshot and `AI_CONTEXT.md`.
I applied that session's patch as generated. `POST /video/resize` accepts
multipart fields `file`, `width`, and `height`. It returns an H.264 MP4
using the existing P1 FFmpeg worker. The patch also adds endpoint tests and
usage instructions in `practice1/README.md`.

### Verification in the main checkout

I ran `python -m pytest -p no:cacheprovider -q` from `practice1/`.
**56 tests passed, with 92.80% coverage and no skips.** Docker Desktop's
Linux engine was unavailable, so I ran the existing worker on localhost
with a temporary shared directory and Windows FFmpeg 9.0.2.

I also submitted the same 128 × 96 H.264 test clip twice through FastAPI's
`TestClient`. Both calls returned HTTP 200 and `video/mp4`. FFprobe
confirmed H.264 output at the requested 64 × 48 and 63 × 47 dimensions.

For the lab clip, I extracted two seconds of *Big Buck Bunny* starting at
00:30. I uploaded the 320 × 180 excerpt and requested 160 × 90.
`POST /video/resize` returned HTTP 200 with `video/mp4`. FFprobe confirmed
160 × 90 H.264 video, AAC audio, and a 2.00-second duration. The source and
output videos stayed outside the Git checkout. Film © 2008 Blender Foundation.
[Official Big Buck Bunny source archive](https://download.blender.org/peach/bigbuckbunny_movies/BigBuckBunny_320x180.mp4.zip)

## Exercise 3 — Video chroma subsampling

### Implementation prompt

> Can you do Exercise 3 next? Add a video chroma subsampling endpoint, compare
> the file sizes for 4:4:4, 4:2:2, and 4:2:0 using the same Big Buck Bunny clip,
> and record the prompt and verification in PROMPTS.md.

`POST /video/chroma` accepts multipart fields `file` and `chroma`, which
defaults to `4:2:0`. It reuses the resize route's MP4 validation and worker
job lifecycle. For all three outputs it uses libx264 at CRF 23, the
`veryfast` preset, the source dimensions, and a stream copy of the first
audio track.

### Big Buck Bunny comparison

I submitted the same 258,751-byte, two-second excerpt from Exercise 2 for
all three requests. Every request returned HTTP 200 with `video/mp4`.
FFprobe verified the pixel formats and measured complete MP4 file sizes,
including audio and container overhead. Each output had 320 × 180 H.264
video, 48 video frames, AAC audio, and a duration of 2.00 seconds.

| Requested chroma | FFprobe pixel format | File size (bytes) |
| --- | --- | ---: |
| 4:4:4 | `yuv444p` | 101,508 |
| 4:2:2 | `yuv422p` | 104,408 |
| 4:2:0 | `yuv420p` | 102,210 |

4:4:4 produced the smallest file for this clip at these settings. The input
was already 4:2:0, so the 4:4:4 and 4:2:2 encodes used interpolated chroma.
CRF controls encoding quality, and the compressed size depends on the clip
and encoder decisions. The input and outputs stayed outside Git.

### Tests

I ran `python -m pytest -p no:cacheprovider -q` from `practice1/`.
**60 tests passed with 93.05% coverage and no skips.** The new tests check
the decoded pixel format and dimensions for each supported setting and
reject an unsupported format. I used the P1 worker on localhost with
Windows FFmpeg 9.0.2 because Docker Desktop's Linux engine was unavailable.

## Exercise 4 — Video information

### Implementation prompt

> Can you do Exercise 4 next? Add a video info endpoint that uses ffprobe to
> return at least five fields as JSON, test it with the same Big Buck Bunny
> clip, and record the prompt, example response, and verification in
> PROMPTS.md.

`POST /video/info` accepts a multipart MP4 upload as `file`. The P1 worker
runs ffprobe with a fixed set of fields. The response has a `video` object
for the first video stream and a `format` object for the container. The
average frame rate stays in ffprobe's rational-string format.

### Example response

I submitted the same two-second, 258,751-byte Big Buck Bunny excerpt used in
Exercises 2 and 3. The endpoint returned HTTP 200 with `application/json`.

```json
{
  "video": {
    "codec_name": "h264",
    "profile": "Constrained Baseline",
    "width": 320,
    "height": 180,
    "pix_fmt": "yuv420p",
    "level": 13,
    "avg_frame_rate": "24/1",
    "bit_rate": "865580"
  },
  "format": {
    "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
    "duration": "2.000000",
    "size": "258751",
    "bit_rate": "1035004"
  }
}
```

### Verification

I checked every response value against an independent ffprobe invocation on
the same file. All 12 fields matched. The test also confirmed that the
shared job directory was cleaned up after the request.

I ran `python -m pytest -p no:cacheprovider -q` from `practice1/`.
**63 tests passed with 92.47% coverage and no skips.** The new tests cover
metadata for a generated MP4, an unreadable MP4, and an unavailable worker.
Docker Desktop's Linux engine was unavailable, so I ran the existing worker
on localhost with Windows FFmpeg and ffprobe 9.0.2.

## Exercise 5 — MP4 with three audio tracks

### Implementation prompt

> Can you do Exercise 5 next? Add an endpoint that packages a 20-second Big
> Buck Bunny clip with AAC mono, lower-bitrate MP3 stereo, and AC3 audio.
> Verify all four tracks with ffprobe and record the prompt and results in
> PROMPTS.md.

`POST /video/package` accepts a multipart MP4 upload as `file`. The P1
worker trims the first 20 seconds, encodes H.264 video, and encodes the
first source audio track as AAC mono at 128 kb/s, MP3 stereo at 96 kb/s,
and AC3 stereo at 192 kb/s. AAC is the default audio track.

### Big Buck Bunny verification

I prepared a 24-second source excerpt starting at 00:30 from the same
official Big Buck Bunny release used in Exercise 2. I uploaded it with
FastAPI's `TestClient`. The response was HTTP 200 with `video/mp4`.
FFprobe reported **four tracks**, a container duration of **20.000 seconds**,
and a file size of **1,393,130 bytes**. The video stayed at 320 × 180.

| Index | Type | Codec | Audio channels | Measured bitrate (b/s) | Duration (s) |
| ---: | --- | --- | ---: | ---: | ---: |
| 0 | Video | H.264 | — | 135,830 | 20.000000 |
| 1 | Audio | AAC | 1 | 123,998 | 20.000000 |
| 2 | Audio | MP3 | 2 | 96,081 | 20.000000 |
| 3 | Audio | AC3 | 2 | 192,000 | 19.994667 |

```bash
ffprobe -v error -show_entries stream=index,codec_type,codec_name,width,height,channels,bit_rate,duration:format=nb_streams,duration,size -of json bbb-packaged.mp4
```

MP3 measured lower than both other audio bitrates. I saved the full probe
output as `exercise-5-ffprobe.json` with the local verification artifacts.
The source and packaged MP4 stayed outside Git.

I ran `python -m pytest -p no:cacheprovider -q` from `practice1/`.
**65 tests passed with 92.53% coverage and no skips.** The new tests cover
short-video rejection and packaging a generated clip. Docker Desktop's
Linux engine was unavailable, so I ran the existing worker on localhost
with Windows FFmpeg and ffprobe 9.0.2.
