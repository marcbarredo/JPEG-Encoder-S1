# JPEG zigzag scanning


def _zigzag_order(size=8):
    """
    The (row, col) positions of a size x size block in zigzag order.

    The block has 2*size-1 anti-diagonals (row + col = constant). They are
    visited in order, and every even diagonal is read bottom-up.
    """
    order = []
    for diagonal in range(2 * size - 1):
        positions = [(row, diagonal - row) for row in range(size)
                     if 0 <= diagonal - row < size]
        if diagonal % 2 == 0:
            positions.reverse()
        order.extend(positions)
    return order


# Computed once: zigzag() and inverse_zigzag() share the same path
ZIGZAG_ORDER = _zigzag_order()


class ZigzagEncoder:
    """
    Convert an 8x8 matrix into a zigzag sequence
    and reconstruct the original matrix.
    """

    def zigzag(self, matrix):
        """Convert an 8x8 matrix into a list of 64 values."""
        if len(matrix) != 8 or any(len(row) != 8 for row in matrix):
            raise ValueError("Input matrix must be 8x8")
        return [matrix[row][col] for row, col in ZIGZAG_ORDER]

    def inverse_zigzag(self, sequence):
        """Reconstruct an 8x8 matrix from 64 zigzag values."""
        if len(sequence) != 64:
            raise ValueError("Input sequence must contain 64 values")
        matrix = [[0] * 8 for _ in range(8)]
        for value, (row, col) in zip(sequence, ZIGZAG_ORDER):
            matrix[row][col] = value
        return matrix
