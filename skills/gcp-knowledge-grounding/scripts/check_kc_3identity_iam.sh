#!/usr/bin/env bash
# Audits (default, read-only) or applies (--apply) the Google Cloud Knowledge
# Catalog APIs and 3-Identity IAM Matrix:
#   1. End User (includes Content roles NOT included in catalogAdmin!)
#   2. Execution Service Account (for Knowledge Studio enrichment tasks)
#   3. Knowledge Catalog Google-managed Service Agent
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-}"
PRINCIPAL=""
SA_NAME="kc-enrichment-sa"
APPLY="false"

usage() {
  cat <<'EOF'
Usage: check_kc_3identity_iam.sh --project <PROJECT_ID> --principal <MEMBER> [OPTIONS]

Modes:
  (default)   Read-only audit of APIs and all 3 required IAM identities.
  --apply     Enable missing APIs, create Execution SA if absent, and bind missing roles (--condition=None).

Options:
  --project <id>        GCP Project ID (defaults to PROJECT_ID env or gcloud default)
  --principal <member>  End-user IAM member (e.g., user:alice@example.com)
  --sa-name <name>      Execution service account short name (default: kc-enrichment-sa)
  --apply               Apply missing APIs, SA, and IAM bindings (confirm with user first!)
  -h, --help            Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project)
      PROJECT_ID="${2:?Missing value for --project}"
      shift 2
      ;;
    --principal)
      PRINCIPAL="${2:?Missing value for --principal}"
      shift 2
      ;;
    --sa-name)
      SA_NAME="${2:?Missing value for --sa-name}"
      shift 2
      ;;
    --apply)
      APPLY="true"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: unknown option '$1'" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ -z "${PROJECT_ID}" ]]; then
  PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
fi
if [[ -z "${PROJECT_ID}" || "${PROJECT_ID}" == "(unset)" ]]; then
  echo "Error: pass --project <PROJECT_ID> or set PROJECT_ID." >&2
  exit 1
fi
if [[ -z "${PRINCIPAL}" ]]; then
  echo "Error: pass --principal user:you@example.com." >&2
  exit 1
fi

SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
PROJECT_NUMBER="$(gcloud projects describe "${PROJECT_ID}" --format="value(projectNumber)")"
KC_SERVICE_AGENT="service-${PROJECT_NUMBER}@gcp-sa-dataplex.iam.gserviceaccount.com"

REQUIRED_APIS=(
  "dataplex.googleapis.com"
  "bigquery.googleapis.com"
  "bigqueryconnection.googleapis.com"
  "storage.googleapis.com"
  "iamcredentials.googleapis.com"
  "aiplatform.googleapis.com"
  "serviceusage.googleapis.com"
)

USER_ROLES=(
  "roles/dataplex.catalogAdmin"
  "roles/dataplex.contentCreator"
  "roles/dataplex.contentAdmin"
  "roles/dataplex.dataScanEditor"
  "roles/mcp.toolUser"
  "roles/serviceusage.serviceUsageConsumer"
  "roles/bigquery.connectionAdmin"
)

SA_ROLES=(
  "roles/serviceusage.serviceUsageConsumer"
  "roles/dataplex.contentEditor"
  "roles/dataplex.catalogEditor"
  "roles/dataplex.catalogViewer"
  "roles/bigquery.dataViewer"
  "roles/bigquery.jobUser"
  "roles/bigquery.resourceViewer"
  "roles/storage.objectViewer"
)

AGENT_ROLES=(
  "roles/bigquery.dataViewer"
  "roles/bigquery.resourceViewer"
)

check_project_roles() {
  local label="$1"
  local member="$2"
  shift 2
  local roles=("$@")

  echo ""
  echo "==> ${label}: ${member}"
  local current
  current="$(gcloud projects get-iam-policy "${PROJECT_ID}" \
    --flatten="bindings[].members" \
    --filter="bindings.members:${member}" \
    --format="value(bindings.role)" 2>/dev/null || true)"

  local role
  for role in "${roles[@]}"; do
    if grep -qx "${role}" <<<"${current}"; then
      echo "  [OK]      ${role}"
    else
      echo "  [MISSING] ${role}"
      if [[ "${APPLY}" == "true" ]]; then
        gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
          --member="${member}" \
          --role="${role}" \
          --condition=None \
          --quiet >/dev/null
        echo "            -> granted (${role})"
      fi
    fi
  done
}

echo "==> Checking Knowledge Catalog APIs on '${PROJECT_ID}' (mode: $( [[ "${APPLY}" == "true" ]] && echo APPLY || echo READ-ONLY AUDIT ))..."
ENABLED_APIS="$(gcloud services list --enabled --project="${PROJECT_ID}" --format="value(config.name)")"
MISSING_APIS=()
for API in "${REQUIRED_APIS[@]}"; do
  if grep -qx "${API}" <<<"${ENABLED_APIS}"; then
    echo "  [OK]      ${API}"
  else
    echo "  [MISSING] ${API}"
    MISSING_APIS+=("${API}")
  fi
done

if [[ "${APPLY}" == "true" && ${#MISSING_APIS[@]} -gt 0 ]]; then
  echo "==> Enabling missing APIs (dataplex.googleapis.com also enables Remote MCP)..."
  gcloud services enable "${MISSING_APIS[@]}" --project="${PROJECT_ID}"
fi

echo ""
echo "==> Checking Execution Service Account: ${SA_EMAIL}"
SA_EXISTS="false"
if gcloud iam service-accounts describe "${SA_EMAIL}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "  [OK]      Service account exists"
  SA_EXISTS="true"
else
  echo "  [MISSING] Service account does not exist"
  if [[ "${APPLY}" == "true" ]]; then
    gcloud iam service-accounts create "${SA_NAME}" \
      --project="${PROJECT_ID}" \
      --display-name="Knowledge Catalog Enrichment SA" \
      --description="Least-privilege execution SA for Knowledge Studio enrichment tasks"
    SA_EXISTS="true"
  fi
fi

if [[ "${APPLY}" == "true" ]]; then
  gcloud beta services identity create --service=dataplex.googleapis.com --project="${PROJECT_ID}" >/dev/null 2>&1 || true
fi

check_project_roles "[Identity 1/3] End User" "${PRINCIPAL}" "${USER_ROLES[@]}"
if [[ "${SA_EXISTS}" == "true" ]]; then
  check_project_roles "[Identity 2/3] Execution SA" "serviceAccount:${SA_EMAIL}" "${SA_ROLES[@]}"
else
  echo ""
  echo "==> [Identity 2/3] Execution SA roles skipped (SA does not exist yet; re-run with --apply to create)."
fi
check_project_roles "[Identity 3/3] Knowledge Catalog Service Agent" "serviceAccount:${KC_SERVICE_AGENT}" "${AGENT_ROLES[@]}"

if [[ "${SA_EXISTS}" == "true" ]]; then
  echo ""
  echo "==> Checking Service-Account-Level Bindings on ${SA_EMAIL}..."
  SA_POLICY="$(gcloud iam service-accounts get-iam-policy "${SA_EMAIL}" --project="${PROJECT_ID}" --format=json 2>/dev/null || echo '{}')"

  check_sa_binding() {
    local member="$1"
    local role="$2"
    if python3 - "$SA_POLICY" "$member" "$role" <<'PY'
import json, sys
policy = json.loads(sys.argv[1])
member, role = sys.argv[2], sys.argv[3]
ok = any(b.get("role") == role and member in b.get("members", []) for b in policy.get("bindings", []))
sys.exit(0 if ok else 1)
PY
    then
      echo "  [OK]      ${member} -> ${role}"
    else
      echo "  [MISSING] ${member} -> ${role}"
      if [[ "${APPLY}" == "true" ]]; then
        gcloud iam service-accounts add-iam-policy-binding "${SA_EMAIL}" \
          --project="${PROJECT_ID}" \
          --member="${member}" \
          --role="${role}" \
          --condition=None \
          --quiet >/dev/null
        echo "            -> granted"
      fi
    fi
  }

  check_sa_binding "${PRINCIPAL}" "roles/iam.serviceAccountUser"
  check_sa_binding "serviceAccount:${KC_SERVICE_AGENT}" "roles/iam.serviceAccountTokenCreator"
fi

echo ""
echo "==> Audit complete. Remember: catalogAdmin does NOT cover Context Set content roles."
