variable "name_prefix" {
  description = "Prefix for resource names, e.g. patertap-dev"
  type        = string
}

variable "seed_dir" {
  description = "Folder with listings.json and roommates.json"
  type        = string
}

variable "seed_demo_data" {
  description = "Load demo listings and roommate profiles"
  type        = bool
  default     = true
}

variable "enable_pitr" {
  description = "Point-in-time recovery (backups) for tables"
  type        = bool
  default     = false
}

variable "deletion_protection" {
  description = "Protect tables from deletion"
  type        = bool
  default     = false
}
