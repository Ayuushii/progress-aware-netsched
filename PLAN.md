# CS 740 Midterm Plan (report due Nov 10, 2026)

## 0. Context

Read `docs/proposal.tex` first. Project: progress-aware network scheduling for heterogeneous AI traffic on a single controlled bottleneck. The unit of cost is a compute-gating event, weighted by logical accelerators `A_e`, measured in wasted accelerator-seconds. The proposed policy is the preemptive ATC-style index in the proposal, plus per-job fairness floors `G_j = min(alpha*B/N, demand_j)`.

Midterm goals:
1. A discrete-event simulator with the proposed policy and the baselines.
2. First results for experiments E0 to E4 (E5 only if time allows).
3. A CloudLab skeleton: a routed single-bottleneck topology with HTB + DSCP enforcement, validated with iperf3.

Out of scope for now (leave hooks only if cheap): checkpoint extension, semantic ladder, noisy/stale estimate sweeps, Gloo/MPI traffic, the centralized controller.

## 1. Working rules

- Python 3.10+, stdlib + numpy + pandas + pyyaml. No simpy. matplotlib only if I ask.
- Simple, readable code in small modules. Minimal comments. No speculative abstractions.
- Every run takes a seed and is deterministic.
- Work phase by phase. Run tests before moving on. At the end of each phase, print a short summary of what was done and what is next, then stop for my review.
- Ask before changing any modeling decision written in this plan. If something here is wrong or ambiguous, say so instead of silently picking.
- Outputs are raw CSV logs plus simple markdown tables. No polished report, no plots unless I ask.

## 2. Repo layout

```
CLAUDE.md         # standing rules (read automatically)
README.md
PLAN.md
docs/proposal.tex
sim/
  model.py        # Job, Op, GatingEvent dataclasses
  engine.py       # fluid single-link event loop
  workload.py     # job generators and scenario builders
  policies.py     # index functions + allocator + fair-share baselines
  metrics.py
  offline_opt.py  # brute-force optimum for small static instances
  run.py          # CLI, e.g. python -m sim.run --exp E1a --seeds 10
  configs/        # one yaml per experiment
tests/
testbed/
  profile.py      # CloudLab profile (done)
  hosts.env       # ssh hosts + experiment IPs (done)
  TESTBED.md      # testbed fact sheet (done, read before section 5)
  setup_host.sh
  setup_router.sh
  tc_tree.sh
  sender.py
  validate/
results/
  raw/<exp>/
  tables/<exp>.md
  SUMMARY.md
```

## 3. Simulator

### 3.1 Network model

- One bottleneck link with capacity `B` (default 10 Gbps = 1.25e9 bytes/s).
- Fluid model: each active op `i` gets rate `r_i`, with `sum(r_i) <= B` and an optional per-op cap (default `B`). Rates are constant between events, so completion times are exact.
- Events: op release, op completion, compute phase end, CPU preprocessing done, and a scheduler epoch tick (default 1 ms, so the time-dependent ATC index can reorder between other events).
- Recompute the allocation at every event. Advance time to `min(next heap event, earliest op completion under current rates)`.

### 3.2 Jobs, operations, gating events

Job `j` has `A_j` logical accelerators, `N_iter` iterations, mean compute time per iteration `T_c`, and backward fraction `f_bwd` (default 0.6). The true compute time of each iteration is `T_c * lognormal(0, sigma)` (default `sigma = 0.05`).

Iteration loop:
1. At the start of iteration `n`, the job needs batch `n` in its DataLoader queue. If it is missing, the job waits (data-starvation stall).
2. Pop the batch and compute for the sampled duration. Gradient buckets are a list of `(bytes, frac)`. Bucket `k` is released at `start + (1 - f_bwd)*T + frac_k*f_bwd*T`. Each bucket is one op. All buckets of iteration `n` form gating event `sync_n`, due at the end of compute.
3. At the end of compute, wait until `sync_n` completes (exposed-collective stall). Then start iteration `n+1`.

A job with no collective bytes skips step 3. A job with no data I/O always has batches available.

DataLoader per job: queue capacity `Q` (default 4), prefetch concurrency `P` (default 2 batches in flight), initial queue depth `q0` (default `Q`). Pipeline per batch:
- one metadata op (default 4 KB, can be disabled), then
- on its completion, `R` read ops, then
- once all reads finish, CPU preprocessing `T_pre` (off-network, not contended), then
- the batch enters the queue.

All ops of batch `n` belong to gating event `batch_n`, with weight `A_j`.

Due times the proposed system sees (estimates):
- `sync_n`: `d = iteration start + T_c` (mean, not the sampled value).
- `batch_n`: estimated start of iteration `n` = now + remaining compute of the current iteration + `(n - current_iter - 1) * T_c`. This ignores future stalls. Then `due_net = that - T_pre`.
- Read ops: `d_i = due_net`.
- Metadata op: `d_i = due_net - D_hat`, where `D_hat = (total read bytes of the batch) / B` (nominal full-rate downstream time).

Oracle due times (for `atc_oracle`): the same formulas, but with the actual sampled compute times instead of `T_c`.

Event service for the index: `p_e = W_e / B`, where `W_e` is all remaining bytes needed to satisfy event `e`, including reads not yet released. A metadata op therefore sees the full downstream work of its batch.

Ground truth: `wasted_j += A_j * (time job j waits at any gate)`, logged separately for collective stalls and data stalls.

### 3.3 Allocation

Index-based allocator, shared by all priority policies:
1. Active jobs are jobs with at least one released, incomplete op. Let `N` be their count. `floor_j = min(alpha*B/N, demand_j)`, where `demand_j` is the sum of caps of job `j`'s active ops.
2. For each job, pour `floor_j` into its own ops in descending index order (each up to its cap).
3. Pour the remaining capacity into all ops in global descending index order.
4. Break ties by earlier release, then op id.

Fair-share baselines do not use an index:
- `fair_flow`: processor sharing over active ops (max-min with caps). This is what TCP roughly does.
- `fair_job`: max-min across jobs, processor sharing within a job.

### 3.4 Policies

Higher index is served first. `t` is now, `b_i` is remaining op bytes, `p_i = b_i/B`.

| name | index | info used |
|---|---|---|
| fair_flow | (no index) | none |
| fair_job | (no index) | job id |
| srpt | `-b_i` | none |
| edf | `-d_i`, tie-break srpt | deadlines (PDQ-style) |
| static_qos | class rank: collective 3, metadata 2, read 1, other 0; FIFO within a class | class |
| safs_like | ops whose event is bubble-imminent (`d_i - t - p_i <= 0`) first, by edf; then collectives before I/O | bubble awareness, no `A` (approximation of SAFS's goal; I will refine it after rereading the paper) |
| crux_like | static per-job priority `A_j * T_c / (collective bytes per iteration / B)`; FIFO within a job | job-level GPU intensity (approximation) |
| coflow | `1 / W_e` (Varys-style smallest event first, equal job weights) | event grouping |
| atc_noslack | `A_e / p_e` (k -> infinity) | A + grouping |
| atc | `A_e/p_e * exp(-max(0, d_i - t - p_i) / (k * p_bar))`, estimated due times | all |
| atc_oracle | same as atc, oracle due times | all + ground truth |

`p_bar` is the mean remaining service `b_i/B` over currently active ops. Default `k = 2`, `alpha = 0.2`.

### 3.5 Offline optimum (small static instances)

Static instances: `n` events (n <= 8), each with 1 to 3 ops, all released at `t = 0`, with random `A_e`, `d_e`, and bytes. Cost = `sum A_e * max(0, C_e - d_e)`. With equal release times preemption does not help, so OPT is the best permutation of events, each served contiguously at full rate. Brute force all permutations.

Run every policy on the same instance through the engine in a static mode (ops + events, no jobs, `alpha = 0`) and compare the costs.

### 3.6 Tests (must pass before any experiment)

- A single op of `b` bytes alone completes at `b/B` under every policy.
- Two ops with `b = 1`, `B = 1`, `d = 0`, `A = 1`: `fair_flow` costs 4; `srpt` and `atc` cost 3 (sharing vs sequential).
- Gating: an event whose 3 ops each finish 10 ms late costs `A * 10 ms`, not `A * 30 ms`.
- `sum(r_i) <= B` at every allocation, and floors are honored when `alpha > 0`.
- OPT <= every policy on 50 random static instances.
- No contention: one job alone gives identical wasted time under every policy.

## 4. Experiments

Defaults: `B = 10 Gbps`, epoch 1 ms, `alpha = 0.2`, `k = 2`, `sigma = 0.05`, 10 seeds. For every config, compute and report offered load `rho = sum_j (network bytes per iteration_j / T_c_j) / B`. The numbers below are starting points: adjust bytes so `rho` hits the target, and record what you changed.

- **E0 (control).** Each job type alone, then a 2-job mix at `rho ~ 0.4`. Hypothesis: identical results alone, near-identical at low load.
- **E1a (size vs value).** Job L: `A = 64`, `T_c = 200 ms`, 4 buckets x 25 MB spread over backward, no data I/O. Job S: `A = 8`, `T_c = 50 ms`, 8 x 2 MB reads per batch, `Q = 4`, metadata on. Target `rho ~ 1.0`. Hypothesis: srpt favors S's small reads and stalls L's 64 accelerators.
- **E1b (metadata gating).** Job M: `A = 32`, 4 KB metadata gating 4 x 16 MB reads, `Q = 2`. Job K: `A = 8`, bulk 64 MB reads per batch, `Q = 8`. Target `rho ~ 1.0`. Hypothesis: the dependency-derived metadata deadline matters.
- **E2 (dynamic priority reversal).** Job C: `A = 32`, collective-heavy. Job D: `A = 32`, data-heavy, starting at `q0 = 8`, with supply below consumption under contention. Log a per-epoch timeseries for `atc`, `static_qos`, and `fair_flow`: D's queue depth, D's rate share, and the max index of C's and D's ops. Hypothesis: static_qos starves D once the queue drains, while atc flips priority.
- **E3 (OPT gap).** 200 random static instances, `n` in {4, 6, 8}. Per policy, report the mean and p95 of `cost/OPT`, plus the fraction of instances where the policy equals OPT. Exclude `OPT = 0` instances from the ratio and report their count separately.
- **E4 (mixed workload, headline).** 6 jobs, `A` in {8, 16, 32, 64}, a random mix of collective-heavy, data-heavy, and both, `T_c` in [50, 300] ms, `rho` in {0.6, 0.9, 1.2}, 10 seeds. Table columns: total wasted accel-s (mean +- std), normalized to fair_flow, collective vs data stall breakdown, max per-job slowdown vs running alone, and Jain's index over per-job slowdown.
- **E5 (only if time).** `alpha` sweep {0, 0.1, 0.2, 0.4, 0.7, 1.0} and `k` sweep {0.5, 1, 2, 4, inf} for atc, on E4 at `rho = 0.9`.

Outputs per experiment:
- `results/raw/<exp>/<policy>_s<seed>_events.csv`: one row per gating event, with job, type, A, due, completion, stall, cost.
- `results/raw/<exp>/<policy>_s<seed>_jobs.csv`: per-job summary.
- `results/tables/<exp>.md`: a simple table plus the config dump and `rho`.
- E2 also writes `results/raw/E2/<policy>_timeseries.csv`.

## 5. CloudLab skeleton

Read `testbed/TESTBED.md` first. It has the real interface names, IPs, versions, and gotchas for the current experiment (3 Utah m510 nodes).

Summary: send0 (10.10.1.10) -> router (10.10.1.1 | 10.10.2.1) -> recv0 (10.10.2.10). All contended traffic flows send0 -> recv0. The bottleneck is the router's egress on its linkB VLAN interface (the one holding 10.10.2.1), shaped to 1 Gbps, well below the 10 Gbps NIC so the sender can always overdrive it.

Multiple jobs run as separate processes on send0, distinguished only by DSCP marking. The receiver runs one iperf3 server or receiver process per job, on separate ports. Roles (storage, peers, workers) are logical: only the bytes crossing the bottleneck matter.

Claude Code runs on one of the CloudLab nodes (VS Code Remote-SSH). Testbed scripts reach every node over ssh using `testbed/hosts.env`, including the node Claude Code is on, so they work from anywhere. All scripts must be idempotent (safe to rerun). Do not run heavy simulator sweeps while T2 validation is running: they share CPU with the testbed.

### T0: setup scripts

`setup_host.sh` (send0, recv0):
- Find the experiment interface by IP (never hardcode names; VLAN ids change on re-instantiation).
- `ip route replace` a route to the other subnet via the router (send0: 10.10.2.0/24 via 10.10.1.1; recv0: 10.10.1.0/24 via 10.10.2.1).
- Install `iperf3` (not preinstalled) with `DEBIAN_FRONTEND=noninteractive`, so its daemon prompt doesn't hang the script.

`setup_router.sh`:
- Set `net.ipv4.ip_forward=1`.
- Find the linkB VLAN interface and its physical parent by IP.
- Install `iperf3` the same way.
- Run `sudo ethtool -K <iface> tso off gso off gro off` on both the linkB VLAN interface and its physical parent, so the qdisc sees MTU-sized packets. Save `ethtool -k` for both into the raw outputs.

Finish T0 with a connectivity check: `ping -c 3 10.10.2.10` from send0, and `traceroute` or `ip route get` showing the path goes via 10.10.1.1.

### T1: `tc_tree.sh <rate> <alpha> <njobs>` on the router's linkB interface

- HTB root `1:`, with `default` pointing to a catch-all class for unmarked traffic at the lowest priority.
- `1:1` with `rate = ceil = <rate>`.
- Per job `j` (1..njobs): job class with `rate = alpha*rate/njobs`, `ceil = rate`.
- Per (job, band `b` in 0..7): leaf with a tiny `rate` (e.g. 1mbit), `ceil = rate`, `prio b` (band 0 is highest). Leaf qdisc is `fq_codel`.
- tc class minors are hex. Use a collision-free scheme (e.g. job `j` -> `1:j00`, leaf -> `1:j0(b+1)`) and document it in the script header.
- Set `quantum` explicitly to avoid HTB r2q warnings.
- DSCP encoding: `dscp = (job << 3) | band`, with job 1..7 and band 0..7. TOS byte = `dscp << 2`. Filters: `u32 match ip dsfield <tos> 0xfc` -> leaf.
- Add a `tc -s class show` dump helper. Save dumps as raw outputs.

### T2: validation

Save raw `iperf3 --json` output and the tc dumps. Make one simple table per test.

- **v1 cap.** One unmarked flow send0 -> recv0 for 20 s. Expect ~1 Gbps.
- **v2 floors.** Two jobs, both in a low band, `alpha = 0.5`. Job 1 runs 8 parallel flows, job 2 runs 1 flow. Expect each job to get at least its floor, not a per-flow split.
- **v3 priority borrowing.** Job 1 in band 0, job 2 in band 7, `alpha = 0.2`. Expect job 1 ~ `B - G_2` and job 2 ~ `G_2`. If HTB does not respect `prio` across job parents, stop and report. Do not redesign.
- **v4 band change mid-flow.** `sender.py` sends 1 MB chunks over one TCP connection and switches `IP_TOS` between band 0 and band 7 every N chunks, while a competing low-band flow runs. Log per-second throughput and retransmits (from `ss -ti`) to measure the reordering cost.

`sender.py` stays minimal: a socket, `setsockopt(IPPROTO_IP, IP_TOS, ...)`, a chunk loop, and a receiver that logs timestamps. It is the seed for the emulated workers later.

## 6. Schedule

- **Sun Nov 8:** I instantiate CloudLab. You do section 3 (simulator, policies, tests).
- **Mon Nov 9:** E0 to E3 in the morning. E4 and CloudLab T0 to T2 in the afternoon. E5 in the evening if time allows.
- **Tue Nov 10:** I write the report.

If behind, cut in this order: E5, then v4, then E4 down to one `rho` value. Must-haves: tests, E0, E1a, E3, and v1 to v3.

## 7. Handoff for the report

Write `results/SUMMARY.md` covering:
- For each experiment: the config, `rho`, the table, and 2 to 3 lines of factual observations from the numbers (no interpretation beyond them), plus anything surprising or broken.
- Testbed: the validation tables and current status.
- A list of every deviation from this plan.