output "user_pool_id" {
  description = "Cognito user pool id"
  value       = aws_cognito_user_pool.users.id
}

output "client_id" {
  description = "App client id (JWT audience)"
  value       = aws_cognito_user_pool_client.web.id
}

output "login_url" {
  description = "Hosted login page domain"
  value       = "https://${aws_cognito_user_pool_domain.login.domain}.auth.${data.aws_region.current.name}.amazoncognito.com"
}
