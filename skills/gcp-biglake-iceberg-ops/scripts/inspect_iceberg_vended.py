#!/usr/bin/env python3
"""Open-source PyIceberg inspector for any BigLake Iceberg REST Catalog using
Credential Vending (`X-Iceberg-Access-Delegation: vended-credentials`).

Requires zero direct GCS bucket IAM permissions for the caller — uses ADC
OAuth2 tokens + short-lived tokens minted by the BigLake catalog service account.

Optional dependencies (only required at runtime):
  pip install "pyiceberg[pyarrow,gcsfs]>=0.9.0" google-auth pyarrow

Usage:
  python3 inspect_iceberg_vended.py --project my-proj --catalog my_lakehouse
  python3 inspect_iceberg_vended.py --project my-proj --catalog my_lakehouse --namespace sales
  python3 inspect_iceberg_vended.py --project my-proj --catalog my_lakehouse --namespace sales --table orders --preview 5
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys

REST_ENDPOINT = "https://biglake.googleapis.com/iceberg/v1/restcatalog"


def load_vended_catalog(project_id: str | None, catalog_id: str):
    try:
        import google.auth
        import google.auth.transport.requests
        from pyiceberg.catalog import load_catalog
    except ImportError as exc:
        sys.exit(
            f"Missing optional dependency: {exc}\n"
            'Install with: pip install "pyiceberg[pyarrow,gcsfs]>=0.9.0" google-auth pyarrow'
        )

    credentials, detected_project = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    credentials.refresh(google.auth.transport.requests.Request())
    if not credentials.token:
        sys.exit("Error: failed to obtain Google OAuth2 access token via ADC.")

    resolved_project = project_id or os.environ.get("PROJECT_ID") or os.environ.get("GOOGLE_CLOUD_PROJECT") or detected_project
    if not resolved_project:
        sys.exit("Error: pass --project <PROJECT_ID> or export PROJECT_ID / GOOGLE_CLOUD_PROJECT.")

    warehouse_uri = f"bl://projects/{resolved_project}/catalogs/{catalog_id}"
    catalog = load_catalog(
        catalog_id,
        **{
            "type": "rest",
            "uri": REST_ENDPOINT,
            "warehouse": warehouse_uri,
            "token": credentials.token,
            "header.x-goog-user-project": resolved_project,
            "header.X-Iceberg-Access-Delegation": "vended-credentials",
            "py-io-impl": "pyiceberg.io.pyarrow.PyArrowFileIO",
        },
    )
    return catalog, resolved_project, warehouse_uri


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inspect namespaces, schemas, snapshots, and sample rows in a BigLake Iceberg REST Catalog via PyIceberg."
    )
    parser.add_argument("--project", help="GCP Project ID (defaults to PROJECT_ID / GOOGLE_CLOUD_PROJECT / ADC)")
    parser.add_argument("--catalog", required=True, help="BigLake Iceberg REST Catalog ID")
    parser.add_argument("--namespace", help="Iceberg namespace to list tables in")
    parser.add_argument("--table", help="Specific Iceberg table name to inspect (requires --namespace)")
    parser.add_argument("--preview", type=int, default=0, help="Optional number of rows to read via PyArrow (default: 0)")
    args = parser.parse_args()

    if args.table and not args.namespace:
        parser.error("--table requires --namespace.")

    catalog, project_id, warehouse_uri = load_vended_catalog(args.project, args.catalog)
    print(f"==> Connected to {REST_ENDPOINT}")
    print(f"    Warehouse : {warehouse_uri}")
    print("    Header    : X-Iceberg-Access-Delegation=vended-credentials\n")

    namespaces = catalog.list_namespaces()
    print(f"Namespaces ({len(namespaces)}): {namespaces}")

    if not args.namespace:
        return

    tables = catalog.list_tables(args.namespace)
    print(f"Tables in `{args.namespace}` ({len(tables)}): {tables}")

    if not args.table:
        return

    tbl = catalog.load_table((args.namespace, args.table))
    fields = tbl.schema().fields
    print(f"\nSchema for `{args.namespace}.{args.table}` ({len(fields)} column(s)):")
    for f in fields:
        req = "NOT NULL" if f.required else "NULLABLE"
        print(f"  - {f.name:<32} {str(f.field_type):<18} ({req})")

    snapshots = sorted(tbl.metadata.snapshots, key=lambda s: s.timestamp_ms)
    print(f"\nSnapshot History ({len(snapshots)} snapshot(s)):")
    for idx, snap in enumerate(snapshots, start=1):
        ts_utc = dt.datetime.fromtimestamp(snap.timestamp_ms / 1000.0, tz=dt.timezone.utc)
        op = snap.summary.operation.value if snap.summary else "unknown"
        print(
            f"  v{idx} | snapshot_id={snap.snapshot_id} | "
            f"committed_at={ts_utc.strftime('%Y-%m-%d %H:%M:%S UTC')} | op={op}"
        )

    if snapshots:
        earliest_ts = dt.datetime.fromtimestamp(snapshots[0].timestamp_ms / 1000.0, tz=dt.timezone.utc)
        pcnt = f"`{project_id}.{args.catalog}.{args.namespace}.{args.table}`"
        print("\nReady-to-paste BigQuery Time Travel Hints:")
        print(f"  FROM {pcnt} FOR SYSTEM_TIME AS OF TIMESTAMP '{earliest_ts.strftime('%Y-%m-%d %H:%M:%S UTC')}'")
        print(f"  FROM {pcnt} FOR SYSTEM_VERSION AS OF {snapshots[0].snapshot_id}")

    if args.preview > 0:
        print(f"\nPreviewing up to {args.preview} row(s) via vended credentials (PyArrow):")
        arrow_tbl = tbl.scan(limit=args.preview).to_arrow()
        for row in arrow_tbl.to_pylist():
            print(f"  {row}")


if __name__ == "__main__":
    main()
