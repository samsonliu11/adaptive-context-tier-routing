#!/bin/sh
# Runs the follow-up on O-netloss. Usage: followup.sh OUT_DIR
set -eu
cd "$(dirname "$0")/.."
out=$1; mkdir -p "$out"
F=datasets/features
c="-client data/client.json -tuned data/tuned.json -by cluster -loss 0.17,0.5,1,2,5,10 -policies A-stateless,B-widest,I-utility,J-utility+risk,M-hybrid,O-netloss -workers 1"
r="-restore -risk data/risk.json -pools R-anthropic-tok30,R-openai-maxin,S-mono"
bin/actr run -trace $F/swechat.csv.gz -splits unused $c $r -out "$out/unused.csv" &
bin/actr run -trace $F/swechat.csv.gz -splits test $c $r -out "$out/test.csv" &
bin/actr run -trace $F/swechat.csv.gz -splits test-early,test-later $c $r -out "$out/early.csv" &
{ bin/actr run -trace $F/pi.csv.gz $c $r -out "$out/pi.csv"; bin/actr run -trace $F/agentlogs.csv.gz $c $r -out "$out/agentlogs.csv"; } &
wait
bin/actr run -first 4000 -seeds 42 -sessions 20 $c -risk data/risk_synth.json -workers 4 -out "$out/synthetic.csv"
