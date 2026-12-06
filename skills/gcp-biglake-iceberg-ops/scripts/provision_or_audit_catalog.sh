#!/usr/bin/env bash
# Audits (default: --mode audit) or provisions (--mode create) a BigLake Apache
# Iceberg REST Catalog in `vended-credentials` mode on Google Cloud, checking:
#   - Required APIs
#   - VPC subnet Private Google Access (for Dataproc Serverless / Managed Spark)
#   - GCS warehouse bucket location alignment with BigQuery
#   - BigLake Iceberg REST Catalog credentialMode (VENDED_CREDENTIALS)
#   - Auto-provisioned `biglake-service-account` `roles/storage.objectUser` binding
#   - Target Iceberg namespace
set -euo pipefail

MODE="audit"
PROJECT_ID="${PROJECT_ID:-}"
CATALOG_ID=""
BUCKET=""
NAMESPACE=""
BQ_LOCATION="US"
REGION="us-central1"
SUBNET="default"
SPARK_SA=""

usage() {
  cat <<'EOF'
Usage: provision_or_audit_catalog.sh --project <ID> --catalog <CAT> --bucket <BUCKET> [OPTIONS]

Modes:
  --mode audit     (Default) Read-only check of APIs, VPC PGA, bucket, catalog, SA IAM & namespace.
  --mode create    Enable missing APIs, enable subnet PGA, create bucket/catalog/namespace, and bind
                   `roles/storage.objectUser` to the auto-provisioned `biglake-service-account`
                   with async propagation retries and `--condition=None`.

Options:
  --project <id>         GCP Project ID (defaults to PROJECT_ID env or gcloud config)
  --catalog <id>         BigLake Iceberg REST Catalog ID (required)
  --bucket <name>        GCS bucket name without gs:// prefix (required)
  --namespace <name>     Optional Iceberg namespace to verify/create
  --bq-location <loc>    BigQuery dataset location (default: US; catalog primary-location is lowercased)
  --region <region>      Compute/Dataproc region for subnet PGA check (default: us-central1)
  --subnet <name>        VPC subnet name for Managed Spark (default: default)
  --spark-sa <email>     Optional Spark execution SA email to grant staging bucket access in create mode
  -h, --help             Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode)
      MODE="${2:?Missing value for --mode}"
      shift 2
      ;;
    --project)
      PROJECT_ID="${2:?Missing value for --project}"
      shift 2
      ;;
    --catalog)
      CATALOG_ID="${2:?Missing value for --catalog}"
      shift 2
      ;;
    --bucket)
      BUCKET="${2:?Missing value for --bucket}"
      BUCKET="${BUCKET#gs://}"
      BUCKET="${BUCKET%/}"
      shift 2
      ;;
    --namespace)
      NAMESPACE="${2:?Missing value for --namespace}"
      shift 2
      ;;
    --bq-location)
      BQ_LOCATION="${2:?Missing value for --bq-location}"
      shift 2
      ;;
    --region)
      REGION="${2:?Missing value for --region}"
      shift 2
      ;;
    --subnet)
      SUBNET="${2:?Missing value for --subnet}"
      shift 2
      ;;
    --spark-sa)
      SPARK_SA="${2:?Missing value for --spark-sa}"
      shift 2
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

if [[ "${MODE}" != "audit" && "${MODE}" != "create" ]]; then
  echo "Error: --mode must be 'audit' or 'create'." >&2
  exit 1
fi
if [[ -z "${PROJECT_ID}" ]]; then
  PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
fi
if [[ -z "${PROJECT_ID}" || "${PROJECT_ID}" == "(unset)" ]]; then
  echo "Error: pass --project <PROJECT_ID> or set PROJECT_ID." >&2
  exit 1
fi
if [[ -z "${CATALOG_ID}" || -z "${BUCKET}" ]]; then
  echo "Error: --catalog and --bucket are required." >&2
  usage >&2
  exit 1
fi

PRIMARY_LOC="$(tr '[:upper:]' '[:lower:]' <<<"${BQ_LOCATION}")"
REQUIRED_APIS=(
  "biglake.googleapis.com"
  "bigquery.googleapis.com"
  "dataproc.googleapis.com"
  "storage.googleapis.com"
  "dataplex.googleapis.com"
  "compute.googleapis.com"
  "iamcredentials.googleapis.com"
  "serviceusage.googleapis.com"
)

echo "==> BigLake Iceberg REST Catalog (${MODE^^})"
echo "    Project          : ${PROJECT_ID}"
echo "    Catalog          : ${CATALOG_ID} (primary-location=${PRIMARY_LOC})"
echo "    Warehouse Bucket : gs://${BUCKET} (expected location=${BQ_LOCATION})"
echo "    Spark Subnet     : ${SUBNET} (${REGION})"
echo ""

echo "[1/5] Checking required APIs..."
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
if [[ "${MODE}" == "create" && ${#MISSING_APIS[@]} -gt 0 ]]; then
  gcloud services enable "${MISSING_APIS[@]}" --project="${PROJECT_ID}"
fi

echo ""
echo "[2/5] Checking VPC subnet Private Google Access (${SUBNET} in ${REGION})..."
PGA="$(gcloud compute networks subnets describe "${SUBNET}" \
  --region="${REGION}" --project="${PROJECT_ID}" \
  --format="value(privateIpGoogleAccess)" 2>/dev/null || echo "UNKNOWN")"
if [[ "${PGA}" == "True" || "${PGA}" == "true" ]]; then
  echo "  [OK]      privateIpGoogleAccess=True"
else
  echo "  [WARN]    privateIpGoogleAccess=${PGA} (Dataproc Serverless requires True)"
  if [[ "${MODE}" == "create" ]]; then
    gcloud compute networks subnets update "${SUBNET}" \
      --region="${REGION}" \
      --enable-private-ip-google-access \
      --project="${PROJECT_ID}" \
      --quiet
    echo "            -> enabled Private Google Access"
  fi
fi

echo ""
echo "[3/5] Checking GCS warehouse bucket gs://${BUCKET}..."
if BUCKET_LOC="$(gcloud storage buckets describe "gs://${BUCKET}" --project="${PROJECT_ID}" --format="value(location)" 2>/dev/null)"; then
  BUCKET_LOC_LOW="$(tr '[:upper:]' '[:lower:]' <<<"${BUCKET_LOC}")"
  if [[ "${BUCKET_LOC_LOW}" == "${PRIMARY_LOC}" ]]; then
    echo "  [OK]      Exists (location=${BUCKET_LOC}, matches ${BQ_LOCATION})"
  else
    echo "  [WARN]    Exists with location=${BUCKET_LOC}, which differs from --bq-location=${BQ_LOCATION}!"
    echo "            BigQuery 4-part P.C.N.T. joins across mismatched locations will fail."
  fi
else
  echo "  [MISSING] gs://${BUCKET} does not exist"
  if [[ "${MODE}" == "create" ]]; then
    gcloud storage buckets create "gs://${BUCKET}" \
      --project="${PROJECT_ID}" \
      --location="${BQ_LOCATION}" \
      --uniform-bucket-level-access
    echo "            -> created gs://${BUCKET} (${BQ_LOCATION})"
  fi
fi

echo ""
echo "[4/5] Checking BigLake Iceberg REST Catalog '${CATALOG_ID}' & Credential Vending..."
CATALOG_EXISTS="false"
if CRED_MODE="$(gcloud biglake iceberg catalogs describe "${CATALOG_ID}" --project="${PROJECT_ID}" --format="value(credentialMode)" 2>/dev/null)"; then
  CATALOG_EXISTS="true"
  if [[ "${CRED_MODE}" == "VENDED_CREDENTIALS" || "${CRED_MODE}" == "vended-credentials" ]]; then
    echo "  [OK]      Catalog exists (credentialMode=${CRED_MODE})"
  else
    echo "  [WARN]    Catalog exists with credentialMode=${CRED_MODE:-UNSET} (expected VENDED_CREDENTIALS)"
  fi
else
  echo "  [MISSING] Catalog '${CATALOG_ID}' does not exist"
  if [[ "${MODE}" == "create" ]]; then
    gcloud biglake iceberg catalogs create "${CATALOG_ID}" \
      --project="${PROJECT_ID}" \
      --catalog-type=biglake \
      --primary-location="${PRIMARY_LOC}" \
      --default-location="gs://${BUCKET}/warehouse" \
      --credential-mode=vended-credentials
    CATALOG_EXISTS="true"
  fi
fi

if [[ "${CATALOG_EXISTS}" == "true" ]]; then
  CATALOG_SA=""
  MAX_TRIES=$([[ "${MODE}" == "create" ]] && echo 5 || echo 1)
  for ATTEMPT in $(seq 1 "${MAX_TRIES}"); do
    CATALOG_SA="$(gcloud biglake iceberg catalogs describe "${CATALOG_ID}" \
      --project="${PROJECT_ID}" --format="value(biglake-service-account)" 2>/dev/null || true)"
    if [[ -z "${CATALOG_SA}" ]]; then
      CATALOG_SA="$(gcloud biglake iceberg catalogs describe "${CATALOG_ID}" \
        --project="${PROJECT_ID}" --format="value(biglakeServiceAccount)" 2>/dev/null || true)"
    fi
    [[ -n "${CATALOG_SA}" ]] && break
    if [[ "${MODE}" == "create" ]]; then
      echo "    Waiting for async BigLake catalog SA provisioning (${ATTEMPT}/${MAX_TRIES})..."
      sleep 5
    fi
  done

  if [[ -n "${CATALOG_SA}" ]]; then
    echo "  [OK]      Catalog SA: ${CATALOG_SA}"
    BUCKET_POLICY="$(gcloud storage buckets get-iam-policy "gs://${BUCKET}" --format=json 2>/dev/null || echo '{}')"
    if python3 - "${BUCKET_POLICY}" "serviceAccount:${CATALOG_SA}" "roles/storage.objectUser" <<'PY'
import json, sys
p = json.loads(sys.argv[1])
member, role = sys.argv[2], sys.argv[3]
ok = any(b.get("role") == role and member in b.get("members", []) for b in p.get("bindings", []))
sys.exit(0 if ok else 1)
PY
    then
      echo "  [OK]      Catalog SA has roles/storage.objectUser on gs://${BUCKET}"
    else
      echo "  [MISSING] Catalog SA lacks roles/storage.objectUser on gs://${BUCKET}"
      if [[ "${MODE}" == "create" ]]; then
        BOUND="false"
        for ATTEMPT in 1 2 3 4; do
          if gcloud storage buckets add-iam-policy-binding "gs://${BUCKET}" \
            --member="serviceAccount:${CATALOG_SA}" \
            --role="roles/storage.objectUser" \
            --condition=None \
            --quiet >/dev/null 2>&1; then
            BOUND="true"
            echo "            -> granted roles/storage.objectUser"
            break
          fi
          echo "    Waiting for SA propagation before binding bucket IAM (${ATTEMPT}/4)..."
          sleep 8
        done
        if [[ "${BOUND}" != "true" ]]; then
          echo "  [ERROR]   Failed to bind roles/storage.objectUser; retry in ~30s." >&2
          exit 1
        fi
      fi
    fi
  else
    echo "  [WARN]    Could not read biglake-service-account yet (may still be provisioning)."
  fi

  if [[ "${MODE}" == "create" && -n "${SPARK_SA}" ]]; then
    echo "    Granting Spark SA staging/deps access (roles/storage.objectUser) -> ${SPARK_SA}"
    gcloud storage buckets add-iam-policy-binding "gs://${BUCKET}" \
      --member="serviceAccount:${SPARK_SA}" \
      --role="roles/storage.objectUser" \
      --condition=None \
      --quiet >/dev/null
  fi
fi

echo ""
echo "[5/5] Checking Iceberg namespace..."
if [[ -z "${NAMESPACE}" ]]; then
  echo "  [SKIP]    No --namespace specified."
elif [[ "${CATALOG_EXISTS}" == "true" ]]; then
  if gcloud biglake iceberg namespaces describe "${NAMESPACE}" \
    --catalog="${CATALOG_ID}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    echo "  [OK]      Namespace '${NAMESPACE}' exists"
  else
    echo "  [MISSING] Namespace '${NAMESPACE}' does not exist"
    if [[ "${MODE}" == "create" ]]; then
      gcloud biglake iceberg namespaces create "${NAMESPACE}" \
        --catalog="${CATALOG_ID}" \
        --project="${PROJECT_ID}"
      echo "            -> created namespace '${NAMESPACE}'"
    fi
  fi
else
  echo "  [SKIP]    Catalog does not exist yet."
fi

echo ""
echo "==> Reference Endpoints:"
echo "    REST Endpoint : https://biglake.googleapis.com/iceberg/v1/restcatalog"
echo "    Warehouse URI : bl://projects/${PROJECT_ID}/catalogs/${CATALOG_ID}"
if [[ -n "${NAMESPACE}" ]]; then
  echo "    BigQuery P.C.N: \`${PROJECT_ID}.${CATALOG_ID}.${NAMESPACE}.<table_name>\`"
fi
