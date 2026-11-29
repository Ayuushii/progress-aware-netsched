#!/bin/bash
# Phase T1 validation (run on send0): v1, v2, v3 with iperf3 through the HTB tree.
# Writes raw iperf3 JSON and router `tc -s class show` into results/testbed/T1/.
# Usage: t1_validate.sh [v1|v2|v3 ...]   (default: all three)
set -euo pipefail
cd "$(dirname "$0")"
. ./hosts.env
OUT=../results/testbed/T1
DUR=20; OMIT=2
mkdir -p "$OUT"
scp -q hosts.env tc_tree.sh "$ROUTER":~/testbed/

ssh "$RECV0" "pkill -x iperf3 || true; sleep 0.3; iperf3 -s -B $RECV0_IP -p 5201 -D; iperf3 -s -B $RECV0_IP -p 5202 -D"
sleep 1

tree() { ssh "$ROUTER" "bash ~/testbed/tc_tree.sh $*" 2>>"$OUT/log.txt"; }
snap() { ssh "$ROUTER" "IF=\$(ip -o -4 addr show | awk -v ip=$ROUTER_B_IP '{split(\$4, a, \"/\")} a[1] == ip {print \$2}'); tc -s class show dev \$IF" > "$OUT/$1"; }
flow() { iperf3 -c "$RECV0_IP" -B "$SEND0_IP" -t $DUR -O $OMIT -J "$@"; }

v1() {
  tree 1000 0.2 2; snap v1_tc_before.txt
  flow -p 5201 -P 1 > "$OUT/v1_unmarked.json"
  snap v1_tc_after.txt
}
v2() {
  tree 1000 0.5 2; snap v2_tc_before.txt
  flow -p 5201 -P 8 -S 60 > "$OUT/v2_job1.json" &   # job 1 band 7, 8 flows
  flow -p 5202 -P 1 -S 92 > "$OUT/v2_job2.json" &   # job 2 band 7, 1 flow
  wait
  snap v2_tc_after.txt
}
v3() {
  tree 1000 0.2 2; snap v3_tc_before.txt
  flow -p 5201 -P 1 -S 32 > "$OUT/v3_job1.json" &   # job 1 band 0
  flow -p 5202 -P 1 -S 92 > "$OUT/v3_job2.json" &   # job 2 band 7
  wait
  snap v3_tc_after.txt
}

for t in ${*:-v1 v2 v3}; do echo "== $t $(date -Is)" >> "$OUT/log.txt"; $t; done
