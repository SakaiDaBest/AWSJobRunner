data "aws_caller_identity" "current" {}
data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  name_prefix = "${var.project}-${var.environment}"
  azs         = slice(data.aws_availability_zones.available.names, 0, 2)
  account_id  = data.aws_caller_identity.current.account_id
}

module "vpc" {
  source      = "./modules/vpc"
  name_prefix = local.name_prefix
  vpc_cidr    = var.vpc_cidr
  azs         = local.azs
}

module "storage" {
  source      = "./modules/storage"
  name_prefix = local.name_prefix
  account_id  = local.account_id
}

module "queue" {
  source                     = "./modules/queue"
  name_prefix                = local.name_prefix
  visibility_timeout_seconds = var.job_visibility_timeout
  max_receive_count          = var.max_receive_count
}

module "ecr" {
  source      = "./modules/ecr"
  name_prefix = local.name_prefix
}

module "eks" {
  source             = "./modules/eks"
  name_prefix        = local.name_prefix
  cluster_name       = "${var.cluster_name}-${var.environment}"
  vpc_id             = module.vpc.vpc_id
  private_subnet_ids = module.vpc.private_subnet_ids
}

module "iam" {
  source            = "./modules/iam"
  name_prefix       = local.name_prefix
  oidc_provider_arn = module.eks.oidc_provider_arn
  oidc_provider_url = module.eks.oidc_provider_url
  queue_arn         = module.queue.queue_arn
  dlq_arn           = module.queue.dlq_arn
  bucket_arn        = module.storage.bucket_arn
  table_arn         = module.storage.table_arn
}

module "lambda_api" {
  source          = "./modules/lambda_api"
  name_prefix     = local.name_prefix
  lambda_role_arn = module.iam.lambda_role_arn
  queue_url       = module.queue.queue_url
  table_name      = module.storage.table_name
  aws_region      = var.aws_region
}

module "alarms" {
  source      = "./modules/alarms"
  name_prefix = local.name_prefix
  queue_name  = module.queue.queue_name
  dlq_name    = module.queue.dlq_name
}

# Patch CoreDNS for Fargate (required on EKS Fargate) and install KEDA
resource "null_resource" "cluster_addons" {
  triggers = {
    cluster   = module.eks.cluster_name
    keda_role = module.iam.keda_role_arn
    enable    = var.enable_keda
  }

  provisioner "local-exec" {
    interpreter = ["/bin/bash", "-c"]
    command     = <<-EOT
      set -euo pipefail
      aws eks update-kubeconfig --name "${module.eks.cluster_name}" --region "${var.aws_region}"
      kubectl -n kube-system patch deployment coredns \
        --type json \
        -p='[{"op": "remove", "path": "/spec/template/metadata/annotations/eks.amazonaws.com~1compute-type"}]' \
        || true

      if [[ "${var.enable_keda}" == "true" ]]; then
        helm repo add kedacore https://kedacore.github.io/charts
        helm repo update
        helm upgrade --install keda kedacore/keda \
          --namespace keda --create-namespace \
          --version 2.16.1 \
          --set serviceAccount.operator.annotations.eks\\.amazonaws\\.com/role-arn=${module.iam.keda_role_arn} \
          --wait --timeout 10m
      fi
    EOT
  }

  depends_on = [module.eks, module.iam]
}

# Rendered worker manifests for GitOps / kubectl
resource "local_file" "worker_deployment" {
  filename = "${path.root}/../gitops/apps/job-worker/deployment.yaml"
  content = templatefile("${path.root}/templates/worker-deployment.yaml.tftpl", {
    worker_role_arn = module.iam.worker_role_arn
    image           = "${module.ecr.repository_url}:${var.worker_image_tag}"
    aws_region      = var.aws_region
    queue_url       = module.queue.queue_url
    bucket_name     = module.storage.bucket_name
    table_name      = module.storage.table_name
  })
}

resource "local_file" "scaledobject" {
  filename = "${path.root}/../gitops/apps/job-worker/scaledobject.yaml"
  content = templatefile("${path.root}/templates/scaledobject.yaml.tftpl", {
    queue_url  = module.queue.queue_url
    aws_region = var.aws_region
  })
}

resource "local_file" "kustomization" {
  filename = "${path.root}/../gitops/apps/job-worker/kustomization.yaml"
  content  = <<-EOT
    apiVersion: kustomize.config.k8s.io/v1beta1
    kind: Kustomization
    namespace: default
    resources:
      - deployment.yaml
      - scaledobject.yaml
    commonLabels:
      app.kubernetes.io/name: job-worker
      app.kubernetes.io/part-of: awsjobrunner
  EOT
}
