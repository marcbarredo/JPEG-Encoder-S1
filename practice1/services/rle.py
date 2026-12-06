# Run-Length Encoding

class RLEEncoder:
    """
    Compress and decompress repeated values using RLE.
    """

    def encode(self, sequence):
        """
        Convert repeated values into (value, count) pairs.
        """

        if len(sequence) == 0:
            return []

        encoded = []

        current_value = sequence[0]
        count = 1

        # Count consecutive repeated values
        for value in sequence[1:]:

            if value == current_value:
                count += 1

            else:
                encoded.append((current_value, count))

                current_value = value
                count = 1

        # Store the final group
        encoded.append((current_value, count))

        return encoded

    def decode(self, encoded_sequence):
        """
        Reconstruct the original sequence from RLE pairs.
        """

        decoded = []

        # Expand each value according to its count
        for value, count in encoded_sequence:

            if count <= 0:
                raise ValueError("RLE counts must be positive")

            decoded.extend([value] * count)

        return decoded