# Discrete Wavelet Transform

import numpy as np
import pywt


class DWTCodec:
    """
    Apply the Discrete Wavelet Transform
    and reconstruct the original image.
    """

    def __init__(self, wavelet="haar"):
        # Select the wavelet type
        self.wavelet = wavelet

    def encode(self, image):
        """
        Apply a one-level 2D DWT.
        """

        # Convert image to floating-point values
        image = image.astype(np.float64)

        # Apply the wavelet transform
        return pywt.dwt2(image, self.wavelet)

    def decode(self, coefficients):
        """
        Reconstruct the image using the inverse DWT.
        """

        reconstructed = pywt.idwt2(
            coefficients, self.wavelet
        )

        # Convert to 8-bit pixel values
        return np.clip(
            np.rint(reconstructed), 0, 255
        ).astype(np.uint8)