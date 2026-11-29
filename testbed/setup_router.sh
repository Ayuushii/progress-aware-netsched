#!/bin/bash
# Router setup. Safe to rerun.
# Enables forwarding, sets MTU 1500 on both experiment VLAN interfaces,
# turns off offloads that merge or split packets (so HTB sees real 1500-byte
# packets), and installs iperf3.
# Offloads: tso/gso/gro off on linkB and its physical parent, gro off on linkA,
# lro and rx-gro-hw off on the physical port(s) unless the driver has them fixed.
# Prints `ethtool -k` for all touched interfaces to stdout; status goes to stderr.
set -euo pipefail
cd "$(dirname "$0")"
. ./hosts.env

iface_of() { ip -o -4 addr show | awk -v ip="$1" '{split($4, a, "/")} a[1] == ip {print $2}'; }
parent_of() { ip -o link show dev "$1" | sed -n 's/^[0-9]*: [^@]*@\([^:]*\):.*/\1/p'; }
not_fixed() { sudo ethtool -k "$1" | grep -q "^$2: .*" && ! sudo ethtool -k "$1" | grep -q "^$2: .*\[fixed\]"; }

IF_A=$(iface_of "$ROUTER_A_IP"); IF_B=$(iface_of "$ROUTER_B_IP")
[ -n "$IF_A" ] && [ -n "$IF_B" ] || { echo "router IPs not found on this host" >&2; exit 1; }
PHYS=$(printf '%s\n' "$(parent_of "$IF_A")" "$(parent_of "$IF_B")" | sort -u)
PHYS_B=$(parent_of "$IF_B")

sudo sysctl -q -w net.ipv4.ip_forward=1
for i in "$IF_A" "$IF_B"; do sudo ip link set dev "$i" mtu 1500; done

for i in "$IF_B" "$PHYS_B"; do sudo ethtool -K "$i" tso off gso off gro off; done
sudo ethtool -K "$IF_A" gro off
for p in $PHYS; do
  for f in large-receive-offload:lro rx-gro-hw:rx-gro-hw; do
    if not_fixed "$p" "${f%:*}"; then sudo ethtool -K "$p" "${f#*:}" off; else echo "$p: ${f%:*} fixed or absent, skipped" >&2; fi
  done
done

export DEBIAN_FRONTEND=noninteractive
sudo -E apt-get update -qq
sudo -E apt-get install -y -qq iperf3 >/dev/null

echo "router: linkA=$IF_A linkB=$IF_B phys=$(echo $PHYS) ip_forward=$(sysctl -n net.ipv4.ip_forward)" >&2
for i in "$IF_A" "$IF_B" $PHYS; do
  echo "=== ethtool -k $i (mtu $(cat /sys/class/net/$i/mtu))"
  sudo ethtool -k "$i"
done
