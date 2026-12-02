# EXERCISE 2: a container whose only job is running FFmpeg
# Debian 13 (trixie) ships FFmpeg 7.1, already built with libx264, libx265,
# libaom, libsvtav1 and libopenjpeg (the libraries from S1, exercise 1)
FROM debian:trixie-slim

# --no-install-recommends + deleting the apt lists keeps the image smaller
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Don't run FFmpeg as root
RUN useradd --create-home ffmpeguser
USER ffmpeguser

# Folder where the images to process will be (shared volume in exercise 5)
WORKDIR /data

# The container behaves like the ffmpeg command:
#   docker run --rm p1-ffmpeg -version
ENTRYPOINT ["ffmpeg"]
CMD ["-version"]
