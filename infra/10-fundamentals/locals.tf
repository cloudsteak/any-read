data "google_project" "this" {
  project_id = var.project_id
}

locals {
  services = toset([
    "run.googleapis.com",
    "artifactregistry.googleapis.com",
    "firestore.googleapis.com",
    "storage.googleapis.com",
    "iam.googleapis.com",
    "texttospeech.googleapis.com",
    "aiplatform.googleapis.com",
  ])
  labels = {
    app = "any-read"
  }

  # Cloud Run v2 URLs are SERVICE-PROJECTNUMBER.REGION.run.app. Computing them here lets the
  # backend know the frontend origin and the frontend know the backend URL without a cycle.
  backend_url     = "https://any-read-backend-${data.google_project.this.number}.${var.region}.run.app"
  frontend_url    = "https://any-read-frontend-${data.google_project.this.number}.${var.region}.run.app"
  allowed_origins = join(",", concat([local.frontend_url], var.extra_allowed_origins))
}
