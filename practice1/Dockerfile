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
RUN pip install --no-cache-dir -r requirements.txt

# Our code
COPY app/ app/
COPY services/ services/
COPY tests/ tests/

# Don't run the API as root
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

# 0.0.0.0 so the API is reachable from outside the container
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
