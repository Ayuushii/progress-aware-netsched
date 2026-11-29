#!/bin/bash
# Usage: tb/run_tb.sh <exp> <scenario> "<policies>" "<seeds>" [octile|rank|fixed|octile_migrate|rank_migrate] [key=value...]
#   e.g. tb/run_tb.sh T2 E2_value "fair atc" "0 1" rank_migrate epoch_ms=2
# The last argument sets how ranked policies (srpt, edf, atc) map keys to bands: octile cut
# points (default), rank bands (band = rank, capped at 7), or octiles fixed at op start;
# *_migrate moves a promoted op to a fresh connection instead of re-marking it in place.
# key=value arguments override these scenario.conf keys: goodput_mbit (B used by workers and
# controller; default rate_mbit), rcv_clamp (receiver TCP_WINDOW_CLAMP bytes; default 0 = off),
# epoch_ms (controller and worker epoch; default 10).
# Runs on send0. For each (policy, seed): installs the HTB tree for the scenario's
# job count on the router, starts the controller and one worker per job (send0)
# against the receiver (recv0), then collects results into results/testbed/<exp>/:
#   events.csv, jobs.csv  rows from all workers (rows for the same scenario/policy/seed are replaced)
#   runs.csv              one row per run: settings, send0 TCP retransmits and segments sent, wall time
#   migrations.csv        one row per op that migrated: last ack time on its final and on its old connections
#   tc/<scenario>_<policy>_<seed>.txt   router `tc -s class show` after the run
# Scenario dir tb/conf/<scenario>/: scenario.conf (rate_mbit, alpha, k) and job1.conf .. jobN.conf.
set -euo pipefail
[ $# -ge 4 ] || { sed -n '2,9p' "$0" >&2; exit 1; }
EXP=$1; SCEN=$2; POLICIES=$3; SEEDS=$4; BANDS=${5:-octile}
OVERRIDES=("${@:6}")
case $BANDS in octile|rank|fixed|octile_migrate|rank_migrate) ;; *) echo "bad band mode $BANDS" >&2; exit 1;; esac
TB=$(cd "$(dirname "$0")" && pwd); ROOT=$(dirname "$TB")
. "$ROOT/testbed/hosts.env"
CONF=$TB/conf/$SCEN
OUT=$ROOT/results/testbed/$EXP
PORT=5300
[ -f "$CONF/scenario.conf" ] || { echo "no $CONF/scenario.conf" >&2; exit 1; }

get() {  # get <key> [default]: last value from scenario.conf, then the key=value arguments
  local v; v=$(printf '%s\n' "$(cat "$CONF/scenario.conf")" "${OVERRIDES[@]}" | sed -n "s/^$1=//p" | tail -n 1)
  echo "${v:-${2:-}}"
}
for o in "${OVERRIDES[@]}"; do
  case ${o%%=*} in goodput_mbit|rcv_clamp|epoch_ms) ;; *) echo "unknown override $o" >&2; exit 1;; esac
done
RATE=$(get rate_mbit); ALPHA=$(get alpha); K=$(get k)
GOODPUT=$(get goodput_mbit "$RATE"); CLAMP=$(get rcv_clamp 0); EPOCH_MS=$(get epoch_ms 10)
B=$(awk -v r="$GOODPUT" 'BEGIN {printf "%.0f", r * 1e6 / 8}')
mapfile -t JOBS < <(ls "$CONF"/job*.conf | sort -V)
NJOBS=${#JOBS[@]}

tcp_stat() { awk -v k="$1" '$1 == "Tcp:" { if (!c) { for (i = 1; i <= NF; i++) if ($i == k) c = i } else print $c }' /proc/net/snmp; }
merge() {  # merge <dest.csv> <src.csv...>: drop dest rows of this run, append the sources
  local dest=$1 tmp; shift; tmp=$(mktemp)
  if [ -f "$dest" ]; then
    awk -F, -v s="$SCEN" -v p="$pol" -v d="$seed" 'NR == 1 || !($1 == s && $2 == p && $3 == d)' "$dest" > "$tmp"
  else
    head -n 1 "$1" > "$tmp"
  fi
  for f; do tail -n +2 "$f" >> "$tmp"; done
  mv "$tmp" "$dest"
}

make -s -C "$TB"
ssh "$RECV0" 'mkdir -p ~/tb' && scp -q "$TB"/{Makefile,common.h,receiver.c} "$RECV0":~/tb/
ssh "$RECV0" 'make -s -C ~/tb bin/receiver'
ssh "$ROUTER" 'mkdir -p ~/testbed' && scp -q "$ROOT"/testbed/{hosts.env,tc_tree.sh} "$ROUTER":~/testbed/

RUN=$(mktemp -d)
cleanup() {
  pkill -x controller 2>/dev/null || true
  ssh "$RECV0" 'pkill -x receiver' || true
  rm -rf "$RUN"
}
trap cleanup EXIT
ssh "$RECV0" "pkill -x receiver; sleep 0.2; nohup ~/tb/bin/receiver $RECV0_IP $PORT $CLAMP >/dev/null 2>&1 < /dev/null &"
sleep 0.5

mkdir -p "$OUT/tc"
for pol in $POLICIES; do
  for seed in $SEEDS; do
    echo "== $SCEN $pol seed $seed" >&2
    ssh "$ROUTER" "bash ~/testbed/tc_tree.sh $RATE $ALPHA $NJOBS"
    rm -f "$RUN"/*
    "$TB/bin/controller" "$NJOBS" "$B" "$([[ $BANDS == rank* ]] && echo rank || echo octile)" "$EPOCH_MS" & cpid=$!
    retr0=$(tcp_stat RetransSegs); segs0=$(tcp_stat OutSegs); t0=$(date +%s.%N)
    pids=()
    for i in "${!JOBS[@]}"; do
      j=$((i + 1))
      python3 "$TB/comp_times.py" "${JOBS[$i]}" "$seed" "$i" "$RUN/comp$j.txt"
      { cat "${JOBS[$i]}"; echo
        printf '%s\n' "job=$j" "seed=$seed" "B=$B" "k=$K" "dst=$RECV0_IP" "port=$PORT" \
          "scenario=$SCEN" "comp_file=$RUN/comp$j.txt" "out=$RUN" "bands=$BANDS" "epoch_ms=$EPOCH_MS"; } > "$RUN/job$j.conf"
      "$TB/bin/worker" --policy="$pol" "$RUN/job$j.conf" & pids+=($!)
    done
    for p in "${pids[@]}"; do wait "$p"; done
    t1=$(date +%s.%N); retr1=$(tcp_stat RetransSegs); segs1=$(tcp_stat OutSegs)
    kill "$cpid"; wait "$cpid"
    ssh "$ROUTER" "IF=\$(ip -o -4 addr show | awk -v ip=$ROUTER_B_IP '{split(\$4, a, \"/\")} a[1] == ip {print \$2}'); tc -s class show dev \$IF" \
      > "$OUT/tc/${SCEN}_${pol}_${seed}.txt"
    merge "$OUT/events.csv" "$RUN"/events_*.csv
    merge "$OUT/jobs.csv" "$RUN"/jobs_*.csv
    merge "$OUT/migrations.csv" "$RUN"/migrations_*.csv
    printf 'scenario,policy,seed,bands,goodput_mbit,rcv_clamp,epoch_ms,retrans_segs,out_segs,wall_s\n%s,%s,%s,%s,%s,%s,%s,%d,%d,%.3f\n' \
      "$SCEN" "$pol" "$seed" "$BANDS" "$GOODPUT" "$CLAMP" "$EPOCH_MS" \
      $((retr1 - retr0)) $((segs1 - segs0)) "$(awk -v a="$t0" -v b="$t1" 'BEGIN {print b - a}')" > "$RUN/run.csv"
    merge "$OUT/runs.csv" "$RUN/run.csv"
  done
done
