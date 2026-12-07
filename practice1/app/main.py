
"""
P1 - Ship it! JPEG as a Service
Entry point of the API.

Run it locally with:
    uvicorn app.main:app --reload
and open http://localhost:8000/docs

FastAPI docs used as reference:
https://fastapi.tiangolo.com/tutorial/first-steps/
"""

import io
import math

import cv2
import numpy as np
from PIL import Image

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

# Import our classes from the migrated S1 services
from services.color import ColorTranslator
from services.mini_jpeg import MiniJPEG, calculate_psnr


app = FastAPI(
    title="JPEG as a Service",
    description="Our S1 JPEG encoder (color, resize, chroma, mini-JPEG, "
                "JPEG vs JPEG2000) exposed as an HTTP API.",
    version="0.2.0",
)


# EXERCISE 1: Health check
@app.get("/health", tags=["health"])
def health():
    """Simple check to know that the API is alive (used by Docker too)."""
    return {"status": "ok"}


# EXERCISE 4: Four endpoints

# Define the input data for RGB conversion
class RGBInput(BaseModel):
    r: int
    g: int
    b: int


async def load_image(file, grayscale=False):
    """
    Load an uploaded image and check that it is valid.
    """

    # Read the uploaded file
    data = await file.read()

    # Limit the uploaded file size to 10 MB
    if not data or len(data) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=400,
            detail="Image must be between 1 byte and 10 MB"
        )

    # Convert the uploaded bytes into an image
    array = np.frombuffer(data, dtype=np.uint8)

    if grayscale:
        flag = cv2.IMREAD_GRAYSCALE
    else:
        flag = cv2.IMREAD_COLOR

    image = cv2.imdecode(array, flag)

    if image is None:
        raise HTTPException(
            status_code=400,
            detail="Invalid image"
        )

    # Avoid processing excessively large images
    if image.shape[0] * image.shape[1] > 4_000_000:
        raise HTTPException(
            status_code=400,
            detail="Image dimensions are too large"
        )

    return image


# ENDPOINT 1: RGB to YUV
@app.post("/color/rgb-to-yuv", tags=["color"])
def rgb_to_yuv(color: RGBInput):
    """
    Convert RGB values to YUV using our S1 ColorTranslator.
    """

    # Check that RGB values are between 0 and 255
    if any(v < 0 or v > 255 for v in (color.r, color.g, color.b)):
        raise HTTPException(
            status_code=400,
            detail="RGB values must be between 0 and 255"
        )

    translator = ColorTranslator()

    # Convert RGB into YUV
    y, u, v = translator.rgb_to_yuv(
        color.r, color.g, color.b
    )

    return {
        "Y": float(y),
        "U": float(u),
        "V": float(v)
    }


# ENDPOINT 2: Resize image
@app.post("/image/resize", tags=["image"])
async def resize_image(
    file: UploadFile = File(...),
    width: int = Form(...),
    height: int = Form(...)
):
    """
    Resize an uploaded image and return a PNG.
    """

    # Validate the output dimensions
    if width <= 0 or height <= 0 or width * height > 4_000_000:
        raise HTTPException(
            status_code=400,
            detail="Invalid output dimensions"
        )

    # Load the uploaded image
    image = await load_image(file)

    # Resize using bicubic interpolation
    resized = cv2.resize(
        image,
        (width, height),
        interpolation=cv2.INTER_CUBIC
    )

    # Encode the resized image as PNG
    success, buffer = cv2.imencode(".png", resized)

    if not success:
        raise HTTPException(
            status_code=500,
            detail="Could not encode image"
        )

    return Response(
        content=buffer.tobytes(),
        media_type="image/png"
    )


# ENDPOINT 3: Chroma subsampling
@app.post("/image/chroma", tags=["image"])
async def chroma_subsampling(
    file: UploadFile = File(...),
    chroma: str = Form("4:2:0")
):
    """
    Convert an uploaded image to JPEG using
    the selected chroma subsampling format.
    """

    # Pillow uses 0, 1 and 2 for chroma subsampling
    formats = {
        "4:4:4": 0,
        "4:2:2": 1,
        "4:2:0": 2
    }

    if chroma not in formats:
        raise HTTPException(
            status_code=400,
            detail="Choose 4:4:4, 4:2:2 or 4:2:0"
        )

    # Load image and convert BGR into RGB
    image = await load_image(file)
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

    # Convert the image to Pillow format
    pil_image = Image.fromarray(rgb)

    # Save the image as JPEG with the selected chroma format
    output = io.BytesIO()

    pil_image.save(
        output,
        format="JPEG",
        quality=90,
        subsampling=formats[chroma]
    )

    return Response(
        content=output.getvalue(),
        media_type="image/jpeg",
        headers={"X-Chroma-Format": chroma}
    )


# ENDPOINT 4: Mini-JPEG compression
@app.post("/jpeg/encode", tags=["jpeg"])
async def jpeg_encode(
    file: UploadFile = File(...),
    quality: int = Form(50)
):
    """
    Compress an image using our S1 Mini-JPEG
    and return the estimated size and PSNR.
    """

    # Validate the quality factor
    if quality < 1 or quality > 100:
        raise HTTPException(
            status_code=400,
            detail="Quality must be between 1 and 100"
        )

    # Load the image in grayscale
    image = await load_image(file, grayscale=True)

    # Create our Mini-JPEG encoder
    codec = MiniJPEG()

    # Compress and reconstruct the image
    encoded, shape = codec.encode(image, quality)
    reconstructed = codec.decode(encoded, shape, quality)

    # Calculate the PSNR
    psnr = float(calculate_psnr(image, reconstructed))

    # Count the number of RLE pairs
    rle_pairs = sum(len(block) for block in encoded)

    # Estimate storage using 4 bytes per RLE pair
    estimated_size = rle_pairs * 4

    return {
        "quality": quality,
        "image_width": shape[1],
        "image_height": shape[0],
        "blocks": len(encoded),
        "rle_pairs": rle_pairs,
        "estimated_size_bytes": estimated_size,
        "psnr_db": round(psnr, 2) if math.isfinite(psnr) else None
    }
