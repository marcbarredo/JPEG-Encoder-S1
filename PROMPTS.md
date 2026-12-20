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

## Exercise 6 — MP4 track counter

### Implementation prompt

> Can you do Exercise 6 next? Add an endpoint that uses ffprobe to count the
> tracks in an MP4 and return each track’s type and codec. Test it with the
> Exercise 5 clip and record the prompt and results in PROMPTS.md.

`POST /video/tracks` accepts a multipart MP4 upload as `file`. The P1
worker runs ffprobe across all streams. The API counts the returned streams
and reports the index, type, and codec of each.

### Exercise 5 clip verification

I submitted the packaged 20-second Big Buck Bunny MP4 from Exercise 5.
The endpoint returned HTTP 200 with `application/json` and reported
one H.264 video track and three audio tracks.

```json
{
  "track_count": 4,
  "tracks": [
    {"index": 0, "codec_type": "video", "codec_name": "h264"},
    {"index": 1, "codec_type": "audio", "codec_name": "aac"},
    {"index": 2, "codec_type": "audio", "codec_name": "mp3"},
    {"index": 3, "codec_type": "audio", "codec_name": "ac3"}
  ]
}
```

I compared the count and all three fields for each track against a direct
ffprobe run on the same MP4. Every value matched.

```bash
ffprobe -v error -show_entries stream=index,codec_type,codec_name -of json bbb-packaged.mp4
```

I ran `python -m pytest -p no:cacheprovider -q` from `practice1/`.
**66 tests passed with 92.64% coverage and no skips.** The suite checks all
four tracks on an MP4 generated by the packaging endpoint and verifies
that the track endpoint rejects an unreadable MP4. Docker Desktop's Linux
engine was unavailable, so I ran the existing worker on localhost with
Windows FFmpeg and ffprobe 9.0.2.

## Exercise 7 — Macroblocks and motion vectors

### Implementation prompt

> Can you do Exercise 7 next? Add an endpoint that shows macroblocks and
> motion vectors on the Big Buck Bunny clip, verify the output, and record
> the prompt, first FFmpeg command, and any fixes in PROMPTS.md.

### First FFmpeg command

I ran this command on the 20-second Big Buck Bunny MP4 from Exercise 5.

```bash
ffmpeg -hide_banner -loglevel error -nostdin -flags2 +export_mvs -i exercise-5-bbb-packaged.mp4 -map 0:V:0 -vf "codecview=block=1:mv=pf+bf+bb" -an -c:v libx264 -preset veryfast -crf 23 -y exercise-7-first-attempt.mp4
```

The command produced a 480-frame MP4 with motion vectors. The
`+export_mvs` flag exported the vector data only, so `block=1` had no
block data to draw. With one decoder and filter thread, the first filter
configuration matched the vectors-only control on all 480 frame hashes.

### Fix

I replaced `-flags2 +export_mvs` with
`-export_side_data +mvs+venc_params` before the input. The H.264 decoder
then supplies both motion vectors and encoding parameters to `codecview`.
The endpoint also copies the input audio tracks.
[FFmpeg decoder options](https://ffmpeg.org/ffmpeg-codecs.html#Codec-Options) · [FFmpeg codecview filter](https://ffmpeg.org/ffmpeg-filters.html#codecview)

`POST /video/motion-vectors` accepts a multipart H.264 MP4 upload as
`file`. This is the worker command with illustrative job paths.

```bash
ffmpeg -hide_banner -nostdin -y -loglevel error -abort_on empty_output_stream -export_side_data +mvs+venc_params -f mov -i job/in.mp4 -map 0:V:0 -map '0:a?' -vf "codecview=block=1:mv=pf+bf+bb" -c:v libx264 -preset veryfast -crf 23 -c:a copy -movflags +faststart job/out.mp4
```

### Verification

The corrected filter differed from the vectors-only control on all 480
frames and from the blocks-only control on 477 frames. I inspected the
side-by-side image at 19.250 seconds and saw the block outlines and motion
arrows in the endpoint output.

The endpoint returned HTTP 200 with `video/mp4`. FFprobe confirmed
320 × 180 H.264 video at 24 fps with 480 frames and a 20.000-second
duration. All three copied audio streams matched the source stream hashes.
The output MP4, frame comparison, and FFprobe JSON are saved with the
local verification artifacts.

I ran `python -m pytest -p no:cacheprovider -q` from `practice1/`.
**67 tests passed with 92.60% coverage and no skips.** The added test
decodes the endpoint output and checks the macroblock lines on a black
source frame. Docker Desktop's Linux engine was unavailable, so I ran the
existing worker on localhost with Windows FFmpeg and ffprobe 9.0.2.

## Exercise 8 — YUV histogram overlay

### Implementation prompt

> Can you do Exercise 8 next? Add an endpoint that overlays a YUV histogram
> on the Big Buck Bunny clip, verify the output, and record the prompt,
> results, and a screenshot in PROMPTS.md.

`POST /video/histogram` accepts a multipart MP4 upload as `file`. The P1
worker splits the input video, computes the Y, U, and V histograms for
each frame, and overlays their logarithmic plots side by side in the
upper-right corner. It copies all audio tracks.
[FFmpeg histogram filter](https://ffmpeg.org/ffmpeg-filters.html#histogram)

### Verification

I submitted the packaged 20-second Big Buck Bunny clip from Exercise 5.
The endpoint returned HTTP 200 with `video/mp4`. FFprobe confirmed
320 × 180 H.264 video at 24 fps and 480 frames over 20.000 seconds. All
three audio stream hashes matched the input.

I decoded the output at 1.000 and 19.250 seconds and compared the
plot regions. The Y, U, and V regions changed by 706, 1,071, and 653
pixels respectively, confirming that the overlay updates with the clip.
The screenshot below is a frame from the endpoint output at 19.250 seconds.
The panels are Y (white), U (purple), and V (pink), from left to right.
Film © 2008 Blender Foundation.

![Big Buck Bunny at 19.250 seconds with the Y, U, and V histogram overlay](practice1/screenshots/s2-ex8-yuv-histogram.png)

I ran `python -m pytest -p no:cacheprovider -q` from `practice1/`.
**68 tests passed with 92.71% coverage and no skips.** The added test
decodes the result, checks the source dimensions, and detects the
histogram panel on a black input clip. Docker Desktop's Linux engine was
unavailable, so I ran the worker locally with Windows FFmpeg and ffprobe 9.0.2.

## Exercise 9 — GOP explorer

### Implementation prompt

> Can you do Exercise 9 next? Add a GOP explorer endpoint that returns I/P/B
> frame types and sizes, test it on Big Buck Bunny with different -g and -bf
> values, and record the prompt and results in PROMPTS.md. I’ll write the
> interpretation.

`POST /video/gop` accepts a multipart MP4 upload as `file`. The P1 worker
uses ffprobe on the first video stream. The JSON contains `frame_count`
and a frame list in ffprobe's decoded order. Each frame has a zero-based
`index`, `frame_type`, and `size_bytes` from ffprobe's `pkt_size`.

### Big Buck Bunny measurements

I encoded the video from the 20-second Exercise 5 clip four times. Each
encode used libx264 at CRF 23, the `veryfast` preset, one encoder thread,
scene-cut insertion disabled, and adaptive B-frame placement disabled.
Audio was omitted from all four comparison files. I varied only `-g`
and `-bf`.

```bash
ffmpeg -i bbb-packaged.mp4 -map 0:V:0 -an -c:v libx264 -preset veryfast -crf 23 -threads 1 -sc_threshold 0 -x264-params b-adapt=0 -g G -bf BF bbb-gop.mp4
```

| `-g` | `-bf` | I frames | P frames | B frames | Frame packet bytes | MP4 bytes | First 12 frames |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 24 | 0 | 20 | 460 | 0 | 564,300 | 567,302 | `IPPPPPPPPPPP` |
| 24 | 3 | 20 | 120 | 340 | 418,742 | 425,442 | `IBBBPBBBPBBB` |
| 96 | 0 | 5 | 475 | 0 | 437,615 | 440,557 | `IPPPPPPPPPPP` |
| 96 | 3 | 5 | 120 | 355 | 282,252 | 289,012 | `IBBBPBBBPBBB` |

### Our interpretation (written by us, without AI)

The clip has 480 frames, so with `-g 24` there are 20 I-frames, while with `-g 96` there are only 5. Increasing `-g` reduces the file size because there are fewer I-frames, which take up more space. Enabling B-frames also makes the video smaller because they take up less space than P-frames. The smallest file is with `-g 96 -bf 3`, while the biggest is with `-g 24 -bf 0`, a difference of 49%. However, using a large `-g` makes it harder to jump to a specific point in the video and errors can affect more frames.

### Verification

Each upload returned HTTP 200 with `application/json` and 480 frames.
I compared every frame type and packet size with a direct ffprobe run on
the corresponding MP4. All 1,920 frame records matched.

```bash
ffprobe -v error -select_streams V:0 -show_frames -show_entries frame=pict_type,pkt_size -of json bbb-gop.mp4
```

The full frame sequences and measurement summary are in the local
`exercise-9-gop-results.zip` bundle. The comparison videos stayed outside
Git.

I ran `python -m pytest -p no:cacheprovider -q` from `practice1/`.
**71 tests passed with 92.87% coverage and no skips.** The new tests cover
the complete frame sequence for an MP4 with audio, plus unreadable and
audio-only inputs. Docker Desktop's Linux engine was unavailable, so I ran
the worker locally with Windows FFmpeg and ffprobe 9.0.2.

## Exercise 10 — Resize prompt comparison

### Shared prompt

> Add POST /video/resize to the P1 FastAPI app. It must accept a multipart
> MP4 file plus positive integer width and height, use the backend FFmpeg
> worker to resize the video, and return an MP4 at the requested dimensions,
> including odd dimensions. Keep existing endpoints working and show how
> you would verify the endpoint using a short local clip.

I ran two fresh Codex CLI agents, one powered by GPT-6.3 Astra and one by
GPT-6.2 Sol. Both received the exact prompt, the same P1 source snapshot
from commit `7bdcdae`, and the same `AI_CONTEXT.md`. Each returned a patch.
I applied each original patch to its own baseline copy before testing.

### Results

| Measure | Codex with GPT-6.3 Astra | Codex with GPT-6.2 Sol |
| --- | --- | --- |
| Valid clips on the first attempt | 3/3 resized to the requested dimensions | 3/3 resized to the requested dimensions |
| Shared checks on the first attempt | 7/7 passed | 6/7 passed |
| Implementation lines added | 57 | 48 initially, 51 after the fix |
| Test lines added by the agent | 110 | 0 |
| Pytest results | 63 passed, including 19 new cases | 44 passed before and after the fix |
| Fix and time spent | No fix needed, 0 seconds | Added an MP4 header check, 14.4 seconds |
| Shared checks after fixes | 7/7 passed | 7/7 passed |

Line counts use added diff lines, including comments and blank lines.
Implementation counts exclude tests and README changes. Fix time covers the
interval from confirming the failing check to applying the edit, excluding
the automated retest.

### Verification

For both proposals I submitted the same synthetic clip at 64 × 48 and
63 × 47, and the same Big Buck Bunny excerpt at 160 × 90. All six responses
were H.264 MP4s at the requested dimensions, verified with ffprobe. The
worker log confirmed an FFmpeg request for each resize. I also checked
zero width, zero height, missing height, and a non-MP4 upload. All ran
against the P1 worker on localhost with Windows FFmpeg and ffprobe 9.0.2
because Docker Desktop's Linux engine was unavailable.

Sol's first version sent the non-MP4 upload to FFmpeg and returned HTTP
503. The header check changed that case to HTTP 400. I reran all seven
shared checks and the P1 pytest suite after applying the fix.

For this task I preferred Astra's original submission because it passed
all shared checks on the first run and added regression tests for the
resize route. The two agent transcripts, original patches, Sol fix, and
test logs are in the local `exercise-10-resize-comparison.zip` bundle.
