# Google Cloud Agentic Data Science Skills

> **Standalone, self-contained Agent Skills** you can install directly into **any** repository and run against **your own** Google Cloud project, BigQuery datasets, Knowledge Catalog Context Sets, BigLake Apache Iceberg catalogs, AlloyDB clusters, and Cloud Run multi-agent data apps.

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

## What This Repository Provides

Each skill under `skills/` is **100% self-contained** (`SKILL.md` + `scripts/` + `references/`) and works directly inside Antigravity, Claude Code, Cursor, Codex, or Gemini CLI without external boilerplate:

1. **Parameterized helper scripts** — SQL/notebook static auditors, a `LookupContext` REST API client, a hosted Remote MCP inspector, a PyIceberg vended-credential inspector, an AlloyDB SQL renderer, an MCP Toolbox `tools.yaml` static auditor, and read-only-first IAM/catalog auditors.
2. **Verified, copy-ready templates** — Colab Enterprise Custom Instructions, Open Knowledge Format (OKF v0.2) structure, Dataproc Serverless `2.3` Iceberg properties, BigQuery 4-part `P.C.N.T.` & Time Travel audit SQL, AlloyDB `bigquery_fdw` / `alloydb_sync` / `USING iceberg` SQL, and MCP Toolbox v1+ multi-document YAML + Google ADK patterns.
3. **Production Google Cloud guardrails** — Schema-First & No-Improvised-SQL enforcement, Knowledge Catalog 3-identity IAM matrix, lowercase location normalization (`us`/`eu`), `--condition=None` IAM bindings, Dataproc `GoogleAuthManager` runtime requirements, async BigLake SA propagation retries, `readOnlyHint: true` MCP Toolbox checks, `GOOGLE_CLOUD_LOCATION="global"` for Gemini 3.x, and Cloud Run Secret Manager password injection.

---

## Available Skills

| Skill | Summary | Example Prompt |
|---|---|---|
| [`gcp-bq-ds-workflow`](skills/gcp-bq-ds-workflow/SKILL.md) | Audit BigQuery SQL, Python, and notebooks; route workloads across Data Canvas, pandas, BigFrames 2.0, BQML, and Managed Spark 4.0 | *"Audit my BigQuery notebooks and SQL, and recommend pandas vs BigFrames 2.0 vs BQML vs Spark 4.0"* |
| [`gcp-knowledge-grounding`](skills/gcp-knowledge-grounding/SKILL.md) | Scan SQL/code for undocumented or coded columns, verify Dataplex 3-identity IAM, call `LookupContext` & Remote MCP, index PDFs via Object Tables, and prep OKF v0.2 Context Sets | *"Scan my SQL for undocumented columns, check Dataplex IAM, and fetch Knowledge Catalog context"* |
| [`gcp-biglake-iceberg-ops`](skills/gcp-biglake-iceberg-ops/SKILL.md) | Audit or provision BigLake Iceberg REST Catalogs (`vended-credentials`), render Spark `2.3` configs, inspect snapshots via PyIceberg, and write 4-part `P.C.N.T.` / Time Travel SQL | *"Audit my BigLake Iceberg catalog with vended credentials, generate Spark 2.3 props, or build a Time Travel query"* |
| [`gcp-alloydb-iceberg-sync`](skills/gcp-alloydb-iceberg-sync/SKILL.md) | Audit AlloyDB PostgreSQL 18 flags & per-cluster IAM; generate verified SQL for `bigquery_fdw`, `alloydb_sync` (one-time & periodic mirrors), and direct `USING iceberg` + Columnar Engine | *"Audit my AlloyDB PG 18 cluster for BigQuery sync, or generate SQL for bigquery_fdw and USING iceberg"* |
| [`gcp-adk-mcp-data-agent`](skills/gcp-adk-mcp-data-agent/SKILL.md) | Audit MCP Toolbox v1+ `tools.yaml` configs (`readOnlyHint`, least-privilege isolation), wire Google ADK multi-agent apps on Gemini Enterprise Agent Platform, and deploy securely on Cloud Run | *"Audit my MCP Toolbox tools.yaml and build an ADK multi-agent data app for Cloud Run"* |

---

## Quick Install (Into Any Codebase)

### Option 1: Open Agent Skills CLI (`skills`)
```bash
# Install all skills into your current repo
npx skills add AbiramiSukumaran/gcp-agentic-data-skills

# Or install a single skill
npx skills add AbiramiSukumaran/gcp-agentic-data-skills --skill gcp-knowledge-grounding
```

### Option 2: Bundled Zero-Dependency Installer (`install.sh`)
Clone once, then copy (or symlink) any skill into your target workspace or user-global agent config:

```bash
git clone https://github.com/AbiramiSukumaran/gcp-agentic-data-skills.git

# Install all skills into a target repository for Antigravity / Codex (.agents/skills/)
./gcp-agentic-data-skills/install.sh --target antigravity --dest /path/to/your-repo

# Install one skill for Claude Code (.claude/skills/) or Cursor (.cursor/skills/)
./gcp-agentic-data-skills/install.sh --target claude --skill gcp-knowledge-grounding --dest /path/to/your-repo
./gcp-agentic-data-skills/install.sh --target cursor --skill gcp-biglake-iceberg-ops --dest /path/to/your-repo

# Install globally for your user profile
./gcp-agentic-data-skills/install.sh --target antigravity --scope global
./gcp-agentic-data-skills/install.sh --target gemini --scope global
```

Run `./install.sh --help` for all supported targets (`antigravity`, `claude`, `cursor`, `codex`, `gemini`, `custom`) and `--symlink` mode.

### Option 3: Manual Copy
Every directory under `skills/<skill-name>/` is **100% self-contained**. Copy it straight into:
- **Antigravity / Codex / Open Agent Skills:** `<your-repo>/.agents/skills/<skill-name>/`
- **Claude Code:** `<your-repo>/.claude/skills/<skill-name>/`
- **Cursor:** `<your-repo>/.cursor/skills/<skill-name>/`
- **Gemini CLI:** `<your-repo>/.gemini/skills/<skill-name>/`

---

## Google Cloud Hosted Remote MCP Reference

`gcp-knowledge-grounding` connects directly to Google Cloud's **first-party hosted Knowledge Catalog Remote MCP Server** (`https://dataplex.googleapis.com/mcp`, stateless MCP `2026-07-28`). See [`mcp/dataplex_remote_mcp.example.json`](mcp/dataplex_remote_mcp.example.json) for a client configuration template and OAuth/IAM notes.

> **Interop Note:** For authoring and pushing Open Knowledge Format (OKF v0.2) Context Sets, `gcp-knowledge-grounding` delegates cleanly to Google Cloud's official scoped CLI (`@google-cloud/kcmd`) and complements the `curate-context` skill in Google Cloud Data Agent Kit rather than duplicating them.

---

## Repository Structure

```text
gcp-agentic-data-skills/
├── AGENTS.md                                  # Workspace skill index for agent harnesses
├── install.sh                                 # Cross-agent zero-dependency installer
├── mcp/
│   └── dataplex_remote_mcp.example.json       # Reference config for hosted Dataplex Remote MCP
├── skills/
│   ├── gcp-bq-ds-workflow/                    # Multi-engine BigQuery DS audit & routing
│   │   ├── SKILL.md
│   │   ├── scripts/
│   │   └── references/
│   ├── gcp-knowledge-grounding/               # Semantic SQL audit, LookupContext, MCP & OKF
│   │   ├── SKILL.md
│   │   ├── scripts/
│   │   └── references/
│   ├── gcp-biglake-iceberg-ops/               # BigLake REST Catalog, Spark 2.3 & PyIceberg
│   │   ├── SKILL.md
│   │   ├── scripts/
│   │   └── references/
│   ├── gcp-alloydb-iceberg-sync/              # AlloyDB PG 18: bigquery_fdw, alloydb_sync & USING iceberg
│   │   ├── SKILL.md
│   │   ├── scripts/
│   │   └── references/
│   └── gcp-adk-mcp-data-agent/                # Google ADK, MCP Toolbox v1+ & Cloud Run
│       ├── SKILL.md
│       ├── scripts/
│       └── references/
└── tests/
    └── validate_skills.py                     # Automated schema, self-containment, AST, bash -n & zero-secret checks
```

---

## Local Validation (No Cloud Spend)

```bash
python3 tests/validate_skills.py
```

Checks performed:
- Valid YAML frontmatter (`name` matches directory name, lowercase hyphenated, clear `description`)
- **Strict self-containment:** every relative link resolves inside its own `skills/<name>/` folder (zero `../..` escapes)
- **Portability checks:** no machine-local absolute paths (`/Users/`, `/home/`) or repo-specific hardcoded setup paths inside `skills/`
- Python `ast.parse` + `--help` smoke tests for all helper scripts
- `bash -n` syntax validation for `install.sh` and all shell helpers, plus installer copy/symlink smoke tests
- Valid JSON in `mcp/` and strict zero-secret / zero-PII scan across the repository

## Security & Optional Attribution
- This repository contains **zero credentials, project IDs, or PII**.
- All cloud-touching shell scripts default to **read-only audit mode** and require explicit `--apply` / `--mode create` flags to modify resources.
- No hidden telemetry. For transparent attribution in shared environments, `render_spark_iceberg_props.py` supports an explicit opt-in `--with-label` flag (`source=gcp-agentic-data-skills`).
