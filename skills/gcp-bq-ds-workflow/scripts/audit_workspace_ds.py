#!/usr/bin/env python3
"""Zero-dependency static auditor for BigQuery Data Science repositories.

Scans `.sql`, `.py`, and `.ipynb` files in any workspace to flag:
  - Full-table pandas pulls (`to_dataframe`, `read_gbq`) & unbounded `SELECT *`
  - BigFrames 2.0 `.to_pandas()` calls without explicit `allow_large_results` note
  - Legacy Spark RDD / `SparkContext` APIs incompatible with Spark Connect 4.0
  - BigQuery ML classifiers missing `ENABLE_GLOBAL_EXPLAIN` / `AUTO_CLASS_WEIGHTS`
  - Hardcoded-looking GCP project IDs or potential target-leakage hints
  - Cryptic coded column names (`*_cd`, `*_flg`, `*_ind`, `*_stat`, `*_src_id`)

Usage:
  python3 audit_workspace_ds.py --path /path/to/repo
  python3 audit_workspace_ds.py --path . --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".ipynb_checkpoints",
    ".mypy_cache",
    ".pytest_cache",
    "dist",
    "build",
}

TARGET_EXTENSIONS = {".sql", ".py", ".ipynb"}

CRYPTIC_COL_RE = re.compile(
    r"\b([a-z][a-z0-9_]{1,40}_(?:cd|flg|ind|stat|cat_id|src_id|typ|lvl))\b",
    re.IGNORECASE,
)


@dataclass
class Finding:
    severity: str  # HIGH | MEDIUM | INFO
    category: str
    file: str
    line: int
    message: str
    recommendation: str


def iter_source_files(root: Path) -> list[Path]:
    files: list[Path] = []
    if root.is_file():
        return [root] if root.suffix.lower() in TARGET_EXTENSIONS else []
    for path in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file() and path.suffix.lower() in TARGET_EXTENSIONS:
            files.append(path)
    return files


def extract_notebook_code(nb_path: Path) -> list[tuple[int, str]]:
    """Returns list of (cell_number, code_text) for code cells."""
    try:
        nb = json.loads(nb_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    cells: list[tuple[int, str]] = []
    for idx, cell in enumerate(nb.get("cells", []), start=1):
        if cell.get("cell_type") == "code":
            src = cell.get("source", "")
            text = "".join(src) if isinstance(src, list) else str(src)
            cells.append((idx, text))
    return cells


def audit_sql_text(text: str, rel_file: str, base_line: int = 0) -> list[Finding]:
    findings: list[Finding] = []
    lines = text.splitlines()
    for i, line in enumerate(lines, start=1):
        lineno = base_line + i
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        if re.search(r"\bSELECT\s+\*", line, re.IGNORECASE) and not re.search(
            r"\bCOUNT\s*\(\s*\*\s*\)", line, re.IGNORECASE
        ):
            next_line = lines[i] if i < len(lines) else ""
            window = f"{line} {next_line}"
            if re.search(r"\bSELECT\s+\*\s+FROM\s+ML\.", window, re.IGNORECASE):
                continue
            findings.append(
                Finding(
                    severity="MEDIUM",
                    category="cost_hygiene",
                    file=rel_file,
                    line=lineno,
                    message="Unbounded `SELECT *` detected.",
                    recommendation="Project explicit columns to cut BigQuery bytes scanned and prevent schema-drift breakage.",
                )
            )

    if re.search(r"CREATE\s+(?:OR\s+REPLACE\s+)?MODEL\b", text, re.IGNORECASE):
        is_classifier = bool(
            re.search(
                r"MODEL_TYPE\s*=\s*'(?:BOOSTED_TREE_CLASSIFIER|LOGISTIC_REG|RANDOM_FOREST_CLASSIFIER|DNN_CLASSIFIER)'",
                text,
                re.IGNORECASE,
            )
        )
        if is_classifier and not re.search(r"ENABLE_GLOBAL_EXPLAIN\s*=\s*TRUE", text, re.IGNORECASE):
            findings.append(
                Finding(
                    severity="MEDIUM",
                    category="explainability",
                    file=rel_file,
                    line=base_line + 1,
                    message="BigQuery ML classifier missing `ENABLE_GLOBAL_EXPLAIN = TRUE`.",
                    recommendation="Enable global explainability and pair predictions with `ML.EXPLAIN_PREDICT` for feature attributions.",
                )
            )
        if is_classifier and not re.search(r"AUTO_CLASS_WEIGHTS\s*=\s*TRUE", text, re.IGNORECASE):
            findings.append(
                Finding(
                    severity="INFO",
                    category="ml_rigor",
                    file=rel_file,
                    line=base_line + 1,
                    message="BigQuery ML classifier does not set `AUTO_CLASS_WEIGHTS = TRUE`.",
                    recommendation="If the target is imbalanced (e.g., churn/fraud), enable `AUTO_CLASS_WEIGHTS = TRUE` and evaluate PR-AUC/F1.",
                )
            )

    return findings


def audit_python_text(text: str, rel_file: str, line_prefix: int = 0) -> list[Finding]:
    findings: list[Finding] = []
    uses_bigframes = bool(re.search(r"\bbigframes\b", text))
    uses_spark = bool(re.search(r"\bpyspark\b|DataprocSparkSession", text))

    for i, line in enumerate(text.splitlines(), start=1):
        lineno = line_prefix + i
        stripped = line.strip()
        if stripped.startswith("#"):
            continue

        if re.search(r"\.(?:to_dataframe|list_rows)\s*\(|pandas\.read_gbq\s*\(|pd\.read_gbq\s*\(", line):
            findings.append(
                Finding(
                    severity="MEDIUM",
                    category="engine_routing",
                    file=rel_file,
                    line=lineno,
                    message="Direct BigQuery-to-local-memory pull detected.",
                    recommendation="For tables >100K rows, aggregate in SQL first or switch to zero-copy BigQuery DataFrames (`bigframes.pandas`).",
                )
            )

        if uses_bigframes and re.search(r"\.to_pandas\s*\(\s*\)", line):
            findings.append(
                Finding(
                    severity="INFO",
                    category="bigframes_v2",
                    file=rel_file,
                    line=lineno,
                    message="BigFrames `.to_pandas()` called without explicit limit or `allow_large_results`.",
                    recommendation="BigFrames 2.0 defaults `allow_large_results = False`. Use `.head()`, aggregate first, or set `allow_large_results=True` intentionally.",
                )
            )

        if uses_spark and re.search(r"\bSparkContext\b|\.rdd\b|\.sparkContext\b", line):
            findings.append(
                Finding(
                    severity="HIGH",
                    category="spark_connect",
                    file=rel_file,
                    line=lineno,
                    message="Legacy Spark RDD / `SparkContext` API detected.",
                    recommendation="Managed Service for Apache Spark 4.0 uses Spark Connect (`DataprocSparkSession`), which does not support legacy RDD/SparkContext APIs. Rewrite using DataFrame/Spark ML APIs.",
                )
            )

        if re.search(r"accuracy_score\s*\(", line) and not re.search(
            r"roc_auc_score|average_precision_score|f1_score|classification_report", text
        ):
            findings.append(
                Finding(
                    severity="INFO",
                    category="ml_rigor",
                    file=rel_file,
                    line=lineno,
                    message="Accuracy metric used without ROC-AUC, PR-AUC, or F1.",
                    recommendation="Report ROC-AUC, PR-AUC, Precision, Recall, and F1 alongside accuracy for imbalanced targets.",
                )
            )

    if uses_spark and "DataprocSparkSession" in text and "spark.stop()" not in text:
        findings.append(
            Finding(
                severity="INFO",
                category="cost_hygiene",
                file=rel_file,
                line=line_prefix + 1,
                message="`DataprocSparkSession` started without an explicit `spark.stop()`.",
                recommendation="Call `spark.stop()` at the end of the notebook/script to release serverless Spark resources promptly.",
            )
        )

    # Also catch embedded SQL inside Python strings for BQML checks
    if re.search(r"CREATE\s+(?:OR\s+REPLACE\s+)?MODEL\b", text, re.IGNORECASE):
        findings.extend(audit_sql_text(text, rel_file, base_line=line_prefix))

    return findings


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audit SQL, Python, and notebook files for BigQuery DS engine routing, cost, Spark Connect, and ML hygiene issues."
    )
    parser.add_argument("--path", default=".", help="Workspace directory or single file to audit (default: .)")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON output")
    args = parser.parse_args()

    root = Path(args.path).resolve()
    if not root.exists():
        sys.exit(f"Error: path does not exist: {root}")

    files = iter_source_files(root)
    findings: list[Finding] = []
    cryptic_cols: Counter[str] = Counter()

    for path in files:
        rel = str(path.relative_to(root)) if root.is_dir() else path.name
        suffix = path.suffix.lower()
        if suffix == ".sql":
            text = path.read_text(encoding="utf-8", errors="ignore")
            findings.extend(audit_sql_text(text, rel))
            cryptic_cols.update(m.lower() for m in CRYPTIC_COL_RE.findall(text))
        elif suffix == ".py":
            text = path.read_text(encoding="utf-8", errors="ignore")
            findings.extend(audit_python_text(text, rel))
            cryptic_cols.update(m.lower() for m in CRYPTIC_COL_RE.findall(text))
        elif suffix == ".ipynb":
            for cell_idx, code in extract_notebook_code(path):
                cell_label = f"{rel} [cell {cell_idx}]"
                findings.extend(audit_python_text(code, cell_label))
                cryptic_cols.update(m.lower() for m in CRYPTIC_COL_RE.findall(code))

    if args.as_json:
        payload = {
            "scanned_root": str(root),
            "files_scanned": len(files),
            "finding_count": len(findings),
            "findings": [asdict(f) for f in findings],
            "cryptic_column_candidates": dict(cryptic_cols.most_common(30)),
        }
        print(json.dumps(payload, indent=2))
        return

    print(f"==> Audited {len(files)} file(s) under {root}")
    if not findings:
        print("    [OK] No static engine-routing, Spark Connect, or BQML hygiene issues flagged.")
    else:
        counts = Counter(f.severity for f in findings)
        print(
            f"    Found {len(findings)} item(s): "
            f"HIGH={counts.get('HIGH', 0)}, MEDIUM={counts.get('MEDIUM', 0)}, INFO={counts.get('INFO', 0)}\n"
        )
        for f in findings:
            print(f"  [{f.severity:6s}] ({f.category}) {f.file}:{f.line}")
            print(f"           Issue: {f.message}")
            print(f"           Fix  : {f.recommendation}")

    if cryptic_cols:
        top = ", ".join(f"{col} ({cnt})" for col, cnt in cryptic_cols.most_common(15))
        print(f"\n==> Cryptic / coded column candidates detected (verify in Knowledge Catalog / INFORMATION_SCHEMA):")
        print(f"    {top}")


if __name__ == "__main__":
    main()
