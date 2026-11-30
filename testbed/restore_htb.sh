#!/bin/bash
# Recovery (router): remove any root qdisc on the linkB VLAN interface, unload
# sch_atcq if loaded, and reinstall the T3 HTB tree (tc_tree.sh 1000 0.2 2).
# Safe to rerun. Usage: restore_htb.sh [rate_mbit alpha njobs]
set -uo pipefail
cd "$(dirname "$0")"
. ./hosts.env
IF=$(ip -o -4 addr show | awk -v ip="$ROUTER_B_IP" '{split($4, a, "/")} a[1] == ip {print $2}')
[ -n "$IF" ] || { echo "$ROUTER_B_IP not found on this host" >&2; exit 1; }
sudo tc qdisc del dev "$IF" root 2>/dev/null || true
if lsmod | grep -q '^sch_atcq '; then sudo rmmod sch_atcq || echo "rmmod sch_atcq failed" >&2; fi
bash ./tc_tree.sh "${1:-1000}" "${2:-0.2}" "${3:-2}"
echo "$IF: $(tc qdisc show dev "$IF" | head -1); sch_atcq loaded: $(lsmod | grep -c '^sch_atcq ')" >&2
