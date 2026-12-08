# JPEG vs JPEG2000 comparison helpers (S1 exercise 9, P1 exercise 6)

import os
import re
import subprocess


def run_ffmpeg(arguments):
    """
    Execute FFmpeg locally and return its diagnostic output.

    This is the S1 version. Inside docker-compose the API passes
    app.ffmpeg_client.run_ffmpeg instead, which runs the same command in
    the FFmpeg container. Every function below accepts a `runner` so it
    works with both.
    """

    command = [
        "ffmpeg",
        "-hide_banner",
        "-y"
    ] + arguments

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=True
    )

    return result.stderr


def get_metric(image_path, metric, original_path, runner=run_ffmpeg):
    """
    Calculate PSNR or SSIM using FFmpeg.
    """

    if metric not in ("psnr", "ssim"):
        raise ValueError("Metric must be psnr or ssim")

    output = runner([
        "-i", str(image_path),
        "-i", str(original_path),
        "-lavfi", metric,
        "-f", "null", "-"
    ])

    # FFmpeg uses different labels for PSNR and SSIM
    label = "average:" if metric == "psnr" else "All:"

    # PSNR is 'inf' when both images are identical
    values = re.findall(
        re.escape(label) + r"(inf|[0-9.]+)",
        output
    )

    if not values:
        raise ValueError(f"Could not find {metric} in FFmpeg output")

    return float(values[-1])


def save_zoom(image_path, output_path, runner=run_ffmpeg):
    """
    Save an enlarged region to compare artifacts.
    """

    runner([
        "-i", str(image_path),
        "-vf",
        "crop=96:54:372:190,scale=768:432:flags=neighbor",
        "-frames:v", "1",
        "-update", "1",
        str(output_path)
    ])


# P1 EXERCISE 6: the battle as a service

# For both encoders a BIGGER -q:v means MORE compression (smaller file).
# The ranges were found by testing: MJPEG accepts 2-31, and the FFmpeg
# JPEG2000 encoder keeps getting smaller up to a few thousand.
#
# Both use 4:2:0 chroma (like a normal JPEG). Without -pix_fmt, an RGB
# input gives a 4:4:4 JPEG, which spends many bytes on color and makes
# the battle unfair.
CODECS = {
    "jpeg": {"ext": "jpg",
             "args": ["-pix_fmt", "yuvj420p", "-c:v", "mjpeg"],
             "q_range": (2, 31)},
    "jpeg2000": {"ext": "jp2",
                 "args": ["-pix_fmt", "yuv420p", "-c:v", "jpeg2000"],
                 "q_range": (1, 3000)},
}


def compress_to_size(codec, job, job_path, target_size, runner=run_ffmpeg):
    """
    Find the best quality (smallest -q:v) whose file is <= target_size.

    Binary search instead of trying every value (as in S1): JPEG2000 has
    3000 possible values, and a binary search needs only ~12 encodes.

    job: folder relative to FFmpeg's working dir (for the runner)
    job_path: the same folder as seen by us (to read the file size)
    Returns (q, size_in_bytes, fits_target).
    """
    settings = CODECS[codec]
    name = f"{codec}.{settings['ext']}"

    def encode(q):
        runner(["-i", f"{job}/in.png"] + settings["args"]
               + ["-q:v", str(q), f"{job}/{name}"])
        return os.path.getsize(os.path.join(job_path, name))

    low, high = settings["q_range"]

    # Even the strongest compression is too big: return it anyway
    size = encode(high)
    if size > target_size:
        return high, size, False

    # Invariant: `high` always gives a file <= target_size
    while low < high:
        middle = (low + high) // 2
        if encode(middle) <= target_size:
            high = middle
        else:
            low = middle + 1

    # Encode again with the final value (the file on disk may be from
    # the last value we tried, not from the best one)
    return high, encode(high), True


def battle(job, job_path, target_size, runner=run_ffmpeg):
    """
    JPEG vs JPEG2000 at the same file size.
    The input must already be saved as <job>/in.png.
    """
    result = {"target_size_bytes": target_size}

    for codec, settings in CODECS.items():
        q, size, fits = compress_to_size(codec, job, job_path,
                                         target_size, runner)
        output = f"{job}/{codec}.{settings['ext']}"
        original = f"{job}/in.png"

        psnr = get_metric(output, "psnr", original, runner)
        ssim = get_metric(output, "ssim", original, runner)

        result[codec] = {
            "q": q,
            "size_bytes": size,
            "fits_target": fits,
            # JSON has no 'infinity', so identical images give None
            "psnr_db": round(psnr, 2) if psnr != float("inf") else None,
            "ssim": round(ssim, 4),
        }

    # SSIM is closer to what the eye sees than PSNR, so it decides
    if result["jpeg"]["ssim"] > result["jpeg2000"]["ssim"]:
        result["winner"] = "jpeg"
    elif result["jpeg"]["ssim"] < result["jpeg2000"]["ssim"]:
        result["winner"] = "jpeg2000"
    else:
        result["winner"] = "draw"

    return result
