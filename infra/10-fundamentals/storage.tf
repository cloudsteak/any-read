# Uploaded PDFs' extracted text and generated audio. Every object path starts with the
# tenant id: docs/<tenant>/... and audio/<tenant>/... The bucket is never public.
resource "google_storage_bucket" "data" {
  project                     = var.project_id
  name                        = "${var.project_id}-any-read-data"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false
  labels                      = local.labels

  lifecycle_rule {
    condition {
      age            = var.audio_retention_days
      matches_prefix = ["audio/"]
    }
    action {
      type = "Delete"
    }
  }

  depends_on = [google_project_service.required]
}
