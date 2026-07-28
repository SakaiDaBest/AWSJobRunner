# Kubernetes manifests

Worker Deployment / ServiceAccount / KEDA ScaledObject now live under
[`gitops/apps/job-worker/`](../gitops/apps/job-worker/) and are rendered by Terraform
(`local_file` resources in `terraform/main.tf`).

```bash
kubectl apply -k gitops/apps/job-worker/
# or sync via Argo CD: gitops/argocd/application.yaml
```

Legacy IRSA trust examples remain in this folder (`keda-trust.json`) for reference;
authoritative trust policies are created by the Terraform IAM module.
