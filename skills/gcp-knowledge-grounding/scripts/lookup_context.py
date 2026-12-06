#!/usr/bin/env python3
"""Zero-dependency client for Google Cloud Knowledge Catalog REST APIs:
  1. `projects.locations.lookupContext` — returns an LLM-ready YAML/JSON context
     bundle (schema, glossary terms, joins, Data Profile stats, AutoDQ results),
     automatically filtered by the caller's IAM permissions.
  2. `projects.locations.searchEntries` — searches Knowledge Catalog entries
     across global locations when table paths are not yet known.

Requires `gcloud` CLI authenticated (`gcloud auth print-access-token`).

Usage:
  python3 lookup_context.py --project my-proj --location us --table sales.orders --table sales.customers
  python3 lookup_context.py --project my-proj --search "revenue OR orders"
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from urllib import error, request


def get_access_token() -> str:
    try:
        return subprocess.check_output(
            ["gcloud", "auth", "print-access-token"], text=True, stderr=subprocess.PIPE
        ).strip()
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        sys.exit(
            f"Error obtaining access token via `gcloud auth print-access-token`: {exc}\n"
            "Run `gcloud auth login` and confirm gcloud is installed."
        )


def resolve_project(explicit: str | None) -> str:
    if explicit:
        return explicit
    env_proj = os.environ.get("PROJECT_ID") or os.environ.get("GOOGLE_CLOUD_PROJECT")
    if env_proj:
        return env_proj
    try:
        detected = subprocess.check_output(
            ["gcloud", "config", "get-value", "project"], text=True, stderr=subprocess.DEVNULL
        ).strip()
        if detected and detected != "(unset)":
            return detected
    except (FileNotFoundError, subprocess.CalledProcessError):
        pass
    sys.exit("Error: provide --project <PROJECT_ID> or export PROJECT_ID / GOOGLE_CLOUD_PROJECT.")


def format_bq_resource(table_spec: str, default_project: str, location: str) -> str:
    """Normalizes `dataset.table` or `project.dataset.table` to a Dataplex entry name."""
    cleaned = table_spec.strip().strip("`")
    if cleaned.startswith("projects/") and "/entries/" in cleaned:
        return cleaned
    parts = cleaned.split(".")
    if len(parts) == 2:
        tbl_project, dataset, table = default_project, parts[0], parts[1]
    elif len(parts) == 3:
        tbl_project, dataset, table = parts
    else:
        sys.exit(
            f"Error: invalid --table '{table_spec}'. Expected `dataset.table`, "
            "`project.dataset.table`, or a full Dataplex entry resource path."
        )
    return (
        f"projects/{tbl_project}/locations/{location}/entryGroups/@bigquery/entries/"
        f"bigquery.googleapis.com/projects/{tbl_project}/datasets/{dataset}/tables/{table}"
    )


def post_json(url: str, payload: dict, token: str, quota_project: str) -> dict:
    req = request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "x-goog-user-project": quota_project,
        },
    )
    try:
        with request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        sys.exit(f"HTTP {exc.code} calling {url}:\n{body}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Search or retrieve LLM-ready semantic context from Google Cloud Knowledge Catalog."
    )
    parser.add_argument("--project", help="GCP project ID (defaults to PROJECT_ID / GOOGLE_CLOUD_PROJECT / gcloud)")
    parser.add_argument(
        "--location",
        default="us",
        help="BigQuery/Knowledge Catalog location (lowercased automatically, e.g., us, eu, us-central1)",
    )
    parser.add_argument(
        "--table",
        action="append",
        default=[],
        help="BigQuery table (`dataset.table` or `project.dataset.table`) or full Dataplex entry path. Repeatable.",
    )
    parser.add_argument("--budget", type=int, default=6000, help="Context token budget (default: 6000)")
    parser.add_argument(
        "--format",
        dest="ctx_format",
        choices=("yaml", "json"),
        default="yaml",
        help="Returned context format (default: yaml)",
    )
    parser.add_argument("--search", help="Optional Knowledge Catalog searchEntries query (locations/global)")
    parser.add_argument("--page-size", type=int, default=10, help="Max results for --search (default: 10)")
    args = parser.parse_args()

    if not args.table and not args.search:
        parser.error("Provide at least one --table or a --search query.")

    project_id = resolve_project(args.project)
    location = args.location.strip().lower()
    token = get_access_token()

    if args.search:
        search_url = f"https://dataplex.googleapis.com/v1/projects/{project_id}/locations/global:searchEntries"
        print(f"==> Searching Knowledge Catalog (project={project_id}): {args.search}")
        data = post_json(
            search_url,
            {"query": args.search, "pageSize": args.page_size},
            token,
            project_id,
        )
        results = data.get("results", [])
        print(f"    Found {len(results)} entry(ies):\n")
        for item in results:
            entry = item.get("dataplexEntry", {})
            print(f"  - {entry.get('name', 'unknown')}  (type={entry.get('entryType', 'unknown')})")
        if args.table:
            print("")

    if args.table:
        resources = [format_bq_resource(t, project_id, location) for t in args.table]
        lookup_url = f"https://dataplex.googleapis.com/v1/projects/{project_id}/locations/{location}:lookupContext"
        payload = {
            "resources": resources,
            "options": {
                "format": args.ctx_format,
                "context_budget": str(args.budget),
            },
        }
        print(f"==> Calling LookupContext ({len(resources)} resource(s), location={location}, format={args.ctx_format})...")
        result = post_json(lookup_url, payload, token, project_id)
        ctx = result.get("context", "")
        if not ctx:
            print(
                "(Empty context returned — verify `roles/dataplex.catalogViewer` / "
                "`roles/dataplex.contentUser`, BigQuery read permissions, and lowercase `--location` "
                "matching your dataset location.)"
            )
        else:
            print(ctx)


if __name__ == "__main__":
    main()
