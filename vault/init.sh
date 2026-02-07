#!/usr/bin/env bash
set -euo pipefail

# ------------------------------------------------------------------------------
# Obsidian MCP Note System — Vault Initializer
# ------------------------------------------------------------------------------

ROOT_DIR="${1:-.}"

echo "Initializing Obsidian vault at: ${ROOT_DIR}"

# Helper: mkdir with logging
mkdirp () {
  mkdir -p "$1"
  echo "  created: $1"
}

# ------------------------------------------------------------------------------
# Core directories
# ------------------------------------------------------------------------------

mkdirp "${ROOT_DIR}/_Templates"

mkdirp "${ROOT_DIR}/00-Inbox"

mkdirp "${ROOT_DIR}/01-Daily"

mkdirp "${ROOT_DIR}/02-TODOs/pending"
mkdirp "${ROOT_DIR}/02-TODOs/done"

mkdirp "${ROOT_DIR}/03-Journal"

mkdirp "${ROOT_DIR}/04-Plans"
mkdirp "${ROOT_DIR}/05-Projects"
mkdirp "${ROOT_DIR}/06-Decisions"
mkdirp "${ROOT_DIR}/07-Learning"
mkdirp "${ROOT_DIR}/08-Resources"
mkdirp "${ROOT_DIR}/09-Tools"
mkdirp "${ROOT_DIR}/10-Ideas"
mkdirp "${ROOT_DIR}/11-Notes"

mkdirp "${ROOT_DIR}/12-Scratchpad"

mkdirp "${ROOT_DIR}/13-Goals"
mkdirp "${ROOT_DIR}/13-Goals/done"

mkdirp "${ROOT_DIR}/14-Reviews/weekly"
mkdirp "${ROOT_DIR}/14-Reviews/monthly"
mkdirp "${ROOT_DIR}/14-Reviews/quarterly"

mkdirp "${ROOT_DIR}/15-Archive/goals"
mkdirp "${ROOT_DIR}/15-Archive/projects"
mkdirp "${ROOT_DIR}/15-Archive/plans"
mkdirp "${ROOT_DIR}/15-Archive/notes"

# ------------------------------------------------------------------------------
# Optional: create .gitkeep files so empty dirs are tracked
# ------------------------------------------------------------------------------

find "${ROOT_DIR}" -type d -empty -exec touch "{}/.gitkeep" \;

# ------------------------------------------------------------------------------
# Seed templates (idempotent)
# ------------------------------------------------------------------------------

seed_template () {
  local path="$1"
  local content="$2"
  if [[ ! -f "${path}" ]]; then
    echo "${content}" > "${path}"
    echo "  seeded template: ${path}"
  fi
}

seed_template "${ROOT_DIR}/_Templates/Daily.md" "# Daily — {{date}}

## Actions
- [ ]

## Notes

## TODOs
- [ ]
"

seed_template "${ROOT_DIR}/_Templates/Journal.md" "# Journal — {{date}}

## Reflection

## State
- Energy:
- Mood:
- Focus:
"

seed_template "${ROOT_DIR}/_Templates/Plan.md" "# Plan — {{title}}

## Objective

## Context

## Strategy

## Related Goals
"

seed_template "${ROOT_DIR}/_Templates/Decision.md" "# Decision — {{title}}

## Context

## Options

## Decision

## Consequences
"

# ------------------------------------------------------------------------------
# Optional: seed README
# ------------------------------------------------------------------------------

README="${ROOT_DIR}/README.md"
if [[ ! -f "${README}" ]]; then
  cat > "${README}" <<'EOF'
# Obsidian MCP Note System

This vault is a **local-first, agent-operable knowledge system** with explicit
semantics and strict lifecycle boundaries.

Humans think here.
Agents operate here.
Structure is a contract.

See `PLAN.md` for full design rationale and agent rules.
EOF
  echo "  created: README.md"
fi

# ------------------------------------------------------------------------------
# Generate today's Daily and Journal entries (if missing)
# ------------------------------------------------------------------------------

TODAY="$(date +%Y-%m-%d)"
YEAR_MONTH="$(date +%Y-%m)"

DAILY_DIR="${ROOT_DIR}/01-Daily/${YEAR_MONTH}"
JOURNAL_DIR="${ROOT_DIR}/03-Journal/${YEAR_MONTH}"

mkdirp "${DAILY_DIR}"
mkdirp "${JOURNAL_DIR}"

DAILY_FILE="${DAILY_DIR}/${TODAY}.md"
JOURNAL_FILE="${JOURNAL_DIR}/${TODAY}.md"

if [[ ! -f "${DAILY_FILE}" ]]; then
  sed "s/{{date}}/${TODAY}/g" "${ROOT_DIR}/_Templates/Daily.md" > "${DAILY_FILE}"
  echo "  created: ${DAILY_FILE}"
fi

if [[ ! -f "${JOURNAL_FILE}" ]]; then
  sed "s/{{date}}/${TODAY}/g" "${ROOT_DIR}/_Templates/Journal.md" > "${JOURNAL_FILE}"
  echo "  created: ${JOURNAL_FILE}"
fi

# ------------------------------------------------------------------------------
# Emit vault manifest for MCP
# ------------------------------------------------------------------------------

MANIFEST="${ROOT_DIR}/vault.json"

cat > "${MANIFEST}" <<EOF
{
  "version": "1.0",
  "root": "$(cd "${ROOT_DIR}" && pwd)",
  "structure": {
    "inbox": "00-Inbox",
    "daily": "01-Daily",
    "todos": "02-TODOs",
    "journal": "03-Journal",
    "plans": "04-Plans",
    "projects": "05-Projects",
    "decisions": "06-Decisions",
    "learning": "07-Learning",
    "resources": "08-Resources",
    "tools": "09-Tools",
    "ideas": "10-Ideas",
    "notes": "11-Notes",
    "scratchpad": "12-Scratchpad",
    "goals": "13-Goals",
    "reviews": "14-Reviews",
    "archive": "15-Archive"
  },
  "agent_policies": {
    "journal": {
      "read_only": true
    },
    "decisions": {
      "immutable": true
    }
  }
}
EOF

echo "  emitted: vault.json"

echo "Vault initialization complete."