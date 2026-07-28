# CI secrets / variables

Configure these repository variables for GitHub Actions OIDC deploy:

| Variable | Purpose |
|----------|---------|
| `AWS_ROLE_ARN` | IAM role trustable by `repo:OWNER/AWSJobRunner:*` |
| `AWS_REGION` | Default `ap-southeast-1` |

Trust policy sketch for the deploy role:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Principal": {
      "Federated": "arn:aws:iam::ACCOUNT_ID:oidc-provider/token.actions.githubusercontent.com"
    },
    "Action": "sts:AssumeRoleWithWebIdentity",
    "Condition": {
      "StringEquals": {
        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
      },
      "StringLike": {
        "token.actions.githubusercontent.com:sub": "repo:SakaiDaBest/AWSJobRunner:*"
      }
    }
  }]
}
```

Attach AdministratorAccess only for bootstrap demos; prefer a scoped deploy policy (EKS, ECR, Lambda, SQS, S3, DynamoDB, IAM PassRole for known roles) for production-like posture.
