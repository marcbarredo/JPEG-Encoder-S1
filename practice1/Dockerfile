# EXERCISE 1: API container
# Slim image: Debian + Python, without compilers or docs we don't need
FROM python:3.12-slim

# Don't write .pyc files and print logs straight away (no buffering)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /code

# Install the dependencies first, so Docker can reuse this layer
# while we only change our code
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --no-compile -r requirements.txt

# Don't run the API as root. UID 1000 = same user as the FFmpeg container,
# so both can read/write the shared volume /data (exercise 5).
# /code is ours too, so pytest can write its coverage file (exercise 7)
RUN useradd --create-home --uid 1000 appuser \
    && mkdir /data && chown appuser /data /code

# Our code
COPY app/ app/
COPY services/ services/
COPY tests/ tests/
# P2 exercise 6: the web GUI, served by the API at http://localhost:8000/
COPY frontend/ frontend/
COPY pytest.ini .

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=5s --timeout=3s --start-period=10s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).close()"]

# 0.0.0.0 so the API is reachable from outside the container
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
