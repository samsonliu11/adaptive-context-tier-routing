#!/bin/sh
# Hashes of what decides a held-out result. Usage: freeze.sh > evidence/freeze-X.sha256
cd "$(dirname "$0")/.."
find src algorithms simulator experiments scripts data datasets/features datasets/manifest.json go.mod -type f ! -name '*.pyc' | LC_ALL=C sort | xargs shasum -a 256
