#!/usr/bin/env bash
# Audits (default, read-only) or applies (--apply) prerequisites for AlloyDB for
# PostgreSQL 18 BigQuery & Apache Iceberg integrations:
#   - Required APIs (alloydb, bigquery, bigquerystorage, biglake, storage, servicenetworking)
#   - Cluster PostgreSQL version (POSTGRES_18 required for alloydb_sync & USING iceberg)
#   - Instance database flags (bigquery_fdw, alloydb_sync, columnar engine + iceberg reads)
#   - Per-cluster serviceAccountEmail IAM roles (including critical readSessionUser!)
#   - Optional GCS bucket storage.objectViewer binding
#   - Optional BigLake catalog credentialMode compatibility check
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-}"
REGION="us-central1"
CLUSTER_ID=""
INSTANCE_ID=""
BUCKET=""
CATALOG_ID=""
APPLY="false"
APPLY_FLAGS="false"

usage() {
  cat <<'EOF'
Usage: audit_alloydb_lakehouse.sh --project <ID> --cluster <CLUSTER> --instance <INST> [OPTIONS]

Modes:
  (default)       Read-only audit of APIs, PG version, instance flags, cluster SA IAM & catalog mode.
  --apply         Enable missing APIs and bind missing IAM roles (--condition=None).
  --apply-flags   Also update AlloyDB instance database flags (WARNING: restarts the instance!).

Options:
  --project <id>      GCP Project ID (defaults to PROJECT_ID env or gcloud default)
  --region <region>   AlloyDB cluster region (default: us-central1)
  --cluster <id>      AlloyDB cluster ID (required)
  --instance <id>     AlloyDB primary instance ID (required)
  --bucket <name>     Optional GCS bucket (without gs://) to check storage.objectViewer for cluster SA
  --catalog <id>      Optional BigLake Iceberg catalog ID to check credentialMode compatibility
  --apply             Enable missing APIs and grant missing IAM roles (confirm with user first!)
  --apply-flags       Update missing database flags on the instance (triggers restart!)
  -h, --help          Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT_ID="${2:?Missing value for --project}"; shift 2 ;;
    --region) REGION="${2:?Missing value for --region}"; shift 2 ;;
    --cluster) CLUSTER_ID="${2:?Missing value for --cluster}"; shift 2 ;;
    --instance) INSTANCE_ID="${2:?Missing value for --instance}"; shift 2 ;;
    --bucket)
      BUCKET="${2:?Missing value for --bucket}"
      BUCKET="${BUCKET#gs://}"
      BUCKET="${BUCKET%/}"
      shift 2
      ;;
    --catalog) CATALOG_ID="${2:?Missing value for --catalog}"; shift 2 ;;
    --apply) APPLY="true"; shift ;;
    --apply-flags) APPLY_FLAGS="true"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Error: unknown option '$1'" >&2; usage >&2; exit 1 ;;
  esac
done

if [[ -z "${PROJECT_ID}" ]]; then
  PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
fi
if [[ -z "${PROJECT_ID}" || "${PROJECT_ID}" == "(unset)" ]]; then
  echo "Error: pass --project <PROJECT_ID> or set PROJECT_ID." >&2
  exit 1
fi
if [[ -z "${CLUSTER_ID}" || -z "${INSTANCE_ID}" ]]; then
  echo "Error: --cluster and --instance are required." >&2
  usage >&2
  exit 1
fi

REQUIRED_APIS=(
  "alloydb.googleapis.com"
  "bigquery.googleapis.com"
  "bigquerystorage.googleapis.com"
  "biglake.googleapis.com"
  "storage.googleapis.com"
  "servicenetworking.googleapis.com"
  "compute.googleapis.com"
  "cloudresourcemanager.googleapis.com"
)

CLUSTER_ROLES=(
  "roles/bigquery.dataViewer"
  "roles/bigquery.readSessionUser"
  "roles/bigquery.jobUser"
  "roles/biglake.viewer"
)

echo "==> AlloyDB Lakehouse Readiness ($( [[ "${APPLY}" == "true" || "${APPLY_FLAGS}" == "true" ]] && echo APPLY || echo READ-ONLY AUDIT ))"
echo "    Project  : ${PROJECT_ID}"
echo "    Cluster  : ${CLUSTER_ID} (${REGION})"
echo "    Instance : ${INSTANCE_ID}"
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
if [[ "${APPLY}" == "true" && ${#MISSING_APIS[@]} -gt 0 ]]; then
  gcloud services enable "${MISSING_APIS[@]}" --project="${PROJECT_ID}"
fi

echo ""
echo "[2/5] Checking AlloyDB cluster version & per-cluster serviceAccountEmail..."
DB_VERSION="$(gcloud alloydb clusters describe "${CLUSTER_ID}" \
  --region="${REGION}" --project="${PROJECT_ID}" \
  --format="value(databaseVersion)" 2>/dev/null || echo "NOT_FOUND")"
if [[ "${DB_VERSION}" == "POSTGRES_18" ]]; then
  echo "  [OK]      databaseVersion=${DB_VERSION} (supports bigquery_fdw, alloydb_sync & USING iceberg)"
elif [[ "${DB_VERSION}" == "NOT_FOUND" ]]; then
  echo "  [MISSING] Cluster '${CLUSTER_ID}' not found in ${REGION}"
  exit 1
else
  echo "  [WARN]    databaseVersion=${DB_VERSION} — alloydb_sync and direct USING iceberg require POSTGRES_18!"
fi

CLUSTER_SA="$(gcloud beta alloydb clusters describe "${CLUSTER_ID}" \
  --region="${REGION}" --project="${PROJECT_ID}" \
  --format="value(serviceAccountEmail)" 2>/dev/null || true)"
if [[ -n "${CLUSTER_SA}" ]]; then
  echo "  [OK]      serviceAccountEmail=${CLUSTER_SA}"
else
  echo "  [WARN]    Could not read serviceAccountEmail via gcloud beta alloydb clusters describe."
fi

echo ""
echo "[3/5] Checking instance database flags..."
INST_JSON="$(gcloud alloydb instances describe "${INSTANCE_ID}" \
  --cluster="${CLUSTER_ID}" --region="${REGION}" --project="${PROJECT_ID}" \
  --format=json 2>/dev/null || echo '{}')"

MISSING_FLAGS="$(python3 - "${INST_JSON}" <<'PY'
import json, sys
inst = json.loads(sys.argv[1])
flags = inst.get("databaseFlags", {}) or {}
required = [
    ("bigquery_fdw.enabled", "on"),
    ("alloydb_sync.enabled", "on"),
    ("google_columnar_engine.enabled", "on"),
    ("google_columnar_engine.enable_iceberg_reads", "on"),
]
missing = []
for k, want in required:
    got = str(flags.get(k, "")).lower()
    if got == want:
        print(f"  [OK]      {k}={got}", file=sys.stderr)
    else:
        print(f"  [MISSING] {k} (current={got or 'unset'}, expected={want})", file=sys.stderr)
        missing.append(f"{k}={want}")
print(",".join(missing))
PY
)"

if [[ "${APPLY_FLAGS}" == "true" && -n "${MISSING_FLAGS}" ]]; then
  echo "  ==> Merging and updating flags on '${INSTANCE_ID}' (instance will restart)..."
  MERGED_FLAGS="$(python3 - "${INST_JSON}" "${MISSING_FLAGS}" <<'PY'
import json, sys
flags = dict((json.loads(sys.argv[1]).get("databaseFlags") or {}))
for pair in sys.argv[2].split(","):
    if "=" in pair:
        k, v = pair.split("=", 1)
        flags[k] = v
print(",".join(f"{k}={v}" for k, v in sorted(flags.items())))
PY
)"
  gcloud alloydb instances update "${INSTANCE_ID}" \
    --cluster="${CLUSTER_ID}" --region="${REGION}" --project="${PROJECT_ID}" \
    --database-flags="${MERGED_FLAGS}"
fi

echo ""
echo "[4/5] Checking per-cluster service account IAM bindings..."
if [[ -n "${CLUSTER_SA}" ]]; then
  MEMBER="serviceAccount:${CLUSTER_SA}"
  CURRENT_ROLES="$(gcloud projects get-iam-policy "${PROJECT_ID}" \
    --flatten="bindings[].members" \
    --filter="bindings.members:${MEMBER}" \
    --format="value(bindings.role)" 2>/dev/null || true)"

  for ROLE in "${CLUSTER_ROLES[@]}"; do
    if grep -qx "${ROLE}" <<<"${CURRENT_ROLES}"; then
      echo "  [OK]      ${ROLE}"
    else
      if [[ "${ROLE}" == "roles/bigquery.readSessionUser" ]]; then
        echo "  [MISSING] ${ROLE}  (CRITICAL: missing causes silent empty bigquery_fdw results!)"
      else
        echo "  [MISSING] ${ROLE}"
      fi
      if [[ "${APPLY}" == "true" ]]; then
        gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
          --member="${MEMBER}" --role="${ROLE}" --condition=None --quiet >/dev/null
        echo "            -> granted ${ROLE}"
      fi
    fi
  done

  if [[ -n "${BUCKET}" ]]; then
    BPOLICY="$(gcloud storage buckets get-iam-policy "gs://${BUCKET}" --format=json 2>/dev/null || echo '{}')"
    if python3 - "${BPOLICY}" "${MEMBER}" "roles/storage.objectViewer" <<'PY'
import json, sys
p = json.loads(sys.argv[1])
m, r = sys.argv[2], sys.argv[3]
sys.exit(0 if any(b.get("role") == r and m in b.get("members", []) for b in p.get("bindings", [])) else 1)
PY
    then
      echo "  [OK]      roles/storage.objectViewer on gs://${BUCKET}"
    else
      echo "  [MISSING] roles/storage.objectViewer on gs://${BUCKET}"
      if [[ "${APPLY}" == "true" ]]; then
        gcloud storage buckets add-iam-policy-binding "gs://${BUCKET}" \
          --member="${MEMBER}" --role="roles/storage.objectViewer" --condition=None --quiet >/dev/null
        echo "            -> granted roles/storage.objectViewer on gs://${BUCKET}"
      fi
    fi
  fi
else
  echo "  [SKIP]    Cluster serviceAccountEmail unavailable."
fi

echo ""
echo "[5/5] Checking optional BigLake catalog credentialMode..."
if [[ -z "${CATALOG_ID}" ]]; then
  echo "  [SKIP]    No --catalog specified."
else
  CMODE="$(gcloud biglake iceberg catalogs describe "${CATALOG_ID}" \
    --project="${PROJECT_ID}" --format="value(credentialMode)" 2>/dev/null || echo "NOT_FOUND")"
  case "${CMODE}" in
    END_USER|end-user|"")
      echo "  [OK]      Catalog '${CATALOG_ID}' credentialMode=${CMODE:-END_USER} (compatible with USING iceberg, bigquery_fdw & alloydb_sync)"
      ;;
    VENDED_CREDENTIALS|vended-credentials)
      echo "  [INFO]    Catalog '${CATALOG_ID}' credentialMode=${CMODE}"
      echo "            - bigquery_fdw & alloydb_sync: SUPPORTED (via BigQuery 4-part Catalog.Namespace)"
      echo "            - Direct USING iceberg (Preview): NOT SUPPORTED (requires an 'end-user' catalog)"
      ;;
    *)
      echo "  [WARN]    Catalog '${CATALOG_ID}' returned credentialMode=${CMODE}"
      ;;
  esac
fi

echo ""
echo "==> Audit complete."
