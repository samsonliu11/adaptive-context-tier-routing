#!/bin/bash
# Rebuild everything from data/ into results/ and figures/, then compare with
# the results that were there before. Needs Go and the packages in requirements.txt.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHON="${PYTHON:-python3}"
old="$(mktemp -d)"; trap 'rm -rf "$old"' EXIT
cp -R results "$old/"
mkdir -p bin
(cd sim && go vet . && go build -o ../bin/actr . && go test .)
"$PYTHON" scripts/experiments.py
scripts/extra.sh
"$PYTHON" scripts/analyze.py
scripts/posthoc.sh
"$PYTHON" -W ignore scripts/figures.py
"$PYTHON" scripts/compare.py "$old/results" results
