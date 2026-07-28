#!/usr/bin/env python3
"""Manual SQS producer for local testing (prefer scripts/demo.sh against the HTTP API)."""

from __future__ import annotations

import argparse
import json
import os
import uuid

import boto3


def main() -> None:
    parser = argparse.ArgumentParser(description="Enqueue a job directly to SQS")
    parser.add_argument("--queue-url", default=os.environ.get("QUEUE_URL"))
    parser.add_argument("--region", default=os.environ.get("AWS_REGION", "ap-southeast-1"))
    parser.add_argument("--task", default="echo", choices=["echo", "resize_image", "crash_me"])
    parser.add_argument("--url", default=None, help="Image URL for resize_image")
    parser.add_argument("--width", type=int, default=800)
    parser.add_argument("--height", type=int, default=600)
    args = parser.parse_args()

    if not args.queue_url:
        raise SystemExit("Set QUEUE_URL or pass --queue-url")

    job_id = str(uuid.uuid4())
    payload: dict = {}
    if args.task == "resize_image":
        if not args.url:
            raise SystemExit("resize_image requires --url")
        payload = {"url": args.url, "width": args.width, "height": args.height}

    body = {
        "job_id": job_id,
        "task": args.task,
        "payload": payload,
        "correlation_id": job_id,
    }

    sqs = boto3.client("sqs", region_name=args.region)
    resp = sqs.send_message(QueueUrl=args.queue_url, MessageBody=json.dumps(body))
    print(json.dumps({"job_id": job_id, "message_id": resp["MessageId"]}, indent=2))


if __name__ == "__main__":
    main()
