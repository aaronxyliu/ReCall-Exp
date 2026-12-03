#!/bin/sh
set -eu
cd "$(dirname "$0")"
test -f preflight.json
test -f vendor/babel-parser/lib/index.js
# This run uses the non-root Docker container as its sandbox.
exec codex --ask-for-approval never \
  -c 'web_search="live"' \
  -c 'model_reasoning_effort="medium"' \
  exec --skip-git-repo-check --sandbox danger-full-access --json - \
  < STANDALONE-PROMPT.md > codex-events.jsonl
