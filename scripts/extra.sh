#!/bin/bash
# Calibration, adversary and timelines.
set -euo pipefail
cd "$(dirname "$0")/.."
tuned="-tuned data/tuned.json"
bin/actr calibrate -set trace -split eval -weight 32 -prior data/prior_trace.json > results/raw/calibration_trace.csv &
bin/actr calibrate -set synth -scenario 05 -seeds 30 -split eval -weight 32 -prior data/prior_synth.json > results/raw/calibration_synth.csv &
bin/actr adversary $tuned -prior data/prior_synth.json -tries 600 > results/adversary.csv &
bin/actr timeline $tuned -set synth -scenario 02 -seeds 30 -split eval -prior data/prior_synth.json -session 02-decreasing/2000/0 > results/raw/timeline_decreasing.csv &
bin/actr timeline $tuned -set synth -scenario 07 -seeds 30 -split eval -prior data/prior_synth.json -session 07-compaction/2000/0 > results/raw/timeline_compaction.csv &
wait
