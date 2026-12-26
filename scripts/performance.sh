#!/bin/sh
# Time, throughput, memory and adversarial demand. Run it when the machine is quiet; only the adversary is deterministic.
# Usage: performance.sh [adversary|timing]
set -eu
cd "$(dirname "$0")/.."
c="-risk data/risk.json -tuned data/tuned.json -client data/client.json"
some=A-stateless,B-widest,H-quantile,I-utility,J-utility+risk,O-netloss,K-confident,L-selective,M-hybrid
mkdir -p results/performance
if [ "${1:-timing}" = timing ]; then
  uptime > results/performance/machine.txt
  bin/actr overhead $c -policies $some -n 50000 > results/performance/overhead.csv
  bin/actr throughput $c -policies I-utility,J-utility+risk,O-netloss,M-hybrid -n 400000 > results/performance/throughput.csv
  uptime >> results/performance/machine.txt
else
  bin/actr adversary $c > results/robustness/adversary.csv # USD 0.50 per refusal
fi
