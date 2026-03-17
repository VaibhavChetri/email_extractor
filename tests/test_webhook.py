"""
Tests for webhook endpoint.

Tests Pub/Sub payload handling, dummy mode, and edge cases.
Uses FastAPI TestClient (no real Celery needed).
"""

import json
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    """Create a test client with mocked Celery tasks."""
    # Patch Celery tasks before importing the app
    with patch("app.api.webhook.process_email_notification") as mock_notification, \
         patch("app.api.webhook.process_single_email") as mock_single:

        mock_task = MagicMock()
        mock_task.id = "test-task-id-123"
        mock_notification.delay.return_value = mock_task
        mock_single.delay.return_value = mock_task

        from app.main import app
        yield TestClient(app), mock_notification, mock_single


class TestGmailWebhook:
    """Test POST /api/v1/gmail-webhook."""

    def test_dummy_mode_webhook(self, client):
        test_client, mock_notification, _ = client

        response = test_client.post(
            "/api/v1/gmail-webhook",
            json={"message": {"data": "dGVzdA=="}},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "accepted"
        assert "task_id" in data

    def test_webhook_with_empty_body(self, client):
        test_client, _, _ = client

        response = test_client.post(
            "/api/v1/gmail-webhook",
            json={},
        )

        # Should still return 200 (Pub/Sub requirement)
        assert response.status_code == 200

    def test_webhook_with_invalid_json(self, client):
        test_client, _, _ = client

        response = test_client.post(
            "/api/v1/gmail-webhook",
            content="not json",
            headers={"Content-Type": "application/json"},
        )

        assert response.status_code == 200  # Always 200 for Pub/Sub


class TestRootEndpoint:
    """Test GET /."""

    def test_root_returns_service_info(self, client):
        test_client, _, _ = client

        response = test_client.get("/")

        assert response.status_code == 200
        data = response.json()
        assert "service" in data
        assert "version" in data
        assert "docs" in data
        assert data["docs"] == "/docs"
