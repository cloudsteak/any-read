#!/usr/bin/env bash
# Creates the Cloud Storage bucket that holds OpenTofu state, and the service account
# OpenTofu applies as. Then it registers GitHub Actions (../12-oidc) so the pipeline
# can plan and apply. Neither the bucket nor the service account is an OpenTofu resource.
# Checks that gcloud is installed and logged in before it creates anything.
# Same steps as gcp-any-read-tfstate.ps1. The bash shipped with macOS is enough.

set -euo pipefail

# Values come from the environment (see ../env.sh) unless a flag below overrides them.
PROJECT_ID="${PROJECT_ID:-}"
BUCKET_NAME=""
LOCATION="${REGION:-europe-west1}"
GITHUB_REPO="${GITHUB_REPO:-}"

usage() {
  echo "Usage: $0 [--project-id PROJECT] [--bucket-name NAME] [--location REGION] [--github-repo OWNER/NAME]" >&2
  exit 2
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project-id)
      [[ $# -ge 2 && -n "${2:-}" ]] || usage
      PROJECT_ID=$2
      shift 2
      ;;
    --bucket-name)
      [[ $# -ge 2 && -n "${2:-}" ]] || usage
      BUCKET_NAME=$2
      shift 2
      ;;
    --location)
      [[ $# -ge 2 && -n "${2:-}" ]] || usage
      LOCATION=$2
      shift 2
      ;;
    --github-repo)
      [[ $# -ge 2 && -n "${2:-}" ]] || usage
      GITHUB_REPO=$2
      shift 2
      ;;
    -h|--help)
      usage
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      ;;
  esac
done

die() {
  echo "$1" >&2
  exit 1
}

require_commands() {
  local missing="" name
  for name in "$@"; do
    if ! command -v "$name" >/dev/null 2>&1; then
      missing="${missing}${name} "
    fi
  done
  if [[ -n "$missing" ]]; then
    die "Not installed or not on PATH: ${missing% }"
  fi
}

read_gcloud_account() {
  local listed code first
  set +e
  listed=$(gcloud auth list --filter="status:ACTIVE" --format="value(account)" 2>/dev/null)
  code=$?
  set -e
  first=${listed%%$'\n'*}
  first=$(printf '%s' "$first" | tr -d '[:space:]')
  if [[ "$code" -ne 0 || -z "$first" || "$first" == "(unset)" ]]; then
    GCLOUD_ACCOUNT=""
    return 1
  fi
  set +e
  gcloud auth print-access-token >/dev/null 2>&1
  code=$?
  set -e
  if [[ "$code" -ne 0 ]]; then
    GCLOUD_ACCOUNT=""
    return 1
  fi
  GCLOUD_ACCOUNT="$first"
  return 0
}

ensure_gcloud_login() {
  if read_gcloud_account; then
    return 0
  fi
  echo "Starting gcloud auth login. A browser window will open."
  local saved="${CLOUDSDK_CORE_DISABLE_PROMPTS-}"
  unset CLOUDSDK_CORE_DISABLE_PROMPTS
  gcloud auth login --update-adc || die "gcloud auth login failed."
  if [[ -n "$saved" ]]; then
    export CLOUDSDK_CORE_DISABLE_PROMPTS="$saved"
  fi
  read_gcloud_account || die "gcloud auth login did not produce a usable account."
}

require_gcloud_login() {
  ensure_gcloud_login
  gcloud config set account "$GCLOUD_ACCOUNT" >/dev/null
  export CLOUDSDK_CORE_DISABLE_PROMPTS=1
  echo "gcloud account: ${GCLOUD_ACCOUNT}"
}

require_gcloud_groups() {
  local group code
  for group in "$@"; do
    set +e
    gcloud "$group" --help >/dev/null 2>&1
    code=$?
    set -e
    if [[ "$code" -ne 0 ]]; then
      die "gcloud does not provide '${group}'. Update the Google Cloud SDK."
    fi
  done
}

require_gcloud_project() {
  local code
  set +e
  gcloud projects describe "$1" --format="value(projectId)" >/dev/null 2>&1
  code=$?
  set -e
  if [[ "$code" -ne 0 ]]; then
    die "The active gcloud account cannot read project $1."
  fi
}

require_commands gcloud

if [[ -z "$PROJECT_ID" ]]; then
  PROJECT_ID=$(gcloud config get-value project 2>/dev/null || true)
  PROJECT_ID=$(printf '%s' "$PROJECT_ID" | tr -d '[:space:]')
  [[ "$PROJECT_ID" == "(unset)" ]] && PROJECT_ID=""
  [[ -n "$PROJECT_ID" ]] && echo "Using the gcloud default project."
fi

if [[ -z "$PROJECT_ID" ]]; then
  echo "Pass --project-id, export PROJECT_ID, or run: source infra/env.sh" >&2
  usage
fi

if [[ -z "$BUCKET_NAME" ]]; then
  BUCKET_NAME="${PROJECT_ID}-any-read-tfstate"
fi

if [[ ! "$BUCKET_NAME" =~ ^[a-z0-9][a-z0-9_.-]{1,61}[a-z0-9]$ ]]; then
  echo "Bucket name must be 3-63 characters: lowercase letters, digits, dots, hyphens or underscores." >&2
  exit 1
fi

require_gcloud_login
require_gcloud_groups services storage iam
require_gcloud_project "$PROJECT_ID"

echo "Enabling Cloud Storage API on ${PROJECT_ID}"
gcloud services enable storage.googleapis.com --project="${PROJECT_ID}"

if gcloud storage buckets describe "gs://${BUCKET_NAME}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "Bucket gs://${BUCKET_NAME} already exists"
else
  echo "Creating gs://${BUCKET_NAME} in ${LOCATION}"
  gcloud storage buckets create "gs://${BUCKET_NAME}" \
    --project="${PROJECT_ID}" \
    --location="${LOCATION}" \
    --uniform-bucket-level-access
fi

gcloud storage buckets update "gs://${BUCKET_NAME}" --versioning
gcloud storage buckets update "gs://${BUCKET_NAME}" --public-access-prevention

# Same account and roles as infra/12-oidc. That script only adds GitHub impersonation.
tofu_account_id="any-read-tofu-apply"
tofu_email="${tofu_account_id}@${PROJECT_ID}.iam.gserviceaccount.com"

# iamcredentials is what lets you act as the service account (impersonation). It must be on
# before the application-default login below, or the token request fails in a fresh project.
echo "Enabling IAM APIs on ${PROJECT_ID}"
gcloud services enable iam.googleapis.com iamcredentials.googleapis.com --project="${PROJECT_ID}"

if gcloud iam service-accounts describe "${tofu_email}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "Service account ${tofu_email} already exists"
else
  echo "Creating service account ${tofu_email}"
  gcloud iam service-accounts create "${tofu_account_id}" --project="${PROJECT_ID}" --display-name="Any-Read OpenTofu apply"
fi

for role in \
  roles/serviceusage.serviceUsageAdmin \
  roles/iam.serviceAccountAdmin \
  roles/iam.serviceAccountUser \
  roles/resourcemanager.projectIamAdmin \
  roles/artifactregistry.admin \
  roles/datastore.owner \
  roles/storage.admin \
  roles/run.admin
do
  echo "Granting ${role} to ${tofu_email}"
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${tofu_email}" \
    --role="${role}" \
    --condition=None \
    --quiet >/dev/null
done
for role in roles/storage.objectAdmin roles/storage.legacyBucketReader; do
  echo "Granting ${role} on gs://${BUCKET_NAME} to ${tofu_email}"
  gcloud storage buckets add-iam-policy-binding "gs://${BUCKET_NAME}" \
    --member="serviceAccount:${tofu_email}" \
    --role="${role}" >/dev/null
done

if [[ "$GCLOUD_ACCOUNT" == *.gserviceaccount.com ]]; then
  operator_member="serviceAccount:${GCLOUD_ACCOUNT}"
else
  operator_member="user:${GCLOUD_ACCOUNT}"
fi
echo "Allowing ${GCLOUD_ACCOUNT} to impersonate ${tofu_email}"
gcloud iam service-accounts add-iam-policy-binding "${tofu_email}" \
  --project="${PROJECT_ID}" \
  --role="roles/iam.serviceAccountTokenCreator" \
  --member="${operator_member}" >/dev/null

adc_impersonates() {
  local config_dir adc
  config_dir=$(gcloud info --format="value(config.paths.global_config_dir)")
  adc="${config_dir}/application_default_credentials.json"
  [[ -n "$config_dir" && -f "$adc" ]] && grep -q "${tofu_email}" "$adc"
}

if ! adc_impersonates; then
  echo "Starting application-default login as ${tofu_email}. A browser window will open."
  saved="${CLOUDSDK_CORE_DISABLE_PROMPTS-}"
  unset CLOUDSDK_CORE_DISABLE_PROMPTS
  gcloud auth application-default login --impersonate-service-account="${tofu_email}" || die "gcloud auth application-default login failed."
  if [[ -n "$saved" ]]; then
    export CLOUDSDK_CORE_DISABLE_PROMPTS="$saved"
  fi
fi
# The grant and the API can take a couple of minutes to take effect, so retry for a while.
# Only stderr is kept (it names the real reason); the token itself goes to /dev/null.
set +e
token_err=""
token_code=1
for attempt in 1 2 3 4 5 6 7 8; do
  token_err=$(gcloud auth application-default print-access-token 2>&1 >/dev/null)
  token_code=$?
  if [[ "$token_code" -eq 0 ]]; then
    break
  fi
  echo "Waiting for the impersonation grant to take effect (attempt ${attempt}/8)"
  sleep 15
done
set -e
if [[ "$token_code" -ne 0 ]]; then
  echo "Last error from gcloud:" >&2
  printf '%s\n' "$token_err" | sed 's/^/  /' >&2
  echo "" >&2
  echo "Things to check:" >&2
  echo "  - The browser login for application-default must use the same Google account as gcloud: ${GCLOUD_ACCOUNT}" >&2
  echo "    (gcloud auth application-default revoke, then run this script again, and pick that account)." >&2
  echo "  - If the error mentions an API that is not enabled, enable it and run this script again:" >&2
  echo "    gcloud services enable iamcredentials.googleapis.com --project=${PROJECT_ID}" >&2
  echo "  - A permission error right after the first run is usually propagation. Wait a few minutes and run this script again." >&2
  die "Application default credentials cannot yet act as ${tofu_email}."
fi

echo "OpenTofu applies as ${tofu_email}"
echo "Registering GitHub Actions. The repository is origin when --github-repo is omitted."
oidc_script="$(cd "$(dirname "$0")" && pwd)/../12-oidc/gcp-github-actions.sh"
if [[ ! -f "$oidc_script" ]]; then
  die "Missing ${oidc_script}"
fi
if [[ -n "$GITHUB_REPO" ]]; then
  "$oidc_script" --project-id "${PROJECT_ID}" --bucket-name "${BUCKET_NAME}" --location "${LOCATION}" --github-repo "${GITHUB_REPO}"
else
  "$oidc_script" --project-id "${PROJECT_ID}" --bucket-name "${BUCKET_NAME}" --location "${LOCATION}"
fi

echo "GitHub Actions can plan on a pull request to main and apply after a merge to main."
echo "The workflow runs only when infra/ or .github/workflows/ changes."
echo "Local OpenTofu, from infra/10-fundamentals, one command at a time:"
echo "  tofu init"
echo "  tofu plan -var=\"project_id=${PROJECT_ID}\" -var=\"region=${LOCATION}\""
echo "  tofu apply -var=\"project_id=${PROJECT_ID}\" -var=\"region=${LOCATION}\""
echo "backend.tf must name this bucket. The default name is ${PROJECT_ID}-any-read-tfstate."
