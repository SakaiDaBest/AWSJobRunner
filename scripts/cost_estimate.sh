#!/usr/bin/env bash
# Estimate idle vs under-load monthly Fargate cost (rough, for portfolio narrative).
set -euo pipefail

# Fargate Linux/ARM-ish ballpark in ap-southeast-1 (update from AWS pricing page).
# Values are illustrative for capacity planning discussion, not a quote.
VCPU_HOUR="${VCPU_HOUR:-0.04048}"
MEM_GB_HOUR="${MEM_GB_HOUR:-0.004445}"
REQUEST_VCPU="${REQUEST_VCPU:-0.25}"
REQUEST_MEM_GB="${REQUEST_MEM_GB:-0.5}"
MAX_PODS="${MAX_PODS:-10}"
HOURS_PER_MONTH=730

pod_hour_cost=$(python3 - <<EOF
print(${REQUEST_VCPU} * ${VCPU_HOUR} + ${REQUEST_MEM_GB} * ${MEM_GB_HOUR})
EOF
)

idle_cost=0
steady_1=$(python3 -c "print(round($pod_hour_cost * $HOURS_PER_MONTH, 2))")
spike_10=$(python3 -c "print(round($pod_hour_cost * $HOURS_PER_MONTH * $MAX_PODS, 2))")

cat <<EOF
AWSJobRunner capacity / cost narrative (estimate)
================================================
Per-pod hourly:  \$${pod_hour_cost}  (${REQUEST_VCPU} vCPU, ${REQUEST_MEM_GB} GB)
Idle (KEDA min=0): \$${idle_cost} / month for workers
Steady (1 pod always): ~\$${steady_1} / month
Peak (10 pods always): ~\$${spike_10} / month

Design intent:
  - Scale to zero when the queue is empty (cooldown 300s)
  - Cap blast radius at ${MAX_PODS} pods
  - Pay for control plane + NAT + Lambda/API/SQS/S3/DDB separately

Tag resources with Project=awsjobrunner for Cost Explorer.
EOF
