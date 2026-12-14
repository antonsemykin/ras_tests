#!/usr/bin/env bash
set -euo pipefail

PKG="$(cd "$(dirname "$0")/.." && pwd)"
ROOT="${1:-$(pwd)}"

if [[ ! -d "$ROOT/backend" || ! -d "$ROOT/frontend" ]]; then
  echo "Usage: $0 /path/to/RAS-project" >&2
  exit 2
fi

mkdir -p "$ROOT/backend/ras_plan" "$ROOT/frontend/tests"
cp -R "$PKG/backend/ras_plan/." "$ROOT/backend/ras_plan/"
cp -R "$PKG/frontend/tests/." "$ROOT/frontend/tests/"
cp "$PKG/frontend/vitest.ras.config.ts" "$ROOT/frontend/vitest.ras.config.ts"

echo "QA tests copied into: $ROOT"
echo "No production source files were changed."
