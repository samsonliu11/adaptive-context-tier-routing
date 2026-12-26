#!/bin/sh
# Checks the repository without rerunning the evaluation: about two minutes.
# Usage: verify.sh. PYTHON may name an interpreter with requirements.txt installed.
set -eu
cd "$(dirname "$0")/.."
python=${PYTHON:-python3}
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
test -z "$(gofmt -l src algorithms simulator experiments tests)"
go vet ./...
go test ./...
# The files that decided the held-out results, as they were frozen (needs the git history).
frozen() {
  mkdir "$tmp/$1" && git archive "$1" | tar -x -C "$tmp/$1"
  (cd "$tmp/$1" && shasum -a 256 -c --status "evidence/$2.sha256") && echo "$2: every hash matches at $1"
}
if git rev-parse -q --verify v0.4.0 >/dev/null 2>&1; then
  frozen d93b9bb freeze-0.4
  frozen v0.4.0 freeze-followup
fi
# Every number, table and language edition follows from the results.
cp report/numbers.json "$tmp/numbers.json"; for l in en zh-CN zh-TW; do cp "report/report.$l.md" "$tmp/"; done; cp README.md "$tmp/"
"$python" scripts/router_tables.py >/dev/null
"$python" scripts/cite_numbers.py
"$python" scripts/report.py --no-pdf
cmp report/numbers.json "$tmp/numbers.json"
for l in en zh-CN zh-TW; do cmp "report/report.$l.md" "$tmp/report.$l.md"; done
cmp README.md "$tmp/README.md"
"$python" scripts/audit.py
"$python" scripts/audit_tables.py
[ ! -f SHA256SUMS ] || shasum -a 256 -c --status SHA256SUMS
echo "all checks passed"
