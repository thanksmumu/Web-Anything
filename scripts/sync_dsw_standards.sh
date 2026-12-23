#!/usr/bin/env bash
# Refresh vendored DSW app standard docs from a local Digital-Society-World git checkout.
set -euo pipefail

WA_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DSW_REPO="${1:-$(dirname "$WA_ROOT")/Digital-Society-World-webanything}"
REF="${2:-origin/feat/os-shell-polish}"
DST="$WA_ROOT/docs/dsw-standards"

if [[ ! -d "$DSW_REPO/.git" && ! -f "$DSW_REPO/.git" ]]; then
  echo "ERROR: DSW repo not found at $DSW_REPO" >&2
  exit 1
fi

mkdir -p "$DST"
git -C "$DSW_REPO" fetch origin "${REF#origin/}" >/dev/null 2>&1 || true

git -C "$DSW_REPO" show "${REF}:docs/REFERENCE_DEMO_STANDARD.md" > "$DST/REFERENCE_DEMO_STANDARD.md"
git -C "$DSW_REPO" show "${REF}:contracts/schemas/app_bundle.schema.json" > "$DST/app_bundle.schema.json"
git -C "$DSW_REPO" show "${REF}:docs/WORLD_ENGINE_SPEC.md" > "$DST/WORLD_ENGINE_SPEC.md"
git -C "$DSW_REPO" show "${REF}:docs/references/SHARED_DATA_AND_WORLD_STATE.md" > "$DST/SHARED_DATA_AND_WORLD_STATE.md"

REV="$(git -C "$DSW_REPO" rev-parse --short "$REF")"
echo "Synced 4 DSW standard docs from $REF ($REV) into $DST"
