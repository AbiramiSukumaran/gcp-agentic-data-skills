#!/usr/bin/env python3
"""Zero-dependency SQL generator for AlloyDB for PostgreSQL 18 BigQuery & Apache
Iceberg integrations:
  * `fdw`           — `bigquery_fdw` with mandatory server name `bigquery_server`
                      and least-privilege `REVOKE USAGE ... FROM PUBLIC`
  * `sync-once`     — `alloydb_sync.import_bq_table` (writable local table)
  * `sync-periodic` — `alloydb_sync.create_bq_sync_table` (read-only scheduled mirror)
                      with built-in validation of single whole-unit refresh intervals!
  * `iceberg`       — direct `USING iceberg` table access method with `databases/` URI
                      and Columnar Engine population / verification commands

Usage:
  python3 render_alloydb_sql.py --mode fdw --project my-proj --dataset analytics --table orders --dest-table public.ft_orders
  python3 render_alloydb_sql.py --mode sync-periodic --project my-proj --dataset cat.ns --table inv --dest-table public.inv_mirror --interval "1 hour" --pk warehouse_id,sku
  python3 render_alloydb_sql.py --mode iceberg --project my-proj --catalog my_euc_cat --namespace sales --table events --dest-table public.events_iceberg
"""

from __future__ import annotations

import argparse
import re
import sys

INTERVAL_RE = re.compile(r"^\s*(\d+)\s+(day|days|hour|hours|minute|minutes|second|seconds)\s*$", re.IGNORECASE)


def validate_refresh_interval(raw: str) -> str:
    """Validates official alloydb_sync single-whole-unit interval rules."""
    m = INTERVAL_RE.match(raw)
    if not m:
        sys.exit(
            f"Error: invalid --interval '{raw}'.\n"
            "alloydb_sync requires a SINGLE whole unit of days, hours (<24), minutes (<60), or seconds (<60).\n"
            "Months, years, and mixed units (like '1 hour 30 minutes') are unsupported or truncated.\n"
            "Examples: '30 minutes', '1 hour', '12 hours', '1 day'."
        )
    qty = int(m.group(1))
    unit = m.group(2).lower()
    if qty <= 0:
        sys.exit(f"Error: --interval quantity must be > 0 (got {qty}).")
    if unit.startswith("hour") and qty >= 24:
        sys.exit(f"Error: --interval hours must be < 24 (got '{raw}'). Use days instead (e.g., '1 day').")
    if unit.startswith("minute") and qty >= 60:
        sys.exit(f"Error: --interval minutes must be < 60 (got '{raw}'). Use hours instead (e.g., '1 hour').")
    if unit.startswith("second") and qty >= 60:
        sys.exit(f"Error: --interval seconds must be < 60 (got '{raw}'). Use minutes instead (e.g., '1 minute').")
    return f"{qty} {unit}"


def format_pk_array(pk_csv: str | None) -> str:
    if not pk_csv:
        return ""
    cols = [c.strip() for c in pk_csv.split(",") if c.strip()]
    if not cols:
        return ""
    joined_len = len(",".join(cols).encode("utf-8"))
    if joined_len > 1023:
        sys.exit(f"Error: primary key column list exceeds 1,023-byte limit ({joined_len} bytes).")
    quoted = ", ".join(f"'{c}'" for c in cols)
    return f"ARRAY[{quoted}]"


def render_fdw(args) -> str:
    if not args.dataset or not args.table:
        sys.exit("Error: --dataset and --table are required for --mode fdw.")
    runtime = args.runtime_project or args.project
    return f"""-- Pattern: Live Lakehouse Federation (bigquery_fdw)
-- NOTE: Server is named `bigquery_server` so `alloydb_sync` can reuse it directly.
CREATE EXTENSION IF NOT EXISTS bigquery_fdw;

CREATE SERVER IF NOT EXISTS bigquery_server
  FOREIGN DATA WRAPPER bigquery_fdw
  OPTIONS (runtime_project '{runtime}');

REVOKE USAGE ON FOREIGN SERVER bigquery_server FROM PUBLIC;
GRANT USAGE ON FOREIGN SERVER bigquery_server TO {args.user};

CREATE USER MAPPING IF NOT EXISTS FOR {args.user}
  SERVER bigquery_server;

-- Replace placeholder columns with exact-cased BigQuery columns
-- (STRING->VARCHAR, INT64->BIGINT, FLOAT64->DOUBLE PRECISION, TIMESTAMP->TIMESTAMPTZ)
CREATE FOREIGN TABLE IF NOT EXISTS {args.dest_table} (
  -- id BIGINT,
  -- name VARCHAR,
  -- amount DOUBLE PRECISION,
  -- updated_at TIMESTAMPTZ
)
SERVER bigquery_server
OPTIONS (
  project '{args.project}',
  dataset '{args.dataset}',
  table '{args.table}',
  runtime_project '{runtime}'
);

-- Verify (if 0 rows with no error, grant roles/bigquery.readSessionUser to cluster SA!)
SELECT * FROM {args.dest_table} LIMIT 10;
"""


def validate_sync_dataset(dataset: str) -> None:
    if "." in dataset:
        sys.exit(
            f"Error: --dataset '{dataset}' contains a dot (4-part Catalog.Namespace).\n"
            "alloydb_sync parses the source string strictly as 3-part `project.dataset.table` and fails\n"
            "with `Invalid project ID '<project>.<catalog>'` on 4-part strings.\n"
            "Fix: materialize the 4-part Iceberg table into a native 3-part BigQuery serving table first\n"
            "(`CREATE OR REPLACE TABLE project.dataset.serving_tbl AS SELECT * FROM project.catalog.ns.tbl`),\n"
            "then pass `--dataset dataset --table serving_tbl`."
        )


def render_sync_once(args) -> str:
    if not args.dataset or not args.table:
        sys.exit("Error: --dataset and --table are required for --mode sync-once.")
    validate_sync_dataset(args.dataset)
    fqn = f"{args.project}.{args.dataset}.{args.table}"
    pk_arr = format_pk_array(args.pk)
    pk_line = f",\n  {pk_arr}" if pk_arr else ""
    return f"""-- Pattern: One-Time Writable Import (alloydb_sync, PostgreSQL 18 only)
-- Prerequisite: `bigquery_server` foreign server must exist (run --mode fdw first).
-- NOTE: Source MUST be a 3-part native BigQuery TABLE (not a logical VIEW; Storage Read API rejects views).
-- IMPORTANT: Run CREATE EXTENSION in its OWN committed transaction!
CREATE EXTENSION IF NOT EXISTS alloydb_sync CASCADE;

SELECT alloydb_sync.import_bq_table(
  '{fqn}',
  '{args.dest_table}',
  '{args.on_exists}'{pk_line}
) AS import_job_id;

-- Monitor (must be run by the same DB user who started the job)
SELECT import_id, status, records_processed, total_records, error_message
FROM alloydb_sync.job_status;
"""


def render_sync_periodic(args) -> str:
    if not args.dataset or not args.table:
        sys.exit("Error: --dataset and --table are required for --mode sync-periodic.")
    validate_sync_dataset(args.dataset)
    interval = validate_refresh_interval(args.interval)
    fqn = f"{args.project}.{args.dataset}.{args.table}"
    pk_arr = format_pk_array(args.pk)
    pk_line = f",\n  {pk_arr}" if pk_arr else ""
    return f"""-- Pattern: Periodic Read-Only Mirror (alloydb_sync, PostgreSQL 18 only)
-- Prerequisite: `bigquery_server` foreign server must exist (run --mode fdw first).
-- NOTE: Source MUST be a 3-part native BigQuery TABLE (not a logical VIEW; Storage Read API rejects views).
-- IMPORTANT: Run CREATE EXTENSION in its OWN committed transaction!
CREATE EXTENSION IF NOT EXISTS alloydb_sync CASCADE;

SELECT alloydb_sync.create_bq_sync_table(
  '{fqn}',
  '{args.dest_table}',
  '{interval}'::interval,
  '{args.on_exists}'{pk_line}
) AS periodic_sync_job_id;

-- Monitor (must be run by the same DB user who started the job)
SELECT import_id, status, records_processed, total_records, error_message
FROM alloydb_sync.job_status;

-- SAFE TEARDOWN (NEVER run raw DROP TABLE on a periodic sync table!):
-- SELECT alloydb_sync.delete_bq_sync_table('{args.dest_table}');
"""


def render_iceberg(args) -> str:
    if args.gcs_uri:
        uri = args.gcs_uri.rstrip("/")
    else:
        if not args.catalog or not args.namespace or not args.table:
            sys.exit("Error: provide either --gcs-uri OR (--catalog, --namespace, --table) for --mode iceberg.")
        # Official AlloyDB BigLake URI uses `databases/` (NOT `namespaces/`)
        uri = f"bl://projects/{args.project}/catalogs/{args.catalog}/databases/{args.namespace}/tables/{args.table}"
    short_name = args.dest_table.split(".")[-1]
    return f"""-- Pattern: Direct Apache Iceberg Access (USING iceberg, Preview, PG 18+)
-- Connect as an `alloydbsuperuser`. Requires:
--   * google_columnar_engine.enabled=on & google_columnar_engine.enable_iceberg_reads=on
--   * BigLake catalog in `end-user` credential mode (not `vended-credentials`)
--   * Parquet data files, NO schema evolution, NO Iceberg v2 delete files
CREATE TABLE IF NOT EXISTS {args.dest_table} (
  -- id BIGINT,
  -- label TEXT,
  -- metric DOUBLE PRECISION,
  -- is_active BOOLEAN,
  -- event_date DATE,
  -- event_ts TIMESTAMP
)
USING iceberg
WITH (
  uri = '{uri}'
);

-- Populate into AlloyDB in-memory Columnar Engine
-- (If population heap fills on small instances: SET google_job_scheduler.max_parallel_workers_per_job = 0;)
SELECT google_columnar_engine_add('{short_name}');

-- Confirm status = 'USABLE'
SELECT relation_name, status
FROM g_columnar_relations
WHERE relation_name = '{short_name}';

-- Confirm `Custom Scan (ColumnarScan)` in execution plan
EXPLAIN (ANALYZE, COSTS OFF)
SELECT COUNT(*) FROM {args.dest_table};

-- Refresh after external writers append a new Iceberg snapshot:
-- SELECT google_columnar_engine_refresh('{short_name}');
"""


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render verified PostgreSQL 18 SQL for AlloyDB BigQuery federation, sync, and direct Iceberg."
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=("fdw", "sync-once", "sync-periodic", "iceberg"),
        help="Integration pattern to render",
    )
    parser.add_argument("--project", required=True, help="GCP Project ID hosting the data")
    parser.add_argument("--runtime-project", help="Optional separate GCP Project ID billed for BigQuery jobs")
    parser.add_argument("--dataset", help="BigQuery dataset name (or `catalog.namespace` for 4-part Iceberg tables)")
    parser.add_argument("--catalog", help="BigLake catalog ID (for --mode iceberg; must be end-user mode)")
    parser.add_argument("--namespace", help="Iceberg namespace/database name (for --mode iceberg)")
    parser.add_argument("--table", help="Source BigQuery or Iceberg table/view name")
    parser.add_argument("--gcs-uri", help="Optional direct GCS Iceberg table path (`gs://bucket/path`) for --mode iceberg")
    parser.add_argument("--dest-table", required=True, help="Schema-qualified destination table (e.g., public.my_table)")
    parser.add_argument("--user", default="postgres", help="PostgreSQL user role for FDW mapping (default: postgres)")
    parser.add_argument("--interval", default="1 hour", help="Refresh interval for sync-periodic (default: '1 hour')")
    parser.add_argument(
        "--on-exists",
        choices=("replace", "skip", "error"),
        default="replace",
        help="Behavior when destination table exists (default: replace)",
    )
    parser.add_argument("--pk", help="Optional comma-separated primary key column(s) for sync modes")
    args = parser.parse_args()

    dispatch = {
        "fdw": render_fdw,
        "sync-once": render_sync_once,
        "sync-periodic": render_sync_periodic,
        "iceberg": render_iceberg,
    }
    print(dispatch[args.mode](args))


if __name__ == "__main__":
    main()
