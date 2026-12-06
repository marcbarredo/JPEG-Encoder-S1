# JPEG vs JPEG2000 comparison helpers

import re
import subprocess


def run_ffmpeg(arguments):
    """
    Execute FFmpeg and return its diagnostic output.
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


def get_metric(image_path, metric, original_path):
    """
    Calculate PSNR or SSIM using FFmpeg.
    """

    if metric not in ("psnr", "ssim"):
        raise ValueError("Metric must be psnr or ssim")

    output = run_ffmpeg([
        "-i", str(image_path),
        "-i", str(original_path),
        "-lavfi", metric,
        "-f", "null", "-"
    ])

    # FFmpeg uses different labels for PSNR and SSIM
    label = "average:" if metric == "psnr" else "All:"

    values = re.findall(
        re.escape(label) + r"([0-9.]+)",
        output
    )

    if not values:
        raise ValueError(f"Could not find {metric} in FFmpeg output")

    return float(values[-1])


def save_zoom(image_path, output_path):
    """
    Save an enlarged region to compare artifacts.
    """

    run_ffmpeg([
        "-i", str(image_path),
        "-vf",
        "crop=96:54:372:190,scale=768:432:flags=neighbor",
        "-frames:v", "1",
        "-update", "1",
        str(output_path)
    ])