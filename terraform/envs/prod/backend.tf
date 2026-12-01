# Remote state in S3 (bucket is created by terraform/bootstrap).
# Bucket name is passed at init:  terraform init -backend-config="bucket=<state_bucket>"
terraform {
  backend "s3" {
    key          = "patertap/prod/terraform.tfstate"
    region       = "eu-central-1"
    encrypt      = true
    use_lockfile = true
  }
}
