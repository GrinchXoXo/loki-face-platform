variable "media_bucket_name" { type = string }
variable "cloudflare_account_id" { type = string }
variable "cloudflare_zone_id" {
  type    = string
  default = ""
}
variable "site_hostname" {
  type    = string
  default = ""
}
