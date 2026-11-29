# EXERCISE 9: JPEG vs JPEG2000
import os
import re
import subprocess

original = "images/original.png"
jpeg = "images/ex9_jpeg.jpg"
jpeg2000 = "images/ex9_jpeg2000.jp2"


def run_ffmpeg(arguments):
    """Run FFmpeg and return its output (including metrics)."""
    result = subprocess.run( ["ffmpeg", "-hide_banner", "-y"] + arguments, capture_output=True, text=True, check=True)
    return result.stderr


def get_metric(image_path, name):
    """Compare a compressed image with the original using PSNR or SSIM."""
    output = run_ffmpeg([ "-i", image_path, "-i", original, "-lavfi", name, "-f", "null", "-"])

    # FFmpeg prints 'average:' for PSNR and 'All:' for SSIM
    label = "average:" if name == "psnr" else "All:"
    return float(re.findall(re.escape(label) + r"([0-9.]+)", output)[-1])


def save_zoom(image_path, output_path):
    """Enlarge the same image region without smoothing the pixels."""
    run_ffmpeg([ "-i", image_path, "-vf", "crop=96:54:372:190,scale=768:432:flags=neighbor", "-frames:v", "1", "-update", "1", output_path])


if __name__ == "__main__":
    os.makedirs("screenshots", exist_ok=True)

    # First create JPEG2000 and use its file size as the target
    run_ffmpeg(["-i", original, "-c:v", "jpeg2000", "-q:v", "31", jpeg2000])
    target_size = os.path.getsize(jpeg2000)

    # Find the JPEG quality that gives the closest file size
    best_quality = 2
    smallest_difference = float("inf")

    for quality in range(2, 32):
        run_ffmpeg(["-i", original, "-q:v", str(quality), jpeg])
        difference = abs(os.path.getsize(jpeg) - target_size)

        if difference < smallest_difference:
            smallest_difference = difference
            best_quality = quality

    # Save the JPEG at the best quality found
    run_ffmpeg(["-i", original, "-q:v", str(best_quality), jpeg])

    # Compare file size, PSNR, and SSIM
    print(f"JPEG quality: {best_quality}")
    print("\nFormat       Size (bytes)   PSNR (dB)   SSIM")

    for name, path in [("JPEG", jpeg), ("JPEG2000", jpeg2000)]:
        size = os.path.getsize(path)
        psnr = get_metric(path, "psnr")
        ssim = get_metric(path, "ssim")
        print(f"{name:<12} {size:<14} {psnr:<11.2f} {ssim:.4f}")

    difference_percent = smallest_difference / target_size * 100
    print(f"\nFile size difference: {difference_percent:.1f}%")

    if difference_percent > 5:
        print("File sizes are not close enough; try another JPEG2000 quality.")

    # Save enlarged crops to compare compression artifacts
    save_zoom(original, "screenshots/ex9_zoom_original.png")
    save_zoom(jpeg, "screenshots/ex9_zoom_jpeg.png")
    save_zoom(jpeg2000, "screenshots/ex9_zoom_jpeg2000.png")
    print("Zoom images saved in screenshots/")
