#!/bin/bash
# Usage: tb/run_tb.sh <exp> <scenario> "<policies>" "<seeds>" [octile|rank|fixed|octile_migrate|rank_migrate] [key=value...]
#   e.g. tb/run_tb.sh T2 E2_value "fair atc" "0 1" rank_migrate epoch_ms=2
# The last argument sets how ranked policies (srpt, edf, atc) map keys to bands: octile cut
# points (default), rank bands (band = rank, capped at 7), or octiles fixed at op start;
# *_migrate moves a promoted op to a fresh connection instead of re-marking it in place.
# key=value arguments override these scenario.conf keys: goodput_mbit (B used by workers and
# controller; default rate_mbit), rcv_clamp (receiver TCP_WINDOW_CLAMP bytes; default 0 = off),
# epoch_ms (controller and worker epoch; default 10), trace (1 = workers write 1 ms op traces and events,
# 2 = events only; default 0),
# qdisc (htb = tc_tree.sh, default; atcq = TBF + sch_atcq via atcq_tree.sh, Phase Q),
# oob (atcq only: 1 = out-of-band band updates through the router agent; default 0 = in-band),
# tbf_mbit (atcq only: TBF shaping rate; default rate_mbit; floors still use rate_mbit).
# Runs on send0. For each (policy, seed): installs the HTB tree for the scenario's
# job count on the router, starts the controller and one worker per job (send0)
# against the receiver (recv0), then collects results into results/testbed/<exp>/:
#   events.csv, jobs.csv  rows from all workers (rows for the same scenario/policy/seed are replaced)
#   runs.csv              one row per run: settings, send0 TCP retransmits and segments sent, wall time
#   migrations.csv        one row per op that migrated: last ack time on its final and on its old connections
#   trace.csv, trace_events.csv   with trace=1: per-op 1 ms samples and band-change events
#   tc/<scenario>_<policy>_<seed>.txt   router `tc -s class show` (htb) or `tc -s qdisc show` (atcq) after the run
#   atcq/<scenario>_<policy>_<seed>_{stats.txt,updates.csv,agent.csv}   atcq: /proc/atcq_stats, controller
#                         update datagrams (send/ack, send0 clock), agent log (router clock)
# Scenario dir tb/conf/<scenario>/: scenario.conf (rate_mbit, alpha, k) and job1.conf .. jobN.conf.
set -euo pipefail
ssh() {  # retry when the connection itself fails (exit 255: e.g. sshd dropping new handshakes); other exit codes pass through
  local a rc=0
  for a in 1 2 3 4 5; do command ssh "$@" && return 0 || rc=$?; [ "$rc" -eq 255 ] || return "$rc"; echo "ssh retry $a: connection failed" >&2; sleep 3; done
  return "$rc"
}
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
  case ${o%%=*} in goodput_mbit|rcv_clamp|epoch_ms|trace|qdisc|oob|tbf_mbit) ;; *) echo "unknown override $o" >&2; exit 1;; esac
done
RATE=$(get rate_mbit); ALPHA=$(get alpha); K=$(get k)
GOODPUT=$(get goodput_mbit "$RATE"); CLAMP=$(get rcv_clamp 0); EPOCH_MS=$(get epoch_ms 10); TRACE=$(get trace 0)
QDISC=$(get qdisc htb); OOB=$(get oob 0); TBF=$(get tbf_mbit "$RATE")
case $QDISC in htb|atcq) ;; *) echo "qdisc must be htb or atcq" >&2; exit 1;; esac
[ "$OOB" = 0 ] || [ "$QDISC" = atcq ] || { echo "oob=1 needs qdisc=atcq" >&2; exit 1; }
ROUTER_CTL=$(getent ahostsv4 "$ROUTER" | awk 'NR == 1 {print $1}'); SEND0_CTL=$(getent ahostsv4 "$SEND0" | awk 'NR == 1 {print $1}')
AGENT_PORT=5400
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
ssh "$ROUTER" 'mkdir -p ~/testbed ~/tb/kmod' && scp -q "$ROOT"/testbed/{hosts.env,tc_tree.sh,atcq_tree.sh,restore_htb.sh} "$ROUTER":~/testbed/
if [ "$QDISC" = atcq ]; then
  scp -q "$TB"/kmod/{sch_atcq.c,Makefile} "$ROUTER":~/tb/kmod/ && scp -q "$TB"/{Makefile,common.h,agent.c} "$ROUTER":~/tb/
  ssh "$ROUTER" 'make -s -C ~/tb/kmod >/dev/null && make -s -C ~/tb bin/agent'
fi

RUN=$(mktemp -d)
cleanup() {
  pkill -x controller 2>/dev/null || true
  ssh "$RECV0" 'pkill -x receiver' || true
  [ "$OOB" = 1 ] && ssh "$ROUTER" 'sudo pkill -x agent' || true
  rm -rf "$RUN"
}
trap cleanup EXIT
ssh "$RECV0" "pkill -x receiver; sleep 0.2; nohup ~/tb/bin/receiver $RECV0_IP $PORT $CLAMP >/dev/null 2>&1 < /dev/null &"
sleep 0.5

mkdir -p "$OUT/tc"
[ "$QDISC" = atcq ] && mkdir -p "$OUT/atcq"
for pol in $POLICIES; do
  for seed in $SEEDS; do
    echo "== $SCEN $pol seed $seed" >&2
    rm -f "$RUN"/*
    CTL_ARGS=(njobs="$NJOBS" B="$B" bands="$([[ $BANDS == rank* ]] && echo rank || echo octile)" epoch_ms="$EPOCH_MS")
    if [ "$QDISC" = htb ]; then
      ssh "$ROUTER" "bash ~/testbed/tc_tree.sh $RATE $ALPHA $NJOBS"
    else
      ssh "$ROUTER" "sudo pkill -x agent; bash ~/testbed/atcq_tree.sh $RATE 16384 tbf_mbit=$TBF alpha=$(awk -v a="$ALPHA" 'BEGIN {printf "%d", a * 100 + 0.5}') oob=$OOB"
      if [ "$OOB" = 1 ]; then
        ssh "$ROUTER" "sudo nohup ~/tb/bin/agent $ROUTER_CTL $AGENT_PORT $SEND0_CTL /tmp/atcq_agent.csv >/dev/null 2>&1 < /dev/null &"
        sleep 0.3
        CTL_ARGS+=(policy="$pol" agent="$ROUTER_CTL:$AGENT_PORT" src="$SEND0_IP" dst="$RECV0_IP" dport="$PORT" log="$RUN/updates.csv" ulog="$RUN/update_log.csv")
      fi
    fi
    "$TB/bin/controller" "${CTL_ARGS[@]}" & cpid=$!
    retr0=$(tcp_stat RetransSegs); segs0=$(tcp_stat OutSegs); t0=$(date +%s.%N)
    pids=()
    for i in "${!JOBS[@]}"; do
      j=$((i + 1))
      python3 "$TB/comp_times.py" "${JOBS[$i]}" "$seed" "$i" "$RUN/comp$j.txt"
      { cat "${JOBS[$i]}"; echo
        printf '%s\n' "job=$j" "seed=$seed" "B=$B" "k=$K" "dst=$RECV0_IP" "port=$PORT" \
          "scenario=$SCEN" "comp_file=$RUN/comp$j.txt" "out=$RUN" "bands=$BANDS" "epoch_ms=$EPOCH_MS" "trace=$TRACE"; } > "$RUN/job$j.conf"
      "$TB/bin/worker" --policy="$pol" "$RUN/job$j.conf" & pids+=($!)
    done
    for p in "${pids[@]}"; do wait "$p"; done
    t1=$(date +%s.%N); retr1=$(tcp_stat RetransSegs); segs1=$(tcp_stat OutSegs)
    kill "$cpid"; wait "$cpid"
    ssh "$ROUTER" "IF=\$(ip -o -4 addr show | awk -v ip=$ROUTER_B_IP '{split(\$4, a, \"/\")} a[1] == ip {print \$2}'); tc -s $([ "$QDISC" = htb ] && echo class || echo qdisc) show dev \$IF" \
      > "$OUT/tc/${SCEN}_${pol}_${seed}.txt"
    if [ "$QDISC" = atcq ]; then
      R=$OUT/atcq/${SCEN}_${pol}_${seed}
      ssh "$ROUTER" 'cat /proc/atcq_stats' > "${R}_stats.txt"
      if [ "$OOB" = 1 ]; then
        ssh "$ROUTER" 'sudo pkill -x agent; sleep 0.2; cat /tmp/atcq_agent.csv' > "${R}_agent.csv"
        cp "$RUN/updates.csv" "${R}_updates.csv"; cp "$RUN/update_log.csv" "${R}_update_log.csv"
      fi
    fi
    merge "$OUT/events.csv" "$RUN"/events_*.csv
    merge "$OUT/jobs.csv" "$RUN"/jobs_*.csv
    merge "$OUT/migrations.csv" "$RUN"/migrations_*.csv
    [ "$TRACE" = 1 ] && merge "$OUT/trace.csv" "$RUN"/trace_[0-9]*.csv
    [ "$TRACE" != 0 ] && merge "$OUT/trace_events.csv" "$RUN"/trace_events_*.csv
    printf 'scenario,policy,seed,bands,goodput_mbit,rcv_clamp,epoch_ms,qdisc,oob,tbf_mbit,retrans_segs,out_segs,wall_s\n%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%d,%d,%.3f\n' \
      "$SCEN" "$pol" "$seed" "$BANDS" "$GOODPUT" "$CLAMP" "$EPOCH_MS" "$QDISC" "$OOB" "$([ "$QDISC" = atcq ] && echo "$TBF" || echo -)" \
      $((retr1 - retr0)) $((segs1 - segs0)) "$(awk -v a="$t0" -v b="$t1" 'BEGIN {print b - a}')" > "$RUN/run.csv"
    merge "$OUT/runs.csv" "$RUN/run.csv"
  done
done
