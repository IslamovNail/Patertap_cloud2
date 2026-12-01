# One-time setup: S3 bucket for remote Terraform state of dev and prod.
# Its own tiny state stays local (terraform.tfstate here is git-ignored).
terraform {
  required_version = ">= 1.10.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
  }
}

variable "aws_region" {
  description = "Region of the state bucket (must match backend.tf in envs)"
  type        = string
  default     = "eu-central-1"
}

provider "aws" {
  region = var.aws_region
  default_tags {
    tags = { Project = "PaterTap", ManagedBy = "Terraform", Purpose = "terraform-state" }
  }
}

resource "aws_s3_bucket" "state" {
  bucket_prefix = "patertap-tfstate-"
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

output "state_bucket" {
  description = "Bucket for remote state"
  value       = aws_s3_bucket.state.bucket
}

output "next_step" {
  description = "Command to run in terraform/envs/dev"
  value       = "terraform init -backend-config=\"bucket=${aws_s3_bucket.state.bucket}\""
}
