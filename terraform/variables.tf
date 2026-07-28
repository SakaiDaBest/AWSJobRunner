variable "aws_region" {
  description = "AWS region for all resources"
  type        = string
  default     = "ap-southeast-1"
}

variable "project" {
  description = "Project name used for tagging and naming"
  type        = string
  default     = "awsjobrunner"
}

variable "environment" {
  description = "Environment name (dev, prod)"
  type        = string
  default     = "dev"
}

variable "cluster_name" {
  description = "EKS cluster name"
  type        = string
  default     = "job-runner"
}

variable "vpc_cidr" {
  description = "CIDR for the VPC"
  type        = string
  default     = "10.42.0.0/16"
}

variable "enable_keda" {
  description = "Install KEDA via Helm after cluster creation"
  type        = bool
  default     = true
}

variable "worker_image_tag" {
  description = "ECR image tag for the job worker (overridden by CI)"
  type        = string
  default     = "latest"
}

variable "job_visibility_timeout" {
  description = "SQS visibility timeout in seconds (1.5x max job duration)"
  type        = number
  default     = 90
}

variable "max_receive_count" {
  description = "Receives before message moves to DLQ"
  type        = number
  default     = 3
}
