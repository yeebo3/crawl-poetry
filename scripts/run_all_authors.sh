#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

FULL_ROOT="${FULL_ROOT:-data_full}"
AUTHOR_FILE="${AUTHOR_FILE:-$FULL_ROOT/seeds/gushiwen_authors_all.txt}"
SQLITE_PATH="${SQLITE_PATH:-$FULL_ROOT/output/all_authors.db}"
CHECKPOINT_PATH="${CHECKPOINT_PATH:-$FULL_ROOT/checkpoints/all_authors.db}"
EXPORT_JSON="${EXPORT_JSON:-}"
EXPORT_AUTHOR_DIR="${EXPORT_AUTHOR_DIR:-}"
LOG_FILE="${LOG_FILE:-$FULL_ROOT/output/crawler.log}"
WORKERS="${WORKERS:-4}"
SLEEP_MIN="${SLEEP_MIN:-1}"
SLEEP_MAX="${SLEEP_MAX:-2}"
TIMEOUT="${TIMEOUT:-20}"
RETRIES="${RETRIES:-2}"
FORCE_RESEED="${FORCE_RESEED:-0}"
RETRY_FAILED="${RETRY_FAILED:-1}"

python scripts/discover_authors.py \
  --output "$AUTHOR_FILE" \
  --timeout "$TIMEOUT" \
  --retries "$RETRIES" \
  --sleep-min "$SLEEP_MIN" \
  --sleep-max "$SLEEP_MAX"

ARGS=(
  --author-file "$AUTHOR_FILE" \
  --crawl-all-pages \
  --workers "$WORKERS" \
  --sleep-min "$SLEEP_MIN" \
  --sleep-max "$SLEEP_MAX" \
  --timeout "$TIMEOUT" \
  --retries "$RETRIES" \
  --storage sqlite \
  --sqlite-path "$SQLITE_PATH" \
  --checkpoint-path "$CHECKPOINT_PATH" \
  --log-file "$LOG_FILE"
)

if [[ "$FORCE_RESEED" == "1" ]]; then
  ARGS+=(--force-reseed)
fi

if [[ "$RETRY_FAILED" == "1" ]]; then
  ARGS+=(--retry-failed)
fi

if [[ -n "$EXPORT_JSON" ]]; then
  ARGS+=(--export-json "$EXPORT_JSON" --export-full-snapshot)
fi

if [[ -n "$EXPORT_AUTHOR_DIR" ]]; then
  ARGS+=(--export-author-dir "$EXPORT_AUTHOR_DIR" --export-full-snapshot)
fi

python main.py \
  "${ARGS[@]}" \
  "$@"
