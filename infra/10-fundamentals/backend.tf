terraform {
  # The bucket is created by ../00-remote-state. It is not named here, so one copy of the code
  # serves any project. Pass it at init: tofu init -backend-config=backend.hcl
  # (see backend.hcl.example). The GitHub workflow passes the same two values.
  backend "gcs" {}
}
