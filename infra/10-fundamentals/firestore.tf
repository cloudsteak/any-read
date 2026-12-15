# Metadata only: tenants/<tenant>/documents/<id> and tenants/<tenant>/usage/<day>.
resource "google_firestore_database" "app" {
  project                           = var.project_id
  name                              = var.firestore_database_id
  location_id                       = var.region
  type                              = "FIRESTORE_NATIVE"
  delete_protection_state           = "DELETE_PROTECTION_ENABLED"
  deletion_policy                   = "ABANDON"
  point_in_time_recovery_enablement = "POINT_IN_TIME_RECOVERY_DISABLED"

  depends_on = [google_project_service.required]

  timeouts {
    create = "20m"
  }
}
