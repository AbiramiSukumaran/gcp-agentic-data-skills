---
name: gcp-knowledge-grounding
description: >-
  Audits any repository's BigQuery SQL, Python, or notebooks for semantic gaps
  (undocumented or cryptic coded columns), checks the Google Cloud Knowledge Catalog
  (Dataplex Universal Catalog) 3-identity IAM matrix, fetches LLM-ready context via
  the LookupContext REST API and Google's hosted Remote MCP server
  (https://dataplex.googleapis.com/mcp), indexes unstructured policy PDFs into
  BigQuery Object Tables, and prepares Open Knowledge Format (OKF v0.2) Context Sets
  for sync via @google-cloud/kcmd. Use this skill whenever a developer wants to
  ground SQL or AI agents on their own BigQuery datasets and business policies.
---

# Google Cloud Knowledge Catalog Grounding

Close the semantic gap in **any active repository and Google Cloud project** by connecting structured BigQuery schemas and unstructured business documents (PDFs/Markdown policies) to **Google Cloud Knowledge Catalog** (formerly Dataplex Universal Catalog).

## Ecosystem Interop (Do Not Reinvent First-Party Tooling)
- **OKF v0.2 sync:** Delegate pushes to Google Cloud's official scoped CLI **`@google-cloud/kcmd`** (`npm install -g @google-cloud/kcmd`, Node.js `22.12+` — **never** install an unscoped `kcmd` package). When available, pair cleanly with Google Cloud Data Agent Kit's `curate-context` skill.
- **Remote MCP:** Connect to Google Cloud's **first-party hosted** stateless endpoint `https://dataplex.googleapis.com/mcp` (`MCP-Protocol-Version: 2026-07-28`). Do not wrap or re-implement a redundant proxy unless the user's client lacks Streamable HTTP header support.

## Operating Rules
1. **Work on the user's actual workspace:** Dynamically discover referenced BigQuery tables, columns, and local/GCS policy documents—never expect fixed directory names.
2. **Read-only first:** Default to static scanning, read-only IAM checks, and `LookupContext` reads. Ask for explicit confirmation before running `--apply`, `kcmd push`, or creating BigQuery Object Tables.
3. **Critical location rule:** Knowledge Catalog entry paths require **lowercase** locations matching the BigQuery dataset location (`us` for `US`, `eu` for `EU`, or single region like `us-central1`).
4. **Never commit secrets:** Use `gcloud auth print-access-token` at runtime; never store OAuth tokens, real project IDs, or personal emails in committed files.
5. **Progressive disclosure:** Read [`./references/okf_v02_template_guide.md`](./references/okf_v02_template_guide.md) when authoring OKF v0.2 or Object Tables, and [`./references/troubleshooting.md`](./references/troubleshooting.md) when resolving errors.
6. **Schema-First & No-Improvised-SQL Rule:** NEVER guess table names, column names, or enum values from prose. Only reference identifiers directly observed in workspace `.sql`/`.py`/`.ipynb` files, `INFORMATION_SCHEMA.COLUMNS`, or `LookupContext` / Remote MCP responses; use explicit `<PLACEHOLDER>` tokens when offline, and validate generated SQL via `bq query --use_legacy_sql=false --dry_run`.

---

## Step 1 — Scan the Workspace for Tables & Ungrounded Column Signals
Run the zero-dependency scanner across the current repo:
```bash
python3 <skill-dir>/scripts/scan_ungrounded_sql.py --path .
```
Report to the user:
- All referenced BigQuery tables (`project.dataset.table` or `dataset.table`)
- Cryptic / coded column candidates (`*_cd`, `*_flg`, `*_ind`, `*_stat`, `*_src_id`, `*_typ`, `*_lvl`)
- Suspicious hardcoded magic-value filters (e.g., `tier_cd = 1`, `adj_flg = 'N'`, `status_cd IN (1, 2)`) that lack business definitions

*(Pass `--json` for structured output or `--path path/to/sql` to narrow scope.)*

---

## Step 2 — Audit the 3-Identity IAM Matrix (Read-Only by Default)
> **Critical Gotcha:** `roles/dataplex.catalogAdmin` does **NOT** include Knowledge Studio Context Set permissions (`dataplex.entryGroups.*ContextSet`, `dataplex.entries.*Context`). Predefined **Content roles** (`contentCreator`, `contentAdmin`, `contentEditor`, `contentUser`) must be granted explicitly.

Run the read-only audit first:
```bash
bash <skill-dir>/scripts/check_kc_3identity_iam.sh \
  --project "${PROJECT_ID}" \
  --principal "user:YOU@DOMAIN.COM" \
  --sa-name "kc-enrichment-sa"
```
Only after explicit user approval, re-run with `--apply` to enable APIs (enabling `dataplex.googleapis.com` also activates the hosted Remote MCP server), create the Execution SA if needed, and bind all three identities with `--condition=None`:
1. **End User** (`catalogAdmin`, `contentCreator`, `contentAdmin`, `dataScanEditor`, `mcp.toolUser`, `serviceUsageConsumer`, `iam.serviceAccountUser` on the SA)
2. **Execution SA** (`contentEditor`, `catalogEditor`, `catalogViewer`, `bigquery.dataViewer`, `bigquery.jobUser`, `bigquery.resourceViewer`, `storage.objectViewer`)
3. **Knowledge Catalog Service Agent** (`service-<PROJECT_NUMBER>@gcp-sa-dataplex.iam.gserviceaccount.com` → `iam.serviceAccountTokenCreator` on the Execution SA + `bigquery.dataViewer` + `bigquery.resourceViewer`)

---

## Step 3 — Fetch Live Grounding via `LookupContext` API & Remote MCP
Query existing Knowledge Catalog metadata for the tables discovered in Step 1 (single-call YAML context bundle with schema, glossary terms, Data Profile stats, AutoDQ, and joins—filtered by caller IAM):
```bash
python3 <skill-dir>/scripts/lookup_context.py \
  --project "${PROJECT_ID}" \
  --location us \
  --table my_dataset.orders \
  --table my_dataset.customers \
  --budget 6000
```
To search catalog entries before looking them up:
```bash
python3 <skill-dir>/scripts/lookup_context.py --project "${PROJECT_ID}" --search "orders"
```
To verify connectivity and available tools on Google Cloud's hosted Remote MCP server (`https://dataplex.googleapis.com/mcp`):
```bash
python3 <skill-dir>/scripts/inspect_remote_mcp.py
```

---

## Step 4 — Close Gaps: Choose Cloud Enrichment or Local OKF v0.2
Present the user's options based on what Step 3 returned as missing:

- **Option A — Metadata-as-Code with OKF v0.2 & `@google-cloud/kcmd` (Fast, Git-versioned):**
  Read [`./references/okf_v02_template_guide.md`](./references/okf_v02_template_guide.md). Scaffold `./.dataplex/<context-set-id>/` (or a user-chosen path) with `agents.md`, `assets.md`, `assets/bigquery/<dataset>/<table>.md`, and `documents/`.
  - Validate every embedded SQL example with `bq query --use_legacy_sql=false --dry_run`.
  - **NEVER** pre-create a plain entry group via `gcloud dataplex entry-groups create` — let `kcmd push` create the `type="context-set"` container automatically.
  - Preview with `kcmd push --dry-run` before asking to publish, then remind the user to grant `roles/dataplex.contentUser` to readers/agents.

- **Option B — Knowledge Studio UI Cloud Enrichment Task (Async ~20–60 min):**
  If the user has unstructured policy PDFs in GCS + BigQuery tables + a Business Glossary *(note: keep <=10 glossary terms per table for BigQuery Data Agent compatibility)*:
  - Create the Context Set in **the same location** as the BigQuery tables (e.g., `us` for `US`).
  - Attach tables, GCS policy prefix, Business Glossary, and the Execution SA.
  - **Leave `Improve → Evaluation set` blank during Preview** (known backend bug causes `curate-tmp` HTTP 400 failures when staging Change Requests). Keep `.jsonl` golden SQL sets for offline benchmarking instead.
  - Leave **Enable auto-publish** unchecked so a human reviews and approves staged Change Requests (`Needs review` status = expected success).

- **Unstructured PDFs in SQL (Optional):**
  If business rules live in PDFs/policies, use the BigQuery Object Table + `ML.GENERATE_TEXT` template in [`./references/okf_v02_template_guide.md`](./references/okf_v02_template_guide.md) to extract structured policy rules directly alongside SQL queries.

---

## Step 5 — Verify & Re-Ground Active Queries
1. Rewrite or annotate the user's ungrounded SQL queries using **only** verified definitions returned by `LookupContext`, glossary entries, or approved policy docs. Clearly cite the source rule or glossary term in inline SQL comments.
2. Dry-run updated SQL via `bq query --use_legacy_sql=false --dry_run`.
3. Re-run `lookup_context.py` after publishing a Context Set to confirm the agent receives non-empty YAML context.
4. For any error, consult [`./references/troubleshooting.md`](./references/troubleshooting.md).
