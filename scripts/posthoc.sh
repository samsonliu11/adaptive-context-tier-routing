#!/bin/bash
# Exploratory, added after the held-out results were known. Tables: scripts/posthoc.py.
set -euo pipefail
cd "$(dirname "$0")/.."
# Does W need the session's own loops, or does the development prior alone do?
bin/actr run -set synth -split eval -seeds 30 -prior data/prior_synth.json -tuned data/tuned.json -by cluster \
  -variants data/posthoc_state.json -out results/raw/posthoc_state_synth.csv
bin/actr run -set trace -split eval -budget 10 -prior data/prior_trace.json -tuned data/tuned.json -by cluster \
  -pools S-mono,R-anthropic,R-openai -variants data/posthoc_state.json -out results/raw/posthoc_state_trace.csv
# Two corrections of the real pools: GPT-5.4 mini's input limit and Sonnet's tokenizer.
bin/actr run -set trace -split eval -budget 10 -prior data/prior_trace.json -tuned data/tuned.json -by cluster \
  -pools R-openai-maxin,R-anthropic-tok30 -out results/raw/posthoc_pools_trace.csv
gzip -nf results/raw/posthoc_*.csv
"${PYTHON:-python3}" scripts/posthoc.py
