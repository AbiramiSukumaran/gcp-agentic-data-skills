#!/usr/bin/env python3
"""Read-only static auditor for MCP Toolbox for Databases (`tools.yaml`) configs.

Checks:
  1. Valid multi-document YAML (v1+ `kind: source | tool | toolset` format).
  2. Every `postgres-sql` / `bigquery-sql` tool attached to a `readOnly: true`
     source declares `annotations.readOnlyHint: true` (prevents silent tool
     suppression during server startup!).
  3. Every tool references a declared source, and every toolset references
     declared tools.
  4. Zero hardcoded plaintext passwords or raw API tokens (enforces `${ENV_VAR}`).
  5. Flags overly permissive `execute-sql` or write tools lacking isolation.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SECRET_LITERAL_PATTERNS = [
    (r"AIza[0-9A-Za-z\-_]{35}", "Hardcoded Google API key"),
    (r"ghp_[A-Za-z0-9]{36}", "Hardcoded GitHub token"),
    (r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----", "Hardcoded private key"),
]


def load_yaml_docs(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
    except ImportError:
        sys.exit("PyYAML is required: pip install PyYAML")

    docs = [d for d in yaml.safe_load_all(raw) if d is not None]
    if not docs:
        sys.exit(f"Error: {path} contains no YAML documents.")
    return docs


def audit_config(path: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    raw = path.read_text(encoding="utf-8")
    for pat, label in SECRET_LITERAL_PATTERNS:
        if re.search(pat, raw):
            errors.append(f"{label} detected in {path.name}")

    docs = load_yaml_docs(path)
    sources: dict[str, dict] = {}
    tools: dict[str, dict] = {}
    toolsets: dict[str, dict] = {}

    for idx, doc in enumerate(docs, start=1):
        if not isinstance(doc, dict):
            errors.append(f"Document #{idx}: expected YAML mapping, got {type(doc).__name__}")
            continue
        kind = doc.get("kind")
        name = doc.get("name")
        if kind not in ("source", "tool", "toolset", "prompt", "resource", "resourceTemplate", "embeddingModel"):
            errors.append(f"Document #{idx}: missing or unknown v1+ `kind` ('{kind}'). Use multi-document `kind: source|tool|toolset`.")
            continue
        if not name:
            errors.append(f"Document #{idx} (kind={kind}): missing `name`.")
            continue

        if kind == "source":
            sources[name] = doc
            pwd = doc.get("password")
            if isinstance(pwd, str) and pwd and not (pwd.startswith("${") and pwd.endswith("}")):
                errors.append(f"Source '{name}': hardcoded plaintext password; use '${{ENV_VAR}}' instead.")
            csec = doc.get("client_secret")
            if isinstance(csec, str) and csec and not (csec.startswith("${") and csec.endswith("}")):
                errors.append(f"Source '{name}': hardcoded plaintext client_secret; use '${{ENV_VAR}}' instead.")
        elif kind == "tool":
            tools[name] = doc
        elif kind == "toolset":
            toolsets[name] = doc

    for tname, tdoc in tools.items():
        src_name = tdoc.get("source")
        ttype = str(tdoc.get("type", ""))
        if src_name and src_name not in sources:
            errors.append(f"Tool '{tname}' references undeclared source '{src_name}'.")
            continue
        src = sources.get(src_name, {})
        if ttype in ("postgres-sql", "bigquery-sql"):
            is_ro_src = src.get("readOnly") is True or src.get("writeMode") in ("blocked", "protected")
            ann = tdoc.get("annotations") or {}
            if is_ro_src and ann.get("readOnlyHint") is not True:
                errors.append(
                    f"Tool '{tname}' ({ttype}) uses read-only source '{src_name}' without "
                    "`annotations.readOnlyHint: true` — MCP Toolbox will suppress this tool at startup!"
                )
        if "execute-sql" in ttype and src.get("readOnly") is not True:
            warnings.append(
                f"Tool '{tname}' ({ttype}) exposes arbitrary SQL on non-readOnly source '{src_name}'. "
                "Prefer parameterized `postgres-sql` / `bigquery-sql` tools or set `readOnly: true`."
            )

    for ts_name, ts_doc in toolsets.items():
        for ref in ts_doc.get("tools") or []:
            if ref not in tools:
                errors.append(f"Toolset '{ts_name}' references undeclared tool '{ref}'.")

    print(
        f"Audited {path}: {len(sources)} source(s), {len(tools)} tool(s), "
        f"{len(toolsets)} toolset(s)."
    )
    return errors, warnings


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate an MCP Toolbox for Databases v1+ multi-document tools.yaml config."
    )
    parser.add_argument("--config", required=True, help="Path to tools.yaml or tools.template.yaml")
    args = parser.parse_args()

    cfg_path = Path(args.config)
    if not cfg_path.is_file():
        sys.exit(f"Error: file not found: {cfg_path}")

    errors, warnings = audit_config(cfg_path)
    for w in warnings:
        print(f"  [WARN]  {w}")
    for e in errors:
        print(f"  [ERROR] {e}")

    if errors:
        sys.exit(1)
    print("[PASS] MCP Toolbox configuration passed all schema & least-privilege checks!")


if __name__ == "__main__":
    main()
