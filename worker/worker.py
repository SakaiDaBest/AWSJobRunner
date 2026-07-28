"""
SQS-polling job worker for EKS Fargate.

Supports:
  - resize_image: download from S3 or URL, resize with Pillow, write result to S3
  - echo: persist payload as result (smoke test)
  - crash_me: intentional failure for DLQ validation

Status lifecycle in DynamoDB: queued -> running -> completed | failed
Emits structured JSON logs and CloudWatch embedded metrics.
"""

from __future__ import annotations

import io
import json
import logging
import os
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any

import boto3
from botocore.exceptions import ClientError
from PIL import Image

AWS_REGION = os.environ.get("AWS_REGION", "ap-southeast-1")
QUEUE_URL = os.environ.get("QUEUE_URL")
BUCKET_NAME = os.environ.get("BUCKET_NAME")
TABLE_NAME = os.environ.get("TABLE_NAME", "job-status")
LOG_FORMAT = os.environ.get("LOG_FORMAT", "json")

sqs = boto3.client("sqs", region_name=AWS_REGION)
s3 = boto3.client("s3", region_name=AWS_REGION)
dynamodb = boto3.resource("dynamodb", region_name=AWS_REGION)
table = dynamodb.Table(TABLE_NAME)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("job_id", "correlation_id", "task", "receive_count", "duration_ms", "event"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload)


def _configure_logging() -> logging.Logger:
    logger = logging.getLogger("job_worker")
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    if LOG_FORMAT == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.propagate = False
    return logger


logger = _configure_logging()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _log(level: int, message: str, **fields: Any) -> None:
    extra = {k: v for k, v in fields.items() if v is not None}
    logger.log(level, message, extra=extra)


def emit_metric(metric_name: str, value: float = 1.0, unit: str = "Count", **dims: str) -> None:
    """CloudWatch Embedded Metric Format for custom job metrics."""
    dimensions = [{"Name": k, "Value": v} for k, v in dims.items()]
    emf = {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": "AWSJobRunner",
                    "Dimensions": [[d["Name"] for d in dimensions]] if dimensions else [[]],
                    "Metrics": [{"Name": metric_name, "Unit": unit}],
                }
            ],
        },
        metric_name: value,
        **dims,
    }
    print(json.dumps(emf), flush=True)


def update_status(job_id: str, status: str, **extra: Any) -> None:
    expr_names = {"#s": "status"}
    expr_values: dict[str, Any] = {":s": status, ":u": _now()}
    update_parts = ["#s = :s", "updated_at = :u"]

    for key, value in extra.items():
        name_placeholder = f"#{key}"
        value_placeholder = f":{key}"
        expr_names[name_placeholder] = key
        update_parts.append(f"{name_placeholder} = {value_placeholder}")
        expr_values[value_placeholder] = value

    table.update_item(
        Key={"job_id": job_id},
        UpdateExpression="SET " + ", ".join(update_parts),
        ExpressionAttributeNames=expr_names,
        ExpressionAttributeValues=expr_values,
    )


def _download_image_bytes(payload: dict) -> bytes:
    if payload.get("input_key"):
        if not BUCKET_NAME:
            raise ValueError("BUCKET_NAME is required for input_key sources")
        obj = s3.get_object(Bucket=BUCKET_NAME, Key=payload["input_key"])
        return obj["Body"].read()

    if payload.get("url"):
        req = urllib.request.Request(
            payload["url"],
            headers={"User-Agent": "AWSJobRunner/1.0"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 — intentional for demo jobs
            return resp.read()

    raise ValueError("resize_image requires input_key or url")


def process_resize_image(job_id: str, payload: dict) -> dict:
    raw = _download_image_bytes(payload)
    image = Image.open(io.BytesIO(raw))
    width = int(payload.get("width", 800))
    height = int(payload.get("height", 600))
    resized = image.resize((width, height))

    buf = io.BytesIO()
    fmt = (image.format or "PNG").upper()
    if fmt not in {"JPEG", "JPG", "PNG", "WEBP"}:
        fmt = "PNG"
    if fmt == "JPG":
        fmt = "JPEG"
    resized.save(buf, format=fmt)
    buf.seek(0)

    out_key = f"results/{job_id}.{fmt.lower()}"
    s3.put_object(
        Bucket=BUCKET_NAME,
        Key=out_key,
        Body=buf.getvalue(),
        ContentType=f"image/{fmt.lower()}",
    )
    meta_key = f"results/{job_id}.json"
    result = {
        "job_id": job_id,
        "status": "SUCCESS",
        "task": "resize_image",
        "output_key": out_key,
        "width": width,
        "height": height,
        "finished_at": _now(),
    }
    s3.put_object(
        Bucket=BUCKET_NAME,
        Key=meta_key,
        Body=json.dumps(result),
        ContentType="application/json",
    )
    return result


def process_echo(job_id: str, payload: dict) -> dict:
    result = {
        "job_id": job_id,
        "status": "SUCCESS",
        "task": "echo",
        "echo": payload,
        "finished_at": _now(),
    }
    s3.put_object(
        Bucket=BUCKET_NAME,
        Key=f"results/{job_id}.json",
        Body=json.dumps(result),
        ContentType="application/json",
    )
    return result


def process_job(job_data: dict, receive_count: int = 1) -> None:
    job_id = job_data.get("job_id") or str(uuid.uuid4())
    task = job_data.get("task", "unknown_task")
    correlation_id = job_data.get("correlation_id", job_id)
    payload = job_data.get("payload") or {}
    started = time.perf_counter()

    _log(
        logging.INFO,
        "job_started",
        event="job_started",
        job_id=job_id,
        correlation_id=correlation_id,
        task=task,
        receive_count=receive_count,
    )

    update_status(job_id, "running", correlation_id=correlation_id, task=task)

    if task == "crash_me":
        _log(
            logging.ERROR,
            "poison_pill",
            event="poison_pill",
            job_id=job_id,
            correlation_id=correlation_id,
            task=task,
            receive_count=receive_count,
        )
        raise RuntimeError("Simulated processing failure for DLQ validation")

    if task == "resize_image":
        result = process_resize_image(job_id, payload)
    elif task == "echo":
        result = process_echo(job_id, payload)
    else:
        raise ValueError(f"Unsupported task: {task}")

    duration_ms = int((time.perf_counter() - started) * 1000)
    s3_path = f"s3://{BUCKET_NAME}/results/{job_id}.json"
    update_status(
        job_id,
        "completed",
        s3_path=s3_path,
        output_key=result.get("output_key", f"results/{job_id}.json"),
        duration_ms=duration_ms,
    )
    emit_metric("JobsCompleted", 1, task=task)
    emit_metric("JobDurationMs", float(duration_ms), unit="Milliseconds", task=task)
    _log(
        logging.INFO,
        "job_completed",
        event="job_completed",
        job_id=job_id,
        correlation_id=correlation_id,
        task=task,
        receive_count=receive_count,
        duration_ms=duration_ms,
    )


def main() -> None:
    if not QUEUE_URL:
        logger.error("FATAL: QUEUE_URL environment variable not set.")
        return
    if not BUCKET_NAME:
        logger.error("FATAL: BUCKET_NAME environment variable not set.")
        return

    logger.info(json.dumps({"event": "worker_online", "queue_url": QUEUE_URL, "bucket": BUCKET_NAME}))

    while True:
        try:
            response = sqs.receive_message(
                QueueUrl=QUEUE_URL,
                MaxNumberOfMessages=1,
                WaitTimeSeconds=20,
                AttributeNames=["ApproximateReceiveCount"],
            )

            for message in response.get("Messages", []):
                receipt_handle = message["ReceiptHandle"]
                receive_count = int(message.get("Attributes", {}).get("ApproximateReceiveCount", "1"))
                try:
                    body = json.loads(message["Body"])
                    process_job(body, receive_count=receive_count)
                    sqs.delete_message(QueueUrl=QUEUE_URL, ReceiptHandle=receipt_handle)
                except Exception as exc:  # noqa: BLE001
                    job_id = None
                    try:
                        job_id = json.loads(message["Body"]).get("job_id")
                    except Exception:  # noqa: BLE001
                        pass
                    if job_id:
                        try:
                            update_status(job_id, "failed", error=str(exc)[:500])
                        except ClientError:
                            pass
                    emit_metric("JobsFailed", 1)
                    _log(logging.ERROR, f"Failed processing message: {exc}", event="job_failed", job_id=job_id)
                    # Leave message for retry / DLQ

        except Exception as exc:  # noqa: BLE001
            logger.error(json.dumps({"event": "main_loop_error", "error": str(exc)}))
            time.sleep(5)


if __name__ == "__main__":
    main()
