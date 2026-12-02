output "api_endpoint" {
  description = "Direct API Gateway URL"
  value       = aws_apigatewayv2_api.http.api_endpoint
}

output "api_domain" {
  description = "API Gateway host name (CloudFront origin)"
  value       = replace(aws_apigatewayv2_api.http.api_endpoint, "https://", "")
}

output "api_id" {
  description = "HTTP API id (for metrics)"
  value       = aws_apigatewayv2_api.http.id
}

output "function_name" {
  description = "Lambda function name"
  value       = aws_lambda_function.api.function_name
}

output "lambda_role_arn" {
  description = "IAM role used by Lambda"
  value       = aws_iam_role.lambda.arn
}

output "lambda_log_group" {
  description = "CloudWatch log group of the Lambda"
  value       = aws_cloudwatch_log_group.lambda.name
}

output "gemini_key_parameter" {
  description = "SSM parameter that must hold the Gemini API key"
  value       = aws_ssm_parameter.gemini_key.name
}

output "integration_id" {
  description = "Lambda integration id (used by protected routes in the auth module)"
  value       = aws_apigatewayv2_integration.lambda.id
}
