#!/usr/bin/env bash
# apply_fallbacks.sh - Merge the skill's top free models into openclaw.json as fallbacks.
#
# ONLY ADDS models: existing fallbacks are preserved (no removal, no reorder).
# Idempotent: running repeatedly never duplicates or drops entries.
#
# Usage: apply_fallbacks.sh [--config PATH] [--top PATH]
set -euo pipefail

CONFIG="${CONFIG:-$HOME/.openclaw/openclaw.json}"
TOPFILE="${TOPFILE:-$HOME/.openclaw/workspace/top_free_models.txt}"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --config) CONFIG="$2"; shift 2 ;;
        --top)    TOPFILE="$2"; shift 2 ;;
        -h|--help) grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Unknown arg: $1" >&2; exit 2 ;;
    esac
done

command -v jq >/dev/null 2>&1 || { echo "Error: jq not found." >&2; exit 1; }
[[ -f "$TOPFILE" ]] || { echo "Error: top file not found: $TOPFILE" >&2; exit 1; }
[[ -f "$CONFIG" ]] || { echo "Error: config not found: $CONFIG" >&2; exit 1; }

# Read top models, prefix openrouter/ if missing
models_json=$(jq -R -s '
  split("\n")
  | map(select(length>0))
  | map(if startswith("openrouter/") then . else ("openrouter/" + .) end)
' "$TOPFILE")

# Merge: existing order preserved, only new models appended (no removal/reorder)
jq --argjson new "$models_json" '
  .agents.defaults.model.fallbacks =
    (.agents.defaults.model.fallbacks + ($new - .agents.defaults.model.fallbacks))
' "$CONFIG" > "$CONFIG.tmp" && mv "$CONFIG.tmp" "$CONFIG"

echo "✅ Fallbacks aplicados. Total ahora: $(jq -r '.agents.defaults.model.fallbacks | length' "$CONFIG")"
jq -r '.agents.defaults.model.fallbacks[]' "$CONFIG"
