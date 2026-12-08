---
name: gcp-biglake-iceberg-ops
description: >-
  Audits, provisions, and operates zero-copy Apache Iceberg lakehouses on Google
  Cloud using BigLake Metastore (Iceberg REST Catalog) in vended-credentials mode,
  Managed Service for Apache Spark (Dataproc Serverless Runtime 2.3 with
  GoogleAuthManager), BigQuery 4-part P.C.N.T. joins and Time Travel audits
  (FOR SYSTEM_TIME AS OF / FOR SYSTEM_VERSION AS OF), and open-source PyIceberg.
  Use this skill whenever a developer wants to set up or debug a BigLake Iceberg
  catalog, verify credential vending IAM, check VPC Private Google Access, render
  Spark REST catalog properties, inspect Iceberg snapshots via PyIceberg, or write
  zero-copy BigQuery Iceberg queries on their own project.
---

# Google Cloud BigLake Apache Iceberg Operations

Audit, configure, query, and troubleshoot **multi-engine zero-copy Apache Iceberg tables** in **any Google Cloud project** via **BigLake Metastore (Iceberg REST Catalog)** and **Credential Vending** (`https://biglake.googleapis.com/iceberg/v1/restcatalog`).

## Operating Rules
1. **Work on the user's real resources:** Prompt for `PROJECT_ID`, `CATALOG_ID`, `NAMESPACE`, `GCS_BUCKET`, BigQuery location (e.g., `US` / `EU` / `us-central1`), and Spark region/subnet (`default` unless specified). Never assume fixed catalog or table names.
2. **Read-only first:** Always run `provision_or_audit_catalog.sh` in default `--mode audit` before offering `--mode create`. Require explicit user confirmation before creating buckets, catalogs, IAM bindings, or enabling Private Google Access.
3. **Preserve Credential Vending least privilege:** Analysts should receive BigLake catalog roles (`roles/biglake.viewer` / `editor` / `admin`)—**not** blanket GCS bucket permissions. Only the auto-provisioned `biglake-service-account` needs `roles/storage.objectUser` on the warehouse bucket to mint short-lived tokens.
4. **Enforce location alignment:** The GCS warehouse bucket location and BigLake `--primary-location` (lowercase, e.g., `us`) **must** match the target BigQuery dataset location (`US`) so BigQuery 4-part `P.C.N.T.` zero-copy joins do not fail with cross-location errors.
5. **Progressive disclosure:** Read [`./references/bq_pcnt_and_timetravel.md`](./references/bq_pcnt_and_timetravel.md) when writing SQL or planning AWS Glue federation, and [`./references/troubleshooting.md`](./references/troubleshooting.md) when resolving errors.
6. **Schema-First & No-Improvised-SQL Rule:** NEVER guess catalog, namespace, table, or column names from prose. Inspect actual Iceberg schemas via `scripts/inspect_iceberg_vended.py` or BigQuery `INFORMATION_SCHEMA.COLUMNS` (or read local SQL/Spark files) before writing queries; use explicit `<PLACEHOLDER>` tokens when offline, and validate BigQuery SQL via `bq query --use_legacy_sql=false --dry_run`.

---

## Step 1 — Audit (or Provision) Catalog, Bucket, VPC Subnet & IAM
Run the read-only audit first:
```bash
bash <skill-dir>/scripts/provision_or_audit_catalog.sh \
  --mode audit \
  --project "${PROJECT_ID}" \
  --catalog "${CATALOG_ID}" \
  --bucket "${GCS_BUCKET}" \
  --namespace "${NAMESPACE}" \
  --bq-location US \
  --region us-central1 \
  --subnet default
```
This checks:
- Required APIs (`biglake.googleapis.com`, `bigquery.googleapis.com`, `dataproc.googleapis.com`, `storage.googleapis.com`, `dataplex.googleapis.com`)
- VPC subnet **Private Google Access** (required by Dataproc Serverless workers without external IPs)
- GCS bucket existence & location alignment
- BigLake catalog `credentialMode` (`VENDED_CREDENTIALS`)
- Auto-provisioned `biglake-service-account` existence & `roles/storage.objectUser` binding on the bucket
- Target Iceberg namespace existence

Only after explicit user approval, re-run with `--mode create` (handles the eventual-consistency retry loop while Google Cloud provisions `biglake-service-account` asynchronously, and binds IAM with `--condition=None`).

---

## Step 2 — Generate Verified Managed Spark (Runtime 2.3) Iceberg Config
> **Critical Runtime Note:** Dataproc Serverless `< 2.2.60` throws `ClassNotFoundException: org.apache.iceberg.gcp.auth.GoogleAuthManager`. Always default to `--version 2.3`.

Render exact `spark.sql.*` catalog properties (or a full `gcloud dataproc batches submit pyspark` command):
```bash
python3 <skill-dir>/scripts/render_spark_iceberg_props.py \
  --project "${PROJECT_ID}" \
  --catalog "${CATALOG_ID}" \
  --bucket "${GCS_BUCKET}" \
  --region us-central1 \
  --service-account "spark-lakehouse-sa@${PROJECT_ID}.iam.gserviceaccount.com" \
  --script "gs://${GCS_BUCKET}/scripts/my_iceberg_job.py"
```
*(Supports `--format props|gcloud|json` and optional transparent label `--with-label`.)*

---

## Step 3 — Inspect Live Tables, Schema & Snapshots via PyIceberg
Requires `pyiceberg[pyarrow,gcsfs]>=0.9.0` and `google-auth` (only needed if executing this script; checks ADC credentials with zero direct GCS bucket IAM).

List namespaces and tables:
```bash
python3 <skill-dir>/scripts/inspect_iceberg_vended.py \
  --project "${PROJECT_ID}" \
  --catalog "${CATALOG_ID}" \
  --namespace "${NAMESPACE}"
```
Inspect a specific table's schema, snapshot history (`v1 → current`), and emit ready-to-paste BigQuery Time Travel clauses (`FOR SYSTEM_TIME AS OF` / `FOR SYSTEM_VERSION AS OF`):
```bash
python3 <skill-dir>/scripts/inspect_iceberg_vended.py \
  --project "${PROJECT_ID}" \
  --catalog "${CATALOG_ID}" \
  --namespace "${NAMESPACE}" \
  --table my_iceberg_table \
  --preview 5
```

---

## Step 4 — Build BigQuery 4-Part `P.C.N.T.` Joins & Time Travel Audits
Read [`./references/bq_pcnt_and_timetravel.md`](./references/bq_pcnt_and_timetravel.md) for verified templates using:
- **4-part P.C.N.T. naming:** `` `<PROJECT_ID>.<CATALOG_ID>.<NAMESPACE>.<TABLE>` ``
- **Time Travel delta audit:** Compare any historical snapshot timestamp (`FOR SYSTEM_TIME AS OF TIMESTAMP '...'`) or snapshot ID (`FOR SYSTEM_VERSION AS OF <snapshot_id>`) from Step 3 against the live snapshot.
- **Governed executive view:** Wrap multi-engine joins in a native BigQuery view so Knowledge Catalog (`LookupContext`) indexes unified context across BigQuery and Iceberg tables.

Always validate generated SQL with a zero-cost dry run before executing:
```bash
bq query --use_legacy_sql=false --dry_run < path/to/query.sql
```

---

## Step 5 — Verify Governance & Troubleshoot
- If the user wants AI agents grounded on the newly created BigQuery view or Iceberg semantics, chain into the **`gcp-knowledge-grounding`** skill (`lookup_context.py --search "<CATALOG_ID>"`).
- For cross-cloud **AWS Glue / S3** federation questions, check the OIDC per-project trust policy requirements in [`./references/bq_pcnt_and_timetravel.md`](./references/bq_pcnt_and_timetravel.md) (anonymous public S3 buckets are not supported).
- For any failure, consult [`./references/troubleshooting.md`](./references/troubleshooting.md).
