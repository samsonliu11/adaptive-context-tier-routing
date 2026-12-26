#!/bin/zsh
# Tests one semantic-router tree. Usage: test_router.sh TREE NAME OUT_DIR [suite|gateway|executors|all]
# TREE is a checkout of semantic-router with integration/patches applied. One test binary is built
# (about 280 MB, removed at the end) and its tests run in four parallel parts of three threads each.
set -eu
tree=${1:a} name=$2 out=${3:a} what=${4:-all}
[ -z "$(git -C $tree status --porcelain)" ] || echo "warning: $tree has uncommitted changes" >&2
mkdir -p $out; work=$(mktemp -d); trap 'rm -rf $work' EXIT
cd $tree/src/semantic-router; go test -c -vet=off -o $work/t ./pkg/extproc; cd pkg/extproc
keep() { grep -E '^ *--- (PASS|FAIL|SKIP)|^panic:|requests: |sessions in ' $work/$1-*.log | sed -E 's/^[^:]*\.log://; s/^ *[a-z_]+_test\.go:[0-9]+: //' ; }
if [[ $what = (suite|all) ]]; then
  tests=($($work/t -test.list . | grep '^Test'))
  for i in 1 2 3 4; do
    re=$(for ((k = i; k <= $#tests; k += 4)); do echo $tests[k]; done | paste -sd'|' -)
    GOMAXPROCS=3 $work/t -test.run "^($re)\$" -test.v -test.timeout 25m > $work/suite-$i.log 2>&1 &
  done; wait || true
  keep suite | grep -E '^(--- |panic)' | sort -k3 | gzip -n9 > $out/suite-$name.txt.gz
fi
if [[ $what = (gateway|all) ]]; then
  for part in extproc/v1/chat extproc/v1/responses extproc/v1/messages sessions; do
    GOMAXPROCS=3 $work/t -test.run "ThroughTheGateway/$part" -test.v -test.timeout 25m > $work/gateway-${part//\//_}.log 2>&1 &
  done; wait || true
  keep gateway > $out/gateway-$name.txt
fi
if [[ $what = (executors|all) ]]; then
  $work/t -test.run LeavesExecutorsTheirModels -test.v -test.timeout 25m > $work/executors-1.log 2>&1 || true
  keep executors > $out/executors-$name.txt
fi
