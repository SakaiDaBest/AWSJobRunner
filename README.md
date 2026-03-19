# Cloud Job Runner Platform

Event-driven job execution platform built on AWS EKS (Fargate), Lambda, and SQS.
Containerised workers process queued tasks with automatic scaling and full observability.

## Architecture

[paste your architecture diagram or an image]

## Stack

- **EKS Fargate** — Kubernetes workers, zero node management
- **SQS** — durable job queue, decouples producer from worker
- **Lambda** — event router, triggered on queue messages
- **ECR** — container image registry
- **CloudWatch** — logs and alarms
- **KEDA** — autoscales worker pods to zero when idle (optional)

## How it works

1. Client POSTs a job to API Gateway → Lambda
2. Lambda validates and forwards to SQS
3. Worker pod polls SQS, processes the job, deletes the message on success
4. Results written to S3 / DynamoDB
5. CloudWatch captures logs and fires alarms on queue depth or errors

## Key design decisions

- Message only deleted after successful processing — failed jobs stay in queue
- Visibility timeout set to 1.5× max job duration to prevent duplicate processing
- KEDA scales workers to 0 replicas when queue is empty (cost saving)
- Dead Letter Queue captures jobs that fail 3+ times for inspection
