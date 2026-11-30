# Phase Q: E2_value

Wasted accelerator-seconds, mean ± std over seeds. Utilization in Mbps.

| policy | mechanism | seeds | wasted | coll / data | retransmits per run | utilization |
|---|---|---|---|---|---|---|
| fair | HTB+migrate (T3) | 5 | 42.37 ± 0.48 | 42.37 / 0.00 | 1 | 709 |
| fair | qdisc in-band, 1 Gbps | 5 | 39.28 ± 0.14 | 39.28 / 0.00 | 0 | 727 |
| fair | qdisc out-of-band, 1 Gbps | 5 | 39.27 ± 0.14 | 39.27 / 0.00 | 0 | 727 |
| fair | qdisc out-of-band, publish bug | 5 | 39.24 ± 0.26 | 39.24 / 0.00 | 0 | 728 |
| fair | simulator (fair_job, 934 Mbps) | 5 | 41.30 ± 0.33 | 41.30 / 0.00 |  |  |
| static_qos | HTB+migrate (T3) | 5 | 236.63 ± 4.59 | 26.05 / 210.57 | 1 | 813 |
| static_qos | qdisc in-band, 1 Gbps | 5 | 208.68 ± 2.68 | 22.83 / 185.85 | 1 | 837 |
| static_qos | qdisc out-of-band, 1 Gbps | 5 | 209.34 ± 4.24 | 22.80 / 186.54 | 1 | 836 |
| static_qos | qdisc out-of-band, publish bug | 5 | 211.01 ± 4.42 | 22.85 / 188.16 | 1 | 835 |
| static_qos | simulator (static_qos, 934 Mbps) | 5 | 212.65 ± 1.03 | 24.50 / 188.15 |  |  |
| srpt | HTB+migrate (T3) | 5 | 44.49 ± 0.48 | 44.49 / 0.00 | 819 | 697 |
| srpt | simulator (srpt, 934 Mbps) | 5 | 42.04 ± 0.25 | 42.04 / 0.00 |  |  |
| edf | HTB+migrate (T3) | 5 | 115.91 ± 8.40 | 31.73 / 84.18 | 809 | 777 |
| edf | simulator (edf, 934 Mbps) | 5 | 206.31 ± 2.81 | 24.81 / 181.50 |  |  |
| atc | HTB+migrate (T3) | 5 | 53.82 ± 0.72 | 38.59 / 15.23 | 451 | 731 |
| atc | qdisc in-band, 1 Gbps | 5 | 40.79 ± 1.23 | 37.00 / 3.79 | 19 | 741 |
| atc | qdisc out-of-band, 1 Gbps | 5 | 36.00 ± 0.32 | 35.94 / 0.07 | 112 | 748 |
| atc | qdisc out-of-band, publish bug | 5 | 89.06 ± 7.86 | 36.85 / 52.22 | 143 | 742 |
| atc | simulator (atc, 934 Mbps) | 5 | 33.88 ± 0.38 | 33.88 / 0.00 |  |  |

## Paired per-seed differences (policy minus fair, same seed and mechanism)

| policy | mechanism | seeds | mean diff | std | range |
|---|---|---|---|---|---|
| static_qos | HTB+migrate (T3) | 5 | +194.26 | 4.15 | +188.11 .. +198.71 |
| static_qos | qdisc in-band, 1 Gbps | 5 | +169.40 | 2.71 | +165.59 .. +172.43 |
| static_qos | qdisc out-of-band, 1 Gbps | 5 | +170.06 | 4.30 | +165.78 .. +177.11 |
| static_qos | qdisc out-of-band, publish bug | 5 | +171.77 | 4.28 | +166.19 .. +176.49 |
| static_qos | simulator | 5 | +171.35 | 0.73 | +170.27 .. +172.08 |
| srpt | HTB+migrate (T3) | 5 | +2.13 | 0.76 | +0.87 .. +2.96 |
| srpt | simulator | 5 | +0.74 | 0.19 | +0.52 .. +1.03 |
| edf | HTB+migrate (T3) | 5 | +73.54 | 8.57 | +63.14 .. +86.84 |
| edf | simulator | 5 | +165.01 | 2.83 | +160.27 .. +167.62 |
| atc | HTB+migrate (T3) | 5 | +11.45 | 0.75 | +10.56 .. +12.53 |
| atc | qdisc in-band, 1 Gbps | 5 | +1.51 | 1.19 | +0.19 .. +3.05 |
| atc | qdisc out-of-band, 1 Gbps | 5 | -3.27 | 0.37 | -3.52 .. -2.63 |
| atc | qdisc out-of-band, publish bug | 5 | +49.82 | 7.94 | +39.49 .. +58.50 |
| atc | simulator | 5 | -7.42 | 0.32 | -7.74 .. -6.95 |
