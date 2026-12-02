"""
P1 - Ship it! JPEG as a Service
Entry point of the API.

Run it locally with:
    uvicorn app.main:app --reload
and open http://localhost:8000/docs

FastAPI docs used as reference: https://fastapi.tiangolo.com/tutorial/first-steps/
"""

from fastapi import FastAPI

app = FastAPI(
    title="JPEG as a Service",
    description="Our S1 JPEG encoder (color, resize, chroma, mini-JPEG, "
                "JPEG vs JPEG2000) exposed as an HTTP API.",
    version="0.1.0",
)


# EXERCISE 1: health check
@app.get("/health", tags=["health"])
def health():
    """Simple check to know that the API is alive (used by Docker too)."""
    return {"status": "ok"}
