variable "name_prefix" {
  description = "Prefix for resource names, e.g. patertap-dev"
  type        = string
}

variable "environment" {
  description = "dev or prod (dimension of custom metrics)"
  type        = string
}

variable "alert_email" {
  description = "E-mail for alarms and budget notifications"
  type        = string
}

variable "function_name" {
  description = "Lambda function to watch"
  type        = string
}

variable "api_id" {
  description = "HTTP API id to watch"
  type        = string
}

variable "listings_table" {
  description = "DynamoDB listings table name"
  type        = string
}

variable "p95_threshold_ms" {
  description = "Alarm threshold for Lambda p95 duration"
  type        = number
  default     = 8000
}

variable "monthly_budget_usd" {
  description = "Monthly AWS budget in USD (0 = no budget)"
  type        = number
  default     = 5
}
