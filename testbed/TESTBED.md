# Testbed fact sheet

Collected 2026-11-28 (Phase T0). CloudLab experiment `finalprojcn`, project `cs740-uwmadison-pg0`, Utah m510 nodes, image UBUNTU22-64-STD. Hostnames are in `hosts.env`.

```
send0 10.10.1.10 --linkA (VLAN 312)-- 10.10.1.1 router 10.10.2.1 --linkB (VLAN 310)-- 10.10.2.10 recv0
```
The bottleneck is the router's egress on linkB (10.10.2.1).

## Nodes

| node | hostname | control iface (do not touch) | experiment IP | VLAN iface | VLAN id | parent port |
|---|---|---|---|---|---|---|
| send0 | ms1115.utah.cloudlab.us | eno1, 128.110.217.175/21 | 10.10.1.10/24 | vlan312 | 312 | eno1d1 |
| router | ms1136.utah.cloudlab.us | eno1, 128.110.217.196/21 | 10.10.1.1/24 (linkA) | vlan312 | 312 | eno1d1 |
| router | | | 10.10.2.1/24 (linkB) | vlan310 | 310 | eno1d1 |
| recv0 | ms1113.utah.cloudlab.us | eno1, 128.110.217.173/21 | 10.10.2.10/24 | vlan310 | 310 | eno1d1 |

Interface names are recorded here for reference only. Scripts find interfaces by IP.

On the router, both linkA and linkB are VLANs on the same physical port (eno1d1). The port is full duplex, so ingress from send0 and egress to recv0 don't compete. The router's qdisc tree still goes only on vlan310, never on eno1d1.

## Hardware and software (identical on all three nodes)

- CPU: 16 x Intel Xeon D-1548 @ 2.00 GHz, 62 GiB RAM.
- Experiment NIC: Mellanox ConnectX-3 Pro (MT27520), driver mlx4_en 4.0-0, firmware 2.36.7000, 10 Gb/s.
- OS: Ubuntu 22.04.2 LTS, kernel 5.15.0-203-generic (headers installed).
- iproute2 5.15.0 (libbpf 0.5.0), ethtool 5.16, gcc 11.4.0, GNU Make 4.3, tcpdump 4.99.1, Python 3.10.12.
- Not in the base image: iperf3 (installed in T1), clang, bpftool, libbpf-dev (T4).
- TCP congestion control: cubic. Default qdisc: fq_codel.

## Initial state (before T1)

- MTU 1500 on all VLAN interfaces and physical ports.
- Offloads on every experiment interface: TSO, GSO and GRO on. LRO and rx-gro-hw are `off [fixed]` in mlx4_en, so they can't be changed (and don't need to be).
- Qdiscs: `noqueue` on the VLAN interfaces; `mq` with 16 fq_codel children on eno1d1.
- `ip_forward` is already 1 on all three nodes (CloudLab default).
- No routes between subnets yet. send0 only knows 10.10.1.0/24 and recv0 only knows 10.10.2.0/24.
- RTT is about 0.2 ms on each link (ping send0 to router, recv0 to router).

## State after T1 (`setup_host.sh`, `setup_router.sh`, `tc_tree.sh`)

- Routes: send0 has 10.10.2.0/24 via 10.10.1.1, and recv0 has 10.10.1.0/24 via 10.10.2.1. send0 to recv0 is one hop (TTL 63), with an RTT of about 0.37 ms.
- Router offloads: TSO, GSO and GRO are off on vlan310 and eno1d1, and GRO is off on vlan312. LRO and rx-gro-hw were skipped because they are fixed off. The full state is in `results/testbed/T1/ethtool_router.txt`.
- Unshaped send0 to recv0 throughput (one iperf3 flow, router offloads off): 7.4 Gbps.
- HTB tree on vlan310. Shaped at 1000 Mbit, one unmarked TCP flow gets 934 Mbps goodput, about 98% of the 956 Mbps a 1 Gbit HTB rate allows. HTB's default burst is 1600 b.
- iperf3 3.9 is installed on all three nodes. Routes and ethtool settings don't survive a reboot, so rerun the setup scripts after one.

## State after T2 (`tb/`)

- `tb/run_tb.sh` builds the runtime on send0 (`make -C tb`) and the receiver on recv0 (`~/tb/bin/receiver`, listening on 10.10.2.10:5300). It reinstalls the HTB tree on the router before every run.
- send0 TCP: cubic, `tcp_reordering` = 3 (default). `tcp_slow_start_after_idle` = 0, set by `setup_host.sh`, so pooled connections keep their congestion window between ops. Workers set `TCP_NODELAY` and `TCP_NOTSENT_LOWAT` = 128 KB per socket.
- Ops are sent as 64 KB chunks, each framed {op_id, bytes} and acked by the receiver.
- numpy 1.21.5 and pandas 1.3.5 (Ubuntu packages) are on send0 and recv0 for the simulator and `tb/comp_times.py`.

## Phase Q: TBF + sch_atcq (router)

- `testbed/atcq_tree.sh` installs TBF (shaping) with `sch_atcq` as its child on vlan310; `testbed/restore_htb.sh` puts the HTB tree back. Module source `tb/kmod/`, built on the router against the 5.15.0-203 headers (unsigned modules load; Secure Boot off).
- **Capacity calibration (frozen):** TBF at 1000 Mbit gives 954.5 Mbps single-flow goodput, about 2% more than HTB. At **979 Mbit** it gives 934.3 / 934.4 Mbps (two 20 s runs), matching the 934 Mbps used for worker B and the simulator; HTB measured 938.0 Mbps the same day (934.1 in T1). `tbf_mbit=979` is set in every `tb/conf/*/scenario.conf`; the module's `rate_mbit` stays 1000, so fairness floors match HTB's alpha * 1000 / N. Raw: `results/testbed/Q/calibration/`.
- TBF burst 16 KB. Module defaults: per-flow limit 256 packets, total 10,000, idle timeout 1 s (10 ms before the final round), unmarked traffic 100 kbit/s.
- Router agent (`tb/agent.c`, out-of-band mode) listens on the router's control IP, UDP 5400, and accepts only send0's control IP.

## Access

- send0 has its own key (`~/.ssh/id_ed25519`, comment `send0-testbed`), authorized on router and recv0, so ssh from send0 works without a forwarded agent.
- send0's `~/.ssh/config` multiplexes ssh to router and recv0 (ControlMaster, persist 30 min): the router's sshd intermittently drops new handshakes, and `tb/run_tb.sh` also retries an ssh whose connection fails (exit 255).

## Decisions carried over from earlier testbeds

- MTU 1500 on all experiment VLAN interfaces; physical ports left as they are.
- Router: GRO, TSO and GSO off on the linkB interface; GRO off on the linkA interface; LRO (and rx-gro-hw if listed) off on the physical port(s).
