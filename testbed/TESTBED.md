# Testbed fact sheet

Experiment `ayushii-325477`, CloudLab project UWGradSystems, Utah cluster, 3 x m510.
Captured Nov 9, 2026. Interface names and VLAN ids change on re-instantiation; IPs do not.

## Nodes

| node | ssh host | experiment IP | experiment iface | control iface (do not touch) |
|---|---|---|---|---|
| send0 | ms1006.utah.cloudlab.us | 10.10.1.10 | vlan354@eno1d1 | eno1, 128.110.217.121 |
| router | ms1011.utah.cloudlab.us | 10.10.1.1 (linkA), 10.10.2.1 (linkB) | vlan354@eno1d1 (A), vlan388@eno1d1 (B) | eno1, 128.110.217.126 |
| recv0 | ms1019.utah.cloudlab.us | 10.10.2.10 | vlan388@eno1d1 | eno1, 128.110.217.134 |

## Common software and hardware

- Ubuntu 22.04 image, kernel 5.15.0-198-generic
- Python 3.10.12
- iproute2 5.15.0 (tc)
- iperf3: not installed on any node
- Physical experiment port: eno1d1, 10000 Mb/s, full duplex (m510: Mellanox ConnectX-3)

## Bottleneck

- Shape on the router's **linkB VLAN interface** (currently vlan388, holds 10.10.2.1). Traffic direction: send0 -> recv0.
- Do **not** put qdiscs on eno1d1. Packets there carry an 802.1Q tag, so `u32 match ip dsfield` offsets shift and filters silently miss. On the VLAN interface packets are still plain IP.
- vlan388 default qdisc is `noqueue`. Attaching the HTB root replaces it.
- Both router links share eno1d1. That is fine: linkA traffic is ingress, linkB traffic is egress, and the port is full duplex.

## Gotchas

- `ethtool` without sudo prints `netlink error: Operation not permitted`. Use sudo for ethtool, tc, sysctl.
- vlan388 reports gso_max_size 65536. Disable tso/gso/gro on both the VLAN interface and eno1d1 before shaping.
- Routes between 10.10.1.0/24 and 10.10.2.0/24 are not assumed. setup scripts add them with `ip route replace`.
- Never modify eno1 on any node. It is the ssh/control network, and breaking it locks us out until re-instantiation.
- The experiment expires. Extend it in the CloudLab portal before long runs.
