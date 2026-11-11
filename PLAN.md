# CS 740 Midterm Plan (v2, Nov 10)

## 0. Context

Read `docs/proposal.tex` first. Progress-aware network scheduling for heterogeneous AI traffic on a single bottleneck. The unit of cost is a compute-gating event, weighted by logical accelerators `A_e`, measured in wasted accelerator-seconds. The proposed policy is the ATC-style index in the proposal, with per-job fairness floors.

Midterm deliverables (due today):
1. Simulator and tests: done.
2. Results: E0, E1a, E3 (must). E1b and E2 if time. E4 and E5 after the midterm unless I ask.
3. Testbed skeleton: v1 to v3 with bash, tc and iperf3. No C code for the midterm.

## 1. Status

Phase 1 is done: `sim/` (engine, model, policies, offline_opt, workload, metrics). Tests: `python3 -m unittest tests.test_sim`.

Progress as of Nov 10 (results, configs and every deviation are in `results/SUMMARY.md`):
- Tests: 7/7 pass. This includes `test_batch_dues_refreshed`, which confirmed that batch due times are recomputed at every event and epoch tick. No fix was needed.
- Phase 2a is done and reviewed: E0, E1a and E3 (200 instances per n, 600 total; static_qos labelled "FIFO (no classes in static mode)"; crux_like excluded).
- Phase 2b is done: E1b, plus E2 with three scenarios:
  - drain: as in §4, Q = q0 = 8.
  - slack: D has 10 x 4 MB reads, Q = q0 = 2, rho ~0.96.
  - value: C has A = 8; D has A = 64, T_c = 25 ms, Q = q0 = 2, 4 x 3.125 MB reads; rho 1.04.
- Decisions made in review:
  - E1b, E2-drain and E2-slack are kept as valid findings. They show no data stalls, so atc and static_qos tie.
  - E2-value was a single run, with no further tuning. It separates the policies: atc wastes 0.829x fair_flow, static_qos 4.863x.
  - Don't change H, q0 or E2-drain.
- Reproduce with `python3 -m sim.run --exp <E0|E1a|E1b|E2|E3>`. Each run takes 15-90 s. Outputs go to `results/raw/<exp>/` and `results/tables/<exp>.md`.
- Next: §5 testbed skeleton (T0 setup scripts, T1 `tc_tree.sh`, T2 v1-v3). Not started.

## 2. Settled decisions (ask before changing any of these)

Network
- One link, `B = 10 Gbps`, fluid model, exact completion times.
- Allocation recomputed at every event. 1 ms epoch ticks only for time-dependent policies (edf, safs_like, atc, atc_oracle).

Jobs
- `A_j`, `T_c`, `f_bwd = 0.6`, compute jitter lognormal with `sigma = 0.05`.
- `N_iter = H / T_c`, `H = 10 s`.
- RNG seeded per (seed, job index), so a job gets the same samples alone or in a mix.
- Bucket k of n released at fraction (k+1)/n of the backward pass. All buckets of an iteration form the sync event, due at the end of compute.

DataLoader
- `Q = 4`, `P = 2`. Start a fetch only while queued + in-flight < Q and in-flight < P.
- Per batch: 4 KB metadata, then R reads, then `T_pre = 5 ms` preprocessing (the batch holds its in-flight slot), then the queue.

Due times and service
- As in the proposal. Metadata `d_i = d_e - D_hat`, with `D_hat = read bytes / B`.
- **Check:** batch due times must be recomputed at every event and epoch tick, not only at fetch. Verify this and fix it if needed, before any experiment.
- `p_e = W_e / B`. `W_e` includes reads and buckets not yet released.

Allocator
- Floors first: `min(alpha*B/N, demand_j)` per job, poured into that job's ops by index.
- Then the remainder by global index.
- Defaults: `alpha = 0.2`, `k = 2`.

Policies (11)
- fair_flow, fair_job, srpt, edf, static_qos
- safs_like: urgent ops first by EDF, then collectives, then EDF. This is an approximation that I will check against the SAFS paper.
- crux_like: `A_j * T_c / (all network bytes per iteration / B)`. Excluded from E3 (static mode has no jobs).
- coflow: `1 / W_e`
- atc_noslack, atc, atc_oracle

Reporting
- Minimum possible stall: `sum_j A_j * N_iter * (last bucket bytes / B)`, or the op cap instead of B if a cap is set. Report it as a separate line in each table.

E3 static instances
- A from {8, 16, 32, 64}, 1 to 50 MB per op, due times uniform up to the total work time.
- OPT by brute force over event orders.

## 3. Outputs

- Experiment configs are Python dicts in `run.py`. No YAML.
- Per experiment:
  - `results/raw/<exp>/events.csv` and `results/raw/<exp>/jobs.csv`, with `policy` and `seed` columns.
  - `results/tables/<exp>.md`: a simple table plus the config and rho.
  - E2 also writes `results/raw/E2/timeseries.csv`.
- No plots.

## 4. Experiments

Defaults: 10 seeds. Report offered load rho for every config. If you change bytes to hit a rho target, log the change in the table file.

Phase 2a (do these, then stop and show me the tables):
- **E0 (control).** Each job type alone, then a 2-job mix at rho ~ 0.4. Expect equal results across policies.
- **E1a (size vs value).**
  - Job L: A = 64, T_c = 200 ms, 4 x 25 MB buckets, no data I/O.
  - Job S: A = 8, T_c = 50 ms, 2 MB reads, Q = 4, metadata on.
  - Reach rho ~ 1 by increasing S's number of reads R. Keep each read at 2 MB.
- **E3 (OPT gap).** 200 static instances, n in {4, 6, 8}.
  - Per policy: mean and p95 of cost/OPT, plus the fraction of instances where it equals OPT.
  - Exclude OPT = 0 instances from the ratios and report their count.

Phase 2b (only after I review 2a):
- **E1b (metadata gating).**
  - Job M: A = 32, 4 KB metadata gating 4 x 16 MB reads, Q = 2.
  - Job K: A = 8, 64 MB bulk reads, Q = 8.
  - Target rho ~ 1.
- **E2 (priority reversal).**
  - Job C: A = 32, collective-heavy.
  - Job D: A = 32, data-heavy, starting at q0 = 8.
  - Timeseries for atc, static_qos and fair_flow: D's queue depth, D's rate share, and the max index of C's and D's ops.

After the midterm: E4 (mixed workload) and E5 (alpha and k sweeps).

## 5. Testbed skeleton

Facts are in `testbed/TESTBED.md`. Topology: send0 (10.10.1.10) -> router -> recv0 (10.10.2.10). The bottleneck is the router's linkB VLAN interface, shaped to 1 Gbps.

SSH: try `ssh -o BatchMode=yes` to the router once. If it fails (your shell may not see my forwarded key), write the scripts and give me the exact commands to run on each node.

T0 `setup_host.sh` (send0, recv0) and `setup_router.sh`:
- Find interfaces by IP.
- `ip route replace` to the other subnet via the router.
- Install iperf3 with `DEBIAN_FRONTEND=noninteractive`.
- Router only: `ip_forward=1`, and `ethtool -K ... tso off gso off gro off` on the linkB VLAN interface and its physical parent.
- Check: `ping 10.10.2.10` from send0.

T1 `tc_tree.sh <rate> <alpha> <njobs>` on the router's linkB VLAN interface:
- HTB root with a default class for unmarked traffic.
- Per-job class: `rate = alpha*rate/njobs`, `ceil = rate`.
- Per (job, band) leaf: tiny rate, `ceil = rate`, `prio = band`, `fq_codel` qdisc.
- DSCP = (job << 3) | band, job 1..7, band 0..7. TOS byte = DSCP << 2.
- Filters: `u32 match ip dsfield`.
- Class minors are hex. Use a collision-free scheme and document it in the script header.
- Set `quantum` explicitly.

T2 validation with iperf3 (`-S <tos>`). Save the raw JSON and `tc -s class show` output. One simple table per test.
- **v1:** one unmarked flow. Expect ~1 Gbps.
- **v2:** two jobs, low band, alpha = 0.5, job 1 with 8 flows and job 2 with 1 flow. Each job should get at least its floor.
- **v3:** job 1 in band 0, job 2 in band 7, alpha = 0.2. Expect job 1 ~ B - G_2 and job 2 ~ G_2. If not, stop and report.

After the midterm: `sender.c` and `receiver.c` (C, Makefile), v4 (mid-flow band change), and the emulated workers.

## 6. Report handoff

`results/SUMMARY.md`:
- Per experiment: the config, rho, the table, and 2 to 3 factual lines.
- Testbed status.
- A list of deviations from this plan.