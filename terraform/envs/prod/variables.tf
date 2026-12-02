variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "eu-central-1"
}

variable "environment" {
  description = "Environment name"
  type        = string
  default     = "prod"

  validation {
    condition     = contains(["dev", "prod"], var.environment)
    error_message = "environment must be dev or prod."
  }
}

variable "alert_email" {
  description = "E-mail for alarms and budget notifications (confirm the SNS letter!)"
  type        = string

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.alert_email))
    error_message = "alert_email must be a valid e-mail."
  }
}

variable "gemini_model" {
  description = "Gemini model id"
  type        = string
  default     = "gemini-3.5-flash-lite"
}

variable "ai_daily_limit" {
  description = "Max AI requests per day for the whole service"
  type        = number
  default     = 300
}

variable "ai_ip_hourly_limit" {
  description = "Max AI requests per hour from one IP"
  type        = number
  default     = 60
}

variable "monthly_budget_usd" {
  description = "Monthly AWS budget, USD"
  type        = number
  default     = 5
}

variable "seed_demo_data" {
  description = "Load demo listings and roommates from data/"
  type        = bool
  default     = true
}
