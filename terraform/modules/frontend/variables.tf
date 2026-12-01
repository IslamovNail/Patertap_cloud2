variable "name_prefix" {
  description = "Prefix for resource names, e.g. patertap-dev"
  type        = string
}

variable "site_dir" {
  description = "Folder with static files (frontend/)"
  type        = string
}

variable "api_domain" {
  description = "API Gateway host name used as the /api/* origin"
  type        = string
}

variable "price_class" {
  description = "CloudFront price class"
  type        = string
  default     = "PriceClass_100"
}
