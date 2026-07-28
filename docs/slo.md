# Service level objectives

## Primary SLO — job start latency

**Definition:** For queues with fewer than 50 visible messages, p95 time from `status=queued` (`created_at`) to `status=running` (`updated_at` while running) is **under 60 seconds**.

**Why this matters:** Scale-to-zero (KEDA `minReplicaCount: 0`) trades idle cost for cold-start delay. The SLO makes that tradeoff explicit.

**Signals:**
- DynamoDB `job-status` timestamps (`created_at` → first `running` update)
- SQS `ApproximateNumberOfMessagesVisible` (backlog alarm at 50)
- Worker structured logs: `event=job_started` with `job_id` / `correlation_id`

**Burn alerts:**
- CloudWatch alarm `*-queue-backlog-high` (depth > 50 for 2 minutes)
- Optional: custom metric comparing queued→running delta (future EMF enhancement)

## Reliability SLO — successful completion

**Definition:** Over a rolling 24h window, ≥ 99% of non-`crash_me` jobs reach `status=completed` without entering the DLQ.

**Signals:**
- EMF metrics `JobsCompleted` / `JobsFailed` (namespace `AWSJobRunner`)
- DLQ depth alarm `*-dlq-not-empty`

## Correlation / tracing model

Every job carries a `correlation_id` (defaults to `job_id`):

1. API Gateway request → Lambda validates and writes DynamoDB `queued`
2. SQS message body includes `correlation_id`
3. Worker logs JSON with `correlation_id`, `receive_count`, `duration_ms`
4. Client can pass `X-Correlation-Id` / body `correlation_id` and receive it on `202` responses

Search CloudWatch Logs Insights:

```
fields @timestamp, job_id, correlation_id, event, duration_ms
| filter correlation_id = "YOUR-ID"
| sort @timestamp asc
```

## Cost posture (related capacity narrative)

| State | Expected behaviour | Cost intent |
|-------|--------------------|-------------|
| Idle | 0 worker pods after 300s cooldown | Near-zero Fargate spend |
| Steady | 1 pod per 5 queued messages | Linear with demand |
| Spike | Cap at 10 pods | Hard blast-radius limit |

Visibility timeout is **90s** (~1.5× expected max job duration) to reduce duplicate processing under retries.
