# The Worker's code and static assets are deployed by CI with `wrangler deploy` (web/).
# Terraform owns only the binding of a custom hostname, so code deploys stay fast and infra stays declarative.
resource "cloudflare_workers_custom_domain" "site" {
  count       = var.zone_id != "" && var.hostname != "" ? 1 : 0
  account_id  = var.account_id
  zone_id     = var.zone_id
  hostname    = var.hostname
  service     = var.worker_name
  environment = "production"
}
