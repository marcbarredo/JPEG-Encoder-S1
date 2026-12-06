"""Run-length encoding and decoding from S1."""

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
