# Exercise 9 – Docker infrastructure review

The review covers the API Dockerfile, the FFmpeg Dockerfile and Docker Compose.
The [actual prompt](PROMPTS.md#prompt-10--exercise-9-docker-infrastructure-review)
is recorded in `PROMPTS.md`.

## Review decisions

| Suggestion | Decision | Reason |
|---|---|---|
| Remove SciPy from the P1 image | Accepted | P1 code and tests have no SciPy imports. The S1 dependency list at the repository root still supports the original seminar code. |
| Skip cached Python bytecode in both images | Accepted | `pip --no-compile` skips the API dependency bytecode. The FFmpeg Dockerfile deletes Python bytecode in the apt install layer and disables writing it at runtime. Python loads the source in both containers. Startup times were outside the measurement. |
| Keep dependencies in a reusable build layer | Retained | The API installs requirements before copying the source. FFmpeg installs its Debian packages and removes the apt indexes in a single layer. Both patterns were already in place. |
| Drop Linux capabilities and disable privilege escalation | Accepted | Both services already run as UID 1000 and use unprivileged ports. Compose now drops all capabilities and sets `no-new-privileges` on both services. The containers retain access to the shared volume. |
| Add an API health check and an init process for FFmpeg | Accepted | The API health check makes `docker compose up --wait` probe `/health`. The FFmpeg init process forwards signals and reaps child processes. |
| Replace the Debian FFmpeg package with a custom build | Rejected | The Debian package retains the existing codec selection and package update path. |
| Use `python3-minimal` in the FFmpeg image | Rejected | The Python server needs `http.server`, which was missing when the project tried `python3-minimal`. |
| Move the test dependencies to a separate image | Rejected | The exercise requires the test suite to run with `docker compose run api pytest`. Keeping them in the API image preserves that command. |
| Add secret mounts | Rejected | The Dockerfiles and Compose file contain no credentials. `FFMPEG_URL`, `DATA_DIR` and `PORT` are ordinary service settings. |

## Image sizes

The baseline was built from commit `5ac5751`. Both measurements use the same
Docker Desktop engine, `linux/amd64`, and the same base image digests. The
baseline used `docker compose build`. The updated images were rebuilt with
`docker compose up --build -d --wait`.

Run these commands from `practice1/` after each build to reproduce the
measurements. The comparison uses the `.Size` field in bytes. `docker images`
also displays rounded disk usage and content size on the engine used here.

```bash
docker images --filter "reference=practice1-*"
docker image inspect --format '{{.Os}}/{{.Architecture}} {{.Id}} {{.Size}}' practice1-api:latest practice1-ffmpeg:latest
```

| Image | Baseline ID | Updated ID | Before (bytes) | After (bytes) | Reduction |
|---|---|---|---:|---:|---:|
| `practice1-api:latest` | `ff66eb11eda8` | `8c7b67ee2e75` | 796,081,041 | 564,578,712 | 231,502,329 bytes (29.08%) |
| `practice1-ffmpeg:latest` | `988dc2036256` | `e84e89c612cf` | 793,988,757 | 776,937,659 | 17,051,098 bytes (2.15%) |

| Image | Disk usage from `docker images` | Content size from `docker images` |
|---|---:|---:|
| API | 796 MB → 565 MB | 197 MB → 142 MB |
| FFmpeg | 794 MB → 777 MB | 212 MB → 207 MB |

The reductions compare the complete before and after builds. The individual
contribution of each change was outside the measurement.

## Verification

```bash
docker compose up --build -d --wait
docker compose run --rm --build api pytest
docker run --rm practice1-ffmpeg:latest -version
```

- Compose reported both containers healthy. Docker confirmed the non-root
  users, dropped capabilities, `no-new-privileges` on both services and
  the init process on FFmpeg.
- The Compose suite passed all **36 tests**, including the three integration
  tests, with **92.77% coverage** against the 70% minimum.
- All 11 README curl examples passed. The returned PNG was 320 × 180, the
  JPEG used 4:2:2 sampling, and both codecs met the 15,000-byte target
  in the `/battle` example.
- Standalone FFmpeg reported version `7.1.6-0+deb13u1`. Its build configuration
  includes libx264, libx265, libaom, libsvtav1 and libopenjpeg.
