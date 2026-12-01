# Mixed workload: mixB

Profile-inspired, bandwidth-scaled emulations (`CONFIGS["MIXED"]` in sim/run.py). Wasted accelerator-seconds; mean ± std over seeds. Wasted / available: wasted over sum of A x finish time. Utilization in Mbps (testbed: on the wire; simulator: payload).

| policy | mechanism | seeds | wasted | wasted / available | retransmits per run | utilization |
|---|---|---|---|---|---|---|
| fair | qdisc in-band | 5 | 1293.0 ± 18.4 | 15.11% | 2807 | 711 |
| fair | qdisc out-of-band | 5 | 1289.7 ± 27.0 | 15.08% | 3290 | 712 |
| fair | simulator | 10 | 1291.9 ± 19.7 | 15.13% |  | 683 |
| static_qos | qdisc in-band | 5 | 760.4 ± 16.1 | 9.47% | 2539 | 760 |
| static_qos | qdisc out-of-band | 5 | 781.4 ± 19.9 | 9.71% | 2446 | 761 |
| static_qos | simulator | 10 | 647.4 ± 17.7 | 8.20% |  | 745 |
| srpt | qdisc in-band | 5 | 1326.5 ± 20.5 | 15.44% | 1964 | 699 |
| srpt | qdisc out-of-band | 5 | 1315.1 ± 33.7 | 15.32% | 2924 | 695 |
| srpt | simulator | 10 | 1333.6 ± 31.7 | 15.55% |  | 669 |
| edf | qdisc in-band | 5 | 757.9 ± 23.0 | 9.44% | 4219 | 761 |
| edf | qdisc out-of-band | 5 | 791.6 ± 25.2 | 9.82% | 3076 | 769 |
| edf | simulator | 10 | 663.9 ± 20.1 | 8.39% |  | 760 |
| atc | qdisc in-band | 5 | 730.4 ± 30.4 | 9.13% | 7146 | 801 |
| atc | qdisc out-of-band | 5 | 808.2 ± 34.2 | 10.01% | 8038 | 785 |
| atc | simulator | 10 | 634.9 ± 21.4 | 8.06% |  | 771 |

## Per-job wasted accel-s (mean over seeds)

| policy | mechanism | rn50 | bert | gpt2 | vis |
|---|---|---|---|---|---|
| fair | qdisc in-band | 198.7 | 937.9 | 156.4 | 0.0 |
| fair | qdisc out-of-band | 201.8 | 933.9 | 153.2 | 0.8 |
| fair | simulator | 199.9 | 939.0 | 153.0 | 0.0 |
| static_qos | qdisc in-band | 335.3 | 312.6 | 50.8 | 61.6 |
| static_qos | qdisc out-of-band | 333.8 | 329.8 | 56.4 | 61.4 |
| static_qos | simulator | 289.4 | 252.5 | 60.7 | 44.8 |
| srpt | qdisc in-band | 253.4 | 1022.8 | 50.2 | 0.0 |
| srpt | qdisc out-of-band | 204.1 | 1052.2 | 58.7 | 0.0 |
| srpt | simulator | 238.4 | 1041.1 | 54.2 | 0.0 |
| edf | qdisc in-band | 331.5 | 301.3 | 74.5 | 50.6 |
| edf | qdisc out-of-band | 309.7 | 347.0 | 83.7 | 51.2 |
| edf | simulator | 246.3 | 307.8 | 71.7 | 38.1 |
| atc | qdisc in-band | 199.2 | 387.3 | 101.1 | 42.9 |
| atc | qdisc out-of-band | 179.9 | 464.5 | 127.3 | 36.6 |
| atc | simulator | 146.8 | 351.0 | 108.4 | 28.7 |

## Per-job iterations completed (min over seeds / target) and slowdown (finish / (n_iter x T_c), mean)

| policy | mechanism | rn50 | bert | gpt2 | vis |
|---|---|---|---|---|---|
| fair | qdisc in-band | 487/487, 1.107 | 34/34, 1.246 | 104/104, 1.163 | 487/487, 1.001 |
| fair | qdisc out-of-band | 487/487, 1.109 | 34/34, 1.245 | 104/104, 1.160 | 487/487, 1.003 |
| fair | simulator | 487/487, 1.105 | 34/34, 1.242 | 104/104, 1.161 | 487/487, 1.001 |
| static_qos | qdisc in-band | 487/487, 1.178 | 34/34, 1.085 | 104/104, 1.053 | 487/487, 1.130 |
| static_qos | qdisc out-of-band | 487/487, 1.178 | 34/34, 1.089 | 104/104, 1.059 | 487/487, 1.129 |
| static_qos | simulator | 487/487, 1.151 | 34/34, 1.065 | 104/104, 1.065 | 487/487, 1.094 |
| srpt | qdisc in-band | 487/487, 1.136 | 34/34, 1.268 | 104/104, 1.053 | 487/487, 1.001 |
| srpt | qdisc out-of-band | 487/487, 1.110 | 34/34, 1.276 | 104/104, 1.061 | 487/487, 1.001 |
| srpt | simulator | 487/487, 1.125 | 34/34, 1.268 | 104/104, 1.058 | 487/487, 1.001 |
| edf | qdisc in-band | 487/487, 1.177 | 34/34, 1.082 | 104/104, 1.078 | 487/487, 1.107 |
| edf | qdisc out-of-band | 487/487, 1.165 | 34/34, 1.094 | 104/104, 1.087 | 487/487, 1.108 |
| edf | simulator | 487/487, 1.129 | 34/34, 1.080 | 104/104, 1.076 | 487/487, 1.080 |
| atc | qdisc in-band | 487/487, 1.108 | 34/34, 1.104 | 104/104, 1.106 | 487/487, 1.091 |
| atc | qdisc out-of-band | 487/487, 1.098 | 34/34, 1.124 | 104/104, 1.133 | 487/487, 1.078 |
| atc | simulator | 487/487, 1.077 | 34/34, 1.091 | 104/104, 1.114 | 487/487, 1.060 |

## Paired per-seed differences (negative: atc wastes less)

| comparison | mechanism | seeds | mean diff | std | range | seeds atc wins |
|---|---|---|---|---|---|---|
| atc - fair | qdisc in-band | 5 | -562.6 | 15.0 | -575.2 .. -537.6 | 5/5 |
|   job rn50: atc - fair | qdisc in-band | 5 | +0.4 |  |  |  |
|   job bert: atc - fair | qdisc in-band | 5 | -550.7 |  |  |  |
|   job gpt2: atc - fair | qdisc in-band | 5 | -55.3 |  |  |  |
|   job vis: atc - fair | qdisc in-band | 5 | +42.9 |  |  |  |
| atc - fair | qdisc out-of-band | 5 | -481.4 | 34.0 | -526.2 .. -433.9 | 5/5 |
|   job rn50: atc - fair | qdisc out-of-band | 5 | -21.9 |  |  |  |
|   job bert: atc - fair | qdisc out-of-band | 5 | -469.4 |  |  |  |
|   job gpt2: atc - fair | qdisc out-of-band | 5 | -25.9 |  |  |  |
|   job vis: atc - fair | qdisc out-of-band | 5 | +35.8 |  |  |  |
| atc - fair | simulator | 10 | -657.0 | 14.8 | -680.6 .. -629.5 | 10/10 |
|   job rn50: atc - fair | simulator | 10 | -53.1 |  |  |  |
|   job bert: atc - fair | simulator | 10 | -588.0 |  |  |  |
|   job gpt2: atc - fair | simulator | 10 | -44.7 |  |  |  |
|   job vis: atc - fair | simulator | 10 | +28.7 |  |  |  |
| atc - static_qos | qdisc in-band | 5 | -30.0 | 24.2 | -53.8 .. +7.4 | 4/5 |
| atc - static_qos | qdisc out-of-band | 5 | +26.9 | 43.5 | -22.5 .. +81.3 | 2/5 |
| atc - static_qos | simulator | 10 | -12.5 | 24.5 | -41.2 .. +27.6 | 7/10 |
