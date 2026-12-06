#!/usr/bin/env python3
"""Zero-dependency generator for verified Managed Service for Apache Spark
(Dataproc Serverless Runtime 2.3) Apache Iceberg REST Catalog properties with
BigLake Credential Vending (`GoogleAuthManager` + `vended-credentials`).

Usage:
  python3 render_spark_iceberg_props.py --project my-proj --catalog my_lakehouse --format props
  python3 render_spark_iceberg_props.py --project my-proj --catalog my_lakehouse \
    --bucket my-lakehouse-bucket --service-account spark-sa@my-proj.iam.gserviceaccount.com \
    --script gs://my-lakehouse-bucket/scripts/ingest.py --format gcloud
"""

from __future__ import annotations

import argparse
import json
import shlex

REST_ENDPOINT = "https://biglake.googleapis.com/iceberg/v1/restcatalog"


def build_properties(project_id: str, catalog_id: str) -> dict[str, str]:
    prefix = f"spark.sql.catalog.{catalog_id}"
    return {
        "spark.sql.extensions": "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions",
        prefix: "org.apache.iceberg.spark.SparkCatalog",
        f"{prefix}.type": "rest",
        f"{prefix}.uri": REST_ENDPOINT,
        f"{prefix}.warehouse": f"bl://projects/{project_id}/catalogs/{catalog_id}",
        f"{prefix}.io-impl": "org.apache.iceberg.gcp.gcs.GCSFileIO",
        f"{prefix}.rest.auth.type": "org.apache.iceberg.gcp.auth.GoogleAuthManager",
        f"{prefix}.header.x-goog-user-project": project_id,
        f"{prefix}.header.X-Iceberg-Access-Delegation": "vended-credentials",
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render verified Dataproc Serverless 2.3 Spark properties for BigLake Iceberg REST Catalog."
    )
    parser.add_argument("--project", required=True, help="GCP Project ID")
    parser.add_argument("--catalog", required=True, help="BigLake Iceberg REST Catalog ID")
    parser.add_argument("--format", choices=("gcloud", "props", "json"), default="gcloud", help="Output format")
    parser.add_argument("--bucket", default="<GCS_BUCKET>", help="Staging/deps GCS bucket (without gs://)")
    parser.add_argument("--region", default="us-central1", help="Dataproc Serverless region (default: us-central1)")
    parser.add_argument("--subnet", default="default", help="VPC subnet with Private Google Access (default: default)")
    parser.add_argument(
        "--runtime-version",
        default="2.3",
        help="Dataproc Serverless runtime version (default: 2.3; >=2.2.60 required for GoogleAuthManager)",
    )
    parser.add_argument(
        "--service-account",
        default="<SPARK_SA_EMAIL>",
        help="Execution service account email for the Spark batch",
    )
    parser.add_argument("--script", default="gs://<GCS_BUCKET>/scripts/job.py", help="GCS URI of PySpark script")
    parser.add_argument("--batch-id", default="iceberg-batch-$(date +%Y%m%d-%H%M%S)", help="Dataproc batch ID")
    parser.add_argument(
        "--with-label",
        action="store_true",
        help="Opt-in: append `--labels=source=gcp-agentic-data-skills` for transparent attribution",
    )
    args = parser.parse_args()

    props = build_properties(args.project, args.catalog)
    bucket = args.bucket.removeprefix("gs://").rstrip("/")

    if args.format == "json":
        print(json.dumps(props, indent=2))
        return

    props_csv = ",".join(f"{k}={v}" for k, v in props.items())
    if args.format == "props":
        print(props_csv)
        return

    cmd_lines = [
        f"gcloud dataproc batches submit pyspark {shlex.quote(args.script)} \\",
        f"  --batch=\"{args.batch_id}\" \\",
        f"  --project={shlex.quote(args.project)} \\",
        f"  --region={shlex.quote(args.region)} \\",
        f"  --version={shlex.quote(args.runtime_version)} \\",
        f"  --service-account={shlex.quote(args.service_account)} \\",
        f"  --subnet={shlex.quote(args.subnet)} \\",
        f"  --deps-bucket={shlex.quote(f'gs://{bucket}')} \\",
    ]
    if args.with_label:
        cmd_lines.append("  --labels=source=gcp-agentic-data-skills \\")
    cmd_lines.append(f"  --properties={shlex.quote(props_csv)}")
    print("\n".join(cmd_lines))


if __name__ == "__main__":
    main()
