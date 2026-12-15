#!/usr/bin/env bash
# Only fixed scenario labels are retained as diagnostics.
set -euo pipefail
result="${RUNNER_TEMP:-/tmp}/sample-results.txt"
trap 'rc=$?; echo "exit=$rc" >> "$result"; exit "$rc"' EXIT
: > "$result"
cd App
npm ci --ignore-scripts --engine-strict --no-audit --no-fund
node --check < bin/www
echo "PASS locked install and entry point" >> "$result"
npm test | grep -Fx -e 'PASS sign-in redirect' -e 'PASS callback and authenticated session' \
    -e 'PASS delegated Graph profile (HTTP mock)' -e 'PASS logout invalidates session' >> "$result"
test "$(sort -u "$result" | wc -l)" -eq 5
