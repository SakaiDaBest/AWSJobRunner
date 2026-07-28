"""Unit tests for worker job processing helpers."""

from __future__ import annotations

import io
import os
import sys
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "worker"))

os.environ.setdefault("QUEUE_URL", "https://sqs.example.com/queue")
os.environ.setdefault("BUCKET_NAME", "test-bucket")
os.environ.setdefault("TABLE_NAME", "job-status")
os.environ.setdefault("AWS_REGION", "ap-southeast-1")
os.environ.setdefault("LOG_FORMAT", "json")


@pytest.fixture
def worker_mod(monkeypatch):
    monkeypatch.setenv("QUEUE_URL", "https://sqs.example.com/queue")
    monkeypatch.setenv("BUCKET_NAME", "test-bucket")
    monkeypatch.setenv("TABLE_NAME", "job-status")
    monkeypatch.setenv("AWS_REGION", "ap-southeast-1")

    with patch("boto3.client") as mock_client, patch("boto3.resource") as mock_resource:
        mock_s3 = MagicMock()
        mock_sqs = MagicMock()
        mock_client.side_effect = lambda service, **kwargs: mock_sqs if service == "sqs" else mock_s3
        mock_table = MagicMock()
        mock_resource.return_value.Table.return_value = mock_table

        import importlib

        import worker

        importlib.reload(worker)
        worker.s3 = mock_s3
        worker.sqs = mock_sqs
        worker.table = mock_table
        worker.QUEUE_URL = "https://sqs.example.com/queue"
        worker.BUCKET_NAME = "test-bucket"
        yield worker, mock_s3, mock_table


def _png_bytes(size=(64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=(10, 20, 30)).save(buf, format="PNG")
    return buf.getvalue()


def test_process_echo(worker_mod):
    mod, mock_s3, mock_table = worker_mod
    mod.process_job({"job_id": "j1", "task": "echo", "payload": {"x": 1}, "correlation_id": "c1"})
    mock_s3.put_object.assert_called()
    assert mock_table.update_item.call_count >= 2  # running + completed


def test_process_resize_from_url(worker_mod):
    mod, mock_s3, mock_table = worker_mod
    png = _png_bytes()

    with patch("worker.urllib.request.urlopen") as mock_urlopen:
        mock_resp = MagicMock()
        mock_resp.read.return_value = png
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        mod.process_job(
            {
                "job_id": "j2",
                "task": "resize_image",
                "payload": {"url": "https://example.com/a.png", "width": 32, "height": 24},
                "correlation_id": "c2",
            }
        )

    assert mock_s3.put_object.call_count >= 2
    keys = [c.kwargs.get("Key") or c[1].get("Key") for c in mock_s3.put_object.call_args_list]
    assert any(k.startswith("results/j2") for k in keys)


def test_crash_me_raises(worker_mod):
    mod, _, _ = worker_mod
    with pytest.raises(RuntimeError, match="DLQ"):
        mod.process_job({"job_id": "j3", "task": "crash_me", "payload": {}})
