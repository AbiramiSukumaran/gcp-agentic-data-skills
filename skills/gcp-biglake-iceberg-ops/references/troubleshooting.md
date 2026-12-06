# BigLake Apache Iceberg Operations — Troubleshooting Reference

Read this file only when encountering an error.

1. **BigQuery 4-part `P.C.N.T.` join fails with `Dataset ... was not found in location` or cross-location join error:**
   - **Cause:** BigQuery dataset location (e.g., multi-region `US`) does not match the GCS warehouse bucket or BigLake catalog `--primary-location` (e.g., `us-central1`).
   - **Fix:** Align bucket location and catalog `--primary-location` (lowercase: `us` for `US`, `eu` for `EU`).
2. **Binding `roles/storage.objectUser` to `biglake-service-account` fails with `Service account ... does not exist`:**
   - **Cause:** Eventual consistency — Google Cloud provisions `biglake-service-account` asynchronously immediately after `gcloud biglake iceberg catalogs create`.
   - **Fix:** Wait 15–30 seconds and re-run `scripts/provision_or_audit_catalog.sh --mode create` (idempotent, includes retry loop).
3. **Managed Spark fails with `Subnetwork ... does not have Private Google Access enabled`:**
   - **Cause:** Dataproc Serverless workers run without external IPs and require Private Google Access on the VPC subnet.
   - **Fix:** Run:
     ```bash
     gcloud compute networks subnets update "${SUBNET:-default}" \
       --region="${REGION:-us-central1}" \
       --enable-private-ip-google-access \
       --project="${PROJECT_ID}"
     ```
4. **Managed Spark fails with `ClassNotFoundException: org.apache.iceberg.gcp.auth.GoogleAuthManager`:**
   - **Cause:** Dataproc Serverless runtime `< 2.2.60` does not bundle `GoogleAuthManager`.
   - **Fix:** Pass `--version=2.3` (default in `scripts/render_spark_iceberg_props.py`).
5. **PyIceberg fails with `403 Forbidden` / `AccessDenied` reading Parquet from GCS:**
   - **Cause:** Catalog not created with `--credential-mode=vended-credentials`, `biglake-service-account` missing `roles/storage.objectUser` on the warehouse bucket, or expired ADC token.
   - **Fix:** Run `gcloud auth application-default login` and run `scripts/provision_or_audit_catalog.sh --mode audit` to confirm `VENDED_CREDENTIALS` and bucket IAM.
6. **PyIceberg fails with `ModuleNotFoundError: No module named 'pyiceberg'` or missing `pyarrow`/`gcsfs`:**
   - **Fix:** `pip install "pyiceberg[pyarrow,gcsfs]>=0.9.0" google-auth pyarrow`
7. **BigQuery Time Travel returns `Invalid snapshot time` or zero delta between snapshots:**
   - **Cause:** Timestamp lies *before* Snapshot v1 committed or *after* the latest snapshot committed.
   - **Fix:** Run `scripts/inspect_iceberg_vended.py --namespace <ns> --table <tbl>` and copy the exact UTC `committed_at` timestamp or switch to `FOR SYSTEM_VERSION AS OF <snapshot_id>`.
8. **Cross-cloud federation against a public anonymous AWS S3 bucket fails:**
   - **Cause:** BigLake Cross-Cloud Catalog Federation requires per-project AWS IAM Role OIDC trust policies (`accounts.google.com:sub`); anonymous S3 access is unsupported.
