#!/bin/bash
# Write SHA256SUMS, build the ZIP next to the project, and verify an extracted copy.
set -euo pipefail
cd "$(dirname "$0")/.."
name="$(basename "$PWD")"
find . -type f ! -path './bin/*' ! -path './.venv/*' ! -path '*/__pycache__/*' ! -name .DS_Store ! -name SHA256SUMS |
  LC_ALL=C sort | sed 's#^\./##' | tr '\n' '\0' | xargs -0 shasum -a 256 > SHA256SUMS
zip="../$name.zip"
rm -f "$zip"
{ cut -c67- SHA256SUMS; echo SHA256SUMS; } | sed "s#^#$name/#" | (cd .. && zip -q -X "$name.zip" -@)
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
unzip -q "$zip" -d "$tmp"
(cd "$tmp/$name" && shasum -a 256 -c --status SHA256SUMS)
echo "$(wc -l < SHA256SUMS | tr -d ' ') files verified in $(cd .. && pwd)/$name.zip"
