# exercise 9: JPEG vs JPEG2000 with (almost) the same file size
import os
import re
import subprocess

SRC = "images/original.png"
JP2 = "images/ex9_jpeg2000.jp2"
JPG = "images/ex9_jpeg.jpg"
JP2_Q = 31


def run(cmd):
    # ffmpeg prints psnr / ssim on stderr
    return subprocess.run(cmd, capture_output=True, text=True,
                          check=True).stderr


def metric(path, filt, pattern):
    out = run(["ffmpeg", "-hide_banner", "-i", path, "-i", SRC,
               "-lavfi", filt, "-f", "null", "-"])
    return float(re.findall(pattern, out)[-1])


def zoom(path, out):
    # crop a part with edges and make it bigger (no smoothing)
    run(["ffmpeg", "-hide_banner", "-y", "-i", path, "-vf",
         "crop=96:54:372:190,scale=768:432:flags=neighbor", out])


os.makedirs("screenshots", exist_ok=True)

# 1) the jpeg2000 file first
run(["ffmpeg", "-hide_banner", "-y", "-i", SRC, "-c:v", "jpeg2000",
     "-q:v", str(JP2_Q), JP2])
target = os.path.getsize(JP2)

# 2) try every jpeg quality and keep the one closest to that size
best = None
for q in range(2, 32):
    run(["ffmpeg", "-hide_banner", "-y", "-i", SRC, "-q:v", str(q), JPG])
    diff = abs(os.path.getsize(JPG) - target)
    if best is None or diff < best[1]:
        best = (q, diff)
run(["ffmpeg", "-hide_banner", "-y", "-i", SRC, "-q:v", str(best[0]), JPG])

# 3) numbers
rows = []
for name, path in [("JPEG", JPG), ("JPEG2000", JP2)]:
    rows.append((name, os.path.getsize(path),
                 metric(path, "psnr", r"average:([0-9.]+)"),
                 metric(path, "ssim", r"All:([0-9.]+)")))

print(f"JPEG used -q:v {best[0]}")
print("\n| Format | Size (bytes) | PSNR (dB) | SSIM |")
print("|---|---:|---:|---:|")
for name, size, psnr, ssim in rows:
    print(f"| {name} | {size} | {psnr:.2f} | {ssim:.4f} |")

size_diff = abs(rows[0][1] - rows[1][1]) / rows[1][1] * 100
print(f"\nsize difference: {size_diff:.1f}%")
if size_diff > 5:
    print("too different, change JP2_Q at the top and run it again")

# 4) zooms for the artifacts
zoom(SRC, "screenshots/ex9_zoom_original.png")
zoom(JPG, "screenshots/ex9_zoom_jpeg.png")
zoom(JP2, "screenshots/ex9_zoom_jpeg2000.png")
print("zooms saved in screenshots/")