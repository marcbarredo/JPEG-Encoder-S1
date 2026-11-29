# AI code review - Exercise 10

Tool used for the review: ChatGPT (OpenAI)

## Prompts

1. "Review the Python implementation of our JPEG encoder. Identify potential
   bugs, code quality issues, missing input validation, and possible
   improvements. Preserve the educational implementations of the algorithms."
2. "Generate pytest unit tests for the implemented classes, covering normal
   functionality, edge cases, and reconstruction accuracy."

## Suggestions

| Suggestion | Decision | Why |
|---|---|---|
| Check that the DCT block is 8x8 | Accepted | Added to `DCTCodec.encode`, it raises `ValueError` |
| Check errors when loading images | Accepted | Added a `load_gray` helper that raises `FileNotFoundError` |
| Test inverse zigzag | Accepted | Checks that the matrix comes back exactly |
| Replace the manual DCT with SciPy | Rejected | Writing the DCT is the point of exercise 6, SciPy is only used to check ours |
| Remove the image padding | Rejected | Needed when the size is not a multiple of 8 |

## Tests

`tests/test_first_seminar.py` has 6 tests: RGB-YUV round trip, zigzag round
trip, zigzag with a wrong size, DCT round trip, RLE round trip and RLE with
an empty list.

Run with `python -m pytest tests/ -v`: 6 passed.

If a test fails, first we check if the test assumes something wrong (for
example a too strict tolerance in the RGB round trip, because the inverse
coefficients are rounded) before changing our code. In this case no test
fails. There are no tests for `ImageResizer`, `MiniJPEG` and `DWTCodec`.