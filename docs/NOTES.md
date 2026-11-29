# Project notes

A running log, one entry per phase. Plain language, for the presentation and final report.

## Starting point (midterm, Nov 10)

The simulator, 11 policies, the brute-force optimum and experiments E0 to E3 are done (see `results/SUMMARY.md`). Main results:
- When size and value disagree (E1a), size-based scheduling (srpt) is barely better than fair sharing. Policies that prioritise the high-accelerator collective get within 3% of the floor.
- When the high-value traffic is data, not collectives (E2-value), static class priority backfires: it wastes 4.9x what fair sharing wastes. ATC is the best non-oracle policy, at 0.83x fair.
- Against the exact optimum on small static instances (E3), ATC averages 1.20x OPT. EDF averages 1.91x and fair sharing 14.5x.

Nothing had been built on the testbed yet. The rest of the project builds the real system and checks the simulator against it.

## Phase T0: testbed refresh

**What:** We re-created the 3-node CloudLab testbed and recorded its facts in `testbed/TESTBED.md`. We also set up ssh so that every node can be driven from send0.

**Topology:** send0 sends to recv0 through a Linux router. send0 and the router share linkA (10.10.1.0/24), and the router and recv0 share linkB (10.10.2.0/24). The router's outgoing side on linkB is the single bottleneck. Later phases shape it to 1 Gbps and put the scheduler's enforcement (an HTB tree) there.

**Concepts:**
- *Control vs experiment network.* Each CloudLab node has two NICs. One holds a public IP and carries ssh. If it is misconfigured we lose the node, so we never touch it. The other NIC carries only experiment traffic, and that is where all our shaping goes.
- *VLANs.* The m510 nodes have only one 10 Gb experiment port, but the router needs two links. CloudLab gives each link a VLAN, a tag in the Ethernet header that splits one physical port into separate virtual networks. On the router, linkA is `vlan312` and linkB is `vlan310`, and both sit on the same port (`eno1d1`). Our shaping goes on the linkB VLAN interface, not on the physical port, so it only affects traffic headed to recv0.

**Design decisions:**
- *Find interfaces by IP, not by name.* Names (`vlan310`, `eno1d1`) can change when the experiment is re-created, but IPs are fixed by the profile. Scripts look up "the interface holding 10.10.2.1".
- *Give send0 its own ssh key.* Before, reaching router and recv0 relied on a key forwarded from the laptop, which disappears when the editor disconnects. send0 now has its own key, authorized on the other two nodes, so experiment scripts can run unattended.

**Findings:**
- All three nodes are identical: Xeon D-1548 (16 cores), ConnectX-3 Pro 10 Gb NIC (mlx4_en driver), Ubuntu 22.04, kernel 5.15.0-203.
- The driver reports LRO and hardware GRO as fixed off, so the T1 step that turns LRO off is a no-op on this hardware.
- `ip_forward` is already on everywhere. There are no cross-subnet routes yet; T1 adds them.
- RTT is about 0.2 ms per link.

**Problems:** None. The nodes came up cleanly and were reachable over both control and experiment networks.

## Phase T1: router enforcement

**What:** This phase built the enforcement half of the system. Hosts label each packet with a (job, band) pair. The router turns the labels into bandwidth with a 1 Gbps HTB tree on its link toward recv0. Then three iperf3 tests checked that the tree does what the design needs. Scripts: `testbed/setup_host.sh`, `setup_router.sh`, `tc_tree.sh`, `t1_validate.sh`. Results: `results/testbed/T1/tables.md`.

**Concepts:**
- *DSCP.* Every IPv4 header has a one-byte "type of service" field. Its top 6 bits are the DSCP (Differentiated Services Code Point), a label routers can match on. The bottom 2 bits are for ECN. A sender sets the byte per socket (`IP_TOS`). We pack our label into the 6 bits as DSCP = job × 8 + band, so job (1..7) is in the top 3 bits and band (0..7, 0 = most urgent) in the bottom 3. The TOS byte is DSCP × 4. Hosts compute the band; the network only reads it.
- *HTB (Hierarchical Token Bucket).* A Linux queueing discipline that arranges bandwidth as a tree of classes. Each class has a `rate` and a `ceil`. The rate is guaranteed: the class is always allowed to send at least that much. The ceil is the most it may send by borrowing capacity that others leave unused. When HTB picks the next packet, it works in three steps:
  1. Classes still under their own rate go first.
  2. Next come classes whose parent still has unused guarantee to lend.
  3. Last, spare capacity at the root is lent out.

  Within each step, the class with the lower `prio` number wins, and ties are shared round-robin by bytes (`quantum`).
- *Our tree.* The root runs at B = 1 Gbps. Under it, each job has one class with rate α·B/N, which is the job's fairness floor G_j from the proposal. Under each job sit 8 band leaves with a tiny rate (100 kbit) and `prio` = band. So the job's floor is shared inside the job, and spare bandwidth from the root is handed out by band across all jobs. Each leaf has an fq_codel queue, so flows inside a leaf share fairly and queues stay short. Unmarked traffic falls into a default class.

**One packet, end to end:** job 2 sends a read in band 7. Its socket has TOS 92 (0x5c = 010 111 00: job 2, band 7, no ECN).
1. The packet reaches the router on linkA. GRO is off there, so it stays a single 1500-byte packet.
2. Routing sends it out linkB, into the HTB tree.
3. The filter `match ip dsfield 0x5c 0xfc` sends it to leaf `1:217`, the class for job 2, band 7.
4. When HTB chooses what to send next, this packet can go out on job 2's 100 Mbit guarantee. Beyond that, it can use spare capacity only after every band-0..6 leaf of every job is satisfied.

That is "minimum rate per job, priority by band for the excess."

**Design decisions:**
- *Class ids encode (job, band).* Leaf `1:j1b` is job j, band b (e.g. `1:217`), and job class `1:j00` is job j. Each digit is one hex nibble, so ids can't collide. A `tc` dump is readable at a glance.
- *Offloads off on the router.* GRO merges incoming packets into large chunks, and TSO/GSO split large chunks on the way out. With them on, HTB would schedule 64 KB blobs instead of real packets, and priorities would become coarse. On the m510 NIC, LRO and hardware GRO are fixed off by the driver, so the scripts skip them.
- *Shape on the VLAN interface, not the port.* The router's two links share one physical port. A qdisc on the port would also shape linkA, so the tree goes only on the linkB VLAN.
- *`quantum` = 1514 bytes (one full frame)* on every class, so round-robin sharing is per packet. It also stops HTB from deriving quantum from the rate, which warns and misbehaves at tiny rates.

**Results (B = 1 Gbps; max TCP goodput through a 1 Gbit HTB is 956 Mbps, because headers take 66 of every 1514 bytes):**
- *v1, one unmarked flow:* 934 Mbps, all in the default class. The shaper runs at line rate.
- *v2, α = 0.5, both jobs in band 7, job 1 with 8 flows and job 2 with 1 flow:* 458 / 458 Mbps, both well above the 250 Mbit floor. HTB shares spare capacity per class, not per flow, so opening 8 connections gave job 1 no advantage. Plain per-flow fairness would have given job 2 only about 1/9 of the link (~104 Mbps), below its floor.
- *v3, α = 0.2, job 1 in band 0, job 2 in band 7:* 820 / 95.5 Mbps; at the router, 89.6% / 10.4% of bytes. Job 2 got almost exactly its 100 Mbit floor: its class borrowed spare capacity for only 64 of its 181k packets. Job 1 got all the rest. This is the behaviour the scheduler relies on: urgent bands take what they need, and less urgent jobs still keep their floor.

**Problems and observations:**
- In v3 the two jobs together reached 915 Mbps, 2% below v1's single flow (934). The class split is right, but a little capacity is lost when HTB alternates between two classes, probably because of its small default burst (1600 bytes). PLAN only asked for priority borrowing, so we did not tune it. It is worth remembering when comparing testbed and simulator in T3.
- Job 2's single flow in v3 had 83 retransmits. TCP keeps probing above its 100 Mbit share, and fq_codel drops the excess. This is normal for a rate-capped flow, and it is why T3 reports retransmits.
- A few hundred bytes landed in the default class during v2 and v3. These are iperf3's control connection, which it does not mark. Harmless.
- Small script fix: `ethtool -k` prints `large-receive-offload`, but `ethtool -K` needs the short name `lro`. Fixed before the first run.
