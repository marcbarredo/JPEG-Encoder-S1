# EXERCISE 2: a container whose only job is running FFmpeg
# Debian 13 (trixie) ships FFmpeg 7.1, already built with libx264, libx265,
# libaom, libsvtav1 and libopenjpeg (the libraries from S1, exercise 1)
FROM debian:trixie-slim

ENV PYTHONDONTWRITEBYTECODE=1

# --no-install-recommends + deleting the apt lists keeps the image smaller
# python3 is only for the tiny HTTP server of exercise 5 (python3-minimal
# is not enough: it has no http.server module)
# Remove Python bytecode generated during installation in the same layer.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg python3 \
    && rm -rf /var/lib/apt/lists/* \
    && find /usr/lib -type f -path '*/__pycache__/*.pyc' -delete

# Don't run FFmpeg as root. Same UID (1000) as the API user, so both
# containers can read and write the files of the shared volume
RUN useradd --create-home --uid 1000 ffmpeguser \
    && mkdir /data && chown ffmpeguser /data

COPY ffmpeg_server.py /app/ffmpeg_server.py

USER ffmpeguser

# Folder with the images to process (shared volume in exercise 5)
WORKDIR /data

# The container behaves like the ffmpeg command:
#   docker run --rm p1-ffmpeg -version
# In docker-compose the entrypoint is changed to the HTTP server (exercise 5)
ENTRYPOINT ["ffmpeg"]
CMD ["-version"]
