---
name: gcp-alloydb-iceberg-sync
description: >-
  Audits, recommends, and generates verified SQL for connecting AlloyDB for
  PostgreSQL 18 clusters to BigQuery and Apache Iceberg on Google Cloud across
  three patterns: live lakehouse federation (bigquery_fdw), managed table sync
  (alloydb_sync one-time writable imports and periodic mirrors), and direct
  Apache Iceberg access (USING iceberg + Columnar Engine Custom Scan). Use this
  skill whenever a developer wants to read BigQuery or BigLake Iceberg tables
  from AlloyDB, verify PostgreSQL 18 flags and per-cluster service account IAM,
  scaffold sync or foreign table DDL, or troubleshoot silent empty FDW results,
  sync intervals, or Columnar Engine population.
---

# Google Cloud AlloyDB Lakehouse Federation, Sync & Direct Iceberg

Audit, design, and configure **BigQuery and Apache Iceberg integration** inside **any AlloyDB for PostgreSQL cluster** on Google Cloud.

## Operating Rules
1. **Work on the user's real resources:** Prompt for `PROJECT_ID`, `REGION`, `CLUSTER_ID`, `INSTANCE_ID`, target BigQuery dataset/table (or BigLake `catalog.namespace.table`), and optional GCS bucket. Never assume fixed cluster, catalog, or table names.
2. **Read-only first:** Always run `audit_alloydb_lakehouse.sh` in default read-only mode before offering `--apply`. Require explicit user confirmation before updating database flags (restarts the instance!) or binding IAM roles (`--condition=None`).
3. **Never leak secrets:** Never hardcode passwords, project IDs, or personal emails into committed files.
4. **Enforce critical platform rules:**
   - Both `alloydb_sync` and direct `USING iceberg` require **PostgreSQL 18 (`POSTGRES_18`)**.
   - The `bigquery_fdw` foreign server **must be named `bigquery_server`** for `alloydb_sync` to work.
   - Always bind **`roles/bigquery.readSessionUser`** on the per-cluster `serviceAccountEmail` — missing `bigquery.readsessions.getData` returns **silent empty results with no error**.
   - Run `CREATE EXTENSION IF NOT EXISTS alloydb_sync CASCADE;` in its **own committed transaction**.
   - **Sync only 3-part native BigQuery tables (`project.dataset.table`) with `alloydb_sync`:** Do NOT pass logical BigQuery `VIEW`s (Storage Read API fails with `non-table entities cannot be read with the storage API`) or 4-part Iceberg strings (`project.catalog.namespace.table` fails with `Invalid project ID '<project>.<catalog>'`). Materialize views or 4-part Iceberg tables into a native 3-part BigQuery serving table first.
   - Never run raw `DROP TABLE` on a periodic sync table — always call `alloydb_sync.delete_bq_sync_table('<schema.table>')`.
   - For direct `USING iceberg` (Preview), BigLake catalogs **must use `end-user` credential mode** (not `vended-credentials`), tables must have **no schema migration and no v2 delete files**, and `bl://` URIs use **`databases/`** (not `namespaces/`).
5. **Progressive disclosure:** Read [`./references/patterns_and_type_mapping.md`](./references/patterns_and_type_mapping.md) for type mappings and decision criteria, and [`./references/troubleshooting.md`](./references/troubleshooting.md) when resolving errors.
6. **Schema-First & No-Improvised-SQL Rule:** NEVER guess table or column names from prose. Before writing or running PostgreSQL/AlloyDB queries, inspect live schemas via `\d <schema.table>` / `information_schema.columns` (or read actual DDL/SQL files in the workspace), emit explicit `<PLACEHOLDER>` tokens when offline, and validate queries via `EXPLAIN (COSTS OFF) ...` before presenting them as verified.

---

## Step 1 — Choose the Right Integration Pattern(s)
Use [`./references/patterns_and_type_mapping.md`](./references/patterns_and_type_mapping.md) to match the workload:
- **`bigquery_fdw` (Live Federation):** Real-time in-place reads with filter/aggregate pushdown. Supports governed BigQuery views, `vended-credentials` BigLake catalogs, and schema-evolved Iceberg tables (`dataset 'catalog.namespace'`).
- **`alloydb_sync` (Managed Sync, PG 18 only):** Local PostgreSQL storage for sub-ms/low-ms OLTP reads and high concurrency (requires 3-part native BigQuery tables; materialize views or 4-part Iceberg tables first):
  - `import_bq_table` → one-time **writable** independent copy.
  - `create_bq_sync_table` → scheduled **read-only** mirror (single whole-unit `refresh_interval`, e.g., `'1 hour'`, `'12 hours'`, `'30 minutes'`; `on_exists = 'replace'`).
- **`USING iceberg` + Columnar Engine (Direct Access, Preview, PG 18+):** Direct Parquet reads from GCS (`gs://...`) or `end-user` BigLake catalogs (`bl://projects/<P>/catalogs/<C>/databases/<NS>/tables/<T>`), accelerated in memory via `google_columnar_engine_add()` → `Custom Scan (ColumnarScan)`.

---

## Step 2 — Audit Cluster Version, Flags, IAM & Catalog Mode (Read-Only Default)
Run the read-only auditor against the user's cluster:
```bash
bash <skill-dir>/scripts/audit_alloydb_lakehouse.sh \
  --project "${PROJECT_ID}" \
  --region us-central1 \
  --cluster my-pg18-cluster \
  --instance my-pg18-primary \
  --bucket my-warehouse-bucket \
  --catalog my_biglake_catalog
```
Checks:
- Required APIs (`alloydb`, `bigquery`, `bigquerystorage`, `biglake`, `storage`, `servicenetworking`)
- Cluster PostgreSQL version (`POSTGRES_18` required for `alloydb_sync` & `USING iceberg`)
- Instance database flags (`bigquery_fdw.enabled`, `alloydb_sync.enabled`, `google_columnar_engine.enabled`, `google_columnar_engine.enable_iceberg_reads`)
- Per-cluster `serviceAccountEmail` (`gcloud beta alloydb clusters describe`) and all 5 required IAM roles
- BigLake catalog `credentialMode` (warns if `VENDED_CREDENTIALS` is selected for direct `USING iceberg` and recommends `bigquery_fdw` / `alloydb_sync` or an `end-user` catalog)

Only after explicit user confirmation, re-run with `--apply` (note: updating database flags restarts the AlloyDB instance).

---

## Step 3 — Generate Verified PostgreSQL 18 SQL
Use the zero-dependency generator (validates single whole-unit `refresh_interval` constraints and 3-part dataset names automatically):

**Foreign Data Wrapper (`bigquery_fdw`):**
```bash
python3 <skill-dir>/scripts/render_alloydb_sql.py \
  --mode fdw \
  --project "${PROJECT_ID}" \
  --dataset my_dataset \
  --table my_table \
  --dest-table public.ft_my_table \
  --user postgres
```
*(For 4-part BigLake Iceberg tables via `bigquery_fdw`, pass `--dataset my_catalog.my_namespace`.)*

**One-time writable import (`alloydb_sync` — 3-part native BigQuery table):**
```bash
python3 <skill-dir>/scripts/render_alloydb_sql.py \
  --mode sync-once \
  --project "${PROJECT_ID}" \
  --dataset my_dataset \
  --table my_table \
  --dest-table public.local_my_table \
  --pk id
```

**Periodic read-only mirror (`alloydb_sync` — 3-part native BigQuery table):**
```bash
python3 <skill-dir>/scripts/render_alloydb_sql.py \
  --mode sync-periodic \
  --project "${PROJECT_ID}" \
  --dataset my_dataset \
  --table inventory_snapshot \
  --dest-table public.inventory_mirror \
  --interval "1 hour" \
  --pk warehouse_id,sku
```

**Direct Apache Iceberg (`USING iceberg` + Columnar Engine):**
```bash
python3 <skill-dir>/scripts/render_alloydb_sql.py \
  --mode iceberg \
  --project "${PROJECT_ID}" \
  --catalog my_euc_catalog \
  --namespace my_namespace \
  --table my_append_only_table \
  --dest-table public.my_table_iceberg
```

---

## Step 4 — Verify Execution & Plans
- **`bigquery_fdw`:** Run a bounded `SELECT ... LIMIT 10`. If 0 rows return with no error, re-verify `roles/bigquery.readSessionUser` on the cluster `serviceAccountEmail`.
- **`alloydb_sync`:** Monitor as the **same** database user who started the job:
  ```sql
  SELECT import_id, status, records_processed, total_records, error_message
  FROM alloydb_sync.job_status;
  ```
- **`USING iceberg` + Columnar Engine:** Connect as an `alloydbsuperuser`, call `google_columnar_engine_add('<table>')`, verify `status = 'USABLE'` in `g_columnar_relations`, and confirm `Custom Scan (ColumnarScan)` in `EXPLAIN (ANALYZE, COSTS OFF)`. After external Iceberg appends, run `SELECT google_columnar_engine_refresh('<table>');`.
- For errors (including population heap full, stuck `QUEUED`/`RUNNING` jobs, or `DROP DATABASE` blocked by `job_tracker`), consult [`./references/troubleshooting.md`](./references/troubleshooting.md).
