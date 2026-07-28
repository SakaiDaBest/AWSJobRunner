# Operational runbook

## Deploy from scratch

```bash
# 1. Bootstrap remote state (once per account)
cd terraform/bootstrap
terraform init && terraform apply
# Copy backend block from output into ../versions.tf (or use -backend-config)

# 2. Provision platform
cd ..
cp terraform.tfvars.example terraform.tfvars
terraform init
terraform apply

# 3. Build & push worker image
aws ecr get-login-password --region ap-southeast-1 \
  | docker login --username AWS --password-stdin "$(terraform output -raw ecr_repository_url | cut -d/ -f1)"
docker build -t "$(terraform output -raw ecr_repository_url):latest" ../worker
docker push "$(terraform output -raw ecr_repository_url):latest"

# 4. Configure kubectl and apply workers (or rely on Argo CD)
eval "$(terraform output -raw configure_kubectl)"
kubectl apply -k ../gitops/apps/job-worker/

# 5. Optional: install Argo CD and sync
kubectl apply -f ../gitops/argocd/namespace.yaml
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
# Wait for pods, then:
kubectl apply -f ../gitops/argocd/application.yaml
```

## Demo flows

```bash
export API="$(cd terraform && terraform output -raw api_endpoint)"
./scripts/demo.sh
```

### Happy path
- `POST /jobs` with `task=echo` or `resize_image`
- Poll `GET /jobs/{job_id}` until `status=completed`
- Inspect S3 `results/` prefix and CloudWatch Logs

### Scale-to-zero
1. Drain the queue and wait for KEDA `cooldownPeriod` (300s)
2. `kubectl get deploy job-worker` → replicas `0`
3. Burst 20 jobs via `scripts/demo.sh --load`
4. Watch pods scale up from queue depth (1 pod / 5 messages)

### DLQ / poison pill
```bash
curl -sS -X POST "$API/jobs" -H 'content-type: application/json' \
  -d '{"task":"crash_me","payload":{}}'
```
After 3 receives, the message lands in the DLQ and `*-dlq-not-empty` fires.

## Alarms

| Alarm | Meaning | Action |
|-------|---------|--------|
| `*-dlq-not-empty` | Poison / persistent failures | Inspect DLQ body, fix worker, redrive |
| `*-queue-backlog-high` | Depth > 50 (SLO pressure) | Raise `maxReplicaCount` or investigate stuck workers |
| `*-job-failures` | EMF `JobsFailed` spike | Check worker logs by `job_id` / `correlation_id` |

## IAM model

- **Lambda**: `sqs:SendMessage` on job queue + DynamoDB put/get/update on status table + logs
- **Worker IRSA**: receive/delete on queue, S3 get/put on results bucket, DynamoDB updates, `PutMetricData` to `AWSJobRunner`
- **KEDA IRSA**: `sqs:GetQueueAttributes` only

No `*FullAccess` managed policies.

## Tear down

```bash
cd terraform
kubectl delete -k ../gitops/apps/job-worker/ || true
terraform destroy
```
