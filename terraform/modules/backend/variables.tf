variable "name_prefix" {
  description = "Prefix for resource names, e.g. patertap-dev"
  type        = string
}

variable "environment" {
  description = "dev or prod"
  type        = string
}

variable "source_dir" {
  description = "Folder with the Lambda source code (backend/)"
  type        = string
}

variable "table_names" {
  description = "Map with keys listings, roommates, inquiries, usage"
  type        = map(string)
}

variable "table_arns" {
  description = "Table and index ARNs the Lambda may access"
  type        = list(string)
}

variable "gemini_model" {
  description = "Gemini model id"
  type        = string
  default     = "gemini-3.5-flash-lite"
}

variable "gemini_thinking_budget" {
  description = "Gemini thinkingBudget: \"0\" = no thinking (fast, for 2.5-flash), \"\" = model default (use for models that reject 0)"
  type        = string
  default     = ""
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

variable "write_ip_hourly_limit" {
  description = "Max new listings/profiles/inquiries per hour from one IP"
  type        = number
  default     = 30
}

variable "throttle_rate" {
  description = "API Gateway steady-state requests per second"
  type        = number
  default     = 20
}

variable "throttle_burst" {
  description = "API Gateway burst limit"
  type        = number
  default     = 40
}

variable "memory_mb" {
  description = "Lambda memory, MB"
  type        = number
  default     = 256
}

variable "timeout_s" {
  description = "Lambda timeout, seconds (API Gateway max is 30)"
  type        = number
  default     = 28
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention"
  type        = number
  default     = 14
}

variable "require_auth" {
  description = "Lambda rejects write/AI requests without Cognito claims (defence in depth)"
  type        = bool
  default     = true
}
