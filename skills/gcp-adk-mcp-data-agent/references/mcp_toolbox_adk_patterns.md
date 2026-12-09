# MCP Toolbox & Google ADK Reference Patterns

Verified against official Google Cloud & MCP Toolbox (`v1.19.0`) documentation.

---

## 1. Multi-Document `tools.yaml` Pattern (v1+)

Use YAML document separators (`---`) with singular resource kinds (`kind: source`, `kind: tool`, `kind: toolset`) and pass `--config tools.yaml`:

```yaml
kind: source
name: catalog-source
type: dataplex
project: "<PROJECT_ID>"
---
kind: source
name: bq-source
type: bigquery
project: "<PROJECT_ID>"
location: "US"
---
kind: source
name: alloydb-readonly
type: alloydb-postgres
project: "<PROJECT_ID>"
region: "<REGION>"
cluster: "<CLUSTER_ID>"
instance: "<INSTANCE_ID>"
database: "<DATABASE>"
user: "<DB_USER>"
password: "${DB_PASSWORD}"
ipType: public
readOnly: true
---
kind: tool
name: search_catalog
type: dataplex-search-entries
source: catalog-source
description: Search Knowledge Catalog entries for certified definitions and assets.
---
kind: tool
name: get_summary_bq
type: bigquery-sql
source: bq-source
description: Run a parameterized read-only BigQuery aggregation.
annotations:
  readOnlyHint: true
  idempotentHint: true
parameters:
  - name: region
    type: string
    description: Target business region.
statement: |
  SELECT region, COUNT(*) AS row_count
  FROM `<PROJECT_ID>.<DATASET>.<TABLE>`
  WHERE region = @region
  GROUP BY region;
---
kind: tool
name: get_live_records_alloydb
type: postgres-sql
source: alloydb-readonly
description: Read live operational records from AlloyDB (session-locked read-only).
annotations:
  readOnlyHint: true
  idempotentHint: true
parameters:
  - name: status
    type: string
    description: Record status filter.
statement: |
  SELECT id, status, updated_at
  FROM public.<TABLE>
  WHERE status = $1
  LIMIT 25;
---
kind: toolset
name: analytics_readonly_toolset
tools:
  - search_catalog
  - get_summary_bq
  - get_live_records_alloydb
```

---

## 2. Google ADK + `toolbox-adk` Pattern

```python
import os
from google.adk.agents import LlmAgent
from toolbox_adk import ToolboxToolset

# Gemini 3.x models (e.g., gemini-3.8-flash) use the `global` endpoint while
# AlloyDB & Cloud Run stay in your regional `REGION` (e.g., us-central1).
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")
os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "global")

readonly_toolset = ToolboxToolset(
    server_url="http://127.0.0.1:5000",
    toolset_name="analytics_readonly_toolset",
)

analyst_agent = LlmAgent(
    name="data_analyst_agent",
    model="gemini-3.8-flash",
    instruction="Answer analytical questions in crisp plain English strictly from tool outputs.",
    tools=[readonly_toolset],
)
```

### Persistent Event Loop & Cloud Shell Pattern for Streamlit Web UIs
- **Persistent loop:** `ToolboxToolset` binds async HTTP clients to the running `asyncio` loop. Calling `asyncio.run(...)` on every web rerun closes the loop and breaks subsequent turns. Spin up a single daemon thread running `loop.run_forever()` and dispatch `Runner.run_async(...)` via `asyncio.run_coroutine_threadsafe(coro, loop).result()`.
- **Launch & layout:** Invoke Streamlit via `python3 -m streamlit run app.py` (works even when `~/.local/bin` is absent from `PATH` in Cloud Shell) and pass `width="stretch"` on charts, buttons, and dataframes instead of deprecated `use_container_width=True`.

---

## 3. Least-Privilege Cloud Run IAM Matrix

Bind all roles with `--condition=None` on a dedicated runtime service account:
- `roles/aiplatform.user` — Gemini Enterprise Agent Platform inference
- `roles/alloydb.client` — AlloyDB Go Connector mTLS authorization
- `roles/bigquery.user` + `roles/bigquery.dataViewer`
- `roles/biglake.viewer` — BigLake Iceberg catalog metadata
- `roles/dataplex.viewer` — Knowledge Catalog search & context lookup
- `roles/serviceusage.serviceUsageConsumer` — Service usage quota billing
- `roles/secretmanager.secretAccessor` — Secret Manager DB password injection (`--set-secrets`)
