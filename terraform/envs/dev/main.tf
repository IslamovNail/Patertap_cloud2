provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "PaterTap"
      Environment = var.environment
      ManagedBy   = "Terraform"
    }
  }
}

locals {
  name_prefix = "patertap-${var.environment}"
  repo_root   = "${path.module}/../../.."
}

module "database" {
  source              = "../../modules/database"
  name_prefix         = local.name_prefix
  seed_dir            = "${local.repo_root}/data"
  seed_demo_data      = var.seed_demo_data
  enable_pitr         = var.environment == "prod"
  deletion_protection = var.environment == "prod"
}

module "backend" {
  source             = "../../modules/backend"
  name_prefix        = local.name_prefix
  environment        = var.environment
  source_dir         = "${local.repo_root}/backend"
  table_names        = module.database.table_names
  table_arns         = module.database.table_arns
  gemini_model       = var.gemini_model
  ai_daily_limit     = var.ai_daily_limit
  ai_ip_hourly_limit = var.ai_ip_hourly_limit
}

module "frontend" {
  source      = "../../modules/frontend"
  name_prefix = local.name_prefix
  site_dir    = "${local.repo_root}/frontend"
  api_domain  = module.backend.api_domain
}

module "auth" {
  source              = "../../modules/auth"
  name_prefix         = local.name_prefix
  app_url             = module.frontend.url
  site_bucket         = module.frontend.bucket_name
  api_id              = module.backend.api_id
  integration_id      = module.backend.integration_id
  deletion_protection = var.environment == "prod"
}

module "monitoring" {
  source             = "../../modules/monitoring"
  name_prefix        = local.name_prefix
  environment        = var.environment
  alert_email        = var.alert_email
  function_name      = module.backend.function_name
  api_id             = module.backend.api_id
  listings_table     = module.database.table_names["listings"]
  monthly_budget_usd = var.monthly_budget_usd
}
