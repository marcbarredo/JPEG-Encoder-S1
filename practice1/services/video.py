"""Video processing through the shared FFmpeg worker."""

from math import ceil, sqrt

VIDEO_CHROMA_FORMATS = {
    "4:4:4": "yuv444p",
    "4:2:2": "yuv422p",
    "4:2:0": "yuv420p",
}
PACKAGE_DURATION_SECONDS = 20


def thumbnail_args(job, duration, count):
    """Sample the video in time order and fit each frame in a 160x90 cell."""
    columns = ceil(sqrt(count))
    rows = ceil(count / columns)
    # Reset timestamps for clips starting away from zero. If the last
    # timestamp rounds down, repeat the last frame to fill the final cell.
    filters = (
        f"setpts=PTS-STARTPTS,fps={count}/{duration}:eof_action=pass,"
        "scale=160:90:force_original_aspect_ratio=decrease:reset_sar=1,"
        "pad=160:90:(ow-iw)/2:(oh-ih)/2,"
        f"tpad=stop_mode=clone:stop={count},"
        f"tile={columns}x{rows}:nb_frames={count}"
    )
    return [
        "-loglevel", "error", "-protocol_whitelist", "file",
        "-i", f"{job}/in.mp4", "-map", "0:V:0", "-vf", filters,
        "-frames:v", "1", "-update", "1", f"{job}/sheet.png",
    ]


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


def visualize_motion_vectors_mp4(job, runner):
    """Render the H.264 decoder's block boundaries and motion vectors."""
    runner([
        "-loglevel", "error", "-abort_on", "empty_output_stream",
        "-export_side_data", "+mvs+venc_params",
        "-f", "mov", "-i", f"{job}/in.mp4",
        "-map", "0:V:0", "-map", "0:a?",
        "-vf", "codecview=block=1:mv=pf+bf+bb",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "copy", "-movflags", "+faststart",
        f"{job}/out.mp4",
    ])


def overlay_yuv_histogram_mp4(job, runner):
    """Draw the current frame's Y, U, and V histograms over its upper right."""
    graph = (
        "[0:V:0]split=3[base][samples][ref];"
        "[samples]format=pix_fmts=yuv420p|yuv422p|yuv444p,"
        "histogram=level_height=240:scale_height=12:display_mode=parade:"
        "levels_mode=logarithmic:components=7:colors_mode=coloronblack:"
        "fgopacity=1:bgopacity=1[hist];"
        "[hist][ref]scale=w='max(2,trunc(min(rw*0.60,rh*2)/2)*2)':"
        "h=-2:flags=area[panel];"
        "[base][panel]overlay=x='max(0,W-w-4)':y=4:shortest=1:format=auto[out]"
    )
    runner([
        "-loglevel", "error", "-abort_on", "empty_output_stream",
        "-f", "mov", "-i", f"{job}/in.mp4",
        "-filter_complex", graph, "-map", "[out]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "copy", "-movflags", "+faststart",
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
