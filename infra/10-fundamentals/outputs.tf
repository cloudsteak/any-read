output "frontend_url" {
  description = "Add this as an Authorized JavaScript origin of the Google OAuth client."
  value       = google_cloud_run_v2_service.frontend.uri
}

output "backend_url" {
  description = "Backend base URL. The frontend receives it as API_BASE_URL."
  value       = google_cloud_run_v2_service.backend.uri
}

output "artifact_registry" {
  description = "Docker repository for the backend and frontend images."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}"
}

output "backend_service_account" {
  value = google_service_account.backend.email
}

output "data_bucket" {
  value = google_storage_bucket.data.name
}

output "firestore_database" {
  value = google_firestore_database.app.name
}
