#!/bin/bash
# Host setup for send0 and recv0. Safe to rerun.
# Finds the experiment interface by IP, sets MTU 1500, routes the other
# experiment subnet via the router, turns off slow start after idle on send0,
# installs iperf3, build tools and the
# simulator's numpy/pandas (used to generate compute times).
set -euo pipefail
cd "$(dirname "$0")"
. ./hosts.env

iface_of() { ip -o -4 addr show | awk -v ip="$1" '{split($4, a, "/")} a[1] == ip {print $2}'; }

if [ -n "$(iface_of "$SEND0_IP")" ]; then
  MY_IP=$SEND0_IP; GW=$ROUTER_A_IP; DST=${RECV0_IP%.*}.0/24
elif [ -n "$(iface_of "$RECV0_IP")" ]; then
  MY_IP=$RECV0_IP; GW=$ROUTER_B_IP; DST=${SEND0_IP%.*}.0/24
else
  echo "neither $SEND0_IP nor $RECV0_IP is on this host" >&2; exit 1
fi
IF=$(iface_of "$MY_IP")

sudo ip link set dev "$IF" mtu 1500
sudo ip route replace "$DST" via "$GW" dev "$IF"
# send0: keep pooled worker connections warm (no cwnd reset after idle)
[ "$MY_IP" = "$SEND0_IP" ] && sudo sysctl -q -w net.ipv4.tcp_slow_start_after_idle=0

export DEBIAN_FRONTEND=noninteractive
sudo -E apt-get update -qq
sudo -E apt-get install -y -qq iperf3 build-essential python3-numpy python3-pandas >/dev/null

echo "$(hostname -s): $IF ($MY_IP) mtu $(cat /sys/class/net/$IF/mtu); $(ip -4 route show "$DST"); $(iperf3 --version | head -1)"
