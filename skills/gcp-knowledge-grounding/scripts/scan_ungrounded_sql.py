#!/usr/bin/env python3
"""Zero-dependency scanner extracting BigQuery table references, cryptic column
names, and hardcoded magic-value filters from `.sql`, `.py`, and `.ipynb` files.

Use this before calling Knowledge Catalog `LookupContext` or authoring an OKF v0.2
Context Set so grounding covers the exact tables & columns used in production code.

Usage:
  python3 scan_ungrounded_sql.py --path /path/to/repo
  python3 scan_ungrounded_sql.py --path ./sql --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".ipynb_checkpoints",
    "dist",
    "build",
}

TARGET_EXTENSIONS = {".sql", ".py", ".ipynb"}

# Matches backticked BigQuery 2-, 3-, or 4-part identifiers after FROM / JOIN / INTO / TABLE / UPDATE
BACKTICK_TABLE_RE = re.compile(
    r"\b(?:FROM|JOIN|INTO|TABLE|UPDATE)\s+`([A-Za-z0-9_\-${}]+(?:\.[A-Za-z0-9_\-${}]+){1,3})`",
    re.IGNORECASE,
)

# Matches unquoted dataset.table references in SQL clauses (avoids common Python module calls)
UNQUOTED_SQL_TABLE_RE = re.compile(
    r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*\.[a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)?)\b",
    re.IGNORECASE,
)

# Coded / cryptic column suffix heuristic
CRYPTIC_COL_RE = re.compile(
    r"\b([a-z][a-z0-9_]{1,40}_(?:cd|flg|ind|stat|cat_id|src_id|typ|lvl|grp|nbr))\b",
    re.IGNORECASE,
)

# Hardcoded magic-value filters on coded columns (e.g., tier_cd = 1, adj_flg = 'N')
MAGIC_FILTER_RE = re.compile(
    r"\b((?:[a-z][a-z0-9_]*\.)?[a-z][a-z0-9_]*_(?:cd|flg|ind|stat|typ|lvl|src_id)\s*"
    r"(?:=|!=|<>|IN)\s*(?:\([^)]{1,40}\)|'[A-Za-z0-9_\-]{1,12}'|\d+))",
    re.IGNORECASE,
)

IGNORE_TABLE_PREFIXES = ("information_schema.", "unnest", "ml.")


def iter_files(root: Path) -> list[Path]:
    if root.is_file():
        return [root] if root.suffix.lower() in TARGET_EXTENSIONS else []
    results: list[Path] = []
    for path in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file() and path.suffix.lower() in TARGET_EXTENSIONS:
            results.append(path)
    return results


def read_code_text(path: Path) -> str:
    if path.suffix.lower() != ".ipynb":
        return path.read_text(encoding="utf-8", errors="ignore")
    try:
        nb = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    chunks: list[str] = []
    for cell in nb.get("cells", []):
        if cell.get("cell_type") == "code":
            src = cell.get("source", "")
            chunks.append("".join(src) if isinstance(src, list) else str(src))
    return "\n".join(chunks)


def is_real_table_ref(ref: str) -> bool:
    low = ref.lower()
    if any(low.startswith(prefix) for prefix in IGNORE_TABLE_PREFIXES):
        return False
    if "information_schema" in low:
        return False
    return "." in ref


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scan a repository for BigQuery table references, cryptic columns, and magic-value filters."
    )
    parser.add_argument("--path", default=".", help="Directory or file to scan (default: .)")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print JSON output")
    args = parser.parse_args()

    root = Path(args.path).resolve()
    if not root.exists():
        sys.exit(f"Error: path does not exist: {root}")

    files = iter_files(root)
    tables_by_ref: dict[str, set[str]] = defaultdict(set)
    cryptic_counts: Counter[str] = Counter()
    cryptic_files: dict[str, set[str]] = defaultdict(set)
    magic_filters: dict[str, set[str]] = defaultdict(set)

    for path in files:
        rel = str(path.relative_to(root)) if root.is_dir() else path.name
        text = read_code_text(path)
        for match in BACKTICK_TABLE_RE.findall(text):
            if is_real_table_ref(match):
                tables_by_ref[match].add(rel)
        if path.suffix.lower() == ".sql":
            for match in UNQUOTED_SQL_TABLE_RE.findall(text):
                if is_real_table_ref(match):
                    tables_by_ref[match].add(rel)
        for col in CRYPTIC_COL_RE.findall(text):
            low = col.lower()
            cryptic_counts[low] += 1
            cryptic_files[low].add(rel)
        for filt in MAGIC_FILTER_RE.findall(text):
            normalized = " ".join(filt.split())
            magic_filters[normalized].add(rel)

    if args.as_json:
        payload = {
            "scanned_root": str(root),
            "files_scanned": len(files),
            "tables": {k: sorted(v) for k, v in sorted(tables_by_ref.items())},
            "cryptic_columns": [
                {"column": col, "occurrences": cnt, "files": sorted(cryptic_files[col])}
                for col, cnt in cryptic_counts.most_common()
            ],
            "magic_value_filters": {k: sorted(v) for k, v in sorted(magic_filters.items())},
        }
        print(json.dumps(payload, indent=2))
        return

    print(f"==> Scanned {len(files)} file(s) under {root}\n")

    print(f"[1/3] Referenced BigQuery / Lakehouse Tables ({len(tables_by_ref)}):")
    if tables_by_ref:
        for ref, seen_in in sorted(tables_by_ref.items()):
            print(f"  - {ref}  (in {len(seen_in)} file(s): {', '.join(sorted(seen_in)[:3])})")
    else:
        print("  (none detected)")

    print(f"\n[2/3] Cryptic / Coded Column Candidates ({len(cryptic_counts)}):")
    if cryptic_counts:
        for col, cnt in cryptic_counts.most_common(25):
            print(f"  - {col:<28} ({cnt} ref(s) across {len(cryptic_files[col])} file(s))")
    else:
        print("  (none detected)")

    print(f"\n[3/3] Hardcoded Magic-Value Filters Requiring Semantic Verification ({len(magic_filters)}):")
    if magic_filters:
        for filt, seen_in in sorted(magic_filters.items())[:25]:
            print(f"  - {filt:<38} [{', '.join(sorted(seen_in)[:2])}]")
    else:
        print("  (none detected)")

    if tables_by_ref:
        sample = next(iter(sorted(tables_by_ref)))
        clean_sample = sample.strip("`").split(".")
        if len(clean_sample) >= 2 and not any("{" in p or "$" in p for p in clean_sample[-2:]):
            ds_tbl = ".".join(clean_sample[-2:])
            print("\nNext step: fetch Knowledge Catalog grounding via:")
            print(f"  python3 lookup_context.py --project \"$PROJECT_ID\" --location us --table {ds_tbl}")


if __name__ == "__main__":
    main()
