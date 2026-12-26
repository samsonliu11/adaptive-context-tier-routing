#!/bin/sh
# Runs every evaluation. Usage: evaluate.sh SPLIT "OTHER SPLITS" FIRST_SEED SEEDS OUT_DIR
# The frozen held-out run: evaluate.sh test "test-early,test-later" 3000 42 build/heldout
# At most four worker threads run at a time.
set -eu
cd "$(dirname "$0")/.."
split=$1 early=$2 first=$3 seeds=$4 out=$5
mkdir -p "$out"
F=datasets/features
swe="-trace $F/swechat.csv.gz -client data/client.json -tuned data/tuned.json -by cluster"
primary=R-anthropic-tok30,R-openai-maxin,S-mono
grid=0,0.01,0.05,0.1,0.17,0.25,0.5,1,2,5,10,25,50,100
# Loop starts, for scoring the forecasts.
starts() { name=$1; shift; [ -s "$out/$name.csv" ] || { bin/actr starts "$@" -restore -out "$out/$name.csv.part" && mv "$out/$name.csv.part" "$out/$name.csv"; }; }
run() { name=$1; shift; bin/actr run "$@" -out "$out/$name.csv.part" && mv "$out/$name.csv.part" "$out/$name.csv"; }
have() { [ -s "$out/$1.csv" ]; }

all=$primary,R-anthropic-now,R-anthropic,R-openai,R-mixed,S-steep,S-widecheap,S-flat,S-narrowcache,S-two
have main || run main $swe -splits "$split" -restore -risk data/risk.json -pools $all -loss $grid -workers 4

{ have early || run early $swe -splits "$early" -restore -risk data/risk.json -pools $primary,R-anthropic-now -loss 0.17,0.5,2,10 -workers 2; } &
{ for s in pi agentlogs; do
    have $s || [ "$split" != test ] || run $s -trace $F/$s.csv.gz -client data/client.json -tuned data/tuned.json -by cluster -restore -risk data/risk.json -pools $primary,R-anthropic-now -loss 0.17,0.5,2,10 -workers 2
  done; } &
wait

{ sizes="-first $first -seeds $seeds -tuned data/tuned.json -client data/client.json -by cluster -loss 0.17,0.5,2,10 -workers 2"
  have synthetic || run synthetic $sizes -sessions 100 -risk data/risk_synth.json; } &
{ have synthetic-transfer || run synthetic-transfer -first "$first" -seeds "$seeds" -tuned data/tuned.json -client data/client.json -by cluster -loss 0.17,0.5,2,10 -workers 2 -sessions 20 -risk data/risk.json; } &
wait

{ have oracle || run oracle -trace $F/swechat.csv.gz -splits "$split" -restore -keep -tuned data/tuned.json -risk data/risk.json -pools $primary -loss 0.17,0.5,2,10 -oracle 400000 -by session -workers 2; } &
{ have oracle-synthetic || run oracle-synthetic -first "$first" -seeds 10 -sessions 10 -keep -tuned data/tuned.json -risk data/risk_synth.json -loss 0.17,0.5,2,10 -oracle 400000 -by session -workers 2; } &
wait

s="$swe -splits $split -pools $primary -loss 0.17,0.5,2,10 -workers 2"
few="-policies A-stateless,B-widest,H-quantile,I-utility,J-utility+risk,K-confident,M-hybrid"
{ have ablation || run ablation -trace $F/swechat.csv.gz -splits "$split" -restore -client data/client.json -by cluster -pools $primary -loss 0.17,0.5,2,10 -workers 2 -variants data/ablation.json -risk data/risk.json
  for r in curve nosession; do have ablation-$r || run ablation-$r $s -restore -policies A-stateless,M-hybrid -risk data/risk_$r.json; done; } &
{ for r in 0 8000 64000 128000; do have reserve-$r || run reserve-$r $s $few -restore -risk data/risk.json -reserve $r; done
  have unlocked || run unlocked $s $few -restore -risk data/risk.json -lock=false
  have recorded || run recorded $s $few -risk data/risk.json
  have exact || run exact $s $few -restore -risk data/risk.json -exact
  have keep || run keep $s $few -restore -risk data/risk.json -keep
  have client-v01 || run client-v01 -trace $F/swechat.csv.gz -splits "$split" -tuned data/tuned.json -by cluster -pools $primary -loss 0.17,0.5,2,10 -workers 2 $few -restore -risk data/risk.json; } &
wait

starts starts-swechat -trace $F/swechat.csv.gz -splits "$split,$early"
[ "$split" != test ] || { starts starts-pi -trace $F/pi.csv.gz; starts starts-agentlogs -trace $F/agentlogs.csv.gz; }
