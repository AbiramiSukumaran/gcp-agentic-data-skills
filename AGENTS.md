# Google Cloud Agentic Data Science Skills

This repository hosts self-contained, reusable Agent Skills designed to work inside **any** developer workspace and Google Cloud project.

## Available Skills

- **[`gcp-bq-ds-workflow`](./skills/gcp-bq-ds-workflow/SKILL.md)** — Activate when auditing or refactoring BigQuery SQL, Python, or `.ipynb` notebooks across pandas, BigQuery DataFrames 2.0 (`bigframes`), BigQuery ML, and Managed Service for Apache Spark 4.0, or checking BigQuery Studio / Colab Enterprise prerequisites.
- **[`gcp-knowledge-grounding`](./skills/gcp-knowledge-grounding/SKILL.md)** — Activate when scanning SQL/Python for undocumented or cryptic columns, auditing the 3-identity Knowledge Catalog / Dataplex IAM matrix, querying the `LookupContext` API or hosted Remote MCP server (`https://dataplex.googleapis.com/mcp`), indexing policy PDFs in BigQuery Object Tables, or preparing OKF v0.2 Context Sets with `@google-cloud/kcmd`.
- **[`gcp-biglake-iceberg-ops`](./skills/gcp-biglake-iceberg-ops/SKILL.md)** — Activate when auditing or provisioning a BigLake Apache Iceberg REST Catalog in `vended-credentials` mode, generating Dataproc Serverless Runtime `2.3` Spark Iceberg properties, inspecting snapshots via PyIceberg, or writing BigQuery 4-part `P.C.N.T.` zero-copy joins and Time Travel audits.
- **[`gcp-alloydb-iceberg-sync`](./skills/gcp-alloydb-iceberg-sync/SKILL.md)** — Activate when auditing AlloyDB PostgreSQL 18 flags and per-cluster IAM, configuring `bigquery_fdw` live federation (`bigquery_server`), setting up `alloydb_sync` one-time or periodic mirrors, or mounting direct Apache Iceberg tables via `USING iceberg` and the Columnar Engine.
- **[`gcp-adk-mcp-data-agent`](./skills/gcp-adk-mcp-data-agent/SKILL.md)** — Activate when auditing or authoring MCP Toolbox for Databases v1+ `tools.yaml` configs (`readOnlyHint`, least-privilege isolation), wiring Google ADK multi-agent data apps on Gemini Enterprise Agent Platform, or deploying securely on Cloud Run.

## Contributor Guardrails
- Keep every folder under `skills/<skill-name>/` **100% self-contained** (no relative links outside the skill folder and zero hardcoded project/dataset names).
- Enforce a **Schema-First & No-Improvised-SQL Rule** in every skill: never guess table or column names from prose; introspect live metadata or read local DDL/SQL files first, emit explicit `<PLACEHOLDER>` tokens when offline, and dry-run / `EXPLAIN` queries before presenting them as verified.
- Default all cloud-touching scripts to **read-only audit mode**; require explicit user confirmation before executing mutating flags (`--apply`, `--mode create`).
- Always run `python3 tests/validate_skills.py` after editing any skill or helper script.
