variable "project_id" {
  type        = string
  description = "Existing Google Cloud project. This stack does not create a project."

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id))
    error_message = "project_id must be a Google Cloud project id."
  }
}

variable "region" {
  type        = string
  description = "Region for Cloud Run, Artifact Registry, Firestore and the data bucket."
  default     = "europe-west1"
}

variable "google_client_id" {
  type        = string
  description = "Google OAuth web client id (created by hand, see docs/mvp-setup.md). Not a secret. The backend only accepts ID tokens issued for this client."
  default     = ""
}

variable "tts_provider" {
  type        = string
  description = "Speech model: chirp3hd (Cloud Text-to-Speech) or gemini (Vertex AI)."
  default     = "chirp3hd"

  validation {
    condition     = contains(["chirp3hd", "gemini"], var.tts_provider)
    error_message = "tts_provider must be chirp3hd or gemini."
  }
}

variable "vertex_location" {
  type        = string
  description = "Vertex AI location used when tts_provider is gemini."
  default     = "us-central1"
}

variable "gemini_tts_model" {
  type        = string
  description = "Vertex AI model id used when tts_provider is gemini."
  default     = "gemini-2.5-flash-tts"
}

variable "daily_char_limit" {
  type        = number
  description = "Characters one tenant may send to speech synthesis per day (cost guard). 60000 is about 65 minutes of audio, roughly $2 of Chirp 3 HD per tenant per day at most. Sign-up is open to anyone, so keep this low."
  default     = 60000
}

variable "audio_retention_days" {
  type        = number
  description = "Generated audio is deleted from the bucket after this many days. It is generated again on demand."
  default     = 90
}

variable "extra_allowed_origins" {
  type        = list(string)
  description = "Extra browser origins the backend accepts (a custom domain in front of the frontend)."
  default     = []
}

variable "allow_unauthenticated" {
  type        = bool
  description = "Let the public internet reach both Cloud Run services. The backend checks the Google ID token itself."
  default     = true
}

variable "backend_image" {
  type        = string
  description = "Image for the first backend revision. Later deploys are done by the workflow and ignored here."
  default     = "us-docker.pkg.dev/cloudrun/container/hello"
}

variable "frontend_image" {
  type        = string
  description = "Image for the first frontend revision. Later deploys are done by the workflow and ignored here."
  default     = "us-docker.pkg.dev/cloudrun/container/hello"
}

variable "firestore_database_id" {
  type        = string
  description = "Named Firestore database. Avoids the (default) database, which an existing project may already use."
  default     = "any-read"
}
