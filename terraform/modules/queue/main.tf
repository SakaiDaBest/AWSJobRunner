variable "name_prefix" {
  type = string
}

variable "visibility_timeout_seconds" {
  type = number
}

variable "max_receive_count" {
  type = number
}

resource "aws_sqs_queue" "dlq" {
  name                      = "${var.name_prefix}-job-queue-dlq"
  message_retention_seconds = 1209600

  tags = {
    Name = "${var.name_prefix}-job-queue-dlq"
  }
}

resource "aws_sqs_queue" "jobs" {
  name                       = "${var.name_prefix}-job-queue"
  visibility_timeout_seconds = var.visibility_timeout_seconds
  receive_wait_time_seconds  = 20
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dlq.arn
    maxReceiveCount     = var.max_receive_count
  })

  tags = {
    Name = "${var.name_prefix}-job-queue"
  }
}

output "queue_url" {
  value = aws_sqs_queue.jobs.url
}

output "queue_arn" {
  value = aws_sqs_queue.jobs.arn
}

output "queue_name" {
  value = aws_sqs_queue.jobs.name
}

output "dlq_url" {
  value = aws_sqs_queue.dlq.url
}

output "dlq_arn" {
  value = aws_sqs_queue.dlq.arn
}

output "dlq_name" {
  value = aws_sqs_queue.dlq.name
}
