terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
    null = {
      source  = "hashicorp/null"
      version = "~> 3.2"
    }
    local = {
      source  = "hashicorp/local"
      version = "~> 2.5"
    }
  }

  # After running terraform/bootstrap, uncomment and fill in values
  # (or pass via -backend-config):
  #
  # backend "s3" {
  #   bucket         = "awsjobrunner-tfstate-<ACCOUNT_ID>"
  #   key            = "awsjobrunner/terraform.tfstate"
  #   region         = "ap-southeast-1"
  #   dynamodb_table = "awsjobrunner-tf-lock"
  #   encrypt        = true
  # }
}
