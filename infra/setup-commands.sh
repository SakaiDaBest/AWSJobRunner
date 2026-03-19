#!/bin/bash

# --- 1. Infrastructure (S3 & DynamoDB) ---
aws s3 mb s3://job-runner-results-116066778375 --region ap-southeast-1
aws dynamodb create-table \
  --table-name job-status \
  --attribute-definitions AttributeName=job_id,AttributeType=S \
  --key-schema AttributeName=job_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --region ap-southeast-1

# --- 2. Queues (Main & DLQ) ---
aws sqs create-queue --queue-name job-queue-dlq --region ap-southeast-1
DLQ_ARN=$(aws sqs get-queue-attributes --queue-url https://sqs.ap-southeast-1.amazonaws.com/116066778375/job-queue-dlq --attribute-names QueueArn --query 'Attributes.QueueArn' --output text)

aws sqs create-queue --queue-name job-queue --region ap-southeast-1 \
  --attributes "{\"RedrivePolicy\":\"{\\\"deadLetterTargetArn\\\":\\\"$DLQ_ARN\\\",\\\"maxReceiveCount\\\":\\\"3\\\"}\"}"

# --- 3. Compute (EKS Cluster & Fargate) ---
eksctl create cluster --name job-runner-cluster --region ap-southeast-1 --fargate
eksctl create fargateprofile --cluster job-runner-cluster --name worker-profile --namespace default

# --- 4. IAM & Permissions ---
# Create OIDC Provider for KEDA/Worker
eksctl utils associate-iam-oidc-provider --cluster job-runner-cluster --approve

# Worker Role & Policies
eksctl create iamserviceaccount \
  --name job-worker-sa \
  --namespace default \
  --cluster job-runner-cluster \
  --role-name job-worker-role \
  --attach-policy-arn arn:aws:iam::aws:policy/AmazonSQSFullAccess \
  --attach-policy-arn arn:aws:iam::aws:policy/AmazonS3FullAccess \
  --attach-policy-arn arn:aws:iam::aws:policy/AmazonDynamoDBFullAccess \
  --approve

# --- 5. Observability (Alarms) ---
aws cloudwatch put-metric-alarm \
  --alarm-name "job-dlq-not-empty" \
  --metric-name ApproximateNumberOfMessagesVisible \
  --namespace AWS/SQS \
  --dimensions Name=QueueName,Value=job-queue-dlq \
  --statistic Sum --period 60 --threshold 1 \
  --comparison-operator GreaterThanOrEqualToThreshold --evaluation-periods 1
