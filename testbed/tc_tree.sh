#!/bin/bash
# Usage: tc_tree.sh <rate_mbit> <alpha> <njobs>      e.g. tc_tree.sh 1000 0.2 2
# Installs the HTB tree on the router's linkB VLAN interface (the one holding
# ROUTER_B_IP). Removes any existing root qdisc first, so it is safe to rerun.
#
# Marking: DSCP = (job << 3) | band, job 1..7, band 0..7 (0 highest).
#          TOS byte = DSCP << 2. Filters match the 6 DSCP bits (mask 0xfc).
#
# Class ids (all hex, collision-free):
#   1:1    root class, rate = ceil = R
#   1:2    default class for unmarked traffic (DSCP job field 0), prio 7
#   1:j00  job j, rate = alpha*R/njobs, ceil = R            (1:100 .. 1:700)
#   1:j1b  leaf (job j, band b), tiny rate, ceil = R, prio b (1:110 .. 1:717)
# Leaf qdiscs are fq_codel with handle j1b: (default leaf: 2:).
# Job and band ids fit in one hex digit each, so ids never collide.
set -euo pipefail
[ $# -eq 3 ] || { echo "usage: $0 <rate_mbit> <alpha> <njobs>" >&2; exit 1; }
RATE=$1; ALPHA=$2; NJOBS=$3
[ "$NJOBS" -ge 1 ] && [ "$NJOBS" -le 7 ] || { echo "njobs must be 1..7" >&2; exit 1; }
cd "$(dirname "$0")"
. ./hosts.env

IF=$(ip -o -4 addr show | awk -v ip="$ROUTER_B_IP" '{split($4, a, "/")} a[1] == ip {print $2}')
[ -n "$IF" ] || { echo "$ROUTER_B_IP not found on this host" >&2; exit 1; }
ip -d link show dev "$IF" | grep -q 'vlan protocol' || { echo "$IF is not a VLAN interface, refusing" >&2; exit 1; }

R=${RATE}mbit
JOB=$(awk -v r="$RATE" -v a="$ALPHA" -v n="$NJOBS" 'BEGIN {printf "%dkbit", r * 1000 * a / n}')
TINY=100kbit
Q=1514

tc() { sudo tc "$@"; }
tc qdisc del dev "$IF" root 2>/dev/null || true

tc qdisc add dev "$IF" root handle 1: htb default 2
tc class add dev "$IF" parent 1: classid 1:1 htb rate "$R" ceil "$R" quantum $Q
tc class add dev "$IF" parent 1:1 classid 1:2 htb rate "$TINY" ceil "$R" prio 7 quantum $Q
tc qdisc add dev "$IF" parent 1:2 handle 2: fq_codel

for j in $(seq 1 "$NJOBS"); do
  tc class add dev "$IF" parent 1:1 classid 1:${j}00 htb rate "$JOB" ceil "$R" quantum $Q
  for b in $(seq 0 7); do
    id=${j}1${b}
    tc class add dev "$IF" parent 1:${j}00 classid 1:$id htb rate "$TINY" ceil "$R" prio "$b" quantum $Q
    tc qdisc add dev "$IF" parent 1:$id handle $id: fq_codel
    tos=$(printf '0x%02x' $(( ((j << 3) | b) << 2 )))
    tc filter add dev "$IF" parent 1: protocol ip prio 1 u32 match ip dsfield "$tos" 0xfc flowid 1:$id
  done
done

echo "$IF: htb root $R, $NJOBS jobs at $JOB guaranteed (alpha $ALPHA), 8 bands each, default 1:2" >&2
