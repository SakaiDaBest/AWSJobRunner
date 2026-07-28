"""
Job router Lambda: validates job submissions, persists status, enqueues to SQS,
and serves job status lookups.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Any

import boto3
from botocore.exceptions import ClientError

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
QUEUE_URL = os.environ.get("QUEUE_URL")
TABLE_NAME = os.environ.get("TABLE_NAME")

logger = logging.getLogger()
logger.setLevel(LOG_LEVEL)

sqs = boto3.client("sqs")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME) if TABLE_NAME else None

ALLOWED_TASKS = {"resize_image", "crash_me", "echo"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _response(status: int, body: dict[str, Any], correlation_id: str | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if correlation_id:
        headers["X-Correlation-Id"] = correlation_id
    return {
        "statusCode": status,
        "headers": headers,
        "body": json.dumps(body),
    }


def _parse_body(event: dict) -> dict:
    body_str = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        body_str = base64.b64decode(body_str).decode("utf-8")
    if isinstance(body_str, dict):
        return body_str
    return json.loads(body_str)


def validate_job(body: dict) -> tuple[dict | None, str | None]:
    """Return (normalized_job, error_message)."""
    if not isinstance(body, dict):
        return None, "Request body must be a JSON object"

    task = body.get("task")
    if not task or not isinstance(task, str):
        return None, "Field 'task' is required and must be a string"
    if task not in ALLOWED_TASKS:
        return None, f"Unsupported task '{task}'. Allowed: {sorted(ALLOWED_TASKS)}"

    payload = body.get("payload", {})
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        return None, "Field 'payload' must be an object"

    if task == "resize_image":
        has_source = bool(payload.get("input_key") or payload.get("url"))
        if not has_source:
            return None, "resize_image requires payload.input_key or payload.url"
        width = payload.get("width", 800)
        height = payload.get("height", 600)
        if not isinstance(width, int) or width <= 0 or width > 4096:
            return None, "payload.width must be an integer between 1 and 4096"
        if not isinstance(height, int) or height <= 0 or height > 4096:
            return None, "payload.height must be an integer between 1 and 4096"
        payload = {
            "input_key": payload.get("input_key"),
            "url": payload.get("url"),
            "width": width,
            "height": height,
        }

    job_id = body.get("job_id") or str(uuid.uuid4())
    if not isinstance(job_id, str) or not job_id:
        return None, "Field 'job_id' must be a non-empty string when provided"

    correlation_id = body.get("correlation_id") or job_id

    return {
        "job_id": job_id,
        "task": task,
        "payload": payload,
        "correlation_id": correlation_id,
        "submitted_at": _now(),
    }, None


def create_job(job: dict) -> dict:
    assert table is not None and QUEUE_URL

    table.put_item(
        Item={
            "job_id": job["job_id"],
            "task": job["task"],
            "status": "queued",
            "correlation_id": job["correlation_id"],
            "payload": json.dumps(job["payload"]),
            "created_at": job["submitted_at"],
            "updated_at": job["submitted_at"],
        },
        ConditionExpression="attribute_not_exists(job_id)",
    )

    sqs.send_message(QueueUrl=QUEUE_URL, MessageBody=json.dumps(job))
    logger.info(
        json.dumps(
            {
                "event": "job_queued",
                "job_id": job["job_id"],
                "task": job["task"],
                "correlation_id": job["correlation_id"],
            }
        )
    )
    return job


def get_job(job_id: str) -> dict | None:
    assert table is not None
    result = table.get_item(Key={"job_id": job_id})
    return result.get("Item")


def _route_key(event: dict) -> str:
    return event.get("requestContext", {}).get("http", {}).get("method", "") + " " + (
        event.get("rawPath") or event.get("path") or ""
    )


def lambda_handler(event, context):
    logger.info(json.dumps({"event": "request_received", "raw": _route_key(event)}))

    if not QUEUE_URL or not TABLE_NAME or table is None:
        return _response(500, {"error": "Server misconfigured: QUEUE_URL/TABLE_NAME missing"})

    # HTTP API (API Gateway v2) vs REST-style body check
    method = event.get("requestContext", {}).get("http", {}).get("method")
    path = event.get("rawPath") or event.get("path") or ""
    path_params = event.get("pathParameters") or {}

    try:
        if method == "POST" and path.endswith("/jobs"):
            body = _parse_body(event)
            job, err = validate_job(body)
            if err:
                return _response(400, {"error": err})
            try:
                create_job(job)
            except ClientError as exc:
                if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                    return _response(409, {"error": f"job_id '{job['job_id']}' already exists"})
                raise
            return _response(
                202,
                {
                    "message": "Job queued",
                    "job_id": job["job_id"],
                    "correlation_id": job["correlation_id"],
                    "status": "queued",
                },
                correlation_id=job["correlation_id"],
            )

        if method == "GET" and path_params.get("job_id"):
            job_id = path_params["job_id"]
            item = get_job(job_id)
            if not item:
                return _response(404, {"error": f"Job '{job_id}' not found"})
            # DynamoDB may return Decimals; serialize safely
            return _response(200, json.loads(json.dumps(item, default=str)), correlation_id=item.get("correlation_id"))

        # Legacy REST API Gateway (v1) with body present
        if "body" in event and event.get("httpMethod") == "POST":
            body = _parse_body(event)
            job, err = validate_job(body)
            if err:
                return _response(400, {"error": err})
            create_job(job)
            return _response(
                202,
                {
                    "message": "Job queued",
                    "job_id": job["job_id"],
                    "correlation_id": job["correlation_id"],
                    "status": "queued",
                },
                correlation_id=job["correlation_id"],
            )

        if event.get("httpMethod") == "GET" and path_params.get("job_id"):
            item = get_job(path_params["job_id"])
            if not item:
                return _response(404, {"error": "Job not found"})
            return _response(200, json.loads(json.dumps(item, default=str)))

        return _response(400, {"error": "Unsupported route. Use POST /jobs or GET /jobs/{job_id}"})

    except Exception as exc:  # noqa: BLE001 — surface as 500 for API clients
        logger.exception("Unhandled error")
        return _response(500, {"error": str(exc)})
