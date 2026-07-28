# Cloud Job Runner Platform

Event-driven **asynchronous job platform** on AWS: HTTP intake, durable queueing, Kubernetes workers that scale to zero, and least-privilege IRSA — provisioned with Terraform and delivered via GitHub Actions + Argo CD.

![Architecture](docs/architecture.svg)

## Stack

| Layer | Technology |
|-------|------------|
| Ingress | API Gateway HTTP API (`POST /jobs`, `GET /jobs/{id}`) |
| Router | Lambda (schema validation, status writes, enqueue) |
| Queue | SQS + DLQ (maxReceiveCount=3, visibility 90s) |
| Compute | EKS Fargate workers + **KEDA** scale 0→10 |
| Identity | IRSA (scoped IAM — no FullAccess) |
| Storage | S3 results + DynamoDB job status |
| Observability | CloudWatch logs, EMF custom metrics, SLO alarms |
| IaC | Terraform modules + S3/DynamoDB remote state |
| Delivery | GitHub Actions (OIDC) → ECR; Argo CD GitOps |

## How it works

1. Client `POST /jobs` → API Gateway → Lambda validates payload and writes `status=queued`
2. Lambda enqueues the job (with `correlation_id`) to SQS
3. KEDA scales worker pods from queue depth; workers long-poll SQS
4. Worker sets `running` → processes (`resize_image` / `echo`) → writes S3 + `completed`
5. Failures retry; after 3 receives the message lands in the DLQ and alarms fire
6. Client polls `GET /jobs/{job_id}` for status and result path

## Key design decisions

- Message deleted **only after successful processing** (at-least-once; retries are expected)
- Visibility timeout = **90s** (~1.5× max job duration) to limit duplicates
- KEDA `minReplicaCount: 0` for idle cost control; cooldown 300s
- DLQ after **3** failures for poison-pill inspection (`task=crash_me`)
- IRSA + **resource-scoped** IAM (SQS/S3/DynamoDB actions limited to this platform’s ARNs)
- Immutable image tags in CI; GitOps syncs desired cluster state

## Quick start

```bash
# Bootstrap state backend (once)
cd terraform/bootstrap && terraform init && terraform apply

# Provision platform
cd .. && cp terraform.tfvars.example terraform.tfvars
# Uncomment/configure S3 backend in versions.tf using bootstrap outputs
terraform init && terraform apply

# Build worker image & apply manifests (see docs/runbook.md)
./scripts/demo.sh
```

Full deploy, Argo CD, and failure drills: **[docs/runbook.md](docs/runbook.md)**  
SLOs and correlation model: **[docs/slo.md](docs/slo.md)**  
CI OIDC setup: **[docs/ci-oidc.md](docs/ci-oidc.md)**  
Cost narrative: `./scripts/cost_estimate.sh`

## API

**Submit a job**

```bash
curl -sS -X POST "$API/jobs" -H 'content-type: application/json' -d '{
  "task": "resize_image",
  "payload": {
    "url": "https://example.com/image.png",
    "width": 800,
    "height": 600
  }
}'
```

**Check status**

```bash
curl -sS "$API/jobs/<job_id>"
```

Allowed tasks: `resize_image`, `echo`, `crash_me`.

## Repository layout

```
terraform/          # Modules: vpc, eks, queue, storage, iam, lambda_api, alarms, ecr
lambda/             # Job router (validate, enqueue, GET status)
worker/             # Containerised SQS consumer (Pillow resize + EMF metrics)
gitops/             # Argo CD Application + Kustomize worker manifests
.github/workflows/  # CI (test + terraform) and deploy (ECR + apply)
docs/               # Architecture, runbook, SLOs
scripts/            # demo.sh, cost_estimate.sh
tests/              # Unit tests for Lambda + worker
```

## Proof of operation

Historical console evidence (queue depth, DLQ, EKS, worker logs) lives under [`screenshots/`](screenshots/):

| Screenshot | What it shows |
|------------|---------------|
| `EKS_Overview.png` / `EKS_Resources.png` | Cluster and Fargate workloads |
| `JobQueueMetrics.png` / `CloudWatch_JobQueue.png` | Queue depth under load |
| `DLQMetrics.png` / `CloudWatch_DLQ.png` | Poison messages after retries |
| `LambdaMetrics.png` | Intake Lambda invocations |
| `WorkerLogs.png` | Worker processing logs |

## CI/CD

- **CI** (PRs): `ruff` + `pytest`, `terraform fmt/validate`, optional `terraform plan` via GitHub OIDC (`vars.AWS_ROLE_ARN`)
- **Deploy** (main): Terraform apply → build/push worker to ECR → update GitOps manifests → kubectl/Argo sync

## License

MIT (portfolio project).
