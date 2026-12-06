# DCT and JPEG quantization

import numpy as np


class DCTCodec:
    """
    Apply the 8x8 Discrete Cosine Transform
    and JPEG quantization.
    """

    def __init__(self):

        # Standard JPEG luminance quantization table
        self.q_table = np.array([
            [16, 11, 10, 16, 24, 40, 51, 61],
            [12, 12, 14, 19, 26, 58, 60, 55],
            [14, 13, 16, 24, 40, 57, 69, 56],
            [14, 17, 22, 29, 51, 87, 80, 62],
            [18, 22, 37, 56, 68, 109, 103, 77],
            [24, 35, 55, 64, 81, 104, 113, 92],
            [49, 64, 78, 87, 103, 121, 120, 101],
            [72, 92, 95, 98, 112, 100, 103, 99]
        ])

        # Build the DCT transformation matrix
        self.C = np.zeros((8, 8))

        for k in range(8):

            if k == 0:
                a = np.sqrt(1 / 8)
            else:
                a = np.sqrt(2 / 8)

            for n in range(8):
                self.C[k][n] = (
                    a * np.cos((2 * n + 1) * k * np.pi / 16)
                )

    def encode(self, block):
        """
        Apply the DCT to an 8x8 image block.
        """

        block = np.array(block, dtype=float)

        # Check the block dimensions
        if block.shape != (8, 8):
            raise ValueError("Block must be 8x8")

        # Center pixel values and apply the DCT
        block = block - 128

        return self.C @ block @ self.C.T

    def decode(self, coefficients):
        """
        Apply the inverse DCT.
        """

        return self.C.T @ coefficients @ self.C + 128

    def get_table(self, quality):
        """
        Adjust the quantization table using a quality factor.
        """

        quality = min(max(quality, 1), 100)

        if quality < 50:
            scale = 5000 / quality
        else:
            scale = 200 - 2 * quality

        table = np.floor(
            (self.q_table * scale + 50) / 100
        )

        return np.clip(table, 1, 255)

    def quantize(self, coefficients, quality):
        """
        Quantize the DCT coefficients.
        """

        return np.round(
            coefficients / self.get_table(quality)
        ).astype(int)

    def dequantize(self, quantized, quality):
        """
        Reverse the quantization scaling.
        """

        return quantized * self.get_table(quality)