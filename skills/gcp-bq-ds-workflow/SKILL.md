---
name: gcp-bq-ds-workflow
description: >-
  Audits and refactors real-world BigQuery SQL, Python, and Jupyter notebooks across
  Google Cloud data science execution engines: BigQuery Data Canvas, pandas, BigQuery
  DataFrames 2.0 (bigframes), BigQuery ML (BOOSTED_TREE, ARIMA_PLUS, Shapley XAI),
  and Managed Service for Apache Spark 4.0 (Spark Connect). Use this skill whenever
  a developer asks to check BigQuery DS code for scale/cost/leakage risks, route a
  workload to the right Gemini Data Science Agent engine, verify BigQuery Studio or
  Colab Enterprise APIs/IAM, generate reusable custom instructions, or audit
  undocumented BigQuery columns in their own project.
---

# Google Cloud BigQuery Data Science Workflow

Help the user audit, route, scaffold, and harden data science workloads in **their active repository and Google Cloud project** using BigQuery Studio, Colab Enterprise, and the Gemini Data Science Agent (`Gemini 3.0 Flash`).

## Operating Rules
1. **Work on the user's real workspace:** Never expect fixed starter files. Inspect the current repo's `.sql`, `.py`, and `.ipynb` files dynamically.
2. **Read-only first:** Run local static audits and read-only `gcloud` / `bq` checks before proposing edits or cloud changes. Always ask for explicit confirmation before running `--apply` or modifying files.
3. **Never leak secrets:** Read `PROJECT_ID`, `REGION`, and dataset names from environment variables, `.env` (gitignored), or `gcloud config get-value project`. Never commit real project IDs, emails, or tokens.
4. **Never assume custom Colab Enterprise runtime templates:** In BigQuery Studio UI, default to **Connect → Default runtime** (`e2-standard-4`). Only create a clean template if the user's org policy disables defaults or they explicitly ask to run via `gcloud colab` CLI.
5. **Progressive disclosure:** Only read [`./references/engine_routing_and_guardrails.md`](./references/engine_routing_and_guardrails.md) when designing prompts/guardrails, and [`./references/troubleshooting.md`](./references/troubleshooting.md) when debugging an error.
6. **Schema-First & No-Improvised-SQL Rule:** NEVER guess table or column names from prose or context. Only reference identifiers directly observed in local `.sql`/`.py`/`.ipynb` files or live BigQuery `INFORMATION_SCHEMA.COLUMNS`; use explicit `<PLACEHOLDER>` tokens when offline, and compile-check generated SQL with `bq query --use_legacy_sql=false --dry_run` before presenting it as verified.

---

## Step 1 — Intake & Workspace Discovery
Ask for or infer:
- Target directory to inspect (default: `.`)
- GCP `PROJECT_ID` (optional for offline code audits; check `gcloud config get-value project` if cloud checks are requested)
- Goal: **(a)** static code/notebook audit, **(b)** engine routing & refactoring, **(c)** API/IAM readiness check, **(d)** `INFORMATION_SCHEMA` undocumented-column scan, or **(e)** generating team Custom Instructions.

Run the zero-dependency workspace auditor from this skill's folder:
```bash
python3 <skill-dir>/scripts/audit_workspace_ds.py --path .
```
Summarize findings grouped by severity:
- **Cost / memory risks:** unbounded `SELECT *`, full-table `.to_dataframe()` / `read_gbq()` pulls into local pandas, or BigFrames `.to_pandas()` without aggregation / `allow_large_results` awareness.
- **Spark Connect compatibility:** legacy `SparkContext`, `.rdd`, or `SparkSession.builder` where `DataprocSparkSession` (Spark 4.0 Spark Connect) is expected.
- **ML & explainability gaps:** BigQuery ML classifiers missing `ENABLE_GLOBAL_EXPLAIN = TRUE` or `AUTO_CLASS_WEIGHTS = TRUE`, accuracy-only reporting hints, or potential target-leakage column names.
- **Semantic hazards:** cryptic/coded column identifiers (`*_cd`, `*_flg`, `*_ind`, `*_stat`) lacking inline documentation.

*(Pass `--json` for machine-readable output.)*

---

## Step 2 — Check GCP APIs & IAM Prerequisites (Optional, Read-Only by Default)
When the user needs to prepare a GCP project for BigQuery Studio, Colab Enterprise, BigFrames, BQML, or Managed Spark, run the read-only check first:
```bash
bash <skill-dir>/scripts/check_bq_dsa_prereqs.sh --project "${PROJECT_ID}" --principal "user:YOU@DOMAIN.COM"
```
Only after the user explicitly confirms, run with `--apply` (binds least-privilege roles with `--condition=None` so conditional IAM policies do not fail non-interactively).

---

## Step 3 — Route Each Workload to the Right Engine
Read [`./references/engine_routing_and_guardrails.md`](./references/engine_routing_and_guardrails.md) and apply these defaults:
- **Visual SQL prototyping & stakeholder DAGs:** BigQuery Data Canvas *(note: no BQML or Spark execution; hand off to Colab Enterprise when modeling).*
- **Local exploratory work (<100K rows) or local CSV joins:** Python runtime (`pandas`, `seaborn`) — default DSA engine when no keyword is specified.
- **Warehouse-scale Python feature engineering & ML (zero-copy):** **BigQuery DataFrames 2.0 (`bigframes`)** — include prompt keyword `"BigFrames"` / `"BigQuery DataFrames"`. Preserve BigFrames 2.0's cost-safe default `bpd.options.bigquery.allow_large_results = False` unless explicitly aggregating down.
- **Persistent, SQL-governed ML & forecasting:** **BigQuery ML (`BOOSTED_TREE_CLASSIFIER`, `ARIMA_PLUS`)** — include prompt keyword `"SQL"` / `"BigQuery ML"`. Always enable `ENABLE_GLOBAL_EXPLAIN = TRUE` and pair with `ML.EXPLAIN_PREDICT` or `ML.EXPLAIN_FORECAST`.
- **Distributed pipelines, PCA/KMeans, or custom PySpark:** **Managed Service for Apache Spark 4.0** — include prompt keyword `"PySpark"` / `"Apache Spark"`. Use `DataprocSparkSession` (Spark Connect), avoid legacy RDD / `SparkContext` APIs, and always call `spark.stop()`.

---

## Step 4 — Audit Undocumented BigQuery Columns (Semantic Gap Check)
Before trusting an AI agent to generate production revenue/KPI SQL against a dataset, offer to run a zero-scan metadata check (replace `<PROJECT_ID>`, `<REGION>`, and `<DATASET>`):
```sql
SELECT
  table_name,
  column_name,
  data_type,
  COALESCE(NULLIF(TRIM(description), ''), '[UNDOCUMENTED]') AS column_description
FROM `<PROJECT_ID>`.`region-<REGION>`.INFORMATION_SCHEMA.COLUMN_FIELD_PATHS
WHERE table_schema = '<DATASET>'
  AND (description IS NULL OR TRIM(description) = '')
ORDER BY table_name, column_name;
```
*(For multi-region datasets, use `` `region-us` `` or `` `region-eu` `` — lowercase.)*

If undocumented cryptic columns appear (e.g., `*_cd`, `*_flg`, `*_id`), recommend grounding the dataset with the **`gcp-knowledge-grounding`** skill (Knowledge Catalog Context Sets, `LookupContext`, and Remote MCP).

---

## Step 5 — Inject Reusable Guardrails & Verify
1. If refactoring SQL, validate via zero-cost BigQuery dry run before running live jobs:
   ```bash
   bq query --use_legacy_sql=false --dry_run < path/to/query.sql
   ```
2. If generating or updating a Colab Enterprise notebook:
   - Embed the team Custom Instructions template from [`./references/engine_routing_and_guardrails.md`](./references/engine_routing_and_guardrails.md) either in Colab Enterprise Settings **or** as a top Markdown cell if the embedded BigQuery Studio UI hides the Configure gear.
   - Remind the user to upload `.ipynb` files via **BigQuery Explorer → `<project>` → Notebooks → `⋮` → Upload notebook** (never the ephemeral `/content/` Files pane).
3. If an error occurs at any step, consult [`./references/troubleshooting.md`](./references/troubleshooting.md).
