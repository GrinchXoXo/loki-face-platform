variable "account_id" {
  type = string
}

variable "zone_id" {
  type        = string
  default     = ""
  description = "Leave empty to stay on the free *.workers.dev subdomain."
}

variable "hostname" {
  type    = string
  default = ""
}

variable "worker_name" {
  type    = string
  default = "loki-face-site"
}
