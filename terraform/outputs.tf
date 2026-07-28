output "account_id" {
  value = local.account_id
}

output "api_endpoint" {
  description = "HTTP API base URL (POST /jobs, GET /jobs/{job_id})"
  value       = module.lambda_api.api_endpoint
}

output "queue_url" {
  value = module.queue.queue_url
}

output "dlq_url" {
  value = module.queue.dlq_url
}

output "results_bucket" {
  value = module.storage.bucket_name
}

output "job_status_table" {
  value = module.storage.table_name
}

output "ecr_repository_url" {
  value = module.ecr.repository_url
}

output "eks_cluster_name" {
  value = module.eks.cluster_name
}

output "worker_role_arn" {
  value = module.iam.worker_role_arn
}

output "keda_role_arn" {
  value = module.iam.keda_role_arn
}

output "oidc_provider_arn" {
  value = module.eks.oidc_provider_arn
}

output "configure_kubectl" {
  value = "aws eks update-kubeconfig --name ${module.eks.cluster_name} --region ${var.aws_region}"
}
