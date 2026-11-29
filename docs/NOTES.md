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

## Phase T2: the C runtime

**What:** This phase built the host side of the system, the part that decides bands. The programs are in `tb/`. Results are in `results/testbed/T2/tables.md`.
- `receiver` (recv0) is a sink.
- `worker` (send0, one per job) emulates a training job.
- `bands.c` holds the policies.
- `controller` (send0) turns ranking keys into bands.
- `run_tb.sh` runs a scenario end to end.

**How the pieces fit:**
- Each worker replays the simulator's job model with timers: compute iterations, gradient buckets released during the backward pass, and a DataLoader that fetches metadata, then reads, then waits T_pre of preprocessing.
- Every network operation is a real TCP transfer to recv0 over a pool of persistent connections. An op sends a 16-byte header and its payload, and it completes when recv0 returns an 8-byte ack.
- Before every 64 KB chunk, and every 10 ms, the worker recomputes the op's band. If the band changed, it re-marks the socket with `setsockopt(IP_TOS)`. The router's HTB tree from T1 does the rest.
- The worker logs each compute-gating event (due, completion, stall, A) and computes wasted accelerator-seconds exactly as the simulator does.

**One gradient bucket, end to end:**
1. Job C's last bucket (2 MB) is released at the end of the backward pass and takes a free connection.
2. Under ATC the worker computes its index from the event's remaining work (2 MB / 125 MB/s = 16 ms), A = 8 and slack ≈ 0. It publishes the index to shared memory and compares it with the controller's latest cut points, which gives, say, band 0.
3. TOS = (job 1 × 8 + band 0) × 4 = 32. The kernel stamps this on each packet, and the router's filter puts it in class `1:110`.
4. recv0 acks the last byte. When all 4 bucket acks are in, the sync event completes, and any time the job spent waiting since compute finished counts as stall.

**Concepts:**
- *Quantile bands.* The controller ranks all active ops by a key (ATC index, or −remaining bytes for srpt, or −slack for edf) and splits them into 8 equal-count groups: the op at rank r of n gets band ⌊8r/n⌋. HTB only cares about order, so this turns any key into "who goes first."
- *Transmit-time marking.* Linux writes the TOS byte into the IP header when each packet is actually sent. So changing the socket's TOS also re-marks data already waiting in the socket, and retransmissions too (measured below).
- *Reordering and spurious retransmissions.* TCP assumes packets of one flow arrive in order. If some arrive late, it suspects loss and retransmits. The receiver then reports a duplicate with a DSACK, proving the retransmission was unnecessary. When an op moves to a higher band mid-flow, its new packets sit in an emptier, higher-priority queue and overtake its older packets in the lower one.

**Design decisions:**
- *Same compute samples as the simulator.* `tb/comp_times.py` calls the simulator's own job builder with the same seed, and the worker reads the resulting times. Testbed and simulator runs differ only in the network. Checked: identical values for E2-value seed 3.
- *One band mapping for srpt, edf and atc.* All three ranked policies use the same controller quantiles and differ only in their key, so the comparison is between keys, not band mappings. static_qos (collective 0, metadata 1, read 2) and fair (all band 7) stay fixed.
- *Re-band every 10 ms as well as per chunk.* An op starving in a low band never reaches its next chunk boundary, so per-chunk re-banding alone would leave it stuck in that band.
- *`TCP_NOTSENT_LOWAT` = 128 KB.* Only a little unsent data waits in each socket, so the worker's notion of "what's left" stays close to what is actually on the wire.
- *Remaining bytes* = unwritten bytes + bytes still in the socket (`SIOCOUTQ`). Data already acked by TCP counts as done.
- *Pool size* = buckets + P × R connections per job, so every op the simulator would have active at once has its own connection.
- *Byte scaling* is 0.1 (1 Gbps testbed vs the simulator's 10 Gbps), so metadata becomes 410 B. Compute times, A, Q and P are unchanged.

**Results (seed 0):**
- *Collective-only job alone:* every policy wastes 33.7-34.4 accel-s against a floor of 32.0 (5-7% above). That is 10.7 ms per last bucket instead of the ideal 10.0 ms; usable goodput is ~934 Mbps, not 1000. Alone, all policies are the same, as they should be.
- *Bytes land where they should:* under static_qos, the router's per-class payload matches the expected op bytes exactly: 800,006,400 B of buckets in (job 1, band 0), 169,548 B of metadata in (job 2, band 1), 497,525,472 B of reads in (job 2, band 2).
- *Quick 2-job run (E2-value):* fair 59.1, static_qos 254.7, srpt 93.8, edf 528.4, atc 385.7. The simulator on the same config gives fair_job 34.7, static_qos 176.9, edf 169.8 and atc 30.5. static_qos and edf starve the high-value data job on both, which matches the midterm finding. But atc does far worse on the testbed than in the simulator, for the reason below.

**Setsockopt re-marks queued data and retransmissions (measured):** a probe flipped one connection's TOS every 20 ms while about 2.5 MB sat unsent in its socket, and a capture recorded the TOS of every outgoing packet.
- All 2,221 packets of data written before a flip but sent after it carried the new TOS.
- All 571 retransmissions of packets first sent with the old TOS carried the new TOS.

So setsockopt already re-marks everything not yet handed to the NIC. eBPF marking (T4) has no advantage on retransmissions. PLAN.md T4 was corrected.

**Problems and how they were solved:**
- *Stale cut points (bug, fixed).* When no op was active, the controller kept publishing the last cut points. A new bucket was then ranked against the previous bucket's near-finished key, landed in band 7, and moved to band 0 a few ms later. The upgrade caused reordering, and the lone job retransmitted thousands of segments and wasted 72 instead of 34. Fix: with no active ops, publish "everything band 0."
- *Cut points on top of an op's own key (fixed).* With one active op, all 7 cut points equalled that op's key, so a tiny drift between epochs flipped it from band 0 to band 7. Fix: same octile ranking, but each cut point sits halfway between the two neighbouring ops it separates, so a lone op has no cut points. After both fixes, the control above is clean (≤ 9 retransmits for every policy).
- *Reordering from band changes (open).* In E2-value under atc, ops changed band about 3,600 times in total (C's buckets ~3.8 times each). The router dropped only ~80 packets, but send0 retransmitted 43k segments, nearly all spurious (DSACKs). TCP backs off, and both jobs slow down. Raising Linux's reordering tolerance (`tcp_reordering` 3 → 127) did not help, because RACK still treats it as loss. This affects the dynamic policies (srpt, edf, atc) and not fair or static_qos, so it has to be resolved or explicitly accepted before T3.
- *Reordering follow-up (after T2).* We compared five ways of handling band changes for atc on E2-value (5 seeds each; table 5 in `results/testbed/T2/tables.md`):

  | variant | atc wasted (C / D) | retransmits |
  |---|---|---|
  | re-band in place, octile or rank bands | 150-153 | ~20k |
  | band fixed at op start | 90.9 (37.9 / 53.0) | 172 |
  | migrate on promotion, octile | 72.5 (36.9 / 35.6) | 355 |
  | migrate on promotion, rank bands | 67.3 ± 1.9 (36.6 / 30.7) | 480 |
  | testbed fair | 43.8 (43.8 / 0) | 204 |
  | simulator atc at the measured 934 Mbps | 33.9 (33.9 / 0) | |
  | simulator fair_job at 934 Mbps | 41.3 | |

  - *Demotion never reorders; only promotion does.* This is the insight behind PIAS (Bai et al., NSDI 2015), which only ever demotes flows to lower-priority queues as they send more bytes. When a flow moves down, its older packets sit in the higher-priority queue and still leave first, so order is kept. When it moves up, its new packets jump ahead of its own older packets still waiting in the lower queue. TCP reads that as loss and retransmits.
  - *Migrate on promotion* uses this. A demotion re-marks the op's connection in place. A promotion moves the op's remaining bytes to a fresh pooled connection marked with the new band, so no single connection ever has its priority raised. To make the move possible, every op is now sent as 64 KB chunks, each with its own {op_id, bytes} header and its own ack from the receiver. The op is done when all its bytes are acked. Promotions wait for the next chunk boundary. The old connection finishes what it already holds, then returns to the pool. The pool is doubled, so a free connection is almost always available (≤ 13 deferred moves per run).
  - Results: migration removes the reordering (≈ 400 retransmits instead of ≈ 20k) and halves atc's waste compared with in-place re-banding. atc's collective stall is now close to the simulator's (36.6 vs 33.9). The gap that remains is the data job: under atc, about 14% of D's batches stall by about 8 ms, while the simulator never stalls D. Testbed fair matches the simulator's fair_job well (43.8 vs 41.3). So the remaining gap is specific to how atc's continuous index becomes 8 bands updated every 10 ms, not to the testbed in general.
  - Also changed: send0 now keeps pooled connections warm between ops (`tcp_slow_start_after_idle` = 0).
- *Diagnostics before T3* (E2-value, atc with rank bands + migrate, worker B = 934 Mbps, 5 seeds; table 6 in `results/testbed/T2/tables.md`). We tested three ideas once each and picked from that single round, without further tuning:
  - *Stragglers.* After a migration, the op's last data can still be sitting on the old, lower-band connection. We logged when each migrated op's old and new connections finished. About 60% of the collective job's stall is spent waiting on such leftover data, but only 11-14% of the data job's stall.
  - *Receiver window clamp* (128 KB, about 2× the path's bandwidth-delay product of 46 KB). This caps how much data a connection can have in flight, so less can get stuck in a low-band router queue. It helped every policy: atc 66.3 → 59.4 accel-s with half the retransmits, and fair 43.8 → 42.4 with 1 retransmit per run instead of about 200. **Kept.**
  - *Shorter controller epoch* (2 ms instead of 10). It did not reduce the data job's stalls (9.9% vs 9.8% of batches stalled). It caused more migrations, more straggler waiting and much more variance (atc 75.2 ± 12.4). So a stale band is not what stalls the data job. **Not kept.**
  - *Result:* atc still trails fair on the testbed (59.4 vs 42.4; simulator: 33.9 vs 41.3). atc's collective stall beats fair's and is close to the simulator, but in about 10% of its batches the high-value data job stalls by several ms, and it never does in the simulator. Stragglers and epoch staleness explain little of that; the rest is not yet identified. T3 uses: rank bands + migrate, worker B = 934 Mbps, window clamp 128 KB, epoch 10 ms, the same for every policy.
- *Decisions for T3 (made after T2):*
  - The testbed's fair is compared with the simulator's fair_job, because HTB shares per job.
  - edf ranks by due time, as in the simulator (PLAN.md said slack; corrected).
  - The simulator side of T3 runs at B = the measured goodput (~934 Mbps), so both sides see the same capacity.
- *numpy/pandas were missing on the new node.* They are now installed by `setup_host.sh`. The simulator tests pass and reproduce the midterm numbers exactly.
- *Small tooling issues:* `pkill -f` matched the ssh shell running it (now an exact-command match), and tcpdump couldn't overwrite its own file in `/tmp` (now it writes elsewhere as the user).

## Phase T3: testbed vs simulator

**What:** We ran the key scenarios on the real system and compared each result with the simulator under identical conditions: E0 (each job alone, then a light mix), E1a (size vs value), E2-slack and E2-value. Each runs five policies over 5 seeds, 175 testbed runs in all. Both sides use the same scaled configs (bytes × 0.1), the same compute samples, and the same capacity: the simulator at the testbed's measured 934 Mbps. Testbed fair is compared with the simulator's fair_job. Tables: `results/testbed/T3/tables.md`; simulator side: `results/tables/T3.md`.

**Settings (fixed before T3, same for every policy):** rank bands + migrate on promotion, worker B = 934 Mbps, receiver window clamp 128 KB, epoch 10 ms.

**Results (wasted accel-s, testbed / simulator, mean of 5 seeds):**

| scenario (floor) | fair (fair_job) | static_qos | srpt | edf | atc |
|---|---|---|---|---|---|
| E0 coll alone (34.3) | 35.3 / 34.3 | 35.9 / 34.3 | 36.1 / 34.3 | 36.3 / 34.3 | 35.7 / 34.3 |
| E0 both alone (13.7) | 14.1 / 13.7 | 14.3 / 13.7 | 14.4 / 13.7 | 14.3 / 13.7 | 14.3 / 13.7 |
| E0 data alone (0) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| E0 mix (34.3) | 41.8 / 40.4 | 37.0 / 35.3 | 42.3 / 41.4 | 42.0 / 35.3 | 41.5 / 35.3 |
| E1a (68.5) | 202.8 / 191.3 | 89.7 / 78.8 | 312.8 / 301.1 | 99.3 / 81.0 | 112.9 / 80.6 |
| E2-slack (54.8) | 134.9 / 126.5 | 112.3 / 87.5 | 156.7 / 141.7 | 108.9 / 87.5 | 115.5 / 87.5 |
| E2-value (13.7) | 42.4 / 41.3 | 236.6 / 212.7 | 44.5 / 42.0 | 115.9 / 206.3 | 53.8 / 33.9 |

**What holds on the real system:**
- *The control holds.* Alone, every policy wastes the same, within 2-6% of the simulator. That small gap is per-op overhead the fluid model doesn't have (the ack round trip, headers).
- *Size-based scheduling is the wrong signal.* In E1a, srpt is worse than fair on both (313 vs 203 on the testbed), and the policies that favour the expensive collective cut waste by more than half. Same order on both sides.
- *Static class priority backfires when the valuable traffic is data.* In E2-value, static_qos starves the high-value data job and wastes 5.6× fair on the testbed (5.1× in the simulator).
- *Fair matches the simulator closely* everywhere (within 3-7%), so the testbed measures what the simulator models when no priorities move.

**What does not hold:**
- *atc does not beat fair in E2-value on the testbed* (53.8 vs 42.4). In the simulator it does (33.9 vs 41.3). It still avoids the catastrophe of static_qos and edf: 4.4× and 2.2× better than them. As measured in the T2 diagnostics, the data job stalls in about 10% of its batches, which never happens in the simulator, and after migrations the collective waits on data left on the old connection.
- *The dynamic policies lose some of their advantage under contention.* Where the simulator has static_qos, edf and atc tied (E0 mix, E1a, E2-slack), the testbed ranks static_qos ≈ edf < atc. In the light E0 mix, edf and atc lose their benefit completely (42.0 and 41.5, the same as fair), while static_qos keeps most of it (37.0). Re-banding has a real cost: migrations, stragglers and retransmits (tens to about 1,000 per run, against about 1 for fair). Bands that never move pay none of it.
- *edf in E2-value is better on the testbed than in the simulator* (115.9 vs 206.3). The simulator's strict earliest-due-first order starves the data job. The testbed's 8 bands, refreshed every 10 ms, blur that order, so the data job is starved less.

**Gap from testbed to simulator** grows with contention. It is 2-6% alone, 3-7% for fair, 5-28% for static_qos, and up to 40-60% for atc (E1a, E2-value), whose bands move most.

**Problems:** none in the runs themselves (175/175, no errors). From now on, long sweeps are launched detached (`setsid nohup`), so they survive an editor disconnect.
