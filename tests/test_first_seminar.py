import numpy as np
import pytest

from first_seminar import (
    ColorTranslator,
    ZigzagEncoder,
    DCTCodec,
    RLEEncoder,
)


def test_rgb_yuv_round_trip():
    """Check that RGB values are recovered after conversion."""
    translator = ColorTranslator()
    original = (255, 100, 50)

    yuv = translator.rgb_to_yuv(*original)
    recovered = translator.yuv_to_rgb(*yuv)

    assert np.allclose(original, recovered, atol=0.1)


def test_zigzag_round_trip():
    """Check that inverse zigzag restores the original matrix."""
    encoder = ZigzagEncoder()
    matrix = np.arange(64).reshape(8, 8)

    sequence = encoder.zigzag(matrix)
    recovered = encoder.inverse_zigzag(sequence)

    assert len(sequence) == 64
    assert np.array_equal(matrix, recovered)


def test_zigzag_invalid_size():
    """Check that invalid matrix dimensions are rejected."""
    encoder = ZigzagEncoder()

    with pytest.raises(ValueError):
        encoder.zigzag([[1, 2], [3, 4]])


def test_dct_round_trip():
    """Check reconstruction without quantization."""
    codec = DCTCodec()
    block = np.arange(64).reshape(8, 8)

    coefficients = codec.encode(block)
    recovered = codec.decode(coefficients)

    assert np.allclose(block, recovered)


def test_rle_round_trip():
    """Check lossless RLE encoding and decoding."""
    encoder = RLEEncoder()
    original = [15, 3, 0, 0, 0, 0, -2, 0, 0, 0]

    encoded = encoder.encode(original)
    recovered = encoder.decode(encoded)

    assert recovered == original


def test_rle_empty_sequence():
    """Check that empty sequences are handled correctly."""
    encoder = RLEEncoder()

    assert encoder.encode([]) == []
    assert encoder.decode([]) == []