#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

FULL_ROOT="${FULL_ROOT:-data_full}"
SQLITE_PATH="${SQLITE_PATH:-$FULL_ROOT/output/selected_authors.db}"
EXPORT_JSON="${EXPORT_JSON:-$FULL_ROOT/output/runs/selected_authors.json}"
EXPORT_AUTHOR_DIR="${EXPORT_AUTHOR_DIR:-$FULL_ROOT/output/runs/by_author_selected}"
LABEL="${LABEL:-selected_authors_snapshot}"

python scripts/export_snapshot.py \
  --sqlite-path "$SQLITE_PATH" \
  --export-json "$EXPORT_JSON" \
  --export-author-dir "$EXPORT_AUTHOR_DIR" \
  --label "$LABEL"
