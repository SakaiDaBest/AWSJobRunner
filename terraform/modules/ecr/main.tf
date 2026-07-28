variable "name_prefix" {
  type = string
}

resource "aws_ecr_repository" "worker" {
  name                 = "${var.name_prefix}-job-worker"
  image_tag_mutability = "MUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "AES256"
  }

  tags = {
    Name = "${var.name_prefix}-job-worker"
  }
}

resource "aws_ecr_lifecycle_policy" "worker" {
  repository = aws_ecr_repository.worker.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Keep last 10 images"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 10
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}

output "repository_url" {
  value = aws_ecr_repository.worker.repository_url
}

output "repository_arn" {
  value = aws_ecr_repository.worker.arn
}

output "repository_name" {
  value = aws_ecr_repository.worker.name
}
