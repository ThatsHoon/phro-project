#!/usr/bin/env bash
# run.sh <skill> <runs> <max_cost_per_arm> [allow-tools...]
# Builds every arm of bench/<skill> and runs it with claude plugin eval. Needs PHRO_BENCH_OUT (where arms and runs go)
# and PHRO_BENCH_VENDOR (the outside repositories, cloned). CASE=<glob> runs only the matching cases.
set -u
here=$(cd "$(dirname "$0")" && pwd)
O=${PHRO_BENCH_OUT:?set PHRO_BENCH_OUT}
: "${PHRO_BENCH_VENDOR:?set PHRO_BENCH_VENDOR}"
skill=$1; runs=$2; cap=$3; shift 3
allow=()
[ $# -gt 0 ] && allow=(--allow-tools "$@")
out=$O/runs/$skill-$(date -u +%Y%m%dT%H%M%S)
mkdir -p "$out"
python -I -X utf8 "$here/build.py" build "$skill" "$O/arms" > "$out/build.log"
for arm in $(ls "$O/arms/$skill"); do
  claude plugin eval "$O/arms/$skill/$arm" --ablation none --runs "$runs" --no-publish --trust-plugin --scaffold \
    --model opus --judge-model sonnet --max-cost-usd "$cap" -j 4 ${CASE:+--case "$CASE"} "${allow[@]}" \
    --json "$out/$arm.json" --report "$out/$arm.html" > "$out/$arm.log" 2>&1
  echo "DONE $arm $(tail -1 "$out/$arm.log")"
done
python -I -X utf8 "$here/build.py" score "$skill" "$out" "$out/score.json" > "$out/score.tsv"
echo "OUT $out"
