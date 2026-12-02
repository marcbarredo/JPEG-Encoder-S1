"""Tests for the /health endpoint (exercise 1)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_ok():
    """GET /health must answer 200 with {"status": "ok"}."""
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_docs_are_served():
    """The Swagger UI (/docs) must be available."""
    response = client.get("/docs")

    assert response.status_code == 200
    assert "swagger" in response.text.lower()
