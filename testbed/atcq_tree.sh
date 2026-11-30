#!/bin/bash
# Usage (router): atcq_tree.sh <rate_mbit> [burst_bytes] [tbf_mbit=X] [module_param=value ...]
#   e.g. atcq_tree.sh 1000 16384 tbf_mbit=979 alpha=20 oob=1
# rate_mbit sets the module's fairness floors; TBF shapes at tbf_mbit (default rate_mbit).
# Installs TBF (aggregate shaping at <rate_mbit>) with the sch_atcq qdisc as its child on the
# router's linkB VLAN interface (the one holding ROUTER_B_IP). Removes any existing root qdisc
# and reloads the module with the given parameters, so it is safe to rerun.
# Module source: ~/tb/kmod (built here with make). Recovery: restore_htb.sh.
set -euo pipefail
cd "$(dirname "$0")"
. ./hosts.env
[ $# -ge 1 ] || { sed -n '2,3p' "$0" >&2; exit 1; }
RATE=$1; BURST=${2:-16384}; shift; [ $# -ge 1 ] && shift
TBF=$RATE; PARAMS=()
for p in "$@"; do case $p in tbf_mbit=*) TBF=${p#tbf_mbit=};; *) PARAMS+=("$p");; esac; done
IF=$(ip -o -4 addr show | awk -v ip="$ROUTER_B_IP" '{split($4, a, "/")} a[1] == ip {print $2}')
[ -n "$IF" ] || { echo "$ROUTER_B_IP not found on this host" >&2; exit 1; }
ip -d link show dev "$IF" | grep -q 'vlan protocol' || { echo "$IF is not a VLAN interface, refusing" >&2; exit 1; }
KO=~/tb/kmod/sch_atcq.ko
make -s -C ~/tb/kmod >/dev/null
sudo tc qdisc del dev "$IF" root 2>/dev/null || true
if lsmod | grep -q '^sch_atcq '; then sudo rmmod sch_atcq; fi
sudo insmod "$KO" rate_mbit="$RATE" "${PARAMS[@]}"
sudo tc qdisc add dev "$IF" root handle 1: tbf rate "${TBF}mbit" burst "$BURST" latency 100ms
sudo tc qdisc add dev "$IF" parent 1:1 handle 10: atcq
echo "$IF: tbf ${TBF}mbit burst $BURST + atcq (rate_mbit=$RATE ${PARAMS[*]})" >&2
