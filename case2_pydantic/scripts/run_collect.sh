#!/bin/bash
# Collect each case and build its LLM inputs. Resumable: re-running continues from the raw cache.
# The token is passed only through the environment. No LLM step here.
R="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
export GITHUB_TOKEN="${GITHUB_TOKEN:-$(tr -d '[:space:]' < "$HOME/.github_token")}"
export PYTHONDONTWRITEBYTECODE=1
status=0
for c in case2_pydantic; do
  log="$R/$c/collect.log"
  echo "=== $c start $(date -u +%FT%TZ)" >> "$log"
  if python3 -W ignore "$R/$c/scripts/collect.py" >> "$log" 2>&1 \
     && python3 -W ignore "$R/$c/scripts/prepare_llm_inputs.py" >> "$log" 2>&1; then
    echo "$c ok"
  else
    echo "$c FAILED (see $log)"
    status=1
  fi
done
exit $status
