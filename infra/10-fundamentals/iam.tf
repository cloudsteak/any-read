resource "google_service_account" "backend" {
  project      = var.project_id
  account_id   = "any-read-backend"
  display_name = "Any-Read backend"
  description  = "Runtime identity of the backend Cloud Run service. No keys are created."

  depends_on = [google_project_service.required]
}

resource "google_service_account" "frontend" {
  project      = var.project_id
  account_id   = "any-read-frontend"
  display_name = "Any-Read frontend"
  description  = "Runtime identity of the frontend Cloud Run service. It has no roles beyond writing logs."

  depends_on = [google_project_service.required]
}

resource "google_project_iam_member" "backend_logs" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.backend.email}"
}

resource "google_project_iam_member" "frontend_logs" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.frontend.email}"
}

# This role covers every Firestore database in the project. The service is expected
# to use only var.firestore_database_id.
resource "google_project_iam_member" "backend_firestore" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = "serviceAccount:${google_service_account.backend.email}"
}

# Gemini speech through Vertex AI. Cloud Text-to-Speech needs only the API to be enabled.
resource "google_project_iam_member" "backend_vertex" {
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${google_service_account.backend.email}"
}

resource "google_storage_bucket_iam_member" "backend_data" {
  bucket = google_storage_bucket.data.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.backend.email}"
}
