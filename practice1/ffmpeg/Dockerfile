# FFmpeg worker (P1 exercise 2, extended in P2)
#
# P2 exercise 3 needs VMAF (FFmpeg's libvmaf filter). Debian's FFmpeg is
# not built with libvmaf, so we use a static FFmpeg build from BtbN
# (https://github.com/BtbN/FFmpeg-Builds), which includes libvmaf,
# libx264, libx265, libvpx (VP8/VP9), libsvtav1 and libaom.
#
# Multi-stage: the first stage only downloads and checks the build;
# curl and xz never reach the final image.

FROM debian:trixie-slim AS download

ARG FFMPEG_BUILD=ffmpeg-master-latest-linux64-gpl
ARG FFMPEG_RELEASE=https://github.com/BtbN/FFmpeg-Builds/releases/download/latest

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl xz-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /tmp
# Download the build AND its published checksum, and refuse to continue if
# they don't match (a corrupted or tampered download fails the build)
RUN curl -fsSLO "${FFMPEG_RELEASE}/${FFMPEG_BUILD}.tar.xz" \
    && curl -fsSLO "${FFMPEG_RELEASE}/checksums.sha256" \
    && grep " ${FFMPEG_BUILD}.tar.xz$" checksums.sha256 | sha256sum -c - \
    && mkdir /ffmpeg \
    && tar -xJf "${FFMPEG_BUILD}.tar.xz" -C /ffmpeg --strip-components=1


FROM debian:trixie-slim

ENV PYTHONDONTWRITEBYTECODE=1

# python3 is only for the tiny HTTP server (P1 exercise 5).
# python3-minimal is not enough: it has no http.server module.
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/* \
    && find /usr/lib -type f -path '*/__pycache__/*.pyc' -delete

COPY --from=download /ffmpeg/bin/ffmpeg /ffmpeg/bin/ffprobe /usr/local/bin/

# Don't run FFmpeg as root. Same UID (1000) as the API user, so both
# containers can read and write the files of the shared volume
RUN useradd --create-home --uid 1000 ffmpeguser \
    && mkdir /data && chown ffmpeguser /data

COPY ffmpeg_server.py /app/ffmpeg_server.py

USER ffmpeguser

# Folder with the media to process (shared volume)
WORKDIR /data

# The container behaves like the ffmpeg command:
#   docker run --rm p1-ffmpeg -version
# In docker-compose the entrypoint is changed to the HTTP server
ENTRYPOINT ["ffmpeg"]
CMD ["-version"]
