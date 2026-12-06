#!/usr/bin/env bash
# Cross-agent zero-dependency installer for gcp-agentic-data-skills.
# Copies (or symlinks) self-contained Agent Skills into a target repository
# or user-global agent customization directory.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS_ROOT="${SCRIPT_DIR}/skills"

TARGET="antigravity"
SCOPE="project"
DEST="$(pwd)"
SKILL_NAME="all"
LINK_MODE="copy"
CUSTOM_DIR=""

usage() {
  cat <<'EOF'
Usage: ./install.sh [OPTIONS]

Install self-contained Google Cloud Agentic Data Science skills into your
repository or user-global agent configuration.

Options:
  --target <name>     Agent harness target (default: antigravity)
                      Values: antigravity | claude | cursor | codex | gemini | custom
  --scope <scope>     Install scope: project | global (default: project)
  --dest <path>       Target repository root when --scope project (default: current directory)
  --custom-dir <path> Exact skills directory when --target custom
  --skill <name>      Specific skill directory name, or "all" (default: all)
  --symlink           Symlink skills instead of copying (useful for local development)
  --list              List available skills and exit
  -h, --help          Show this help message

Examples:
  ./install.sh --target antigravity --dest /path/to/my-repo
  ./install.sh --target claude --skill gcp-knowledge-grounding --dest /path/to/my-repo
  ./install.sh --target cursor --scope global
  ./install.sh --target custom --custom-dir /path/to/skills --symlink
EOF
}

list_skills() {
  echo "Available skills in ${SKILLS_ROOT}:"
  for dir in "${SKILLS_ROOT}"/*; do
    if [[ -d "${dir}" && -f "${dir}/SKILL.md" ]]; then
      echo "  - $(basename "${dir}")"
    fi
  done
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target)
      TARGET="${2:?Missing value for --target}"
      shift 2
      ;;
    --scope)
      SCOPE="${2:?Missing value for --scope}"
      shift 2
      ;;
    --dest)
      DEST="${2:?Missing value for --dest}"
      shift 2
      ;;
    --custom-dir)
      CUSTOM_DIR="${2:?Missing value for --custom-dir}"
      shift 2
      ;;
    --skill)
      SKILL_NAME="${2:?Missing value for --skill}"
      shift 2
      ;;
    --symlink)
      LINK_MODE="symlink"
      shift
      ;;
    --list)
      list_skills
      exit 0
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: unknown option '$1'" >&2
      usage >&2
      exit 1
      ;;
  esac
done

resolve_target_dir() {
  case "${TARGET}" in
    antigravity)
      if [[ "${SCOPE}" == "global" ]]; then
        echo "${HOME}/.gemini/config/skills"
      else
        echo "${DEST}/.agents/skills"
      fi
      ;;
    codex)
      if [[ "${SCOPE}" == "global" ]]; then
        echo "${HOME}/.codex/skills"
      else
        echo "${DEST}/.agents/skills"
      fi
      ;;
    claude)
      if [[ "${SCOPE}" == "global" ]]; then
        echo "${HOME}/.claude/skills"
      else
        echo "${DEST}/.claude/skills"
      fi
      ;;
    cursor)
      if [[ "${SCOPE}" == "global" ]]; then
        echo "${HOME}/.cursor/skills"
      else
        echo "${DEST}/.cursor/skills"
      fi
      ;;
    gemini)
      if [[ "${SCOPE}" == "global" ]]; then
        echo "${HOME}/.gemini/skills"
      else
        echo "${DEST}/.gemini/skills"
      fi
      ;;
    custom)
      if [[ -z "${CUSTOM_DIR}" ]]; then
        echo "Error: --custom-dir is required when --target custom" >&2
        exit 1
      fi
      echo "${CUSTOM_DIR}"
      ;;
    *)
      echo "Error: unsupported --target '${TARGET}'." >&2
      exit 1
      ;;
  esac
}

if [[ "${SCOPE}" != "project" && "${SCOPE}" != "global" ]]; then
  echo "Error: --scope must be 'project' or 'global'." >&2
  exit 1
fi

TARGET_DIR="$(resolve_target_dir)"
mkdir -p "${TARGET_DIR}"

install_one() {
  local name="$1"
  local src="${SKILLS_ROOT}/${name}"
  local dst="${TARGET_DIR}/${name}"

  if [[ ! -f "${src}/SKILL.md" ]]; then
    echo "Error: skill '${name}' not found at ${src}" >&2
    list_skills >&2
    exit 1
  fi

  rm -rf "${dst}"
  if [[ "${LINK_MODE}" == "symlink" ]]; then
    ln -s "${src}" "${dst}"
    echo "  [SYMLINK] ${name} -> ${dst}"
  else
    cp -R "${src}" "${dst}"
    echo "  [COPY]    ${name} -> ${dst}"
  fi
}

echo "==> Installing skills (target=${TARGET}, scope=${SCOPE}, mode=${LINK_MODE})"
echo "    Destination: ${TARGET_DIR}"

if [[ "${SKILL_NAME}" == "all" ]]; then
  for dir in "${SKILLS_ROOT}"/*; do
    if [[ -d "${dir}" && -f "${dir}/SKILL.md" ]]; then
      install_one "$(basename "${dir}")"
    fi
  done
else
  install_one "${SKILL_NAME}"
fi

echo "==> Done! Open your workspace and prompt your agent with a task matching the installed skill."
