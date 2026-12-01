# Private bucket for Studio inputs/outputs. Live-session reference photos are NEVER stored:
# they stay on the phone and in GPU memory for one session.
resource "b2_bucket" "media" {
  bucket_name = var.bucket_name
  bucket_type = "allPrivate"

  default_server_side_encryption {
    mode      = "SSE-B2"
    algorithm = "AES256"
  }

  lifecycle_rules {
    file_name_prefix              = "face/uploads/"
    days_from_uploading_to_hiding = var.upload_days
    days_from_hiding_to_deleting  = 1
  }

  lifecycle_rules {
    file_name_prefix              = "face/studio/"
    days_from_uploading_to_hiding = var.studio_output_days
    days_from_hiding_to_deleting  = 1
  }

  cors_rules {
    cors_rule_name  = "app-presigned-put"
    allowed_origins = ["*"]
    allowed_operations = [
      "s3_put",
      "s3_get",
    ]
    allowed_headers = ["content-type"]
    max_age_seconds = 3600
  }
}
# Application keys are created by hand, scoped to this bucket and the face/ prefix:
# a key created here would live in Terraform state.
