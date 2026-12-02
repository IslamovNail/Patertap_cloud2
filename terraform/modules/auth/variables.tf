variable "name_prefix" {
  description = "Prefix for resource names, e.g. patertap-dev"
  type        = string
}

variable "app_url" {
  description = "Public URL of the site (login redirects back here)"
  type        = string
}

variable "site_bucket" {
  description = "S3 bucket of the site (config.json is written there)"
  type        = string
}

variable "api_id" {
  description = "HTTP API id"
  type        = string
}

variable "integration_id" {
  description = "Lambda integration id of the HTTP API"
  type        = string
}

variable "protected_routes" {
  description = "Routes that require a signed-in user"
  type        = list(string)
  default     = ["POST /api/listings", "POST /api/roommates", "POST /api/inquiries", "POST /api/ai"]
}

variable "deletion_protection" {
  description = "Protect the user pool from deletion"
  type        = bool
  default     = false
}
