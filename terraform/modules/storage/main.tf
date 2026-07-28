variable "name_prefix" {
  type = string
}

variable "account_id" {
  type = string
}

resource "aws_s3_bucket" "results" {
  bucket = "${var.name_prefix}-results-${var.account_id}"

  tags = {
    Name = "${var.name_prefix}-results"
  }
}

resource "aws_s3_bucket_versioning" "results" {
  bucket = aws_s3_bucket.results.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "results" {
  bucket = aws_s3_bucket.results.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "results" {
  bucket                  = aws_s3_bucket.results.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "results" {
  bucket = aws_s3_bucket.results.id

  rule {
    id     = "expire-old-results"
    status = "Enabled"

    filter {
      prefix = "results/"
    }

    expiration {
      days = 90
    }
  }
}

resource "aws_dynamodb_table" "job_status" {
  name         = "${var.name_prefix}-job-status"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "job_id"

  attribute {
    name = "job_id"
    type = "S"
  }

  tags = {
    Name = "${var.name_prefix}-job-status"
  }
}

output "bucket_name" {
  value = aws_s3_bucket.results.bucket
}

output "bucket_arn" {
  value = aws_s3_bucket.results.arn
}

output "table_name" {
  value = aws_dynamodb_table.job_status.name
}

output "table_arn" {
  value = aws_dynamodb_table.job_status.arn
}
