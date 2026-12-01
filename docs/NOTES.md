# Project notes

A running log, one entry per phase. Plain language, for the presentation and final report.

**Main claim:** realizing progress-aware scheduling on commodity TCP requires enforcement that can change priorities without disrupting ordering; the qdisc removes most of that cost. (On the testbed, atc's advantage over fair reaches 93-97% of the simulator's in E1a but only 40-47% in E2-value; see the final round.)

**Headline results:**
- With the qdisc, atc beats fair in every seed on hardware in all four scenarios (E2-value, E1a, Mix A, Mix B), in both signaling modes. That includes both realistic mixes.
- Against static_qos, atc wins in E2-value and Mix A (in-band), is about even in Mix B, and loses slightly in E1a, the same pattern as in the simulator.
- Static priority is strong when collectives are the valuable traffic (E1a, the mixes) and collapses when they aren't: in E2-value it wastes ~5x what fair does (simulator 5.1x, testbed 5.3x).
- In-band signalling is the more robust design. Periodic out-of-band updates go stale on idle connections.
- One-page summary for slides: `docs/RESULTS_SUMMARY.md`.

## Starting point (midterm, Nov 10)

The simulator, 11 policies, the brute-force optimum for the static model and experiments E0 to E3 are done (see `results/SUMMARY.md`). Main results:
- When size and value disagree (E1a), size-based scheduling (srpt) is barely better than fair sharing. Policies that prioritise the high-accelerator collective get within 3% of the minimum stall.
- When the high-value traffic is data, not collectives (E2-value), static class priority backfires: it wastes 4.9x what fair sharing wastes. ATC is the best non-oracle policy, at 0.83x fair.
- On small static instances (E3), ATC averages 1.20x OPT, where OPT is the best order found by brute force over event orders. It is the optimum for that bounded static model only (no dependencies, no arrivals), not for the full dynamic problem. EDF averages 1.91x and fair sharing 14.5x.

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
- *Collective-only job alone:* every policy wastes 33.7-34.4 accel-s against a minimum stall of 32.0 (5-7% above). That is 10.7 ms per last bucket instead of the ideal 10.0 ms; usable goodput is ~934 Mbps, not 1000. Alone, all policies are the same, as they should be.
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

| scenario (minimum stall) | fair (fair_job) | static_qos | srpt | edf | atc |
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

## Stall attribution: why the data job stalls under atc (after T3)

**What:** We traced E2-value under atc (T3 settings, 5 seeds). Every millisecond the workers logged:
- each op's band;
- its ATC key three ways: as last published to the controller, recomputed now from the worker's estimates, and recomputed now from the true (actual) compute times;
- TCP_INFO of its connections.

Band changes and migrations were logged as events. For every stalled batch of the data job D (181 of 1,990 batches, 9.1%), we classified each millisecond from the batch's release to its completion. Categories may overlap. Script: `tb/stall_attr.py`; output: `results/testbed/T3_attr/attribution.md`; trace: `trace.csv.gz` and `trace_events.csv` in the same folder. Tracing barely changes the results (atc D 16.5 / C 38.7 vs 15.2 / 38.6 in T3).

**Where the stall comes from:**
- *54% of D's stall time is the T_pre tail.* The batch finished late, so its 5 ms preprocessing also falls inside the stall. The cause is earlier, while the batch was still in transfer.
- *During the batch's pre-stall window*, D's slowest op is held behind C:
  - *Promotion that cannot happen: 43% of the time.* The policy wants to move D's op up, but the move hasn't been carried out. In 94% of these samples, the op has already written every chunk into its socket: a 312.5 KB read is only 5 chunks. Migration can only move chunks that haven't been written yet, so these reads keep the band they started in for the rest of their life. Pending episodes last 17 ms (median), 45 ms (p90).
  - *Policy: 31%.* All three rankings (published, fresh estimate, true values) agree that C should go first. D then runs at its fairness floor (median 11.6 MB/s; the floor is 11.7). This is ATC's own choice, and not necessarily a bug.
  - *Router backlog: 24%.* A migrated op still has sent-but-unacked data on the old, lower-band connection.
  - *Smaller causes:* TCP blockage (recovery, or a cwnd below the path BDP) 5%, stale controller cut points 3%, estimate error (estimated vs true due times) 1%. A new connection's cwnd at migration is warm: median 84 packets, against a path BDP of about 32.
  - *Unresolved: 14%,* mostly time when no C op is active and D is simply transferring alone.
- *During the stall itself* (45% of stall time): D transferring alone 22%, backlog 11%, blocked promotion 11%, TCP 2%.

**Meaning:**
- About two thirds of the classified pre-stall delay is associated with blocked promotions (43%) or packets stranded on old connections (24%). Both are mechanical: migrate on promotion can't promote an op whose bytes are already in the kernel, and it leaves data behind in a low-band queue. The qdisc experiment (Phase Q) will determine how much of this is actually recoverable.
- Estimates and controller staleness hardly matter (≤ 3%).
- The 31% "policy" share is ATC's own choice to serve C first, not necessarily a bug.

**Related work on reordering.** We reproduce and quantify the cost of mid-flow priority changes; we did not discover it.
- *PIAS* (Bai et al., NSDI 2015) only ever demotes flows, as they send more bytes, across switch priority queues. Demotion keeps packet order and promotion breaks it, which is why PIAS avoids promotion.
- *pCoflow* (Hernandez Benet et al., arXiv 2020) shows that changing coflow priorities at end hosts, without accounting for packets already in flight, reorders packets under multi-level strict-priority queues and hurts congestion control. It fixes this in the network with a single PIFO-style queue that tracks each flow's packet history.
- *STORM* (Wu et al., SIGCOMM 2026) schedules RDMA traffic inside the NIC, using only NIC-visible signals: remaining request size and queue backlog. Only an abstract-level summary was available to us, so how it treats reordering is unverified.
- *What this project adds:* measured numbers for an AI-traffic workload on a real HTB testbed. In-place re-banding gives ~20k retransmits per run and 150 accel-s wasted. Promotion by migration brings that down to ~400 retransmits, but small ops can't be promoted at all, and a migrated op's leftover data on the old connection still delays it (60% of the collective job's stall, 24% of the data job's pre-stall window).

## Phase Q: per-flow priority qdisc

**What:** A Linux kernel module, `sch_atcq` (`tb/kmod/sch_atcq.c`), that replaces HTB's priority queues on the router, under a TBF parent that does the shaping. Nothing about the policies changed: same five policies, ATC index, 10 ms epoch, window clamp, worker B = 934 Mbps. Workers re-band in place, with no migration. Spec: `docs/QDISC_SPEC.md`. Hypothesis from T3: the testbed's gap from the simulator grows with how often bands move, so a qdisc that makes band changes free should shrink atc's gap without hurting the other policies.

**Concepts:**
- *A qdisc* holds packets waiting to leave an interface. It has three hooks:
  - *enqueue:* store a packet, or drop it if full;
  - *dequeue:* choose and return the next packet to send;
  - *peek:* look at the next packet without taking it. TBF peeks to check it has enough tokens; the kernel's helper dequeues the packet and sets it aside, so at most one packet (~12 µs) has already been chosen when a band changes.
- *Per-flow FIFOs:* every connection has its own queue. A flow's band is a property of the flow, not of a queue, so changing it moves all of the flow's queued packets at once, and they stay in order. Promotion becomes free: no reordering, no stranded packets.
- *Dequeue order:* first, any job owed its fairness floor (credit at α·rate / active jobs); otherwise the best band, round-robin by job and then by flow. It always sends the chosen flow's oldest packet (pFabric's rule).
- *Two band sources:*
  - *in-band:* the band of the flow's newest packet;
  - *out-of-band:* the controller pushes (flow, band, generation) updates through a router agent over the control network, once per 10 ms epoch.

**Problems found while building (fixed):**
- A flow's job was taken from its first packet, the SYN, which is unmarked, so every flow was "job 0" and no floors applied. Now the first marked packet sets the job.
- Unmarked traffic (iperf3's control connection) was starved by strict priority. It now gets a small fixed guarantee, like HTB's default class.
- Without a per-flow limit, one TCP flow filled a 15 MB queue and became receive-window limited (636 Mbps). A 256-packet per-flow limit fixed it (954 Mbps).
- Measurement fixes: controller ack times were quantized to the epoch, and the router's latency histogram mixed promotions with demotions.

**Validation** (`results/testbed/Q/validate/tables.md`):
- Per-job sharing 477/477; the low-band job held at its floor (95 Mbps); one job gets the whole link.
- A single out-of-band write promoted a starved flow from its floor to half the link, with no new marks; its first queued packet left 4.5 µs after the write.
- Rapid re-banding: 5,852 retransmits and 5,451 DSACKs on HTB, against 68 and 0 on the qdisc.

**Capacity calibration:** TBF at 1 Gbps gave 954 Mbps, about 2% more than HTB's 934, which made every policy look better (fair 42.4 → 39.3 in E2-value). TBF at 979 Mbit gives 934.3 Mbps, matching the 934 reference used by the workers and the simulator. It's frozen in all configs (`testbed/TESTBED.md`). The 1 Gbps runs are kept as a separate experiment.

**Results at matched capacity, in-band** (wasted accel-s, mean of 5 seeds; qdisc / HTB + migrate (T3) / simulator at 934 Mbps; tables in `results/testbed/Q/<scenario>_matched.md`):

| scenario | fair (fair_job) | static_qos | srpt | edf | atc |
|---|---|---|---|---|---|
| E0 mix | 39.6 / 41.8 / 40.4 | 35.0 / 37.0 / 35.3 | 40.3 / 42.3 / 41.4 | 39.0 / 42.0 / 35.3 | 38.9 / 41.5 / 35.3 |
| E1a | 191.6 / 202.8 / 191.3 | 81.2 / 89.7 / 78.8 | 299.3 / 312.8 / 301.1 | 81.5 / 99.3 / 81.0 | 104.7 / 112.9 / 80.6 |
| E2-value | 41.4 / 42.4 / 41.3 | 222.2 / 236.6 / 212.7 | 41.8 / 44.5 / 42.0 | 110.7 / 115.9 / 206.3 | 45.5 / 53.8 / 33.9 |

Paired difference atc − fair (same seed): E2-value +4.1 on the qdisc, +11.5 on HTB, −7.4 in the simulator; E1a −86.9, −90.0 and −110.7; E0 mix −0.8, −0.3 and −5.1. Retransmits per run fell for every dynamic policy (E2-value atc 451 → 21; E1a edf 1,074 → 12).

**E2-value at 1 Gbps, including out-of-band** (`results/testbed/Q/E2_value_1gbps.md`): fair 39.3; atc in-band 40.8 (paired +1.5); **atc out-of-band 36.0 ± 0.3, paired −3.3 (range −3.5 to −2.6), with the data job's stall essentially gone (0.07)**. This is the only configuration where atc beats fair on the testbed, in every seed. The simulator's paired difference is −7.4. Out-of-band was not run at matched capacity.

**The out-of-band check (E2-value, 1 Gbps):**
- The first out-of-band runs were bad (atc 89.1) because of a bug: once an op had handed all its chunks to the socket, the worker published port 0 for it, so the controller never updated most of the data job's reads (only 140 of 1,990 ops were ever updated). Fixed by publishing the op's latest connection. Those runs are kept as `Q_E2_oob_bug`.
- With the fix, periodic updates still leave reads stale at their start. 99.6% of the data job's reads start on a reused connection with the band of the previous op, and 65% start with a band that differs from the one the worker assigned. They run with that inherited band for a median 4.8 ms, until the next epoch's update. 93% get their correction before they finish. In this scenario the cost is almost nothing: 5 stalled batches, 15 ms of stall in total over 5 seeds.
- This is a limitation of *periodic* out-of-band updates, not of out-of-band signalling in general. Two quantities are separate:
  - *Propagation latency* is fast: 0.21 ms from the controller's send to the agent's ack (median; p99 0.44 ms). The agent applies an update in 21 µs, and the router dequeues the promoted flow within 64 µs in 80% of cases.
  - *Freshness* is the limit: a new op on a reused connection waits up to one epoch (10 ms) for its band.
- A second issue, fixed in the final round: the module's idle-flow timeout never frees a flow on its own lookup, so a reused connection keeps its old flow state even after a long idle period. In-band mode is unaffected, since every packet carries the band.
- *Future work:* event-triggered updates, sent when an op starts and when it is re-banded, with per-connection generations, would remove the freshness gap without per-packet marking.

**What's left of atc's gap, in-band at matched capacity** (stall attribution on traced runs, `results/testbed/Q_matched_attr/attribution.md`):
- *The data job:* it now stalls in 3.1% of batches (was 9.1% on HTB + migrate). Of its pre-stall delay:
  - *43%:* a promotion the worker decided that never reaches the router. All of these ops have already written every chunk into the socket. The worker re-marks a socket only while the op is still writing, so the qdisc never sees a newly marked packet. It's the in-band counterpart of the out-of-band publish bug: a mechanical limit of in-band signalling for small ops, not of the qdisc. It was fixed in the final round.
  - *26%:* ATC's own choice to serve the collective first (the data job then runs at its floor, median 11.6 MB/s).
  - *Smaller causes:* the data job alone and still transferring 17%, stale controller cut points 5%, estimate error 2%, TCP blockage 1%. Stranded packets are gone (0%).
- *The collective job:* it stalls 5.7 ms more per iteration than in the simulator (testbed worse in 65% of iterations). During its stall windows:
  - for 31% of the time the data job was in a better band (ATC choosing D);
  - for 26% D was active but behind C (only D's floor competes);
  - for 43% D wasn't active at all. That last part is transport overhead the fluid model doesn't have: ack round trips, per-chunk acks, TCP dynamics.

**What it means:**
- *The hypothesis holds.* With band changes free, every policy moved toward the simulator, none got worse, and retransmits collapsed. In E1a, fair, static_qos, srpt and edf now land within 0.3–2.4 accel-s of the simulator (they were 11–18 above it on HTB).
- *atc's gap shrank the most but remains the largest* (E2-value 19.9 → 11.6 above the simulator; E1a 32.3 → 24.2; E0 mix 6.2 → 3.6). At matched capacity in-band, atc still trails fair in E2-value (+4.1). The measured reason is that in-band signalling can't promote an op whose bytes are already in the kernel.
- *Out-of-band, with the publish bug fixed, atc beats fair* in E2-value at 1 Gbps (−3.3 per seed). That's the closest the testbed has come to the simulator's −7.4.
- *What remains is about how a priority reaches the router, not ATC itself.* Estimates and controller staleness barely matter (≤ 5%). The rest is ATC's own choices plus transport overhead.

**Positioning:**
- *pFabric:* fine-grained priority carried in each packet; the switch serves the highest-priority packet, and the flow's head packet goes first to avoid reordering.
- *pCoflow:* changing coflow priorities without reordering, using one PIFO-style queue that keeps packet history.
- *Ours:* priorities that change during a transfer, enforced at a real Linux router, either from packet marks or from controller updates pushed to the router, and evaluated against an accelerator-progress objective on real TCP.
- *Crux and SAFS already use accelerator cost.* Crux ranks jobs' communication by GPU computation intensity; SAFS uses AI-runtime semantics to avoid compute bubbles. Ours is not the first to weigh GPU cost. What differs: one per-event index that covers collectives, prefetch reads and dependency-gated metadata, a ladder that measures which pieces of semantics matter, and enforcement on commodity TCP at a Linux router.

## Final round (Nov 30): fixes, matched-capacity sweep, semantic ladder, noise

**Fixes (module and worker):**
- *Clean state per trial:* the module is reloaded before every run.
- *Fairness floors:* the active-job count includes only jobs with packets queued.
- *Idle flows:* a flow idle for more than 1 s is freed when a lookup passes it. A reused connection that went idle now starts fresh. In E1a, flows freed across the 5 atc runs fell from 210 to 39, because pooled connections are no longer torn down after 10 ms gaps.
- *In-band promotions:* the worker keeps re-marking an op's socket on every re-band until the op completes, not just while it is still writing. This fixes the 43% "promotion never reaches the router" case. Pre-fix runs are kept as `Q_matched`.

**Matched-capacity sweep** (TBF 979 Mbit, 5 policies, seeds 0-4, in-band and out-of-band; `results/testbed/Q_final_inband`, `Q_final_oob`; tables `results/testbed/Q/final_E2_value.md`, `final_E1a_mix.md`). Two runs lost their ssh connection and were rerun automatically; all 100 runs completed.

atc − fair, paired per seed (mean; seeds where atc wastes less):

| mechanism | E2-value | E1a |
|---|---|---|
| simulator (934 Mbps) | −7.42 (5/5) | −110.73 (5/5) |
| HTB + migrate (T3) | +11.45 (0/5) | −89.96 (5/5) |
| qdisc in-band, before the fix | +4.13 (0/5) | −86.91 (5/5) |
| qdisc in-band, fixed | −2.99 (5/5) | −102.83 (5/5) |
| qdisc out-of-band | −3.51 (5/5) | −107.79 (5/5) |

- *E2-value:* with the in-band fix, atc now beats fair in every seed (spread −4.0 to −2.0). Out-of-band is slightly better (−4.3 to −3.2). That is 40-47% of the simulator's advantage. atc wastes 38.4 in-band and 37.8 out-of-band, against 33.9 in the simulator (45.5 before the fix, 53.8 on HTB). Out-of-band almost removes the data job's stall (0.07); what is left is the collective's extra stall, the transport overhead found in the attribution.
- *E1a:* atc reaches 93% (in-band) and 97% (out-of-band) of the simulator's advantage over fair.
- *atc vs static_qos and edf in E1a:* the simulator has them nearly tied (atc +1.8 vs static_qos, −0.4 vs edf). On the testbed, atc trails static_qos by +7.5 in-band and +3.3 out-of-band, and edf by +6.3 in-band. Out-of-band, it beats edf by 2.5 (4 of 5 seeds). In E2-value, atc beats both in every seed on every mechanism.
- *Other policies:* on the qdisc (either mode), fair, static_qos and srpt are within 0-10.5 accel-s of the simulator (static_qos in E2-value is the largest gap; it was 24 on HTB). edf in E2-value is the exception: the worse the enforcement, the better edf does (HTB 116, in-band 131, out-of-band 195, simulator 206), because leaky enforcement gives the starved data job bandwidth that edf's strict order would not.
- *Retransmits:* no qdisc drops at all. Out-of-band atc has more retransmits than in-band (E1a 969 vs 326 per run). These are timeouts on flows that wait at a low band, not losses. **Known limitation:** out-of-band mode triggers TCP retransmit timeouts in E1a, because a flow can sit at a low band (inherited from its connection's previous op) long enough to time out before the next epoch's update. Not investigated further.
- *What this says:* the qdisc removes most of the enforcement cost. In E1a almost all of atc's advantage is realized; in E2-value, a bit under half. The rest is transport overhead the fluid model doesn't have (ack round trips, per-chunk acks, TCP dynamics).

**Semantic ladder (RQ2, simulator at 10 Gbps, 10 seeds; `results/tables/LADDER.md`).** Every rung uses the same allocator and fairness floors; only what the scheduler knows changes:
- *L0 network-only:* which ops belong to an event and how many bytes its released ops have left. Key: bytes / B, i.e. weighted SRPT over events with A = 1 and no slack.
- *L1 + role:* op class first (collective > metadata > read), then L0.
- *L2 + slack:* the ATC form with A = 1. Due times are known; metadata uses its batch's due time with no lead; W_e counts released ops only.
- *L3 + accelerators:* L2 with the real A.
- *L4 + dependencies:* full ATC (metadata lead time; unreleased buckets and reads counted in W_e).
- *L5 oracle:* atc_oracle (true due times).

| scenario | L0 | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|---|
| E0 mix | 35.08 | 32.96 | 32.96 | 32.96 | 32.96 | 32.96 |
| E1a | 98.67 | 70.26 | 70.26 | 70.26 | 70.26 | 70.26 |
| E1b | 0 | 0 | 0 | 0 | 0 | 0 |
| E2-slack | 78.21 | 71.66 | 71.66 | 71.66 | 71.66 | 71.66 |
| E2-value | 32.99 | 176.84 | 52.40 | 30.04 | 30.15 | 29.72 |
| E3 static (cost/OPT) | 4.276 | 4.276 | 1.682 | 1.197 | 1.197 | 1.197 |

- *Where the collective is the valuable traffic* (E0 mix, E1a, E2-slack), knowing the role closes the whole L0 → L5 gap. Nothing past L1 changes anything.
- *Where the valuable traffic is data* (E2-value), role is harmful: L1 is the worst rung (it is static_qos). Slack recovers most of that, and A brings it to within 0.3 of the oracle. Network-only L0 happens to do well here because D's reads are smaller than C's buckets. The L0 → L5 gap is only 3.3, so gap shares are not meaningful for this row; read the absolute values.
- *E3 static:* slack closes 84% of the gap and A the other 16%. There are no roles or dependencies in the static model.
- *Dependency information (L4) is untested, not useless.* E1b is the scenario built to need it (large reads gated by metadata), and E1b never stalls under any policy at 10 Gbps, so no rung can show a difference there. In the other scenarios L4 matches L3 within one std (E2-value 30.04 vs 30.15).

**Noise sensitivity (simulator, atc, 10 seeds; `results/tables/NOISE.md`):** each estimate is multiplied by a factor uniform in [1−x, 1+x]. For T_c the factor is drawn per iteration (it moves due times and slack); for A it is drawn once per job. The noise has its own RNG stream, so compute samples don't change.
- E1a: unaffected up to ±25%; +0.4% at ±50% (the collective still ranks first).
- E2-value: within −2.3% to +2.5% of no noise at every level. The worst case, ±50% on both T_c and A, costs +0.7 on average (worst seed +4.4), against a 4.7 advantage over fair_job and 147 over static_qos. Small noise even helps slightly (−0.6), which is within about one std and shows ATC is a heuristic, not an optimum.
- *Conclusion:* ATC's benefit holds under crude estimates. Ordering mostly depends on large differences in A and slack, not on exact values.

## Mixed workload (Nov 30): real-model jobs on the simulator and the testbed

**What:** four *profile-inspired, bandwidth-scaled emulations* of real training jobs (`mixed_jobs` / `CONFIGS['MIXED']` in `sim/run.py`; testbed `tb/conf/mixA`, `mixB`). They are not real training. Each parameter is marked in the code as sourced (published number) or derived (computed or assumed).

| job | what it emulates | A | T_c | network traffic per iteration |
|---|---|---|---|---|
| rn50 | ResNet-50 DDP, 4 nodes x 8 A100 | 32 | 0.123 s (16,621 img/s on 8 A100s, 256 img/GPU) | 4 gradient buckets (102 MB fp32, 25 MB DDP buckets, ring 1.5x) |
| bert | BERT-large phase 1, 8 nodes x 8 A100 | 64 | 1.78 s (4,591 seq/s on 8 A100s; 4 accumulation steps, an extrapolation) | 53 buckets (1.32 GB, ring 1.75x) |
| gpt2 | GPT-2 124M (nanoGPT), 2 nodes (an extrapolation) | 16 | 0.576 s (about 4 days / 600k iterations) | 20 buckets (496 MB, ring 1.0x) |
| vis | ResNet-50 on 1 node, every batch read from remote storage | 8 | 0.123 s | 8 reads of 256 JPEGs x ~108 KB; prefetch Q = 2 |

- *Scaling:* a job's communication/compute ratio is rho = bytes per iteration / (link rate x T_c). T_c is kept and every byte count is multiplied by 934 Mbps / B_ref, so each rho is what it would be on a B_ref per-node NIC. B_ref is the load setting, chosen so both mixes run at total rho ≈ 0.92 (45 Gbps for Mix A, 61 for Mix B). With the corrected ResNet-50 T_c, 50 Gbps would have put Mix A at only 0.83.
- *Mix A:* the four jobs above, B_ref 45 Gbps (rho 0.924).
- *Mix B:* Mix A plus rn50's own ImageNet data path (8 remote reads per batch, Q = 2, next to its collectives), B_ref 61 Gbps (rho 0.917).
- H = 60 s: 487 iterations for rn50 and vis, 34 for bert, 104 for gpt2. Every job completed every iteration in every run, so a policy's cost shows up as wasted accelerator time and finish time, not lost iterations.
- *Runs:* simulator, all 11 policies, 10 seeds; testbed at matched capacity (TBF 979), 5 policies, seeds 0-4, in-band and out-of-band. Tables: `results/testbed/MIX/mixA.md`, `mixB.md`; simulator `results/tables/MIXED.md`. The large raw files (events.csv and the out-of-band update logs) are gzipped (`.csv.gz`; pandas reads them directly).

**Results** (wasted accel-s; "available" is the sum of A x finish time over jobs; simulator over 10 seeds, testbed over 5):

| | Mix A | Mix B |
|---|---|---|
| fair: simulator / in-band / out-of-band | 1701 / 1703 / 1701 (19.0% of available) | 1292 / 1293 / 1290 (15.1%) |
| atc: simulator / in-band / out-of-band | 1076 / 1125 / 1208 (12.9% / 13.4% / 14.3%) | 635 / 730 / 808 (8.1% / 9.1% / 10.0%) |
| static_qos: simulator / in-band / out-of-band | 1197 / 1195 / 1193 | 647 / 760 / 781 |
| atc − fair, paired (seeds won) | sim −625 (10/10), in-band −578 (5/5), oob −493 (5/5) | sim −657 (10/10), in-band −563 (5/5), oob −481 (5/5) |
| atc − static_qos, paired (seeds won) | sim −121 (10/10), in-band −70 (5/5), oob +15 (0/5) | sim −13 (7/10), in-band −30 (4/5), oob +27 (2/5) |

- *Fidelity:* fair on the testbed matches the simulator's total to within 0.3% in both mixes, and every job to within 5 accel-s (2.2%).
- *atc vs fair:* atc wins every seed on every mechanism. In-band realizes 93% (Mix A) and 86% (Mix B) of the simulator's advantage; out-of-band 79% and 73%.
- *Is the gain only from favouring BERT (A = 64)?* Mostly, yes. BERT accounts for 96-98% of atc's saving over fair on the testbed in-band and 89% in the simulator. The other three jobs net out close to even (Mix A in-band −21: rn50 −64, gpt2 −19, vis +62; Mix B in-band −12). atc moves stall from the large-A collective onto the small data job (vis, A = 8), which is exactly what the accelerator-weighted objective rewards. vis's cost is a trade-off bounded by the fairness floor: every backlogged job keeps at least α/N of the link (α = 0.2), so the data job can be slowed but not starved. atc does not slow any one job badly: on the testbed in-band, it has the lowest worst-job slowdown of all five policies in both mixes (Mix A 1.21x vs fair's 1.32x; Mix B 1.11x vs 1.25x). In Mix A, edf is marginally lower out-of-band (1.22x vs 1.23x) and in the simulator (1.19x vs 1.21x). Sweeping α (how much the floor protects small jobs) is future work.
- *atc vs static_qos:* the mixes are mostly collectives, so collective-first priority is already close to right. atc beats static_qos in-band (Mix A 5/5 seeds, Mix B 4/5), but out-of-band it is worse (Mix A +15, 0/5 seeds; Mix B +27, 2/5).
- *In-band is the more robust design.* Out-of-band is worse than in-band here, by about 80 accel-s for atc in both mixes, mostly in BERT (744 vs 666 in Mix A), and it loses to static_qos. Not investigated in detail. The likely cause is the freshness limit of periodic updates: BERT's 53 connections idle about 1.7 s between iterations, so each iteration's buckets start on connections whose flow state has expired or carries an old band: periodic updates go stale on idle connections. Event-triggered updates (sent when an op starts) are future work.
- *Drops:* the qdisc's total buffer is 10,000 packets (about Linux's fq_codel default), ~128 ms at this rate, much deeper than a real switch's. Even so, with about 100 connections sharing the router it overflows. That gives 2,500-4,000 drops per run for fair, static_qos and edf, about 9,000 (Mix A) and 6,500 (Mix B) for atc, and almost none for srpt; the per-flow limit is never hit. Retransmits track the drops. Drops affect all policies, more under atc. Fair still matches the simulator, so drops don't distort it; for atc they may account for part of its remaining gap (not investigated).
- *static_qos in Mix A* matches the simulator's total (1195 vs 1197) but splits it differently between the collective jobs (rn50 176 vs 470, BERT 773 vs 502). Sharing within one band differs between the qdisc (round-robin by job, then flow) and the simulator. Not investigated.

**Run problems:** the router's sshd intermittently dropped new ssh connections during the handshake (probably its limit on unauthenticated connections, filled by internet scanners). Each drop failed a whole run, and the first sweep stopped after 3 failures. Fixes: `tb/run_tb.sh` now retries an ssh command whose connection fails (exit code 255) instead of failing the run, and send0 reuses one authenticated ssh connection per node (ssh multiplexing in send0's `~/.ssh/config`). The sweep then ran with each run retried on its own, and no further retries were needed.

## Limitations

- *Emulated workloads:* the mixed-workload jobs are profile-inspired, bandwidth-scaled emulations, not real training. BERT's 4 accumulation steps and GPT-2 on 2 nodes are extrapolations, and B_ref is the load setting (chosen so both mixes run at total rho ≈ 0.92), not a measured NIC speed.
- *Shallow prefetch buffer (Q = 2) is an assumption.* PyTorch's `prefetch_factor` default of 2 is per DataLoader worker, so real loaders with several workers usually buffer deeper. A deeper buffer would hide more read latency and shrink the data jobs' stalls.
- *Dependency information is untested, not shown useless:* E1b, built to need it, never stalls under any policy.
- *Out-of-band retransmit timeouts in E1a:* a flow can wait at an inherited low band long enough for TCP to time out before the next epoch's update. In the mixes, out-of-band is also worse than in-band. Periodic updates go stale on idle connections; in-band is the more robust design. Event-triggered updates are the likely fix (future work).
- *Router buffer:* the qdisc's 10,000-packet total buffer (~128 ms at this rate) is much deeper than a real switch's, so queueing behaviour differs from a shallow-buffer fabric. In the four-job mixes it still overflows (0.2-0.6% of packets); drops affect all policies, more under atc.
- *Fairness floor not swept:* α = 0.2 throughout; how α trades the large jobs' gain against the small data job's cost is future work.
- *Scale:* one 1 Gbps bottleneck, one router, TCP cubic, fluid-model simulator; the testbed uses 5 seeds per point.
