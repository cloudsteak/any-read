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

require_commands gcloud curl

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

# Every API this script needs is switched on here, before anything uses it.
# iamcredentials is what lets OpenTofu act as the service account (impersonation).
enable_apis() {
  local apis=(
    storage.googleapis.com
    iam.googleapis.com
    iamcredentials.googleapis.com
    sts.googleapis.com
    cloudresourcemanager.googleapis.com
    serviceusage.googleapis.com
  )
  local api attempt
  echo "Enabling Google Cloud APIs on ${PROJECT_ID}"
  gcloud services enable "${apis[@]}" --project="${PROJECT_ID}"
  for api in "${apis[@]}"; do
    for attempt in 1 2 3 4 5 6 7 8; do
      if [[ -n "$(gcloud services list --enabled --project="${PROJECT_ID}" --filter="config.name:${api}" --format="value(config.name)" 2>/dev/null)" ]]; then
        break
      fi
      echo "Waiting for ${api} to become active (${attempt}/8)"
      sleep 10
    done
  done
}
enable_apis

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

# OpenTofu uses plain application-default credentials (you) and impersonates the service account
# through GOOGLE_IMPERSONATE_SERVICE_ACCOUNT, which infra/env.sh sets. So the ADC must be a normal
# user login. An ADC that was created with --impersonate-service-account would impersonate twice.
adc_file() {
  local config_dir
  config_dir=$(gcloud info --format="value(config.paths.global_config_dir)")
  printf '%s/application_default_credentials.json' "$config_dir"
}

adc_token() {
  gcloud auth application-default print-access-token 2>/dev/null
}

ensure_user_adc() {
  local adc saved
  adc=$(adc_file)
  if [[ -f "$adc" ]] && grep -Eq 'impersonated_service_account|service_account_impersonation_url' "$adc"; then
    echo "Resetting application-default credentials: they impersonated a service account, which this setup no longer uses."
    gcloud auth application-default revoke --quiet >/dev/null 2>&1 || true
  fi
  if [[ -z "$(adc_token)" ]]; then
    echo "Starting application-default login. A browser window will open. Choose ${GCLOUD_ACCOUNT}."
    saved="${CLOUDSDK_CORE_DISABLE_PROMPTS-}"
    unset CLOUDSDK_CORE_DISABLE_PROMPTS
    gcloud auth application-default login || die "gcloud auth application-default login failed."
    if [[ -n "$saved" ]]; then
      export CLOUDSDK_CORE_DISABLE_PROMPTS="$saved"
    fi
  fi
  [[ -n "$(adc_token)" ]] || die "Application default credentials are not usable."
  gcloud auth application-default set-quota-project "${PROJECT_ID}" >/dev/null
}

# The account behind the ADC may differ from the gcloud account (the browser lets you pick).
# Whichever it is, it needs permission to act as the service account, so grant it here.
grant_adc_account() {
  local token email member
  token=$(adc_token)
  email=$(curl -s --max-time 20 -d "access_token=${token}" https://oauth2.googleapis.com/tokeninfo     | grep -o '"email": *"[^"]*"' | head -1 | sed 's/.*: *"\(.*\)"/\1/')
  if [[ -z "$email" ]]; then
    echo "Could not tell which account the application-default login uses. Continuing with ${GCLOUD_ACCOUNT}."
    return 0
  fi
  if [[ "$email" == "$GCLOUD_ACCOUNT" ]]; then
    return 0
  fi
  echo "The application-default login uses ${email}, not ${GCLOUD_ACCOUNT}. Granting it the same access."
  if [[ "$email" == *.gserviceaccount.com ]]; then
    member="serviceAccount:${email}"
  else
    member="user:${email}"
  fi
  gcloud iam service-accounts add-iam-policy-binding "${tofu_email}" \
    --project="${PROJECT_ID}" \
    --role="roles/iam.serviceAccountTokenCreator" \
    --member="${member}" >/dev/null
}

# Ask Google for a token as the service account, using the ADC. This is the real path OpenTofu
# takes, so if it works here it works there. A new grant can need a few minutes to spread.
check_impersonation() {
  local token body code="000" attempt
  body=$(mktemp)
  for attempt in 1 2 3 4 5 6 7 8 9 10 11 12; do
    token=$(adc_token)
    if [[ -n "$token" ]]; then
      code=$(curl -s -o "$body" -w '%{http_code}' --max-time 30 -X POST \
        -H "Authorization: Bearer ${token}" \
        -H "x-goog-user-project: ${PROJECT_ID}" \
        -H "Content-Type: application/json" \
        -d '{"scope":["https://www.googleapis.com/auth/cloud-platform"]}' \
        "https://iamcredentials.googleapis.com/v1/projects/-/serviceAccounts/${tofu_email}:generateAccessToken") || code="000"
      if [[ "$code" == "200" ]]; then
        rm -f "$body"
        return 0
      fi
    fi
    echo "Waiting for the permission to take effect (attempt ${attempt}/12, HTTP ${code})"
    sleep 15
  done
  echo "Last answer from Google:" >&2
  sed 's/^/  /' "$body" >&2 || true
  rm -f "$body"
  return 1
}

ensure_user_adc
grant_adc_account
if ! check_impersonation; then
  die "Could not act as ${tofu_email}. Run this script again: it picks up where it stopped."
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

backend_hcl="$(cd "$(dirname "$0")" && pwd)/../10-fundamentals/backend.hcl"
printf 'bucket = "%s"\nprefix = "any-read/infra"\n' "${BUCKET_NAME}" > "$backend_hcl"
echo "Wrote ${backend_hcl} (git-ignored)."

echo "GitHub Actions can plan on a pull request to main and apply after a merge to main."
echo "The workflow runs only when infra/ or .github/workflows/ changes."
echo "Local OpenTofu, from the repository root, one command at a time:"
echo "  source infra/env.sh"
echo "  cd infra/10-fundamentals"
echo "  tofu init -backend-config=backend.hcl"
echo "  tofu plan"
echo "  tofu apply"
