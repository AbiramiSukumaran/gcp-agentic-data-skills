# AlloyDB Lakehouse Federation, Sync & Direct Iceberg — Troubleshooting Reference

Read this file only when encountering an error.

1. **`bigquery_fdw` returns 0 rows with NO error message (silent empty result):**
   - **Cause:** The AlloyDB cluster's `serviceAccountEmail` lacks `bigquery.readsessions.getData` (`roles/bigquery.readSessionUser`).
   - **Fix:** Bind `roles/bigquery.readSessionUser` (plus `roles/bigquery.dataViewer` and `roles/bigquery.jobUser`) with `--condition=None` via `scripts/audit_alloydb_lakehouse.sh --apply`, then wait ~60s.
2. **`alloydb_sync` fails saying `server "bigquery_server" does not exist`:**
   - **Cause:** `alloydb_sync` requires the `bigquery_fdw` foreign server to be named literally **`bigquery_server`**.
   - **Fix:** Create `SERVER bigquery_server FOREIGN DATA WRAPPER bigquery_fdw` and a `USER MAPPING` for the calling database user.
3. **`alloydb_sync` or `USING iceberg` unavailable on the cluster:**
   - **Cause:** Both features require **PostgreSQL 18 (`--database-version=POSTGRES_18`)** plus their corresponding database flags (`alloydb_sync.enabled=on`; `google_columnar_engine.enabled=on` + `google_columnar_engine.enable_iceberg_reads=on`).
4. **`CREATE EXTENSION alloydb_sync` fails inside a multi-statement transaction:**
   - **Fix:** Execute `CREATE EXTENSION IF NOT EXISTS alloydb_sync CASCADE;` in its **own committed transaction** before calling sync functions.
5. **`alloydb_sync.job_status` returns empty even though a job was started:**
   - **Cause:** Only the exact PostgreSQL user who initiated a sync job can view it in `alloydb_sync.job_status`, cancel it (`cancel_import_job`), or delete it (`delete_bq_sync_table`).
6. **`refresh_interval` truncated or rejected in `create_bq_sync_table`:**
   - **Cause:** Months and years are unsupported; mixed units (e.g., `'90 minutes'`, `'1 hour 30 minutes'`) truncate to the whole largest unit (`'1 hour'`).
   - **Fix:** Specify a single whole unit of days, hours `< 24`, minutes `< 60`, or seconds `< 60` and pass `on_exists = 'replace'`.
7. **Sync job stuck in `QUEUED` or `RUNNING` after worker exhaustion or restart:**
   - **Fix:** As the user who started the job:
     ```sql
     UPDATE alloydb_sync.import_job_status
     SET status = 'FAILED'
     WHERE status IN ('QUEUED', 'RUNNING');
     ```
     Then re-run `import_bq_table` with `on_exists = 'replace'`.
8. **Orphaned scheduler errors after dropping a periodic sync table:**
   - **Cause:** Using raw PostgreSQL `DROP TABLE` leaves background scheduler hooks active.
   - **Fix:** Always remove periodic sync tables using `SELECT alloydb_sync.delete_bq_sync_table('<schema.table>');`.
9. **`USING iceberg` fails against a BigLake catalog:**
   - **Check 1:** Catalog must use **`end-user`** credential mode (`vended-credentials` is not supported yet for direct `USING iceberg` Preview — use `bigquery_fdw` or `alloydb_sync` instead).
   - **Check 2:** URI must use **`databases/`** (not `namespaces/`): `bl://projects/<P>/catalogs/<C>/databases/<NS>/tables/<T>`.
   - **Check 3:** Underlying table must be Parquet (not ORC), have **no schema evolution**, and have **no Iceberg v2 positional/equality delete files** or v3 deletion vectors.
   - **Check 4:** Calling DB user must hold the `alloydbsuperuser` role to run `CREATE TABLE ... USING iceberg`.
10. **`ERROR: Columnar engine population heap is full during population`:**
    - **Cause:** Large Parquet row groups exceed the per-worker population heap limit on smaller instances.
    - **Fix:** Reduce parallel population workers in the session before calling `google_columnar_engine_add`:
      ```sql
      SET google_job_scheduler.max_parallel_workers_per_job = 0;
      SELECT google_columnar_engine_add('<table_name>');
      ```
11. **`gcloud alloydb instances create` rejects `--assign-inbound-public-ip`:**
    - **Fix:** Pass `--assign-inbound-public-ip=ASSIGN_IPV4` (or `NO_PUBLIC_IP`), NOT `true`, and set `password.enforce_complexity=on` with a complex password.
12. **`DROP DATABASE` blocked by active background worker:**
    - **Cause:** The `alloydb_sync` `job_tracker` worker stays connected while periodic sync tables exist or for 10 seconds after recent sync activity.
    - **Fix:** Delete periodic sync tables via `delete_bq_sync_table()` and wait 10s, or run `DROP DATABASE <db> WITH (FORCE);`.
13. **Large `alloydb_sync` import hits temporary file size limit:**
    - **Fix:** Increase the instance's `temp_file_limit` (and optionally `work_mem`) database flag.
14. **`alloydb_sync.job_status` fails with `non-table entities cannot be read with the storage API`:**
    - **Cause:** `alloydb_sync` streams rows via the BigQuery Storage Read API, which cannot read a logical BigQuery `VIEW` directly.
    - **Fix:** Materialize the view into a native BigQuery table first (`CREATE OR REPLACE TABLE \`<PROJECT>.<DATASET>.<SERVING_TABLE>\` AS SELECT * FROM \`<PROJECT>.<DATASET>.<VIEW>\`;`), then run `import_bq_table` / `create_bq_sync_table` against that table.
15. **`alloydb_sync.job_status` fails with `Invalid project ID '<project>.<catalog>'`:**
    - **Cause:** `alloydb_sync` parses the source string strictly as 3-part `project.dataset.table`; passing a 4-part BigLake Iceberg string (`project.catalog.namespace.table`) causes the parser to treat `<project>.<catalog>` as the project ID.
    - **Fix:** Materialize the 4-part Iceberg table into a 3-part native BigQuery serving table first (`CREATE OR REPLACE TABLE \`<PROJECT>.<DATASET>.<SERVING_TABLE>\` AS SELECT * FROM \`<PROJECT>.<CATALOG>.<NAMESPACE>.<TABLE>\`;`), remove any failed mirror registration with `SELECT alloydb_sync.delete_bq_sync_table('<schema.table>');`, and sync from the 3-part table.
