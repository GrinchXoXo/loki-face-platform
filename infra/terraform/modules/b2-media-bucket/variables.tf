variable "bucket_name" {
  type = string
}

variable "studio_output_days" {
  type        = number
  default     = 30
  description = "Rendered Studio videos are deleted after this many days."
}

variable "upload_days" {
  type        = number
  default     = 2
  description = "User uploads (driving clips, full-body photos) are deleted soon after the render."
}
