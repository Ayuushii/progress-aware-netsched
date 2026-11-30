# Midterm results summary (Nov 10, 2026)

All numbers come from the fluid simulator (`sim/`), with B = 10 Gbps, alpha = 0.2, k = 2, epoch 1 ms, sigma = 0.05, H = 10 s (N_iter = H / T_c), and 10 seeds. Costs are wasted accelerator-seconds, given as the mean ± std over seeds.

The "minimum stall" is the smallest possible stall, `sum_j A_j * N_iter * (last bucket bytes / B)`. "Above min. stall norm." is (wasted - minimum stall) divided by fair_flow's (wasted - minimum stall).

Full tables, with the collective/data split, per-job columns and config dumps, are in `results/tables/<exp>.md`. Raw data is in `results/raw/<exp>/events.csv` and `results/raw/<exp>/jobs.csv`, plus `E3/costs.csv` and `E2/timeseries.csv`.

Tests: `python3 -m unittest tests.test_sim` runs 7 tests, and all pass. They are the six PLAN tests plus one checking that due times are recomputed at every event and epoch tick.

## E0: control

Config:
- coll: A = 64, T_c = 200 ms, 4 x 12.5 MB buckets.
- data: A = 8, T_c = 50 ms, 4 KB metadata + 6 x 2 MB reads, Q = 4.
- both: A = 32, T_c = 100 ms, 4 x 5 MB buckets + 4 KB metadata + 4 x 2 MB reads, Q = 4.

Alone (rho = 0.200 / 0.192 / 0.224): every policy gives the same result, which equals the minimum stall. That is 32.000 (coll), 0.000 (data) and 12.800 (both), all with std 0.

Mix of coll + data, rho = 0.392, minimum stall 32.000:

| policy | wasted | above min. stall norm. |
|---|---|---|
| fair_flow | 38.947 ± 1.708 | 1.000 |
| fair_job | 36.970 ± 0.840 | 0.715 |
| srpt | 38.424 ± 1.493 | 0.925 |
| coflow | 35.083 ± 0.909 | 0.444 |
| atc_noslack | 32.965 ± 0.171 | 0.139 |
| edf, static_qos, safs_like, crux_like, atc, atc_oracle | 32.963 ± 0.170 | 0.139 |

- Alone, every policy is identical, including the job with both collectives and data.
- At rho = 0.39, the waste is 20-22% above the minimum stall for fair_flow and srpt, and 3.0% for the priority policies.
- In the mix, the data job never stalls under any policy.

## E1a: size vs value

Config:
- L: A = 64, T_c = 200 ms, 4 x 25 MB buckets.
- S: A = 8, T_c = 50 ms, 4 KB metadata + 19 x 2 MB reads, Q = 4.

rho = 1.008, minimum stall 64.000.

| policy | wasted | above min. stall norm. |
|---|---|---|
| fair_flow | 255.958 ± 4.336 | 1.000 |
| srpt | 247.634 ± 3.864 | 0.957 |
| coflow | 168.132 ± 4.340 | 0.542 |
| fair_job | 167.025 ± 2.039 | 0.537 |
| atc_noslack | 70.715 ± 0.148 | 0.035 |
| edf, static_qos, safs_like, crux_like, atc, atc_oracle | 70.258 ± 0.000 | 0.033 |

- srpt is within 4% of fair_flow above the minimum stall. All waste is L's collective stall, and S's data stall is 0 under every policy.
- All policies that favour collectives tie, because prioritising L costs S nothing.
- The 6.258 accel-s above the minimum stall is deterministic. S always has reads in flight, so its alpha floor (0.1 B) leaves L's last bucket at 0.9 B: 22.2 ms instead of 20 ms.

## E1b: metadata gating

Config:
- M: A = 32, T_c = 90 ms, 4 KB metadata + 4 x 16 MB reads, Q = 2.
- K: A = 8, T_c = 125 ms, 4 KB metadata + 1 x 64 MB read, Q = 8.

rho = 0.979, minimum stall 0.

- Every policy wastes 0.000 ± 0.000. Neither job ever runs short of batches, so the policies cannot be told apart in this config.

## E2: priority reversal

### E2-drain

Config:
- C: A = 32, T_c = 100 ms, 4 x 20 MB buckets.
- D: A = 32, T_c = 100 ms, 4 KB metadata + 16 x 4 MB reads, Q = q0 = 8.

rho = 1.152, minimum stall 51.200.

| policy | wasted | above min. stall norm. |
|---|---|---|
| fair_flow | 179.405 ± 1.494 | 1.000 |
| crux_like | 178.579 ± 1.528 | 0.994 |
| srpt | 176.901 ± 1.735 | 0.980 |
| fair_job | 134.667 ± 1.371 | 0.651 |
| coflow, atc_noslack | 107.934 ± 0.794 | 0.443 |
| edf, static_qos, safs_like, atc, atc_oracle | 78.068 ± 0.689 | 0.210 |

- D never stalls under any policy, so all the waste is C's collective stall.
- Timeseries (seed 0): D's per-second minimum queue depth falls 6, 5, 5, 5, 4, 4, 4, 3, 3 and is the same under atc and static_qos. It reaches 0 only in the last second, after D has fetched its final batch.
- crux_like ranks D above C, because D moves fewer bytes per iteration for the same A·T_c. It ends up close to fair_flow.

### E2-slack

Config: the same C as drain; D has 4 KB metadata + 10 x 4 MB reads and Q = q0 = 2.

rho = 0.960, minimum stall 51.200.

| policy | wasted | above min. stall norm. |
|---|---|---|
| fair_flow, crux_like | 121.620 ± 2.170 | 1.000 |
| srpt | 118.477 ± 1.350 | 0.955 |
| fair_job | 104.263 ± 2.165 | 0.754 |
| coflow, atc_noslack | 90.722 ± 1.184 | 0.561 |
| edf, static_qos, safs_like, atc, atc_oracle | 71.658 ± 0.653 | 0.291 |

- atc and static_qos give identical results, and D never stalls under any policy.

### E2-value

Config:
- C: A = 8, T_c = 100 ms, 4 x 20 MB buckets.
- D: A = 64, T_c = 25 ms, 4 KB metadata + 4 x 3.125 MB reads, Q = q0 = 2.

rho = 1.040, minimum stall 12.800. This was one run with no tuning.

| policy | wasted | collective | data | above min. stall norm. |
|---|---|---|---|---|
| fair_flow | 36.368 ± 0.237 | 36.368 | 0.000 | 1.000 |
| fair_job | 34.827 ± 0.270 | 34.827 | 0.000 | 0.935 |
| srpt | 35.859 ± 0.362 | 35.859 | 0.000 | 0.978 |
| edf | 167.515 ± 4.095 | 20.883 | 146.632 | 6.565 |
| static_qos | 176.843 ± 1.446 | 20.538 | 156.305 | 6.961 |
| safs_like | 168.415 ± 2.814 | 20.708 | 147.707 | 6.603 |
| crux_like | 36.574 ± 0.234 | 36.574 | 0.000 | 1.009 |
| coflow | 32.990 ± 0.420 | 32.990 | 0.000 | 0.857 |
| atc_noslack | 36.483 ± 0.269 | 36.483 | 0.000 | 1.005 |
| atc | 30.148 ± 0.446 | 30.148 | 0.000 | 0.736 |
| atc_oracle | 29.722 ± 0.381 | 29.722 | 0.000 | 0.718 |

- static_qos, edf and safs_like stall D (A = 64) for 146-156 accel-s of data stall, and waste 4.6-4.9x as much as fair_flow.
- atc has the lowest total of the non-oracle policies, 0.829x fair_flow, and gives D no data stall at all. atc_oracle is 1.4% lower than atc.
- atc_noslack, crux_like and fair_flow are within 1% of each other.

### Why E1b, E2-drain and E2-slack did not separate atc from static_qos

In all three, no data job ever stalls under any policy, so they give class priority nothing to get wrong.
- **The prefetch buffers cover the contention.** E1b has Q = 2 and Q = 8 at rho 0.98, and E2-slack has Q = 2 at rho 0.96.
- **The collective job slows itself down.** When C stalls, its iterations get longer and its offered load drops. In E2-drain, C finishes at 12.46 s under static_qos (seed 0) and D finishes at 9.99 s, so D's supply keeps up.
- **The run is too short for the queue to empty.** In E2-drain, D's queue was draining (8 down to 3) but did not reach 0 within H = 10 s.

E2-value separates them because D's 2-batch buffer (about 50 ms) is shorter than C's 64 ms bucket burst at full rate, and D carries 8x C's accelerators.

## E3: gap to the offline optimum

200 random static instances for each n in {4, 6, 8}, 600 in total, seed 0. Ops are 1-50 MB, A is in {8, 16, 32, 64}, and due times are uniform up to the total work. No instance had OPT = 0. crux_like is excluded because it needs job-level T_c and bytes per iteration, which static mode does not have.

All 600 instances:

| policy | mean cost/OPT | p95 cost/OPT | frac = OPT |
|---|---|---|---|
| atc / atc_oracle | 1.197 | 1.719 | 0.385 |
| edf | 1.905 | 4.153 | 0.168 |
| safs_like | 1.918 | 4.153 | 0.127 |
| atc_noslack | 3.086 | 7.399 | 0.092 |
| coflow | 4.276 | 11.521 | 0.037 |
| srpt | 6.455 | 17.193 | 0.015 |
| FIFO (static_qos; no classes in static mode) | 8.764 | 21.979 | 0.017 |
| fair_job | 10.999 | 24.878 | 0.000 |
| fair_flow | 14.502 | 35.043 | 0.000 |

- atc has the lowest mean cost/OPT at every n: 1.175 (n = 4), 1.173 (n = 6) and 1.244 (n = 8). The fraction of instances where it matches OPT falls from 0.620 to 0.340 to 0.195.
- edf and safs_like have p95 cost/OPT around 4.1-4.2. For fair_flow it grows from 20.3 to 70.1 as n goes from 4 to 8.
- atc and atc_oracle are identical by construction, because static due times are exact.

## Testbed

Not started. The PLAN §5 work (T0 setup scripts, T1 `tc_tree.sh`, T2 v1-v3 validation) is still to do.

## Deviations and choices not fixed by PLAN.md

- **E0:** I defined the job types. Compared with E1a, L's buckets were reduced from 25 MB to 12.5 MB and S's reads from R = 8 to R = 6, to reach rho ~0.4.
- **E1a:** S's reads were raised from R = 8 to R = 19, with each read kept at 2 MB, to reach rho ~1.0.
- **E1b:** PLAN gives no T_c, so I chose M = 90 ms and K = 125 ms. K uses a single 64 MB read with metadata on.
- **E2:**
  - C and D sizes were chosen by me and approved: T_c = 100 ms, 4 x 20 MB buckets, 16 x 4 MB reads.
  - drain: Q was raised from 4 to 8 so that q0 = 8 is possible.
  - slack: D's reads R = 10, with Q = q0 = 2.
  - value: a third scenario added on request.
- **E2 timeseries:**
  - Seed 0 only, sampled once per epoch.
  - Epoch ticks are forced on for static_qos and fair_flow while sampling. Their rates do not change between events, so their results are unchanged.
  - The index is reported as log(index) for atc and as the class rank for static_qos. fair_flow has no index (NaN).
  - D's rate share is D's rate divided by B.
- **E3:** 200 instances per n (600 total), not 200 in total. static_qos runs as FIFO in static mode. crux_like is excluded.
- **Outputs:**
  - events.csv and jobs.csv have an extra `scenario` column.
  - E3 writes a single `costs.csv` (one row per instance, one column per policy) instead of events/jobs files.
- **Minimum stall:** the op-cap variant of the minimum-stall formula is not used, because no experiment sets a per-op cap (all caps are B).
- **Tests:** the no-contention test uses a collective-only job and a data-only job, each alone. The due-time test uses an overloaded data job (R = 40) so that it stalls.
