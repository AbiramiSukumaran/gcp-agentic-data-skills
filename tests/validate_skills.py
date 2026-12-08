#!/usr/bin/env python3
"""Zero-dependency validation suite for gcp-agentic-data-skills.

Checks:
  1. Every folder under `skills/` has a valid `SKILL.md` with YAML frontmatter
     (`name` matching folder name, lowercase hyphenated, non-empty `description`).
  2. Strict self-containment: every local relative Markdown link (outside fenced
     code templates) resolves to an existing file INSIDE that same skill folder.
  3. Strict portability: zero machine-local paths (`/Users/`, `/home/`) or
     hardcoded external script paths inside `skills/` (plus optional
     `EXTRA_FORBIDDEN_REGEX` env var for custom checks).
  4. All Python helper scripts compile cleanly via `ast.parse` and pass `--help`.
  5. `install.sh` and all shell helper scripts pass `bash -n` syntax checks,
     and `install.sh` executes cleanly into a temporary directory.
  6. All JSON files under `mcp/` parse cleanly.
  7. Strict zero-secret / zero-PII scan across the entire repository.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"

MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

PORTABILITY_BLOCKLIST = [
    (r"/Users/[A-Za-z0-9._-]+/", "Hardcoded macOS user path inside skill"),
    (r"/home/[A-Za-z0-9._-]+/", "Hardcoded Linux user path inside skill"),
    (r"\./infra/0[1-9]_", "Hardcoded external infra script path inside skill"),
]

FORBIDDEN_SECRET_PATTERNS = [
    (r"AIza[0-9A-Za-z\-_]{35}", "Google API key pattern detected"),
    (r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----", "Private key block detected"),
    (r"ghp_[A-Za-z0-9]{36}", "GitHub personal access token detected"),
    (r"ya29\.[0-9A-Za-z\-_]+", "OAuth access token detected"),
    (r"\b[a-zA-Z0-9._%+-]+@google\.com\b", "Corporate email address detected"),
]


def parse_frontmatter(text: str, path: Path) -> dict[str, str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise AssertionError(f"{path}: missing opening YAML frontmatter '---'")
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise AssertionError(f"{path}: missing closing YAML frontmatter '---'")

    fm_lines = lines[1:end_idx]
    parsed: dict[str, str] = {}
    current_key: str | None = None
    buf: list[str] = []
    for line in fm_lines:
        m = re.match(r"^([a-zA-Z0-9_-]+):\s*(.*)$", line)
        if m and not line.startswith(" "):
            if current_key is not None:
                parsed[current_key] = " ".join(buf).strip()
            current_key = m.group(1)
            val = m.group(2).strip()
            buf = [] if val in (">-", ">", "|", "|-", "") else [val.strip("\"'")]
        elif current_key is not None:
            buf.append(line.strip())
    if current_key is not None:
        parsed[current_key] = " ".join(buf).strip()
    return parsed


def strip_fenced_code_blocks(text: str) -> str:
    """Removes Markdown fenced code blocks (respecting fence length >= 3)."""
    out: list[str] = []
    fence_len = 0
    for line in text.splitlines():
        stripped = line.lstrip()
        m = re.match(r"^(`{3,})(.*)$", stripped)
        if m:
            ticks, rest = len(m.group(1)), m.group(2).strip()
            if fence_len == 0:
                fence_len = ticks
                continue
            if ticks >= fence_len and not rest:
                fence_len = 0
                continue
        if fence_len == 0:
            out.append(line)
    return "\n".join(out)


def check_skills() -> list[Path]:
    assert SKILLS_DIR.is_dir(), f"Missing skills/ directory at {SKILLS_DIR}"
    skill_dirs = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
    assert skill_dirs, "Expected at least one skill directory under skills/"

    extra_pattern = os.environ.get("EXTRA_FORBIDDEN_REGEX", "").strip()
    patterns = list(PORTABILITY_BLOCKLIST)
    if extra_pattern:
        patterns.append((extra_pattern, "Matched EXTRA_FORBIDDEN_REGEX"))

    for sdir in skill_dirs:
        skill_md = sdir / "SKILL.md"
        assert skill_md.is_file(), f"Missing SKILL.md in {sdir}"
        text = skill_md.read_text(encoding="utf-8")
        fm = parse_frontmatter(text, skill_md)

        name = fm.get("name", "")
        desc = fm.get("description", "")
        assert name == sdir.name, f"{skill_md}: frontmatter name '{name}' != dir name '{sdir.name}'"
        assert SKILL_NAME_RE.match(name), f"{skill_md}: name '{name}' must be lowercase hyphenated"
        assert len(desc) >= 60, f"{skill_md}: description too short ({len(desc)} chars)"
        assert "Schema-First" in text, f"{skill_md}: missing Schema-First & No-Improvised-SQL guardrail"

        # Verify all local Markdown links (outside fenced code templates) stay inside this skill folder
        for md_file in sorted(sdir.rglob("*.md")):
            md_text = strip_fenced_code_blocks(md_file.read_text(encoding="utf-8"))
            for raw_target in MD_LINK_RE.findall(md_text):
                target = raw_target.strip().split("#", 1)[0]
                if not target or target.startswith(("http://", "https://", "mailto:", "file://")):
                    continue
                resolved = (md_file.parent / target).resolve()
                try:
                    resolved.relative_to(sdir.resolve())
                except ValueError as exc:
                    raise AssertionError(
                        f"{md_file}: relative link '{raw_target}' escapes self-contained skill folder {sdir.name}"
                    ) from exc
                assert resolved.exists(), f"{md_file}: broken link '{raw_target}' -> {resolved}"

        # Strict portability check across all files in the skill folder
        for fpath in sorted(sdir.rglob("*")):
            if not fpath.is_file():
                continue
            content = fpath.read_text(encoding="utf-8", errors="ignore")
            for pattern, reason in patterns:
                if re.search(pattern, content, re.IGNORECASE):
                    raise AssertionError(f"{fpath.relative_to(ROOT)}: {reason}")

    print(f"[PASS] Verified {len(skill_dirs)} self-contained skills: {[d.name for d in skill_dirs]}")
    return skill_dirs


def check_python_scripts() -> None:
    py_files = sorted(SKILLS_DIR.rglob("*.py"))
    assert py_files, "Expected Python helper scripts under skills/"
    for pf in py_files:
        src = pf.read_text(encoding="utf-8")
        ast.parse(src, filename=str(pf))
        res = subprocess.run([sys.executable, str(pf), "--help"], capture_output=True, text=True)
        assert res.returncode == 0, f"{pf.relative_to(ROOT)} --help failed:\n{res.stderr}"
    print(f"[PASS] Python AST & --help verified ({len(py_files)} scripts)")


def check_shell_scripts(skill_dirs: list[Path]) -> None:
    sh_files = [ROOT / "install.sh", *sorted(SKILLS_DIR.rglob("*.sh"))]
    for sf in sh_files:
        subprocess.run(["bash", "-n", str(sf)], check=True)
        res = subprocess.run(["bash", str(sf), "--help"], capture_output=True, text=True)
        assert res.returncode == 0, f"{sf.relative_to(ROOT)} --help failed:\n{res.stderr}"

    # Smoke-test install.sh copy mode & symlink mode into a temp dir
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        subprocess.run(
            ["bash", str(ROOT / "install.sh"), "--target", "antigravity", "--dest", str(tmp)],
            check=True,
            capture_output=True,
            text=True,
        )
        for sdir in skill_dirs:
            assert (tmp / ".agents" / "skills" / sdir.name / "SKILL.md").is_file()

        subprocess.run(
            [
                "bash",
                str(ROOT / "install.sh"),
                "--target",
                "claude",
                "--skill",
                "gcp-knowledge-grounding",
                "--dest",
                str(tmp),
                "--symlink",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        link_path = tmp / ".claude" / "skills" / "gcp-knowledge-grounding"
        assert link_path.is_symlink() and (link_path / "SKILL.md").is_file()

    print(f"[PASS] Shell syntax, --help & installer smoke tests verified ({len(sh_files)} scripts)")


def check_json_configs() -> None:
    json_files = sorted((ROOT / "mcp").glob("*.json"))
    assert json_files, "Expected at least one MCP example JSON config"
    for jf in json_files:
        json.loads(jf.read_text(encoding="utf-8"))
    print(f"[PASS] JSON syntax verified ({len(json_files)} file(s))")


def check_zero_secrets() -> None:
    self_path = Path(__file__).resolve()
    scanned = 0
    for fpath in sorted(ROOT.rglob("*")):
        if not fpath.is_file() or fpath.resolve() == self_path or ".git" in fpath.parts:
            continue
        scanned += 1
        content = fpath.read_text(encoding="utf-8", errors="ignore")
        for pattern, reason in FORBIDDEN_SECRET_PATTERNS:
            if re.search(pattern, content):
                raise AssertionError(f"{fpath.relative_to(ROOT)}: {reason}")
    print(f"[PASS] Zero-secret / zero-PII scan passed ({scanned} files)")


def main() -> None:
    skill_dirs = check_skills()
    check_python_scripts()
    check_shell_scripts(skill_dirs)
    check_json_configs()
    check_zero_secrets()
    print("\nALL VALIDATIONS PASSED.")


if __name__ == "__main__":
    main()
