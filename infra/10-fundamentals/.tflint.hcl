config {
  call_module_type = "local"
  force            = false
}

plugin "terraform" {
  enabled = true
  preset  = "recommended"
}

plugin "google" {
  enabled = true
  version = "0.41.0"
  source  = "github.com/terraform-linters/tflint-ruleset-google"
}

# This root module is split by service (cloudrun.tf, bigquery.tf, ...).
# It is not a reusable child module, so it has no main.tf.
rule "terraform_standard_module_structure" {
  enabled = false
}
