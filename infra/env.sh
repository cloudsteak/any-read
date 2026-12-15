# Source this file once per terminal, from anywhere in the repository:
#
#   source infra/env.sh
#
# It fills in the values every command needs, so nothing has to be copied around:
#   PROJECT_ID   the gcloud default project (gcloud config get-value project)
#   REGION       europe-west1 unless you set it before sourcing
#   GITHUB_REPO  OWNER/NAME, read from the git remote "origin"
# and tells OpenTofu the same values (TF_VAR_project_id, TF_VAR_region), so that
# "tofu plan" and "tofu apply" need no -var arguments. It also sets
# GOOGLE_IMPERSONATE_SERVICE_ACCOUNT, so OpenTofu acts as the deploy service account.
#
# A value you export before sourcing wins:
#   export PROJECT_ID=other-project; source infra/env.sh
# This file contains no project names, ids or secrets.

export PROJECT_ID="${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}"
export REGION="${REGION:-europe-west1}"
export GITHUB_REPO="${GITHUB_REPO:-$(git remote get-url origin 2>/dev/null | sed -E 's#^(https://([^@/]*@)?github\.com/|git@github\.com:|ssh://git@github\.com/)##; s#\.git$##')}"

export TF_VAR_project_id="${PROJECT_ID}"
export TF_VAR_region="${REGION}"

# OpenTofu (provider and state backend) acts as this service account. Your own login only needs
# permission to impersonate it, which infra/00-remote-state/gcp-any-read-tfstate.sh grants.
if [ -n "${PROJECT_ID}" ]; then
  export GOOGLE_IMPERSONATE_SERVICE_ACCOUNT="any-read-tofu-apply@${PROJECT_ID}.iam.gserviceaccount.com"
fi

for _name in PROJECT_ID GITHUB_REPO; do
  if [ -z "$(eval "printf '%s' \"\${$_name}\"")" ]; then
    echo "Figyelem: a(z) $_name nincs beállítva. Állítsd be kézzel: export $_name=..." >&2
  fi
done
unset _name

echo "PROJECT_ID=${PROJECT_ID:-<nincs>}  REGION=${REGION}  GITHUB_REPO=${GITHUB_REPO:-<nincs>}"
