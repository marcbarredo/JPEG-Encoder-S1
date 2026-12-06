# Tests for migrated S1 services

import numpy as np

from services.color import ColorTranslator
from services.zigzag import ZigzagEncoder
from services.dct import DCTCodec
from services.rle import RLEEncoder
from services.mini_jpeg import MiniJPEG, calculate_psnr
from services.dwt import DWTCodec


def test_color():
    translator = ColorTranslator()
    original = (255, 100, 50)
    yuv = translator.rgb_to_yuv(*original)
    recovered = translator.yuv_to_rgb(*yuv)

    assert np.allclose(original, recovered, atol=0.1)


def test_zigzag():
    encoder = ZigzagEncoder()
    matrix = np.arange(64).reshape(8, 8)

    sequence = encoder.zigzag(matrix)
    recovered = encoder.inverse_zigzag(sequence)

    assert np.array_equal(matrix, recovered)


def test_dct():
    codec = DCTCodec()
    block = np.arange(64).reshape(8, 8)

    recovered = codec.decode(codec.encode(block))

    assert np.allclose(block, recovered)


def test_rle():
    encoder = RLEEncoder()
    original = [2, 0, 0, 0, 5, 5, 0]

    encoded = encoder.encode(original)

    assert encoder.decode(encoded) == original


def test_mini_jpeg():
    codec = MiniJPEG()
    image = np.full((16, 16), 128, dtype=np.uint8)

    encoded, shape = codec.encode(image, quality=90)
    recovered = codec.decode(encoded, shape, quality=90)

    assert recovered.shape == image.shape
    assert calculate_psnr(image, recovered) > 40


def test_dwt():
    codec = DWTCodec()
    image = np.arange(64, dtype=np.uint8).reshape(8, 8)

    coefficients = codec.encode(image)
    recovered = codec.decode(coefficients)

    assert np.array_equal(image, recovered)