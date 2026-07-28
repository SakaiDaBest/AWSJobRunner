"""Unit tests for job router validation and routing."""

from __future__ import annotations

import json
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

# Ensure lambda package is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lambda"))

os.environ.setdefault("QUEUE_URL", "https://sqs.example.com/queue")
os.environ.setdefault("TABLE_NAME", "job-status")


@pytest.fixture
def lambda_mod(monkeypatch):
    monkeypatch.setenv("QUEUE_URL", "https://sqs.example.com/queue")
    monkeypatch.setenv("TABLE_NAME", "job-status")

    with patch("boto3.client"), patch("boto3.resource") as mock_resource:
        mock_table = MagicMock()
        mock_resource.return_value.Table.return_value = mock_table
        import importlib

        import lambda_function

        importlib.reload(lambda_function)
        lambda_function.table = mock_table
        lambda_function.QUEUE_URL = "https://sqs.example.com/queue"
        lambda_function.TABLE_NAME = "job-status"
        yield lambda_function, mock_table


def test_validate_resize_image_ok(lambda_mod):
    mod, _ = lambda_mod
    job, err = mod.validate_job(
        {
            "task": "resize_image",
            "payload": {"url": "https://example.com/a.png", "width": 100, "height": 80},
        }
    )
    assert err is None
    assert job["task"] == "resize_image"
    assert job["payload"]["width"] == 100
    assert "job_id" in job
    assert job["correlation_id"] == job["job_id"]


def test_validate_resize_image_missing_source(lambda_mod):
    mod, _ = lambda_mod
    job, err = mod.validate_job({"task": "resize_image", "payload": {"width": 100, "height": 80}})
    assert job is None
    assert "input_key or payload.url" in err


def test_validate_unknown_task(lambda_mod):
    mod, _ = lambda_mod
    job, err = mod.validate_job({"task": "mine_bitcoin"})
    assert job is None
    assert "Unsupported task" in err


def test_post_jobs_returns_202(lambda_mod):
    mod, mock_table = lambda_mod
    mock_sqs = MagicMock()
    mod.sqs = mock_sqs

    event = {
        "requestContext": {"http": {"method": "POST"}},
        "rawPath": "/jobs",
        "body": json.dumps({"task": "echo", "payload": {"hello": "world"}}),
    }
    result = mod.lambda_handler(event, None)
    assert result["statusCode"] == 202
    body = json.loads(result["body"])
    assert body["status"] == "queued"
    assert "job_id" in body
    mock_table.put_item.assert_called_once()
    mock_sqs.send_message.assert_called_once()


def test_get_job_not_found(lambda_mod):
    mod, mock_table = lambda_mod
    mock_table.get_item.return_value = {}
    event = {
        "requestContext": {"http": {"method": "GET"}},
        "rawPath": "/jobs/abc",
        "pathParameters": {"job_id": "abc"},
    }
    result = mod.lambda_handler(event, None)
    assert result["statusCode"] == 404


def test_get_job_found(lambda_mod):
    mod, mock_table = lambda_mod
    mock_table.get_item.return_value = {
        "Item": {"job_id": "abc", "status": "completed", "correlation_id": "abc"}
    }
    event = {
        "requestContext": {"http": {"method": "GET"}},
        "rawPath": "/jobs/abc",
        "pathParameters": {"job_id": "abc"},
    }
    result = mod.lambda_handler(event, None)
    assert result["statusCode"] == 200
    body = json.loads(result["body"])
    assert body["status"] == "completed"
