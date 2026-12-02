# Lambda (Python API) + API Gateway HTTP API + SSM secret + logs

data "archive_file" "lambda" {
  type        = "zip"
  source_dir  = var.source_dir
  output_path = "${path.root}/.build/${var.name_prefix}-api.zip"
}

# Gemini API key. Terraform creates a placeholder only; the real key is put with
# `aws ssm put-parameter ... --overwrite`, so it is never stored in git or in terraform state.
resource "aws_ssm_parameter" "gemini_key" {
  name        = "/${var.name_prefix}/gemini-api-key"
  description = "Gemini API key for PaterTap AI assistant"
  type        = "SecureString"
  value       = "not-set"

  lifecycle {
    ignore_changes = [value]
  }
}

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${var.name_prefix}-api"
  retention_in_days = var.log_retention_days
}

resource "aws_cloudwatch_log_group" "api_access" {
  name              = "/aws/apigateway/${var.name_prefix}-http-api"
  retention_in_days = var.log_retention_days
}

data "aws_iam_policy_document" "assume_lambda" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "lambda" {
  name               = "${var.name_prefix}-api-lambda"
  assume_role_policy = data.aws_iam_policy_document.assume_lambda.json
}

# Least privilege: only its own log group, only 4 tables, only one parameter
data "aws_iam_policy_document" "lambda" {
  statement {
    sid       = "WriteOwnLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.lambda.arn}:*"]
  }
  statement {
    sid       = "AppTables"
    actions   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:Query", "dynamodb:Scan"]
    resources = var.table_arns
  }
  statement {
    sid       = "ReadGeminiKey"
    actions   = ["ssm:GetParameter"]
    resources = [aws_ssm_parameter.gemini_key.arn]
  }
}

resource "aws_iam_role_policy" "lambda" {
  name   = "${var.name_prefix}-api-least-privilege"
  role   = aws_iam_role.lambda.id
  policy = data.aws_iam_policy_document.lambda.json
}

resource "aws_lambda_function" "api" {
  function_name    = "${var.name_prefix}-api"
  description      = "PaterTap REST API + AI assistant"
  role             = aws_iam_role.lambda.arn
  runtime          = "python3.12"
  architectures    = ["arm64"]
  handler          = "app.handler"
  filename         = data.archive_file.lambda.output_path
  source_code_hash = data.archive_file.lambda.output_base64sha256
  memory_size      = var.memory_mb
  timeout          = var.timeout_s

  environment {
    variables = {
      ENVIRONMENT            = var.environment
      REQUIRE_AUTH           = var.require_auth ? "true" : "false"
      LISTINGS_TABLE         = var.table_names["listings"]
      ROOMMATES_TABLE        = var.table_names["roommates"]
      INQUIRIES_TABLE        = var.table_names["inquiries"]
      USAGE_TABLE            = var.table_names["usage"]
      GEMINI_KEY_PARAM       = aws_ssm_parameter.gemini_key.name
      GEMINI_MODEL           = var.gemini_model
      GEMINI_THINKING_BUDGET = var.gemini_thinking_budget
      AI_DAILY_LIMIT         = tostring(var.ai_daily_limit)
      AI_IP_HOURLY_LIMIT     = tostring(var.ai_ip_hourly_limit)
      WRITE_IP_HOURLY_LIMIT  = tostring(var.write_ip_hourly_limit)
    }
  }

  depends_on = [aws_cloudwatch_log_group.lambda, aws_iam_role_policy.lambda]
}

resource "aws_apigatewayv2_api" "http" {
  name          = "${var.name_prefix}-http-api"
  protocol_type = "HTTP"
  description   = "PaterTap public API (reached through CloudFront /api/*)"
}

resource "aws_apigatewayv2_integration" "lambda" {
  api_id                 = aws_apigatewayv2_api.http.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 29000
}

resource "aws_apigatewayv2_route" "api" {
  api_id    = aws_apigatewayv2_api.http.id
  route_key = "ANY /api/{proxy+}"
  target    = "integrations/${aws_apigatewayv2_integration.lambda.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.http.id
  name        = "$default"
  auto_deploy = true

  # Throttling protects Lambda, DynamoDB and the Gemini quota from floods
  default_route_settings {
    throttling_rate_limit  = var.throttle_rate
    throttling_burst_limit = var.throttle_burst
  }

  access_log_settings {
    destination_arn = aws_cloudwatch_log_group.api_access.arn
    format = jsonencode({
      requestId = "$context.requestId"
      ip        = "$context.identity.sourceIp"
      method    = "$context.httpMethod"
      path      = "$context.path"
      status    = "$context.status"
      latencyMs = "$context.responseLatency"
      lambdaMs  = "$context.integrationLatency"
      error     = "$context.integrationErrorMessage"
    })
  }
}

resource "aws_lambda_permission" "apigw" {
  statement_id  = "AllowInvokeFromHttpApi"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.http.execution_arn}/*/*"
}
