# CS 740 Plan (v3, after midterm)

## 0. Context and status

Read `docs/proposal.tex` first. Progress-aware network scheduling for heterogeneous AI traffic on a single bottleneck. Costs are wasted accelerator-seconds per compute-gating event, weighted by logical accelerators `A_e`. The proposed policy is the ATC-style index with per-job fairness floors.

Done (midterm, Nov 10; on GitHub):
- Simulator with 11 policies, the brute-force optimum, and 7 tests.
- Experiments E0, E1a, E1b, E2 (drain, slack, value) and E3. Configs and results are in `results/SUMMARY.md`.
- Midterm report submitted (`docs/`).

Not done: everything on the testbed.

Goal now: build the real system from the proposal. Hosts compute bands and mark DSCP, and a Linux router enforces them with HTB. Then run the key scenarios on it, compare with the simulator, and add eBPF-based marking.

## 1. Settled simulator decisions (ask before changing)

- Network: one link, fluid model, exact completions. Allocation is recomputed at every event; 1 ms epoch ticks only for time-dependent policies.
- Jobs:
  - Compute jitter is lognormal with sigma = 0.05.
  - `N_iter = H / T_c`, `H = 10 s`.
  - RNG is seeded per (seed, job index).
  - Bucket k of n is released at fraction (k+1)/n of the backward pass (`f_bwd = 0.6`). All buckets of an iteration form the sync event, due at the end of compute.
- DataLoader:
  - Fetch only while queued + in-flight < Q and in-flight < P.
  - Per batch: 4 KB metadata, then R reads, then `T_pre = 5 ms` preprocessing (the batch keeps its in-flight slot), then the queue.
- Due times follow the proposal and are recomputed at every event and tick. Metadata `d_i = d_e - D_hat`, with `D_hat = read bytes / B`.
- `p_e = W_e / B`, including unreleased reads and buckets.
- Allocator:
  - Floors `min(alpha*B/N, demand_j)` first, by job-local index; the rest by global index.
  - `alpha = 0.2`, `k = 2`.
- crux_like uses all network bytes per iteration and is excluded from E3.
- The minimum stall in tables is `sum_j A_j * N_iter * (last bucket bytes / B)`.

## 2. Output rules

- Configs are dicts in `run.py` (simulator), or key=value files (testbed).
- Each experiment writes one `events.csv` and one `jobs.csv` with `scenario`, `policy` and `seed` columns, plus a simple markdown table in `results/.../tables/`.
- No plots unless I ask.

## 3. Phases

Do the phases in order (Phase S can run any time). Stop after each phase with the end-of-phase summary from CLAUDE.md.

### Phase T0: testbed refresh

- The old CloudLab experiment has probably expired. I will re-instantiate it with `testbed/profile.py` (now Utah m510: one Mellanox ConnectX-3 10 Gb experiment port, so both router links share it as VLANs) and give you the new hostnames.
- Update `testbed/hosts.env`. Re-collect interface names, VLAN ids, kernel and tool versions into `testbed/TESTBED.md`. IPs stay the same.
- Set up passwordless ssh from send0 to router and recv0, so you can run commands on them yourself. Give me the one or two lines to run once if it needs my forwarded key.
- Start `docs/NOTES.md`.

### Phase T1: router enforcement (bash)

`testbed/setup_host.sh` (send0, recv0):
- Find the experiment interface by IP.
- `ip route replace` to the other subnet via the router.
- Install `iperf3` and build tools with `DEBIAN_FRONTEND=noninteractive`.

`testbed/setup_router.sh`:
- Set `ip_forward=1`.
- Find the linkB VLAN interface (the one holding 10.10.2.1) and its physical parent by IP.
- Set MTU 1500 on all experiment VLAN interfaces (all three nodes). Leave physical ports as they are.
- Run `ethtool -K ... tso off gso off gro off` on the linkB interface and its physical parent. Also turn off GRO on the linkA interface, and LRO (plus rx-gro-hw, if listed) on the physical port(s). Save the `ethtool -k` output.
- Copy scripts to router and recv0 and pull outputs back over ssh from send0. Raw outputs go in `results/testbed/T1/`.

`testbed/tc_tree.sh <rate> <alpha> <njobs>` on the router's linkB VLAN interface:
- HTB root, with a default class for unmarked traffic.
- Per-job class: `rate = alpha*rate/njobs`, `ceil = rate`.
- Per (job, band) leaf: tiny rate, `ceil = rate`, `prio = band`, `fq_codel` qdisc.
- DSCP = (job << 3) | band, job 1..7, band 0..7 (0 highest). TOS byte = DSCP << 2.
- Filters: `u32 match ip dsfield`.
- Class minors are hex. Use a collision-free scheme and document it in the script header.
- Set `quantum` explicitly.
- Never touch the control interface or the physical port.

Validation with iperf3 (`-S <tos>`). Save the raw JSON and `tc -s class show` output, with one simple table per test.
- **v1:** one unmarked flow. Expect ~1 Gbps.
- **v2:** two jobs in a low band, alpha = 0.5, job 1 with 8 flows and job 2 with 1 flow. Each job should get at least its floor.
- **v3:** job 1 in band 0, job 2 in band 7, alpha = 0.2. Expect job 1 ~ B - G_2 and job 2 ~ G_2. If HTB does not behave this way, stop and report. Don't redesign.

### Phase T2: C runtime (C, Makefile, in `tb/`)

`receiver.c` (recv0):
- epoll server.
- Each connection carries a sequence of pieces: a 16-byte header {op_id, bytes}, then the payload.
- After a piece's full payload, it replies with an 8-byte ack.

`worker.c` (send0), one process per job:
- Reads a key=value job config: A, T_c, f_bwd, buckets, Q, P, R, read/meta bytes, T_pre, N_iter, seed.
- Same job model as the simulator:
  - Compute is emulated with timers.
  - Gradient buckets are released during the backward pass and form the sync event.
  - DataLoader pipeline: metadata, then reads, then T_pre, then the queue.
- Single-threaded event loop (epoll + timerfd). Non-blocking sockets.
- A pool of persistent TCP connections per job to recv0. An op takes a free connection and sends its payload as 64 KB chunks, each framed as its own piece {op_id, bytes}; the op completes when all its bytes are acked.
- Before each chunk and every epoch, recompute the op's band (T2 decision, used from T3 on: rank bands + migrate on promotion):
  - A demotion re-marks the op's connection in place (`setsockopt(IP_TOS)`); demotion never reorders.
  - A promotion moves the op's remaining chunks, at the next chunk boundary, to a free pooled connection marked with the new band. The old connection delivers what it holds and is freed when acked. The pool is twice the number of ops that can be active at once.
- `B` in the worker (p_e, metadata lead, slack) is the measured goodput, ~934 Mbps, not the 1 Gbps shaping rate.
- `net.ipv4.tcp_slow_start_after_idle = 0` on send0, so pooled connections stay warm.
- All timing is taken on send0, so no clock sync is needed.
- Logs per gating event: due, completion, stall, A. It computes wasted accel-s exactly as the simulator does.

`bands.c`, shared by all workers. Policy is a command-line flag. Every policy uses the same enforcement; only the band function differs.
- `fair`: every op in band 7.
- `static_qos`: collective 0, metadata 1, read 2.
- `srpt`: bands by remaining bytes (controller ranking, as for edf and atc).
- `edf`: bands by due time `d_i` (earliest first, the same order as the simulator's edf).
- `atc`: the ATC index from the proposal, mapped to bands by the controller's thresholds.

`controller.c` (send0):
- Workers publish each active op's (index, remaining bytes) into a shared-memory table.
- Every 10 ms epoch, the controller computes `p_bar` and 7 cut points over the active ops' ranking keys (ATC index for atc, -remaining bytes for srpt, -due time for edf) and publishes them. Workers read them when computing bands.
- Rank bands (T2 decision): the op at rank r gets band min(r, 7); each cut point sits halfway between the two neighbouring ops it separates. With no active ops, every new op gets band 0.
- Note for the report: across hosts, this would be a network controller. Shared memory is used because all workers run on one host.

`run_tb.sh`:
- Sets up `tc_tree.sh` for the scenario's job count.
- Starts receiver, controller and workers.
- Collects CSVs into `results/testbed/<exp>/`.

Sanity checks before experiments:
- One worker alone with a collective-only job gives stall ~ minimum stall.
- `tc -s class show` shows bytes landing in the expected (job, band) classes.

### Phase T3: testbed experiments vs simulator

- The testbed bottleneck is 1 Gbps. Scale all bytes by 0.1 relative to the simulator configs; keep T_c, A, Q and P.
- Also run the simulator with the same scaled configs at `B` = the testbed's measured goodput (~934 Mbps, T1 v1), so both see the same capacity.
- Testbed `fair` shares per job (HTB per-job classes), so it is compared with the simulator's `fair_job`.
- Testbed settings, fixed by the T2 diagnostics and the same for every policy: rank bands + migrate on promotion, worker `B` = 934 Mbps, receiver `TCP_WINDOW_CLAMP` = 128 KB, epoch 10 ms (`tb/conf/*/scenario.conf`).
- Scenarios: E0 (alone + mix), E1a, E2-slack, E2-value. Policies: fair, static_qos, srpt, edf, atc. 5 seeds each.
- Table per scenario:
  - Testbed wasted accel-s (mean ± std) next to the simulator value for the same policy.
  - Collective and data split.
  - TCP retransmits per run (from `ss -ti` or `/proc/net/netstat` deltas on send0).
- Report honestly where the testbed and simulator disagree, and why if known (TCP ramp-up, reordering on band change, HTB burst behavior). Don't tune to match.

### Phase Q: per-flow priority qdisc (kernel module, router only)

Full spec: `docs/QDISC_SPEC.md`. A mechanism experiment, not a policy change. HTB fixes priority per queue, so a queued packet can't be promoted. The T3 attribution tied about two thirds of the classified pre-stall delay to blocked promotions or stranded packets.
- `tb/kmod/sch_atcq.c` (kernel 5.15): per-flow FIFOs keyed by 5-tuple. The dequeue order is:
  - per-job fairness floors (credit-based), first;
  - then the best current band, round-robin by job and then by flow;
  - always the chosen flow's head packet.

  The qdisc sits under a TBF parent at 1 Gbps on the router's linkB VLAN interface. Queues are bounded, with tail drop and stats.
- Band source (module param `oob`): in-band (the newest packet's DSCP), or out-of-band (controller updates through a router agent, with generation numbers; DSCP sets only a new flow's starting band).
- Workers re-band in place with no migration (`bands=rank`). Everything else stays at T3 settings.
- Follow the spec's build order, and stop if a step fails. If the router crashes, stop and report; don't reload a broken module.
- Experiments:
  - E2-value first: fair, static_qos and atc, seeds 0-4, both modes, next to T3 and the simulator. Stop and report.
  - Then E1a and E0 mix with all five policies.
  - Then repeat the D stall attribution on the qdisc.
- Report paired per-seed differences against fair, and promotion latency per mode.
- Done (Nov 30). TBF is calibrated to 979 Mbit (934 Mbps goodput, matching HTB), frozen in `tb/conf/*/scenario.conf`; the 1 Gbps runs are kept separately. Matched-capacity runs are in-band (E2-value, E1a, E0 mix); out-of-band was run at 1 Gbps (E2-value). Results and known limitations: `docs/NOTES.md`, `results/testbed/Q/`.
- **Implementation frozen after Phase Q** (Dec 3 presentation): no new policies, kernel features or tuning.

### Phase T4 (optional): eBPF DSCP marking

- `tb/bpf/mark.bpf.c`: a tc clsact egress program on send0's linkA VLAN interface (the one holding 10.10.1.10, where packets are plain IP).
  - It looks up a pinned BPF hash map keyed by the TCP 4-tuple, giving the DSCP value.
  - It rewrites the TOS byte and fixes the IP checksum (`bpf_l3_csum_replace`).
- Workers get a `--mark=bpf` mode: instead of `setsockopt`, they update the map entry for the connection through libbpf. This needs root.
- Install clang, llvm, libbpf-dev, bpftool and kernel headers as needed (kernel 5.15). Add a loader script and a detach script; both must be safe to rerun.
- Validation:
  - Packet capture (`tcpdump -v` on the router) shows the expected DSCP.
  - `tc -s class show` matches the setsockopt mode.
- Experiment: rerun E2-value and E1a with `--mark=bpf`. Compare wasted accel-s, retransmits, and the cost of a band update (setsockopt vs map update, measured in the worker).
- Note (measured in T2, `results/testbed/T2/tos_probe/`): setsockopt(IP_TOS) takes effect when each packet is transmitted, so data already queued in the socket and retransmissions both get the op's current band. Under both modes, only packets already handed to the qdisc/NIC keep the old band. eBPF marking therefore does not differ here; compare the two modes on band-update cost and results.

### Phase S: simulator regime sweep (any time, Python)

- Start from E2-value. Sweep the data job's Q in {1, 2, 3, 4, 6, 8} and the accelerator ratio A_D / A_C in {1/8, 1/4, 1/2, 1, 2, 4, 8}, keeping rho ~ 1.0.
- Policies: atc, static_qos, edf, fair_flow. 5 seeds.
- Output: one table where each cell is atc's wasted accel-s divided by static_qos's, plus a raw CSV. No plot unless I ask.

## 4. Testbed safety

- Never modify the control network interface (the one holding the public IP used for ssh) on any node.
- Shape only on the router's linkB VLAN interface. Never attach qdiscs to the physical port.
- Kernel modules (Phase Q) load only on the router. Keep a recovery script that restores the HTB setup. If the router crashes, stop and report; don't keep reloading a broken module.
- Find interfaces by IP, never by name. Scripts must be safe to rerun.
- Don't run heavy simulator sweeps while testbed experiments run.