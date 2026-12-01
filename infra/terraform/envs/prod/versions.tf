terraform {
  required_version = ">= 1.6"
  required_providers {
    b2         = { source = "Backblaze/b2", version = "~> 0.9" }
    cloudflare = { source = "cloudflare/cloudflare", version = "~> 4.40" }
  }
  backend "s3" {}
}

provider "b2" {}
provider "cloudflare" {}

# GPU (Modal) has no Terraform provider: apps are deployed by CI with `modal deploy`,
# and the workspace spend limit is set in the Modal dashboard (see docs/infrastructure.md).
# The control plane runs on the Voice platform's VM (loki-voice-platform/infra/terraform).
