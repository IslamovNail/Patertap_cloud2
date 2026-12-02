# Amazon Cognito: registration / login page hosted by AWS + JWT check in API Gateway.
# Reading the catalog stays public; creating listings, profiles, inquiries and asking the AI need a login.

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

resource "aws_cognito_user_pool" "users" {
  name                     = "${var.name_prefix}-users"
  username_attributes      = ["email"]
  auto_verified_attributes = ["email"]
  deletion_protection      = var.deletion_protection ? "ACTIVE" : "INACTIVE"

  password_policy {
    minimum_length    = 8
    require_lowercase = true
    require_numbers   = true
    require_symbols   = false
    require_uppercase = false
  }

  account_recovery_setting {
    recovery_mechanism {
      name     = "verified_email"
      priority = 1
    }
  }

  admin_create_user_config {
    allow_admin_create_user_only = false # users can sign up themselves
  }

  verification_message_template {
    default_email_option = "CONFIRM_WITH_CODE"
    email_subject        = "PaterTap: код подтверждения"
    email_message        = "Ваш код подтверждения PaterTap: {####}"
  }
}

# Login page address: https://<prefix>.auth.<region>.amazoncognito.com
resource "aws_cognito_user_pool_domain" "login" {
  domain       = "${var.name_prefix}-${data.aws_caller_identity.current.account_id}"
  user_pool_id = aws_cognito_user_pool.users.id
}

resource "aws_cognito_user_pool_client" "web" {
  name                                 = "${var.name_prefix}-web"
  user_pool_id                         = aws_cognito_user_pool.users.id
  generate_secret                      = false # browser app: Authorization Code + PKCE, no secret
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid", "email", "profile"]
  supported_identity_providers         = ["COGNITO"]
  callback_urls                        = ["${var.app_url}/"]
  logout_urls                          = ["${var.app_url}/"]
  explicit_auth_flows                  = ["ALLOW_USER_SRP_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"]
  prevent_user_existence_errors        = "ENABLED"
  id_token_validity                    = 60
  access_token_validity                = 60
  refresh_token_validity               = 30
  token_validity_units {
    id_token      = "minutes"
    access_token  = "minutes"
    refresh_token = "days"
  }
}

resource "aws_apigatewayv2_authorizer" "cognito" {
  api_id           = var.api_id
  name             = "${var.name_prefix}-cognito"
  authorizer_type  = "JWT"
  identity_sources = ["$request.header.Authorization"]

  jwt_configuration {
    audience = [aws_cognito_user_pool_client.web.id]
    issuer   = "https://${aws_cognito_user_pool.users.endpoint}"
  }
}

# Exact routes are more specific than "ANY /api/{proxy+}", so these POSTs always go through the authorizer
resource "aws_apigatewayv2_route" "protected" {
  for_each           = toset(var.protected_routes)
  api_id             = var.api_id
  route_key          = each.value
  target             = "integrations/${var.integration_id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.cognito.id
}

# Public settings for the frontend (no secrets here)
resource "aws_s3_object" "config" {
  bucket        = var.site_bucket
  key           = "config.json"
  content_type  = "application/json"
  cache_control = "public, max-age=60"
  content = jsonencode({
    auth = {
      domain   = "https://${aws_cognito_user_pool_domain.login.domain}.auth.${data.aws_region.current.name}.amazoncognito.com"
      clientId = aws_cognito_user_pool_client.web.id
    }
  })
}
