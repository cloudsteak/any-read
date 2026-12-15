#!/usr/bin/env bash
# Lets GitHub Actions for this repository plan and apply the OpenTofu stack
# without a service-account key. any-read-tofu-apply is created by 00-remote-state.
# This script creates it again if it is missing, keeps the same roles, and lets
# GitHub impersonate it. It also creates the plan service account, the Workload
# Identity pool, and the GitHub environment that gates apply.
#
# Run ../00-remote-state/gcp-any-read-tfstate.sh first. The state bucket must already exist.
# Checks gcloud, gh and git before it changes the project or the GitHub repository.
# Same steps as gcp-github-actions.ps1. The bash shipped with macOS is enough.

set -euo pipefail
export CLOUDSDK_CORE_DISABLE_PROMPTS=1

# Values come from the environment (see ../env.sh) unless a flag below overrides them.
PROJECT_ID="${PROJECT_ID:-}"
GITHUB_REPO="${GITHUB_REPO:-}"
BUCKET_NAME=""
LOCATION="${REGION:-europe-west1}"
APPLY_BRANCH="main"
POOL_ID="any-read-github"
PROVIDER_ID="github"

usage() {
  echo "Usage: $0 [--project-id PROJECT] [--github-repo OWNER/NAME] [--bucket-name NAME] [--location REGION] [--apply-branch BRANCH] [--pool-id ID] [--provider-id ID]" >&2
  exit 2
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project-id)
      [[ $# -ge 2 && -n "${2:-}" ]] || usage
      PROJECT_ID=$2
      shift 2
      ;;
    --github-repo)
      [[ $# -ge 2 && -n "${2:-}" ]] || usage
      GITHUB_REPO=$2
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
    --apply-branch)
      [[ $# -ge 2 && -n "${2:-}" ]] || usage
      APPLY_BRANCH=$2
      shift 2
      ;;
    --pool-id)
      [[ $# -ge 2 && -n "${2:-}" ]] || usage
      POOL_ID=$2
      shift 2
      ;;
    --provider-id)
      [[ $# -ge 2 && -n "${2:-}" ]] || usage
      PROVIDER_ID=$2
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

run_gcloud() {
  set +e
  gcloud "$@" >/dev/null
  local code=$?
  set -e
  if [[ "$code" -ne 0 ]]; then
    die "gcloud exited ${code}"
  fi
}

gcloud_ok() {
  # macOS bash 3.2 still aborts on a failing command inside a function, even
  # when the caller is an if. Turn off -e for the probe itself.
  set +e
  gcloud "$@" >/dev/null 2>&1
  local code=$?
  set -e
  return "$code"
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

adc_is_user() {
  local config_dir adc
  config_dir=$(gcloud info --format="value(config.paths.global_config_dir)")
  adc="${config_dir}/application_default_credentials.json"
  [[ -n "$config_dir" && -f "$adc" ]] || return 1
  if grep -q "impersonated_service_account\|service_account_impersonation_url" "$adc"; then
    return 1
  fi
  grep -Eq '"type"[[:space:]]*:[[:space:]]*"authorized_user"' "$adc"
}

ensure_gcloud_adc() {
  set +e
  gcloud auth application-default print-access-token >/dev/null 2>&1
  local code=$?
  set -e
  if [[ "$code" -ne 0 ]]; then
    echo "Starting application-default login. OpenTofu uses this credential. A browser window will open."
    local saved="${CLOUDSDK_CORE_DISABLE_PROMPTS-}"
    unset CLOUDSDK_CORE_DISABLE_PROMPTS
    gcloud auth application-default login || die "gcloud auth application-default login failed."
    if [[ -n "$saved" ]]; then
      export CLOUDSDK_CORE_DISABLE_PROMPTS="$saved"
    fi
  fi
  if ! adc_is_user; then
    echo "Application default credentials impersonate a service account. The quota project stays unchanged."
    return 0
  fi
  set +e
  quota_output=$(gcloud auth application-default set-quota-project "$PROJECT_ID" 2>&1)
  quota_code=$?
  set -e
  if [[ "$quota_code" -ne 0 ]]; then
    if printf '%s' "$quota_output" | grep -q "not user credentials"; then
      echo "Application default credentials impersonate a service account. The quota project stays unchanged."
      return 0
    fi
    printf '%s\n' "$quota_output" >&2
    die "Could not set the application-default quota project to ${PROJECT_ID}."
  fi
}

require_gcloud_login() {
  ensure_gcloud_login
  gcloud config set account "$GCLOUD_ACCOUNT" >/dev/null
  ensure_gcloud_adc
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

require_gh_login() {
  if gh auth status; then
    return 0
  fi
  echo "Starting gh auth login. A browser window will open."
  gh auth login --hostname github.com --git-protocol https --web || die "gh auth login failed."
  gh auth status || die "gh auth login did not produce a usable login."
}

if [[ -z "$PROJECT_ID" ]] && command -v gcloud >/dev/null 2>&1; then
  PROJECT_ID=$(gcloud config get-value project 2>/dev/null || true)
  PROJECT_ID=$(printf '%s' "$PROJECT_ID" | tr -d '[:space:]')
  [[ "$PROJECT_ID" == "(unset)" ]] && PROJECT_ID=""
fi

if [[ -z "$PROJECT_ID" ]]; then
  echo "Pass --project-id, export PROJECT_ID, or run: source infra/env.sh" >&2
  usage
fi

if [[ ! "$PROJECT_ID" =~ ^[a-z][a-z0-9-]{4,28}[a-z0-9]$ ]]; then
  die "ProjectId must be a Google Cloud project id."
fi
if [[ ! "$POOL_ID" =~ ^[a-z][a-z0-9-]{2,31}$ ]]; then
  die "PoolId must be 4-32 characters: a lowercase letter, then lowercase letters, digits or hyphens."
fi
if [[ ! "$PROVIDER_ID" =~ ^[a-z][a-z0-9-]{2,31}$ ]]; then
  die "ProviderId must be 4-32 characters: a lowercase letter, then lowercase letters, digits or hyphens."
fi
if [[ ! "$APPLY_BRANCH" =~ ^[A-Za-z0-9._/-]+$ ]]; then
  die "ApplyBranch contains a character this script will not put into an IAM binding."
fi

if [[ -z "$GITHUB_REPO" ]]; then
  require_commands gcloud gh git
else
  require_commands gcloud gh
fi
require_gcloud_login
require_gcloud_groups services storage iam
require_gh_login

if [[ -z "$GITHUB_REPO" ]]; then
  origin=$(git remote get-url origin 2>/dev/null || true)
  if [[ "$origin" =~ github\.com[:/]([^/]+)/([^/]+)$ ]]; then
    repo_name=${BASH_REMATCH[2]}
    repo_name=${repo_name%.git}
    GITHUB_REPO="${BASH_REMATCH[1]}/${repo_name}"
  fi
fi
if [[ ! "$GITHUB_REPO" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]; then
  die "GitHubRepo must look like owner/name. Pass --github-repo."
fi

if [[ -z "$BUCKET_NAME" ]]; then
  BUCKET_NAME="${PROJECT_ID}-any-read-tfstate"
fi
if [[ ! "$BUCKET_NAME" =~ ^[a-z0-9][a-z0-9_.-]{1,61}[a-z0-9]$ ]]; then
  die "Bucket name must be 3-63 characters: lowercase letters, digits, dots, hyphens or underscores."
fi

require_gcloud_project "$PROJECT_ID"

echo "Enabling IAM APIs on ${PROJECT_ID}"
run_gcloud services enable iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com cloudresourcemanager.googleapis.com --project="${PROJECT_ID}"

if ! gcloud_ok storage buckets describe "gs://${BUCKET_NAME}" --project="${PROJECT_ID}"; then
  die "State bucket gs://${BUCKET_NAME} is missing. Run ../00-remote-state/gcp-any-read-tfstate.sh first."
fi

set +e
project_number=$(gcloud projects describe "$PROJECT_ID" --format="value(projectNumber)")
project_code=$?
set -e
if [[ "$project_code" -ne 0 ]]; then
  die "gcloud exited ${project_code}"
fi
project_number=$(printf '%s' "$project_number" | tr -d '[:space:]')
if [[ ! "$project_number" =~ ^[0-9]+$ ]]; then
  die "Could not read the project number."
fi

if ! gcloud_ok iam workload-identity-pools describe "$POOL_ID" --project="${PROJECT_ID}" --location=global; then
  echo "Creating workload identity pool ${POOL_ID}"
  run_gcloud iam workload-identity-pools create "$POOL_ID" \
    --project="${PROJECT_ID}" \
    --location=global \
    --display-name="Any-Read GitHub"
else
  echo "Workload identity pool ${POOL_ID} already exists"
fi

attribute_mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref,attribute.environment=assertion.environment"
attribute_condition="assertion.repository=='${GITHUB_REPO}'"
if gcloud_ok iam workload-identity-pools providers describe "$PROVIDER_ID" --project="${PROJECT_ID}" --location=global --workload-identity-pool="${POOL_ID}"; then
  echo "Updating OIDC provider ${PROVIDER_ID}"
  run_gcloud iam workload-identity-pools providers update-oidc "$PROVIDER_ID" \
    --project="${PROJECT_ID}" \
    --location=global \
    --workload-identity-pool="${POOL_ID}" \
    --display-name=GitHub \
    --issuer-uri=https://token.actions.githubusercontent.com \
    --attribute-mapping="${attribute_mapping}" \
    --attribute-condition="${attribute_condition}"
else
  echo "Creating OIDC provider ${PROVIDER_ID}"
  run_gcloud iam workload-identity-pools providers create-oidc "$PROVIDER_ID" \
    --project="${PROJECT_ID}" \
    --location=global \
    --workload-identity-pool="${POOL_ID}" \
    --display-name=GitHub \
    --issuer-uri=https://token.actions.githubusercontent.com \
    --attribute-mapping="${attribute_mapping}" \
    --attribute-condition="${attribute_condition}"
fi

role_id="anyReadTofuPlan"
role_file="${TMPDIR:-/tmp}/any-read-tofu-plan-role.yaml"
cat > "$role_file" <<'EOF'
title: Any-Read OpenTofu plan
description: Read the Any-Read stack and its IAM policies so a pull request can plan. No create, update or delete.
stage: GA
includedPermissions:
- resourcemanager.projects.get
- resourcemanager.projects.getIamPolicy
- serviceusage.services.get
- serviceusage.services.list
- iam.serviceAccounts.get
- iam.serviceAccounts.list
- artifactregistry.repositories.get
- artifactregistry.repositories.list
- storage.buckets.get
- storage.buckets.getIamPolicy
- storage.buckets.list
- datastore.databases.get
- datastore.databases.getMetadata
- datastore.databases.list
- run.services.get
- run.services.getIamPolicy
- run.services.list
- run.operations.get
EOF

set +e
role_deleted=$(gcloud iam roles describe "$role_id" --project="${PROJECT_ID}" --format="value(deleted)" 2>/dev/null)
role_code=$?
set -e
if [[ "$role_code" -ne 0 ]]; then
  echo "Creating custom role ${role_id}"
  run_gcloud iam roles create "$role_id" --project="${PROJECT_ID}" --file="${role_file}" --quiet
else
  if [[ "$role_deleted" == "True" ]]; then
    echo "Restoring deleted custom role ${role_id}"
    run_gcloud iam roles undelete "$role_id" --project="${PROJECT_ID}" --quiet
  fi
  echo "Updating custom role ${role_id}"
  run_gcloud iam roles update "$role_id" --project="${PROJECT_ID}" --file="${role_file}" --quiet
fi
echo "Waiting for the custom role to propagate"
sleep 20

ensure_service_account() {
  local account_id=$1
  local display_name=$2
  local email="${account_id}@${PROJECT_ID}.iam.gserviceaccount.com"
  if gcloud_ok iam service-accounts describe "$email" --project="${PROJECT_ID}"; then
    echo "Service account ${email} already exists" >&2
  else
    echo "Creating service account ${email}" >&2
    run_gcloud iam service-accounts create "$account_id" --project="${PROJECT_ID}" --display-name="${display_name}"
  fi
  printf '%s\n' "$email"
}

plan_email=$(ensure_service_account "any-read-tofu-plan" "Any-Read OpenTofu plan")
apply_email=$(ensure_service_account "any-read-tofu-apply" "Any-Read OpenTofu apply")

grant_project_role() {
  run_gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="$1" \
    --role="$2" \
    --condition=None \
    --quiet
}

grant_bucket_role() {
  run_gcloud storage buckets add-iam-policy-binding "gs://${BUCKET_NAME}" \
    --member="$1" \
    --role="$2"
}

plan_member="principalSet://iam.googleapis.com/projects/${project_number}/locations/global/workloadIdentityPools/${POOL_ID}/attribute.repository/${GITHUB_REPO}"
set +e
sub_prefix=$(gh api "repos/${GITHUB_REPO}/actions/oidc/customization/sub" --jq ".sub_claim_prefix")
sub_code=$?
set -e
sub_prefix=$(printf '%s' "$sub_prefix" | tr -d '[:space:]')
if [[ "$sub_code" -ne 0 || ! "$sub_prefix" =~ ^repo:[A-Za-z0-9_.-]+(@[0-9]+)?/[A-Za-z0-9_.-]+(@[0-9]+)?$ ]]; then
  die "Could not read the GitHub OIDC subject prefix for ${GITHUB_REPO}."
fi
apply_subject="${sub_prefix}:environment:apply"
apply_member="principalSet://iam.googleapis.com/projects/${project_number}/locations/global/workloadIdentityPools/${POOL_ID}/attribute.environment/apply"
apply_subject_member="principal://iam.googleapis.com/projects/${project_number}/locations/global/workloadIdentityPools/${POOL_ID}/subject/${apply_subject}"

echo "Granting plan access to ${plan_email}"
grant_project_role "serviceAccount:${plan_email}" "projects/${PROJECT_ID}/roles/${role_id}"
grant_bucket_role "serviceAccount:${plan_email}" "roles/storage.objectAdmin"
grant_bucket_role "serviceAccount:${plan_email}" "roles/storage.legacyBucketReader"
run_gcloud iam service-accounts add-iam-policy-binding "$plan_email" \
  --project="${PROJECT_ID}" \
  --role=roles/iam.workloadIdentityUser \
  --member="${plan_member}"

echo "Granting apply access to ${apply_email}"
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
  grant_project_role "serviceAccount:${apply_email}" "$role"
done
grant_bucket_role "serviceAccount:${apply_email}" "roles/storage.objectAdmin"
grant_bucket_role "serviceAccount:${apply_email}" "roles/storage.legacyBucketReader"
run_gcloud iam service-accounts add-iam-policy-binding "$apply_email" \
  --project="${PROJECT_ID}" \
  --role=roles/iam.workloadIdentityUser \
  --member="${apply_member}"
run_gcloud iam service-accounts add-iam-policy-binding "$apply_email" \
  --project="${PROJECT_ID}" \
  --role=roles/iam.workloadIdentityUser \
  --member="${apply_subject_member}"

provider_resource="projects/${project_number}/locations/global/workloadIdentityPools/${POOL_ID}/providers/${PROVIDER_ID}"

set_github_side() {
  if ! command -v gh >/dev/null 2>&1; then
    echo "gh is not on PATH. The Google side is done. Set the GitHub variables listed below yourself." >&2
    return 0
  fi
  if ! gh auth status >/dev/null 2>&1; then
    echo "gh is not logged in. The Google side is done. Set the GitHub variables listed below yourself." >&2
    return 0
  fi

  set_variable() {
    echo "Setting GitHub variable $1"
    gh variable set "$1" --repo "$GITHUB_REPO" --body "$2"
  }
  set_variable GCP_PROJECT_ID "$PROJECT_ID"
  set_variable GCP_WORKLOAD_IDENTITY_PROVIDER "$provider_resource"
  set_variable GCP_PLAN_SERVICE_ACCOUNT "$plan_email"
  set_variable GCP_APPLY_SERVICE_ACCOUNT "$apply_email"
  set_variable GCP_TF_STATE_BUCKET "$BUCKET_NAME"
  set_variable GCP_REGION "$LOCATION"

  local env_file="${TMPDIR:-/tmp}/any-read-github-environment.json"
  printf '%s\n' '{"deployment_branch_policy":{"protected_branches":false,"custom_branch_policies":true}}' > "$env_file"
  echo "Limiting the apply environment to ${APPLY_BRANCH}"
  if ! gh api --method PUT "repos/${GITHUB_REPO}/environments/apply" --input "$env_file" >/dev/null; then
    die "Could not create the apply environment. gh needs administration rights on ${GITHUB_REPO}."
  fi

  local existing policies_code
  set +e
  existing=$(gh api "repos/${GITHUB_REPO}/environments/apply/deployment-branch-policies" --jq ".branch_policies[].name")
  policies_code=$?
  set -e
  if [[ "$policies_code" -ne 0 ]]; then
    die "Could not read deployment branch policies."
  fi
  if ! printf '%s\n' "$existing" | grep -Fxq "$APPLY_BRANCH"; then
    if ! gh api --method POST "repos/${GITHUB_REPO}/environments/apply/deployment-branch-policies" -f "name=${APPLY_BRANCH}" -f "type=branch" >/dev/null; then
      die "Could not limit the apply environment to ${APPLY_BRANCH}."
    fi
  fi
}

set_github_side

echo ""
echo "Workload Identity provider: ${provider_resource}"
echo "Plan service account:       ${plan_email}"
echo "Apply service account:      ${apply_email}"
echo "State bucket:               gs://${BUCKET_NAME}"
echo "Apply subject:              ${apply_subject}"
echo "Pull requests plan with the plan account. A merge to ${APPLY_BRANCH} applies with the apply account."
