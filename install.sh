#!/usr/bin/env bash
# Sets up the engine, then links every skill into Claude Code. Never replaces a skill you already have.
set -euo pipefail
REPO="$(cd "$(dirname "$0")" && pwd -P)"
DEST="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"
[ -n "${SKIP_SETUP:-}" ] || "$REPO/setup.sh"
mkdir -p "$DEST"
for s in "$REPO"/skills/*/; do
  s="${s%/}"; name="$(basename "$s")"; at="$DEST/$name"
  if [ -L "$at" ] && [ "$(readlink "$at")" = "$s" ]; then echo "already linked: $name"; continue; fi
  if [ -e "$at" ] || [ -L "$at" ]; then echo "SKIP $name: you already have a skill at $at"; continue; fi
  ln -s "$s" "$at"; echo "linked: $name"
done
echo "Done. Restart Claude Code. For explainer-short, also run: bash $REPO/skills/explainer-short/setup.sh"
