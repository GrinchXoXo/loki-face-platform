module "media" {
  source      = "../../modules/b2-media-bucket"
  bucket_name = var.media_bucket_name
}

module "site" {
  source     = "../../modules/cloudflare-site"
  account_id = var.cloudflare_account_id
  zone_id    = var.cloudflare_zone_id
  hostname   = var.site_hostname
}
