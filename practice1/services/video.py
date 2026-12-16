"""Video processing through the shared FFmpeg worker."""

VIDEO_CHROMA_FORMATS = {
    "4:4:4": "yuv444p",
    "4:2:2": "yuv422p",
    "4:2:0": "yuv420p",
}
PACKAGE_DURATION_SECONDS = 20


def resize_video_mp4(job, width, height, runner):
    """Encode the first video stream and optional audio as an MP4."""
    # 4:2:0 needs even dimensions. Use 4:4:4 for exact odd-sized output.
    pixel_format = "yuv444p" if width % 2 or height % 2 else "yuv420p"
    _encode_video_mp4(
        job, pixel_format, runner,
        filters=("-vf", f"scale={width}:{height},setsar=1"),
    )


def change_video_chroma_mp4(job, pixel_format, runner):
    """Re-encode video at its source dimensions and copy the first audio track."""
    _encode_video_mp4(job, pixel_format, runner, audio_codec="copy")


def package_video_mp4(job, runner):
    """Package one video stream and three encodes of its first audio stream."""
    runner([
        "-loglevel", "error", "-abort_on", "empty_output_stream",
        "-f", "mov", "-i", f"{job}/in.mp4",
        "-t", str(PACKAGE_DURATION_SECONDS),
        "-map", "0:V:0", "-map", "0:a:0", "-map", "0:a:0", "-map", "0:a:0",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-filter:a", "apad",
        "-c:a:0", "aac", "-ac:a:0", "1", "-b:a:0", "128k",
        "-c:a:1", "libmp3lame", "-ac:a:1", "2", "-b:a:1", "96k",
        "-c:a:2", "ac3", "-ac:a:2", "2", "-b:a:2", "192k",
        "-disposition:a:0", "default",
        "-disposition:a:1", "0", "-disposition:a:2", "0",
        "-movflags", "+faststart",
        f"{job}/out.mp4",
    ])


def _encode_video_mp4(job, pixel_format, runner, *, filters=(), audio_codec="aac"):
    runner([
        "-loglevel", "error",
        "-abort_on", "empty_output_stream",
        "-f", "mov", "-i", f"{job}/in.mp4",
        "-map", "0:V:0", "-map", "0:a:0?",
        *filters,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", pixel_format,
        "-c:a", audio_codec,
        "-movflags", "+faststart",
        f"{job}/out.mp4",
    ])
