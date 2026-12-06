#!/usr/bin/env bash
# Audits (default, read-only) or enables (--apply) required Google Cloud APIs
# and least-privilege IAM roles for BigQuery Studio, Colab Enterprise Data
# Science Agent, BigQuery DataFrames 2.0, BQML, and Managed Spark 4.0.
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-}"
PRINCIPAL=""
APPLY="false"

usage() {
  cat <<'EOF'
Usage: check_bq_dsa_prereqs.sh --project <PROJECT_ID> [--principal <MEMBER>] [--apply]

Modes:
  (default)   Read-only audit of enabled APIs and IAM bindings.
  --apply     Enable missing APIs and grant missing IAM roles with --condition=None.

Options:
  --project <id>        GCP Project ID (falls back to PROJECT_ID env or gcloud default)
  --principal <member>  IAM member to check/bind (e.g., user:alice@example.com)
  --apply               Apply missing APIs and IAM bindings (asks nothing; confirm first!)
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

REQUIRED_APIS=(
  "bigquery.googleapis.com"
  "cloudaicompanion.googleapis.com"
  "dataform.googleapis.com"
  "compute.googleapis.com"
  "aiplatform.googleapis.com"
  "dataproc.googleapis.com"
  "dataplex.googleapis.com"
  "storage.googleapis.com"
)

REQUIRED_ROLES=(
  "roles/bigquery.studioUser"
  "roles/bigquery.user"
  "roles/bigquery.dataEditor"
  "roles/aiplatform.colabEnterpriseUser"
  "roles/cloudaicompanion.user"
  "roles/dataproc.editor"
  "roles/iam.serviceAccountUser"
)

echo "==> Checking APIs on project '${PROJECT_ID}' (mode: $( [[ "${APPLY}" == "true" ]] && echo APPLY || echo READ-ONLY AUDIT ))..."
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
  echo "==> Enabling ${#MISSING_APIS[@]} missing API(s)..."
  gcloud services enable "${MISSING_APIS[@]}" --project="${PROJECT_ID}"
fi

if [[ -n "${PRINCIPAL}" ]]; then
  echo ""
  echo "==> Checking project IAM roles for '${PRINCIPAL}'..."
  POLICY_ROLES="$(gcloud projects get-iam-policy "${PROJECT_ID}" \
    --flatten="bindings[].members" \
    --filter="bindings.members:${PRINCIPAL}" \
    --format="value(bindings.role)" 2>/dev/null || true)"

  MISSING_ROLES=()
  for ROLE in "${REQUIRED_ROLES[@]}"; do
    if grep -qx "${ROLE}" <<<"${POLICY_ROLES}"; then
      echo "  [OK]      ${ROLE}"
    else
      echo "  [MISSING] ${ROLE}"
      MISSING_ROLES+=("${ROLE}")
    fi
  done

  if [[ "${APPLY}" == "true" && ${#MISSING_ROLES[@]} -gt 0 ]]; then
    echo "==> Binding ${#MISSING_ROLES[@]} missing role(s) with --condition=None..."
    for ROLE in "${MISSING_ROLES[@]}"; do
      echo "    Granting ${ROLE} -> ${PRINCIPAL}"
      gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
        --member="${PRINCIPAL}" \
        --role="${ROLE}" \
        --condition=None \
        --quiet >/dev/null
    done
    echo "==> Done! Wait ~60 seconds for IAM propagation before launching Colab Enterprise."
  fi
else
  echo ""
  echo "Tip: pass --principal user:you@example.com to also audit/bind required IAM roles."
fi
