# One Docker repository holds both images: .../any-read/backend and .../any-read/frontend.
resource "google_artifact_registry_repository" "images" {
  project       = var.project_id
  location      = var.region
  repository_id = "any-read"
  format        = "DOCKER"
  description   = "Images for the Any-Read backend and frontend."
  labels        = local.labels

  depends_on = [google_project_service.required]
}
