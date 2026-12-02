output "app_url" {
  description = "Public URL of the application (put it on the title page)"
  value       = module.frontend.url
}

output "api_endpoint" {
  description = "Direct API Gateway endpoint"
  value       = module.backend.api_endpoint
}

output "lambda_function" {
  description = "Lambda function name"
  value       = module.backend.function_name
}

output "tables" {
  description = "DynamoDB tables"
  value       = module.database.table_names
}

output "dashboard_url" {
  description = "CloudWatch dashboard"
  value       = module.monitoring.dashboard_url
}

output "set_gemini_key_command" {
  description = "Run once to store the Gemini key (it never goes to git or state)"
  value       = "aws ssm put-parameter --name ${module.backend.gemini_key_parameter} --type SecureString --overwrite --value <YOUR_GEMINI_KEY>"
}

output "login_url" {
  description = "Cognito hosted login domain"
  value       = module.auth.login_url
}

output "user_pool_id" {
  description = "Cognito user pool (Console: Amazon Cognito -> User pools)"
  value       = module.auth.user_pool_id
}
