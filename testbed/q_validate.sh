#!/bin/bash
# Phase Q validation (run on send0) with iperf3 through TBF + sch_atcq on the router.
# Writes raw iperf3 JSON and /proc/atcq_stats into results/testbed/Q/validate/.
# Usage: q_validate.sh [v1|v2|v3|solo|oob|toggle ...]   (default: v1 v2 v3 solo)
#   v1    one unmarked flow: same capacity as HTB
#   v2    alpha 0.5, job 1 (8 flows) and job 2 (1 flow), both band 7: round-robin per job, not per flow
#   v3    alpha 0.2, job 1 band 0, job 2 band 7: job 2 near its floor, job 1 the rest
#   solo  one marked job alone (band 3) gets the full link
#   oob   oob=1: job 1 band 0, job 2 band 7; at 6 s one /proc/atcq_ctl write promotes job 2's flow to band 0
#         (its packets keep band-7 marks, which oob mode ignores)
#   toggle  HTB vs atcq in-band: tos_probe flips one connection between job 1 band 7 and band 0 every 20 ms
#         against a job 2 band 3 flow; TCP counters (nstat) and a send0 capture of the probe
set -euo pipefail
cd "$(dirname "$0")"
. ./hosts.env
OUT=../results/testbed/Q/validate
DUR=20; OMIT=2
mkdir -p "$OUT"
ssh "$ROUTER" 'mkdir -p ~/tb/kmod ~/testbed'
scp -q ../tb/kmod/{sch_atcq.c,Makefile} "$ROUTER":~/tb/kmod/
scp -q hosts.env tc_tree.sh atcq_tree.sh restore_htb.sh "$ROUTER":~/testbed/
ssh "$RECV0" "pkill -x iperf3 || true; sleep 0.3; iperf3 -s -B $RECV0_IP -p 5201 -D; iperf3 -s -B $RECV0_IP -p 5202 -D"
sleep 1

tree() { ssh "$ROUTER" "bash ~/testbed/atcq_tree.sh 1000 16384 $*" 2>>"$OUT/log.txt"; }
stats() { ssh "$ROUTER" 'cat /proc/atcq_stats' > "$OUT/$1"; }
flow() { iperf3 -c "$RECV0_IP" -B "$SEND0_IP" -t "${T:-$DUR}" -O $OMIT -i 0.5 -J "$@"; }

v1() { tree alpha=20; flow -p 5201 -P 1 > "$OUT/v1_unmarked.json"; stats v1_stats.txt; }
v2() {
  tree alpha=50
  flow -p 5201 -P 8 -S 60 > "$OUT/v2_job1.json" &   # job 1 band 7, 8 flows
  flow -p 5202 -P 1 -S 92 > "$OUT/v2_job2.json" &   # job 2 band 7, 1 flow
  wait; stats v2_stats.txt
}
v3() {
  tree alpha=20
  flow -p 5201 -P 1 -S 32 > "$OUT/v3_job1.json" &   # job 1 band 0
  flow -p 5202 -P 1 -S 92 > "$OUT/v3_job2.json" &   # job 2 band 7
  wait; stats v3_stats.txt
}
solo() { tree alpha=20; flow -p 5201 -P 1 -S 44 > "$OUT/solo_job1.json"; stats solo_stats.txt; }   # job 1 band 3
oob() {
  tree alpha=20 oob=1
  T=12 flow -p 5201 -P 1 -S 32 > "$OUT/oob_job1.json" &   # job 1 band 0
  T=12 flow -p 5202 -P 1 -S 92 > "$OUT/oob_job2.json" &   # job 2 band 7
  sleep 6
  ssh "$ROUTER" 'cat /proc/atcq_stats > /tmp/oob_before.txt; sp=$(awk '"'"'$1 == "flow" && $5 == 5202 && $6 == 2 {print $4; exit}'"'"' /tmp/oob_before.txt)
    echo "write: promote 10.10.1.10:$sp -> band 0 at $(cat /proc/uptime)"; echo "10.10.1.10 10.10.2.10 $sp 5202 0 1" | sudo tee /proc/atcq_ctl >/dev/null
    cat /tmp/oob_before.txt' > "$OUT/oob_before.txt"
  wait; stats oob_stats.txt
}
toggle() {
  local S=/tmp/q_toggle.pcap
  ssh "$RECV0" "pkill -xf '/users/$CL_USER/tb/bin/receiver $RECV0_IP 5301'; nohup /users/$CL_USER/tb/bin/receiver $RECV0_IP 5301 >/dev/null 2>&1 </dev/null &"
  for q in htb atcq; do
    if [ $q = htb ]; then ssh "$ROUTER" 'bash ~/testbed/tc_tree.sh 1000 0.2 2' 2>>"$OUT/log.txt"; else tree alpha=20 oob=0; fi
    T=14 flow -p 5202 -P 1 -S 76 > "$OUT/toggle_${q}_competitor.json" &   # job 2 band 3
    sleep 2
    nstat -n
    rm -f $S; sudo tcpdump -Z "$USER" -i "$(ip -o -4 addr | awk -v a="$SEND0_IP" '{split($4, x, "/")} x[1] == a {print $2}')" -nn -s 96 -w $S "tcp and dst host $RECV0_IP and dst port 5301" 2>/dev/null &
    local td=$!; sleep 1
    ../tb/bin/tos_probe "$RECV0_IP" 5301 60 32 20 300000000 > "$OUT/toggle_${q}_probe_log.txt"
    sleep 0.5; sudo pkill -f "tcpdump .*-w $S" || true; wait $td 2>/dev/null || true
    nstat -z TcpRetransSegs TcpExtTCPDSACKRecv TcpExtTCPSACKReorder TcpExtTCPTSReorder > "$OUT/toggle_${q}_nstat.txt"
    tcpdump -r $S -nn -tt -v -S 2>/dev/null | gzip > "$OUT/toggle_${q}_capture.txt.gz"
    wait
    [ $q = atcq ] && stats toggle_atcq_stats.txt
  done
  ssh "$RECV0" "pkill -xf '/users/$CL_USER/tb/bin/receiver $RECV0_IP 5301'" || true
}

for t in ${*:-v1 v2 v3 solo}; do echo "== $t $(date -Is)" >> "$OUT/log.txt"; $t; done
