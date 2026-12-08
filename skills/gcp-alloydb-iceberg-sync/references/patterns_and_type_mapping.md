# AlloyDB PostgreSQL 18 Lakehouse Patterns & Verified Data Type Mappings

## 1. Pattern Selection Matrix

| Dimension | `bigquery_fdw` (Federation) | `alloydb_sync` (PG 18 only) | `USING iceberg` (Preview, PG 18+) |
|---|---|---|---|
| **Execution Path** | BigQuery Storage Read API (in place) | Background worker streams BigQuery → local heap | Direct Parquet reads from GCS / `bl://` via Columnar Engine |
| **Freshness** | Real-time | Static (`import_bq_table`) or scheduled mirror (`create_bq_sync_table`) | Latest snapshot (direct scan) or cached snapshot (`refresh()`) |
| **Write Mode** | Read-only | **Writable** (`import_bq_table`) / Read-only (`create_bq_sync_table`) | Read-only (`SELECT` only) |
| **BigLake `vended-credentials`?** | Yes (via `dataset 'catalog.namespace'`) | Via materialized 3-part BQ serving table *(4-part strings & logical views fail)* | **No** (`end-user` mode only) |
| **Schema-evolved Iceberg / v2 deletes?** | Yes (via BigQuery) | Via materialized 3-part BQ serving table | **No** (un-migrated schema, no v2 delete files or v3 deletion vectors) |
| **Concurrency / Latency** | Pushdown analytical latency | Low-ms OLTP reads; scales across AlloyDB read pools | Fast streaming scan or in-memory `Custom Scan (ColumnarScan)` |
| **Required Flag(s)** | `bigquery_fdw.enabled=on` | `alloydb_sync.enabled=on` (+ `bigquery_fdw.enabled=on`) | `google_columnar_engine.enabled=on`, `google_columnar_engine.enable_iceberg_reads=on` |

---

## 2. Verified Data Type Mappings

### BigQuery → AlloyDB (`bigquery_fdw` & `alloydb_sync`)

| BigQuery Type | `bigquery_fdw` PostgreSQL Type | `alloydb_sync` PostgreSQL Type | Notes |
|---|---|---|---|
| `BOOLEAN` | `BOOLEAN` | `BOOLEAN` | |
| `INT64` (`INTEGER`) | `BIGINT` | `BIGINT` | |
| `FLOAT64` (`FLOAT`) | `DOUBLE PRECISION` | `DOUBLE PRECISION` | |
| `STRING` | `VARCHAR` | `TEXT` | Parameterized `STRING(L)` maps to `TEXT` in `alloydb_sync` |
| `NUMERIC` / `BIGNUMERIC` | `NUMERIC(38, 9)` / `NUMERIC(77, 38)` | `NUMERIC` | Parameterized `NUMERIC(P,S)` maps to `TEXT` in `alloydb_sync` |
| `DATE` | `DATE` | `DATE` | |
| `TIMESTAMP` | `TIMESTAMPTZ` | `TIMESTAMPTZ` | |
| `DATETIME` | `TIMESTAMP` | `TIMESTAMP` | |
| `TIME` | `TIME` | `TIME` | |
| `JSON` | `JSONB` | `JSONB` | |
| `BYTES` | `BYTEA` | `BYTEA` | |
| `ARRAY` / `STRUCT` / `GEOGRAPHY` / `RANGE` / `INTERVAL` | Limited (`GEOGRAPHY` via PostGIS; `VECTOR(N)` with `enable_vector_downcasting`) | **Not supported** | Cast/flatten inside a BigQuery view before syncing |

### Apache Iceberg → AlloyDB (`USING iceberg`)

| Iceberg Type | AlloyDB PostgreSQL Type |
|---|---|
| `boolean` | `BOOLEAN` |
| `int` | `INT` / `INTEGER` |
| `long` | `BIGINT` |
| `float` | `REAL` / `FLOAT4` |
| `double` | `DOUBLE PRECISION` / `FLOAT8` |
| `decimal(P, S)` | `NUMERIC(P, S)` / `DECIMAL(P, S)` |
| `string` | `TEXT` / `VARCHAR` |
| `date` | `DATE` |
| `timestamp` | `TIMESTAMP` |
| `timestamptz` | `TIMESTAMPTZ` |

---

## 3. Per-Cluster IAM Roles (Bind to `serviceAccountEmail`)

Retrieve via:
```bash
gcloud beta alloydb clusters describe <CLUSTER_ID> \
  --region=<REGION> --project=<PROJECT_ID> \
  --format="value(serviceAccountEmail)"
```

Required roles (always bind with `--condition=None`):
- `roles/bigquery.dataViewer` — read table/view metadata & data
- `roles/bigquery.readSessionUser` — **critical** (`bigquery.readsessions.getData` prevents silent empty FDW results!)
- `roles/bigquery.jobUser` — run BigQuery query jobs (on `runtime_project` if separated)
- `roles/biglake.viewer` — read BigLake catalogs, namespaces & tables
- `roles/storage.objectViewer` — read Parquet/metadata objects on the warehouse GCS bucket

---

## 4. Non-Superuser Grants for `alloydb_sync`

```sql
GRANT USAGE ON FOREIGN SERVER bigquery_server TO <role_name>;
GRANT EXECUTE ON FUNCTION
  alloydb_sync.import_bq_table(text, text, text, text[]),
  alloydb_sync.create_bq_sync_table(text, text, interval, text, text[]),
  alloydb_sync.delete_bq_sync_table(text),
  alloydb_sync.cancel_import_job(uuid, boolean)
TO <role_name>;
```
