---
name: gcp-adk-mcp-data-agent
description: Design, audit, and build Google ADK multi-agent data apps wired to MCP Toolbox for Databases (AlloyDB, BigQuery, Knowledge Catalog) and deployed securely on Cloud Run with Gemini Enterprise Agent Platform.
---

# Google Cloud ADK + MCP Toolbox Data Agent

Use this skill when building, auditing, or deploying a multi-agent data application on **Gemini Enterprise Agent Platform** using **Google Agent Development Kit (`google-adk`)** and **MCP Toolbox for Databases** on **Cloud Run**.

## Strict Guardrails
1. **Schema-First & No-Improvised-SQL Rule:** Never guess or fabricate table names, view names, column names, or stored function signatures when authoring `tools.yaml`. Always inspect local DDL/SQL files or live metadata (`information_schema.columns` / `INFORMATION_SCHEMA.COLUMNS`) first, emit explicit `<PLACEHOLDER>` tokens when offline, and dry-run or validate queries before presenting them as verified.
2. **Least-Privilege MCP Toolbox Separation:** Always separate read-only sources (`readOnly: true` on AlloyDB) from write/action sources. Never expose unconstrained `INSERT`/`UPDATE`/`DELETE` SQL tools to an LLM—gate writes behind parameterized stored functions or explicit confirmation guardrails.
3. **`readOnlyHint: true` Annotation Rule:** In MCP Toolbox v1+, when a source sets `readOnly: true` (or `writeMode: blocked`), predefined `postgres-sql` and `bigquery-sql` tools default to `readOnlyHint: false` and are **suppressed on startup** unless explicitly annotated with `annotations: { readOnlyHint: true }`.
4. **Zero-Secret Rule:** Keep database passwords in environment variables (`${DB_PASSWORD}`) inside `tools.yaml`, and inject them via **Secret Manager** (`--set-secrets`) on Cloud Run. Never commit real project IDs, tokens, or passwords.
5. **Official Naming:** Refer to Google Cloud's unified AI & agent platform as **Gemini Enterprise Agent Platform** *(note: `google-genai` / `google-adk` retain `GOOGLE_GENAI_USE_VERTEXAI=TRUE` for SDK backward compatibility)*.

---

## Workflow

### Step 1 — Audit Existing `tools.yaml` (Read-Only First)
Run the bundled zero-dependency validator on any existing MCP Toolbox configuration before editing or deploying:
```bash
python3 scripts/validate_tools_yaml.py --config path/to/tools.yaml
```
This verifies:
- Multi-document YAML structure (`kind: source`, `kind: tool`, `kind: toolset` separated by `---`)
- `annotations.readOnlyHint: true` on every tool bound to a `readOnly: true` source
- Every toolset references valid declared tool names
- Zero hardcoded passwords or credentials

### Step 2 — Configure Least-Privilege MCP Toolbox Sources & Toolsets
Follow [`references/mcp_toolbox_adk_patterns.md`](references/mcp_toolbox_adk_patterns.md) to configure:
- **`dataplex` (Knowledge Catalog):** `dataplex-search-entries`, `dataplex-lookup-entry`, `dataplex-lookup-context`
- **`bigquery`:** Parameterized `bigquery-sql` (`@param_name`) with `annotations: { readOnlyHint: true }`
- **`alloydb-postgres`:** Uses the native AlloyDB Go Connector + mTLS (`ipType: public` or `private`)—**no separate `alloydb-auth-proxy` binary needed!** Split into a session-locked `readOnly: true` source and an isolated action source exposing only governed stored functions.

### Step 3 — Wire the Google ADK Multi-Agent Hierarchy & Web UI
- Use `google.adk.agents.LlmAgent` with scoped `toolbox_adk.ToolboxToolset(server_url=..., toolset_name=...)` per specialist agent so each sub-agent only sees its own least-privilege tools.
- **Gemini 3.x Endpoint Rule:** For Gemini 3.x models (such as `gemini-3.8-flash`), set `GOOGLE_CLOUD_LOCATION="global"` while keeping `REGION` regional (e.g., `us-central1`) for AlloyDB and Cloud Run.
- Export `root_agent` from `<agent_pkg>/__init__.py` so `adk web` works natively for trace debugging.
- When embedding ADK inside a synchronous web UI (e.g., Streamlit):
  - Execute `google.adk.runners.Runner` on **one persistent background `asyncio` event-loop thread** to prevent `RuntimeError: Event loop is closed` across UI reruns.
  - Launch via `python3 -m streamlit run ...` (avoids `streamlit: command not found` when `~/.local/bin` isn't on `PATH`, e.g., Cloud Shell) and use `width="stretch"` instead of deprecated `use_container_width=True`.
  - Keep dashboards business-first: tag top KPI cards with their live Google Cloud data source, map raw database enum codes to readable labels in charts/tables, and instruct agents to reply in concise plain English.

### Step 4 — Deploy Securely on Cloud Run
- **Single-service pattern (fast & simple):** Bundle the official `toolbox` binary + ADK app in one container, start `toolbox --address 127.0.0.1 --port 5000 --disable-reload &`, wait for loopback readiness, and serve the web UI on `${PORT:-8080}` (`python3 -m streamlit run ...`).
- **Shared multi-team pattern:** Deploy MCP Toolbox as its own authenticated Cloud Run service (`--no-allow-unauthenticated`) and pass Google ID tokens from client agents.
- Always create a dedicated least-privilege runtime service account (`--condition=None` IAM bindings), pass `GOOGLE_CLOUD_LOCATION="global"` for Gemini 3.x models, and mount database passwords via Secret Manager (`--set-secrets`).

---

## Bundled Assets
- **Validator script:** [`scripts/validate_tools_yaml.py`](scripts/validate_tools_yaml.py)
- **Architecture & YAML patterns:** [`references/mcp_toolbox_adk_patterns.md`](references/mcp_toolbox_adk_patterns.md)
- **Troubleshooting runbook:** [`references/troubleshooting.md`](references/troubleshooting.md)
