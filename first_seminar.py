import subprocess

import cv2
import numpy as np
import matplotlib.pyplot as plt
import pywt
from scipy.fft import dctn


def load_gray(path):
    img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise FileNotFoundError(f"Image not found: {path}")
    return img


# EXERCISE 2: RGB <-> YUV
class ColorTranslator:
    # BT.601 numbers from https://en.wikipedia.org/wiki/Y%E2%80%B2UV
    def rgb_to_yuv(self, r, g, b):
        y = 0.299 * r + 0.587 * g + 0.114 * b
        u = -0.14713 * r - 0.28886 * g + 0.436 * b
        v = 0.615 * r - 0.51499 * g - 0.10001 * b
        return y, u, v

    def yuv_to_rgb(self, y, u, v):
        r = y + 1.13983 * v
        g = y - 0.39465 * u - 0.58060 * v
        b = y + 2.03211 * u
        return r, g, b


# EXERCISE 3: blur only luma / only chroma
def compare_luma_chroma_blur(path):
    img = cv2.imread(path)
    if img is None:
        raise FileNotFoundError(f"Image not found: {path}")

    yuv = cv2.cvtColor(img, cv2.COLOR_BGR2YUV)
    blur_chroma = yuv.copy()
    blur_luma = yuv.copy()

    # U and V
    for c in (1, 2):
        blur_chroma[:, :, c] = cv2.GaussianBlur(yuv[:, :, c], (31, 31), 0)
    # Y
    blur_luma[:, :, 0] = cv2.GaussianBlur(yuv[:, :, 0], (31, 31), 0)

    orig_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    chroma_rgb = cv2.cvtColor(blur_chroma, cv2.COLOR_YUV2RGB)
    luma_rgb = cv2.cvtColor(blur_luma, cv2.COLOR_YUV2RGB)

    cv2.imwrite("images/chroma_blurred.png",
                cv2.cvtColor(chroma_rgb, cv2.COLOR_RGB2BGR))
    cv2.imwrite("images/luma_blurred.png",
                cv2.cvtColor(luma_rgb, cv2.COLOR_RGB2BGR))

    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    for ax, im, title in zip(axes, [orig_rgb, chroma_rgb, luma_rgb],
                             ["Original", "Chroma blur (U, V)",
                              "Luma blur (Y)"]):
        ax.imshow(im)
        ax.set_title(title)
        ax.axis("off")
    plt.tight_layout()
    plt.savefig("screenshots/Figure_1.png")
    plt.close()


# EXERCISE 4: resize with ffmpeg
class ImageResizer:
    def __init__(self, input_path):
        self.input_path = str(input_path)

    def resize(self, width, height, output_path, algorithm=None):
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", self.input_path]
        # without this ffmpeg uses bicubic
        if algorithm is not None:
            cmd += ["-sws_flags", algorithm]
        cmd += ["-vf", f"scale={width}:{height}", output_path]
        subprocess.run(cmd, check=True)
        print("saved", output_path)


# EXERCISE 5: zigzag
class ZigzagEncoder:
    def _order(self):
        # list of (row, col) in zigzag order
        order = []
        for d in range(15):
            pos = [(r, d - r) for r in range(8) if 0 <= d - r < 8]
            if d % 2 == 0:
                pos.reverse()  # even diagonals go the other way
            order += pos
        return order

    def zigzag(self, matrix):
        if len(matrix) != 8 or any(len(row) != 8 for row in matrix):
            raise ValueError("Input matrix must be 8x8")
        return [matrix[r][c] for r, c in self._order()]

    def inverse_zigzag(self, seq):
        if len(seq) != 64:
            raise ValueError("Input sequence must contain 64 values")
        matrix = [[0] * 8 for _ in range(8)]
        for value, (r, c) in zip(seq, self._order()):
            matrix[r][c] = value
        return matrix


# EXERCISE 6: DCT + quantization
class DCTCodec:
    def __init__(self):
        # luminance table from https://en.wikipedia.org/wiki/JPEG
        self.q_table = np.array([
            [16, 11, 10, 16, 24, 40, 51, 61],
            [12, 12, 14, 19, 26, 58, 60, 55],
            [14, 13, 16, 24, 40, 57, 69, 56],
            [14, 17, 22, 29, 51, 87, 80, 62],
            [18, 22, 37, 56, 68, 109, 103, 77],
            [24, 35, 55, 64, 81, 104, 113, 92],
            [49, 64, 78, 87, 103, 121, 120, 101],
            [72, 92, 95, 98, 112, 100, 103, 99],
        ])

        # DCT matrix, C[k][n] = a(k) * cos((2n+1) * k * pi / 16)
        self.C = np.zeros((8, 8))
        for k in range(8):
            a = np.sqrt(1 / 8) if k == 0 else np.sqrt(2 / 8)
            for n in range(8):
                self.C[k][n] = a * np.cos((2 * n + 1) * k * np.pi / 16)

    def encode(self, block):
        block = np.array(block, dtype=float)
        if block.shape != (8, 8):
            raise ValueError("Block must be 8x8")
        return self.C @ (block - 128) @ self.C.T

    def decode(self, coefs):
        return self.C.T @ coefs @ self.C + 128

    def get_table(self, quality):
        # same formula as libjpeg
        quality = min(max(quality, 1), 100)
        if quality < 50:
            scale = 5000 / quality
        else:
            scale = 200 - 2 * quality
        table = np.floor((self.q_table * scale + 50) / 100)
        return np.clip(table, 1, 255)

    def quantize(self, coefs, quality):
        # this is where the loss happens
        return np.round(coefs / self.get_table(quality)).astype(int)

    def dequantize(self, q, quality):
        return q * self.get_table(quality)


def show_quantization(path):
    img = load_gray(path)
    block = img[8:16, 168:176]  # block with a lot of detail

    codec = DCTCodec()
    coefs = codec.encode(block)
    print("round trip without quantizing:",
          np.allclose(codec.decode(coefs), block))

    fig, axes = plt.subplots(1, 3, figsize=(12, 4))
    for ax, quality in zip(axes, [90, 50, 10]):
        q = codec.quantize(coefs, quality)
        back = np.clip(codec.decode(codec.dequantize(q, quality)), 0, 255)

        zeros = int(np.sum(q == 0))
        zeros_hf = int(np.sum(q[4:, 4:] == 0))  # bottom right corner
        err = np.mean(np.abs(back - block))

        print(f"\nquality {quality}: {zeros}/64 zeros, "
              f"{zeros_hf}/16 in the bottom right, mean error {err:.2f}")
        print(q)

        ax.imshow(q != 0, cmap="gray")  # white = not zero
        ax.set_title(f"Quality {quality} ({64 - zeros} non-zero)")

    plt.tight_layout()
    plt.savefig("screenshots/ex6_quantization.png")
    plt.close()


def check_dct_with_scipy(path):
    img = load_gray(path)
    block = img[8:16, 168:176].astype(float)
    mine = DCTCodec().encode(block)
    theirs = dctn(block - 128, type=2, norm="ortho")
    print("\nsame as scipy:", np.allclose(mine, theirs))


# EXERCISE 7: RLE
class RLEEncoder:
    def encode(self, seq):
        if len(seq) == 0:
            return []

        out = []
        value = seq[0]
        count = 1
        for x in seq[1:]:
            if x == value:
                count += 1
            else:
                out.append((value, count))
                value = x
                count = 1
        out.append((value, count))
        return out

    def decode(self, pairs):
        out = []
        for value, count in pairs:
            out.extend([value] * count)
        return out


# EXERCISE 8: mini jpeg (gray only)
class MiniJPEG:
    def __init__(self):
        self.dct = DCTCodec()
        self.zz = ZigzagEncoder()
        self.rle = RLEEncoder()

    def encode(self, img, quality):
        h, w = img.shape

        # pad to a multiple of 8
        pad_h = (8 - h % 8) % 8
        pad_w = (8 - w % 8) % 8
        padded = np.pad(img, ((0, pad_h), (0, pad_w)), mode="edge")

        blocks = []
        for r in range(0, padded.shape[0], 8):
            for c in range(0, padded.shape[1], 8):
                coefs = self.dct.encode(padded[r:r + 8, c:c + 8])
                q = self.dct.quantize(coefs, quality)
                blocks.append(self.rle.encode(self.zz.zigzag(q)))

        return blocks, (h, w)

    def decode(self, blocks, shape, quality):
        h, w = shape
        ph = ((h + 7) // 8) * 8
        pw = ((w + 7) // 8) * 8
        out = np.zeros((ph, pw))

        i = 0
        for r in range(0, ph, 8):
            for c in range(0, pw, 8):
                seq = self.rle.decode(blocks[i])
                q = np.array(self.zz.inverse_zigzag(seq))
                out[r:r + 8, c:c + 8] = self.dct.decode(
                    self.dct.dequantize(q, quality))
                i += 1

        out = out[:h, :w]  # cut the padding
        return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def calculate_psnr(a, b):
    mse = np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2)
    if mse == 0:
        return float("inf")
    return 10 * np.log10(255 ** 2 / mse)


# EXERCISE 9: DWT
class DWTCodec:
    def __init__(self, wavelet="haar"):
        self.wavelet = wavelet

    def encode(self, img):
        # gives LL and (horizontal, vertical, diagonal)
        return pywt.dwt2(img.astype(np.float64), self.wavelet)

    def decode(self, coefs):
        out = pywt.idwt2(coefs, self.wavelet)
        return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def show_dwt_subbands(path):
    img = load_gray(path)
    codec = DWTCodec()
    coefs = codec.encode(img)
    LL, (cH, cV, cD) = coefs

    print("exact reconstruction:", np.array_equal(img, codec.decode(coefs)))

    fig, axes = plt.subplots(2, 2, figsize=(10, 8))
    for ax, band, title in zip(axes.flat, [LL, cV, cH, cD],
                               ["LL", "HL", "LH", "HH"]):
        ax.imshow(band, cmap="gray")
        ax.set_title(title)
        ax.axis("off")
    plt.tight_layout()
    plt.savefig("screenshots/ex9_dwt_subbands.png")
    plt.close()


if __name__ == "__main__":
    # ex 2
    translator = ColorTranslator()
    rgb = (255, 100, 50)
    yuv = translator.rgb_to_yuv(*rgb)
    back = translator.yuv_to_rgb(*yuv)
    rounded = tuple(round(v) for v in back)
    print("RGB:", rgb)
    print("YUV:", yuv)
    print("back to RGB:", back)
    print("rounded:", rounded, "-> same as the original:", rgb == rounded)

    # ex 3
    compare_luma_chroma_blur("images/original.png")

    # ex 4
    resizer = ImageResizer("images/original.png")
    for w, h, name in [(320, 180, "half"), (160, 90, "quarter"),
                       (80, 45, "eighth")]:
        resizer.resize(w, h, f"images/python_resized_{name}.png")
    for algo in ["neighbor", "bilinear", "bicubic"]:
        resizer.resize(80, 45, f"images/resize_{algo}.png", algorithm=algo)

    # ex 5
    zz = ZigzagEncoder()
    matrix = [[r * 8 + c for c in range(8)] for r in range(8)]
    seq = zz.zigzag(matrix)
    print("\nzigzag:", seq)
    print("inverse works:", zz.inverse_zigzag(seq) == matrix)

    # ex 6
    show_quantization("images/original.png")
    check_dct_with_scipy("images/original.png")

    # ex 7
    rle = RLEEncoder()
    test = [15, 3, 0, 0, 0, 0, -2, 0, 0, 0]
    pairs = rle.encode(test)
    print("\nRLE:", pairs)
    print("decode works:", rle.decode(pairs) == test)

    # same with a real block, quality 50
    block = load_gray("images/original.png")[8:16, 168:176]
    dct = DCTCodec()
    q = dct.quantize(dct.encode(block), 50)
    seq = zz.zigzag(q)
    pairs = rle.encode(seq)
    print("real block:", len(seq), "values ->", len(pairs), "pairs")
    print("lossless:", np.array_equal(q, zz.inverse_zigzag(rle.decode(pairs))))

    # ex 8
    print("\nMini-JPEG")
    gray = load_gray("images/original.png")
    mini = MiniJPEG()
    for quality in [90, 50, 10]:
        blocks, shape = mini.encode(gray, quality)
        decoded = mini.decode(blocks, shape, quality)
        n_pairs = sum(len(b) for b in blocks)
        print(f"quality {quality}: {n_pairs} RLE pairs, "
              f"PSNR {calculate_psnr(gray, decoded):.2f} dB")
        cv2.imwrite(f"images/mini_jpeg_q{quality}.png", decoded)

    # ex 9
    print("\nDWT")
    show_dwt_subbands("images/original.png")