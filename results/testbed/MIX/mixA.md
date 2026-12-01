# Mixed workload: mixA

Profile-inspired, bandwidth-scaled emulations (`CONFIGS["MIXED"]` in sim/run.py). Wasted accelerator-seconds; mean ± std over seeds. Wasted / available: wasted over sum of A x finish time. Utilization in Mbps (testbed: on the wire; simulator: payload).

| policy | mechanism | seeds | wasted | wasted / available | retransmits per run | utilization |
|---|---|---|---|---|---|---|
| fair | qdisc in-band | 5 | 1703.4 ± 25.2 | 18.99% | 3640 | 679 |
| fair | qdisc out-of-band | 5 | 1700.7 ± 32.7 | 18.97% | 3492 | 677 |
| fair | simulator | 10 | 1700.8 ± 23.4 | 19.01% |  | 650 |
| static_qos | qdisc in-band | 5 | 1194.9 ± 13.5 | 14.12% | 2665 | 732 |
| static_qos | qdisc out-of-band | 5 | 1193.2 ± 18.5 | 14.11% | 3157 | 733 |
| static_qos | simulator | 10 | 1196.9 ± 36.7 | 14.18% |  | 695 |
| srpt | qdisc in-band | 5 | 1755.9 ± 19.6 | 19.46% | 2904 | 674 |
| srpt | qdisc out-of-band | 5 | 1730.1 ± 51.3 | 19.23% | 2833 | 672 |
| srpt | simulator | 10 | 1793.7 ± 34.5 | 19.84% |  | 643 |
| edf | qdisc in-band | 5 | 1237.6 ± 19.1 | 14.55% | 4144 | 738 |
| edf | qdisc out-of-band | 5 | 1312.2 ± 22.0 | 15.30% | 3360 | 738 |
| edf | simulator | 10 | 1149.2 ± 18.1 | 13.69% |  | 730 |
| atc | qdisc in-band | 5 | 1125.2 ± 33.9 | 13.41% | 9979 | 751 |
| atc | qdisc out-of-band | 5 | 1208.1 ± 19.7 | 14.25% | 10289 | 736 |
| atc | simulator | 10 | 1076.0 ± 17.4 | 12.93% |  | 717 |

## Per-job wasted accel-s (mean over seeds)

| policy | mechanism | rn50 | bert | gpt2 | vis |
|---|---|---|---|---|---|
| fair | qdisc in-band | 264.2 | 1223.0 | 216.2 | 0.0 |
| fair | qdisc out-of-band | 262.1 | 1223.3 | 214.8 | 0.4 |
| fair | simulator | 263.1 | 1226.1 | 211.6 | 0.0 |
| static_qos | qdisc in-band | 176.4 | 772.6 | 134.5 | 111.4 |
| static_qos | qdisc out-of-band | 175.3 | 773.0 | 133.6 | 111.4 |
| static_qos | simulator | 469.6 | 502.4 | 139.9 | 85.0 |
| srpt | qdisc in-band | 416.0 | 1250.5 | 89.4 | 0.0 |
| srpt | qdisc out-of-band | 360.7 | 1265.1 | 104.3 | 0.0 |
| srpt | simulator | 409.0 | 1283.2 | 101.5 | 0.0 |
| edf | qdisc in-band | 422.7 | 553.4 | 173.7 | 87.9 |
| edf | qdisc out-of-band | 424.1 | 615.0 | 185.1 | 88.0 |
| edf | simulator | 354.9 | 552.8 | 167.7 | 73.9 |
| atc | qdisc in-band | 200.3 | 665.5 | 197.4 | 62.1 |
| atc | qdisc out-of-band | 181.7 | 743.9 | 220.7 | 61.8 |
| atc | simulator | 159.7 | 667.3 | 197.5 | 51.5 |

## Per-job iterations completed (min over seeds / target) and slowdown (finish / (n_iter x T_c), mean)

| policy | mechanism | rn50 | bert | gpt2 | vis |
|---|---|---|---|---|---|
| fair | qdisc in-band | 487/487, 1.141 | 34/34, 1.319 | 104/104, 1.225 | 487/487, 1.001 |
| fair | qdisc out-of-band | 487/487, 1.140 | 34/34, 1.319 | 104/104, 1.224 | 487/487, 1.002 |
| fair | simulator | 487/487, 1.137 | 34/34, 1.316 | 104/104, 1.222 | 487/487, 1.001 |
| static_qos | qdisc in-band | 487/487, 1.095 | 34/34, 1.203 | 104/104, 1.140 | 487/487, 1.233 |
| static_qos | qdisc out-of-band | 487/487, 1.095 | 34/34, 1.203 | 104/104, 1.139 | 487/487, 1.233 |
| static_qos | simulator | 487/487, 1.245 | 34/34, 1.130 | 104/104, 1.147 | 487/487, 1.178 |
| srpt | qdisc in-band | 487/487, 1.220 | 34/34, 1.327 | 104/104, 1.094 | 487/487, 1.001 |
| srpt | qdisc out-of-band | 487/487, 1.191 | 34/34, 1.330 | 104/104, 1.109 | 487/487, 1.001 |
| srpt | simulator | 487/487, 1.213 | 34/34, 1.331 | 104/104, 1.107 | 487/487, 1.001 |
| edf | qdisc in-band | 487/487, 1.224 | 34/34, 1.147 | 104/104, 1.182 | 487/487, 1.184 |
| edf | qdisc out-of-band | 487/487, 1.224 | 34/34, 1.163 | 104/104, 1.193 | 487/487, 1.185 |
| edf | simulator | 487/487, 1.185 | 34/34, 1.143 | 104/104, 1.176 | 487/487, 1.155 |
| atc | qdisc in-band | 487/487, 1.108 | 34/34, 1.176 | 104/104, 1.206 | 487/487, 1.131 |
| atc | qdisc out-of-band | 487/487, 1.098 | 34/34, 1.196 | 104/104, 1.230 | 487/487, 1.130 |
| atc | simulator | 487/487, 1.084 | 34/34, 1.172 | 104/104, 1.207 | 487/487, 1.108 |

## Paired per-seed differences (negative: atc wastes less)

| comparison | mechanism | seeds | mean diff | std | range | seeds atc wins |
|---|---|---|---|---|---|---|
| atc - fair | qdisc in-band | 5 | -578.2 | 29.5 | -607.4 .. -540.8 | 5/5 |
|   job rn50: atc - fair | qdisc in-band | 5 | -63.9 |  |  |  |
|   job bert: atc - fair | qdisc in-band | 5 | -557.6 |  |  |  |
|   job gpt2: atc - fair | qdisc in-band | 5 | -18.8 |  |  |  |
|   job vis: atc - fair | qdisc in-band | 5 | +62.1 |  |  |  |
| atc - fair | qdisc out-of-band | 5 | -492.6 | 17.1 | -512.5 .. -467.8 | 5/5 |
|   job rn50: atc - fair | qdisc out-of-band | 5 | -80.4 |  |  |  |
|   job bert: atc - fair | qdisc out-of-band | 5 | -479.5 |  |  |  |
|   job gpt2: atc - fair | qdisc out-of-band | 5 | +5.9 |  |  |  |
|   job vis: atc - fair | qdisc out-of-band | 5 | +61.4 |  |  |  |
| atc - fair | simulator | 10 | -624.7 | 16.5 | -643.2 .. -596.5 | 10/10 |
|   job rn50: atc - fair | simulator | 10 | -103.4 |  |  |  |
|   job bert: atc - fair | simulator | 10 | -558.8 |  |  |  |
|   job gpt2: atc - fair | simulator | 10 | -14.0 |  |  |  |
|   job vis: atc - fair | simulator | 10 | +51.5 |  |  |  |
| atc - static_qos | qdisc in-band | 5 | -69.6 | 34.8 | -109.9 .. -17.4 | 5/5 |
| atc - static_qos | qdisc out-of-band | 5 | +14.8 | 4.3 | +8.9 .. +19.0 | 0/5 |
| atc - static_qos | simulator | 10 | -120.9 | 41.0 | -170.7 .. -65.7 | 10/10 |
