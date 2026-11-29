# JPEG-Encoder-S1

Seminar 1: JPEG, JPEG2000 and FFmpeg. Everything is in `first_seminar.py`, the JPEG vs JPEG2000 test is in
`ex9_battle.py` and the unit tests are in `tests/`.

Authors: Marc Barredo (U209162) and Aran Bori (U232829)

## Exercise 1 - FFmpeg

Installed FFmpeg 9.0.2 (gyan.dev full build, Windows). Screenshots:
`screenshots/ffmpegVersion.png` and `screenshots/ffmpegCodecs.png`.

## Exercise 2 - RGB <-> YUV

`ColorTranslator` converts with the BT.601 coefficients (the analog YUV ones,
from the Wikipedia YUV article). Test with RGB (255, 100, 50): going to YUV
and back gives about (254.999, 99.999, 50.004), and after rounding we get
(255, 100, 50) again.

It is not exact because the inverse coefficients are rounded to 5 decimals,
so the two matrices are not perfect inverses (the float error alone would be
around 1e-13). Also, this YUV has negative U and V values, so it can not be
saved in a byte without adding an offset, and the class does not clip
values to 0-255.

## Exercise 3 - Chroma

Sizes of the raw 640x360 image with each pixel format:

| Format | Size (bytes) | Reduction |
|---|---:|---:|
| 4:4:4 | 691,200 | 0% |
| 4:2:2 | 460,800 | 33.3% |
| 4:2:0 | 345,600 | 50% |
| 4:1:1 | 345,600 | 50% |

4:2:0 and 4:1:1 weigh the same because both keep a quarter of the color
samples, just arranged differently.

Gaussian blur only on U and V barely changes the image, blur only on Y ruins
it:

![blur](screenshots/Figure_1.png)

Why: the eye is much more sensitive to brightness detail than to color
detail, so JPEG and video codecs keep Y at full resolution and throw away
part of the color.

## Exercise 4 - Resize with FFmpeg

`ImageResizer` calls FFmpeg with `subprocess`. Original is 640x360 (48,802
bytes as PNG).

| Version | Resolution | PNG size (bytes) |
|---|---|---:|
| 1/2 | 320x180 | 108,540 |
| 1/4 | 160x90 | 30,716 |
| 1/8 | 80x45 | 8,656 |

The 1/2 PNG is bigger than the original: PNG is lossless and the original
file is already very well compressed, so file size is not a good measure
here.

Algorithms at 80x45: neighbor (9,240 bytes) looks pixelated with stair-step
edges, bilinear (8,322 bytes) is smoother and a bit blurry, bicubic (8,656
bytes) is in the middle. The default of FFmpeg is bicubic: resizing without
`-sws_flags` gives exactly the same file as `-sws_flags bicubic` (checked
with `cmp`).

## Exercise 5 - Zigzag

`ZigzagEncoder` has `zigzag()` and `inverse_zigzag()`. With a matrix with the
values 0-63 the sequence starts `0, 1, 8, 16, 9, 2, 3, 10...` and the inverse
gives back the same matrix.

Why this order: after the DCT the big coefficients are in the top left and
the small ones in the bottom right, so zigzag leaves the zeros together at
the end of the list.

## Exercise 6 - DCT and quantization

The DCT is written by hand with a matrix `C` and checked against scipy
(`np.allclose` gives True). The quantization uses the standard luminance
table and the libjpeg formula for the quality (1-100). It is the only lossy
step: divide by the table and round.

Test on one 8x8 block with a lot of detail:

| Quality | Zeros (of 64) | Zeros bottom right (of 16) | Mean error |
|---|---:|---:|---:|
| 90 | 28 | 12 | 2.50 |
| 50 | 49 | 16 | 6.26 |
| 10 | 54 | 16 | 12.38 |

![quantization](screenshots/ex6_quantization.png)

When the quality goes down the high frequency coefficients become zero
first, and the error grows.

## Exercise 7 - RLE

`RLEEncoder` turns a list into `(value, count)` pairs and back. With the
quantized block at quality 50 (after zigzag) the 64 values become 19 pairs,
and the last pair is 39 zeros in a row. Decoding gives back exactly the same
values.

## Exercise 8 - Mini-JPEG vs FFmpeg

`MiniJPEG` does 8x8 blocks -> DCT -> quantization -> zigzag -> RLE on the
gray image, and decodes it back. Our "size" is the number of RLE pairs (we
do not write a real file, there is no Huffman). The image has 230,400 pixels.

| Compressor | Quality | Size | PSNR |
|---|---|---:|---:|
| Mini-JPEG | 90 | 87,354 RLE pairs | 41.53 dB |
| Mini-JPEG | 50 | 40,065 RLE pairs | 34.57 dB |
| Mini-JPEG | 10 | 15,429 RLE pairs | 29.28 dB |
| FFmpeg `-q:v 2` | - | 53,091 bytes | 43.27 dB |
| FFmpeg `-q:v 10` | - | 17,510 bytes | 33.78 dB |
| FFmpeg `-q:v 25` | - | 9,767 bytes | 29.96 dB |

Hardest compression with FFmpeg on the b/w image (`-q:v 31`): 8,747 bytes,
PSNR 29.24 dB. The image is still recognizable but the fine detail is lost
and the 8x8 blocks are visible.

The numbers can not be compared directly (pairs vs bytes), but FFmpeg gets
a similar PSNR with much less data: it uses Huffman coding, optimized
tables and a real file format. Ours works, and PSNR goes down with the
quality as expected.

## Exercise 9 - DWT and JPEG vs JPEG2000

`DWTCodec` (PyWavelets, haar, one level) splits the image in 4 subbands and
the inverse gives back the original exactly.

![subbands](screenshots/ex9_dwt_subbands.png)

For the battle, `ex9_battle.py` makes the JPEG2000 file with FFmpeg and then
looks for the JPEG quality that gives the closest file size.

| Format | Size (bytes) | PSNR (dB) | SSIM |
|---|---:|---:|---:|
| JPEG | 21191 | 34.20 | 0.9156 |
| JPEG2000 | 20896 | 35.32 | 0.9277 |

Both files have almost the same size (1.4% difference). JPEG2000 achieves a higher PSNR (35.32 dB vs 34.20 dB) and a higher SSIM (0.9277 vs 0.9156), indicating better image reconstruction quality at a similar file size.

Zoom (8x) on the same part of the image. Original, JPEG and JPEG2000:

![original](screenshots/ex9_zoom_original.png)
![jpeg](screenshots/ex9_zoom_jpeg.png)
![jpeg2000](screenshots/ex9_zoom_jpeg2000.png)

In the JPEG zoom we can see flat 8x8 blocks (blocking), with small color tiles in the smooth areas. In the JPEG2000 zoom there are no blocks, but the image is smoother and blurrier and loses the fine texture.

If JPEG2000 wins, why does everybody still use JPEG? Because JPEG was
already everywhere when JPEG2000 came out, and every browser, phone, camera
and program opens it. JPEG2000 is much slower and needs more memory to
encode and decode, browsers (except Safari) never supported it, and it
had patent and license worries at the beginning. A better codec is not
enough if nothing can open the files.