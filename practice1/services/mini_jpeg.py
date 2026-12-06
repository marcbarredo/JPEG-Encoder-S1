# Mini-JPEG encoder and decoder

import numpy as np

from services.dct import DCTCodec
from services.zigzag import ZigzagEncoder
from services.rle import RLEEncoder


class MiniJPEG:
    """
    Simplified JPEG compression using DCT,
    quantization, zigzag scanning and RLE.
    """

    def __init__(self):
        # Create the encoder components
        self.dct = DCTCodec()
        self.zigzag = ZigzagEncoder()
        self.rle = RLEEncoder()

    def encode(self, image, quality):
        """
        Compress a grayscale image using 8x8 blocks.
        """

        height, width = image.shape

        # Pad image dimensions to multiples of 8
        pad_h = (8 - height % 8) % 8
        pad_w = (8 - width % 8) % 8

        padded = np.pad(
            image,
            ((0, pad_h), (0, pad_w)),
            mode="edge"
        )

        encoded_blocks = []

        # Encode each 8x8 block
        for row in range(0, padded.shape[0], 8):
            for col in range(0, padded.shape[1], 8):

                block = padded[row:row+8, col:col+8]

                # Apply DCT and quantization
                coefficients = self.dct.encode(block)
                quantized = self.dct.quantize(
                    coefficients, quality
                )

                # Apply zigzag and RLE
                sequence = self.zigzag.zigzag(quantized)
                compressed = self.rle.encode(sequence)

                encoded_blocks.append(compressed)

        return encoded_blocks, (height, width)

    def decode(self, encoded_blocks, image_shape, quality):
        """
        Reconstruct the original image from RLE blocks.
        """

        height, width = image_shape

        # Calculate padded dimensions
        padded_h = ((height + 7) // 8) * 8
        padded_w = ((width + 7) // 8) * 8

        reconstructed = np.zeros(
            (padded_h, padded_w),
            dtype=np.float64
        )

        block_index = 0

        # Decode each block
        for row in range(0, padded_h, 8):
            for col in range(0, padded_w, 8):

                compressed = encoded_blocks[block_index]

                # Reverse RLE and zigzag
                sequence = self.rle.decode(compressed)
                quantized = np.array(
                    self.zigzag.inverse_zigzag(sequence)
                )

                # Reverse quantization and DCT
                coefficients = self.dct.dequantize(
                    quantized, quality
                )

                block = self.dct.decode(coefficients)

                reconstructed[row:row+8, col:col+8] = block

                block_index += 1

        # Remove padding
        reconstructed = reconstructed[:height, :width]

        return np.clip(
            np.rint(reconstructed), 0, 255
        ).astype(np.uint8)


def calculate_psnr(original, reconstructed):
    """
    Calculate Peak Signal-to-Noise Ratio.
    """

    original = original.astype(np.float64)
    reconstructed = reconstructed.astype(np.float64)

    mse = np.mean((original - reconstructed) ** 2)

    if mse == 0:
        return float("inf")

    return 10 * np.log10((255 ** 2) / mse)