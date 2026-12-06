# OKF v0.2 Template Guide, `@google-cloud/kcmd` & Unstructured PDF Object Tables

## 1. Open Knowledge Format (OKF v0.2) Minimal Layout

Recommended folder inside a target repo (e.g., `./.dataplex/<context-set-id>/`):

```text
.dataplex/<context-set-id>/
├── agents.md                                  # Root router (type: context-set)
├── assets.md                                  # Index of tables (type: knowledge-base-index)
├── documents.md                               # Index of concepts/policies (type: knowledge-base-index)
├── assets/
│   └── bigquery/
│       └── <dataset>/
│           └── <table>.md                     # Table context (type: table-context)
└── documents/
    ├── concepts/                              # KPI definitions & formulas
    └── policies/                              # Operational/compliance rules
```

### Root `agents.md` Template
```markdown
---
type: context-set
title: <Domain> Analytics Context Set
description: Authoritative semantic context grounding AI agents on <dataset> tables and business policies.
status: active
verified: "YYYY-MM-DD"
sources:
  - path/to/policy_or_glossary.md
---

# <Domain> Context Set — Root Router

## Navigation
- **[Data Assets Index](./assets.md)** — Table grain, coded column decodings, joins, and verified SQL.
- **[Domain Concepts & Policies Index](./documents.md)** — Canonical KPI definitions and business exceptions.

## Critical Guardrails
1. Document any inverted/non-obvious code enums explicitly.
2. Document mandatory revenue/quality filters and exclusion clauses.
```

### Table File Template (`assets/bigquery/<dataset>/<table>.md`)
````markdown
---
type: table-context
title: <dataset>.<table>
description: One-line summary of table business purpose.
sources:
  - path/to/source_policy.md
verified: "YYYY-MM-DD"
---

# Table Context: `<dataset>.<table>`

## Grain & Primary Key
- One row per `<primary_key>`, joining to `<related_table>.<foreign_key>`.

## Critical Column Semantics & Data Hygiene
- **`<col_cd>` (`<TYPE>`):** Decode every enum value explicitly.
- **`<metric_col>` (`<TYPE>`):** Document NULL handling, negative reversals, and outlier thresholds.

## Verified SQL Example
```sql
SELECT ...
FROM `<dataset>.<table>`
WHERE ...
```
````

---

## 2. Official `@google-cloud/kcmd` & Data Agent Kit Sync Rules

- Requires **Node.js `22.12+`**.
- Install **only the scoped package** — never an unscoped `kcmd` package from npm or PyPI:
  ```bash
  npm install -g @google-cloud/kcmd
  kcmd --version
  ```
- **Never pre-create a plain entry group** with `gcloud dataplex entry-groups create`. An entry group's type cannot be changed after creation; let `kcmd push` (or Knowledge Studio) create the `type="context-set"` container automatically.
- Always dry-run embedded SQL examples first (`bq query --use_legacy_sql=false --dry_run`), preview with `kcmd push --dry-run`, get human approval, and grant `roles/dataplex.contentUser` to downstream readers/agents.
- For interactive Context Set authoring inside Data Agent Kit, pair with Google Cloud's first-party `curate-context` skill rather than duplicating its commands.

---

## 3. Unstructured Policy PDFs → BigQuery Object Table Template

Create a Cloud Resource connection first (`bq mk --connection --location=<BQ_LOCATION> --project_id=<PROJECT_ID> --connection_type=CLOUD_RESOURCE <CONNECTION_ID>`), grant the connection's service account `roles/storage.objectViewer` on the GCS bucket (and `roles/aiplatform.user` on the project if using `ML.GENERATE_TEXT`), wait ~60s, then run:

```sql
CREATE OR REPLACE EXTERNAL TABLE `<PROJECT_ID>.<DATASET>.obj_policy_documents`
WITH CONNECTION `<PROJECT_ID>.<BQ_LOCATION>.<CONNECTION_ID>`
OPTIONS (
  object_metadata = 'SIMPLE',
  uris = ['gs://<GCS_BUCKET>/<POLICY_PREFIX>/*.pdf']
);

SELECT uri, content_type, size AS size_bytes, updated
FROM `<PROJECT_ID>.<DATASET>.obj_policy_documents`
ORDER BY uri;
```

## 4. Glossary Term Limit Reminder
Keep **≤ 10 linked business glossary terms per table** when grounding BigQuery Data Agents so terms remain within documented per-table limits.
