# JPEG zigzag scanning

class ZigzagEncoder:
    """
    Convert an 8x8 matrix into a zigzag sequence
    and reconstruct the original matrix.
    """

    def zigzag(self, matrix):
        """
        Convert an 8x8 matrix into a list of 64 values.
        """

        # Validate matrix dimensions
        if len(matrix) != 8 or any(len(row) != 8 for row in matrix):
            raise ValueError("Input matrix must be 8x8")

        result = []

        # An 8x8 matrix contains 15 diagonals
        for diagonal in range(15):

            positions = []

            # Find all positions belonging to the diagonal
            for row in range(8):
                col = diagonal - row

                if 0 <= col < 8:
                    positions.append((row, col))

            # Reverse even diagonals
            if diagonal % 2 == 0:
                positions.reverse()

            # Extract values in zigzag order
            for row, col in positions:
                result.append(matrix[row][col])

        return result

    def inverse_zigzag(self, sequence):
        """
        Reconstruct an 8x8 matrix from 64 zigzag values.
        """

        if len(sequence) != 64:
            raise ValueError("Input sequence must contain 64 values")

        # Create an empty matrix
        matrix = [[0] * 8 for _ in range(8)]

        index = 0

        for diagonal in range(15):

            positions = []

            for row in range(8):
                col = diagonal - row

                if 0 <= col < 8:
                    positions.append((row, col))

            if diagonal % 2 == 0:
                positions.reverse()

            # Restore each value to its original position
            for row, col in positions:
                matrix[row][col] = sequence[index]
                index += 1

        return matrix