# Phase Q: E2_value

Wasted accelerator-seconds, mean ± std over seeds. Utilization in Mbps.

| policy | mechanism | seeds | wasted | coll / data | retransmits per run | utilization |
|---|---|---|---|---|---|---|
| fair | HTB+migrate (T3) | 5 | 42.37 ± 0.48 | 42.37 / 0.00 | 1 | 709 |
| fair | qdisc in-band, matched | 5 | 41.35 ± 0.28 | 41.35 / 0.00 | 0 | 715 |
| fair | simulator (fair_job, 934 Mbps) | 5 | 41.30 ± 0.33 | 41.30 / 0.00 |  |  |
| static_qos | HTB+migrate (T3) | 5 | 236.63 ± 4.59 | 26.05 / 210.57 | 1 | 813 |
| static_qos | qdisc in-band, matched | 5 | 222.23 ± 4.19 | 24.24 / 197.99 | 0 | 825 |
| static_qos | simulator (static_qos, 934 Mbps) | 5 | 212.65 ± 1.03 | 24.50 / 188.15 |  |  |
| srpt | HTB+migrate (T3) | 5 | 44.49 ± 0.48 | 44.49 / 0.00 | 819 | 697 |
| srpt | qdisc in-band, matched | 5 | 41.79 ± 0.28 | 41.79 / 0.00 | 62 | 712 |
| srpt | simulator (srpt, 934 Mbps) | 5 | 42.04 ± 0.25 | 42.04 / 0.00 |  |  |
| edf | HTB+migrate (T3) | 5 | 115.91 ± 8.40 | 31.73 / 84.18 | 809 | 777 |
| edf | qdisc in-band, matched | 5 | 110.72 ± 4.44 | 28.68 / 82.04 | 20 | 798 |
| edf | simulator (edf, 934 Mbps) | 5 | 206.31 ± 2.81 | 24.81 / 181.50 |  |  |
| atc | HTB+migrate (T3) | 5 | 53.82 ± 0.72 | 38.59 / 15.23 | 451 | 731 |
| atc | qdisc in-band, matched | 5 | 45.47 ± 2.63 | 38.03 / 7.44 | 21 | 735 |
| atc | simulator (atc, 934 Mbps) | 5 | 33.88 ± 0.38 | 33.88 / 0.00 |  |  |

## Paired per-seed differences (policy minus fair, same seed and mechanism)

| policy | mechanism | seeds | mean diff | std | range |
|---|---|---|---|---|---|
| static_qos | HTB+migrate (T3) | 5 | +194.26 | 4.15 | +188.11 .. +198.71 |
| static_qos | qdisc in-band, matched | 5 | +180.88 | 4.14 | +176.88 .. +187.88 |
| static_qos | simulator | 5 | +171.35 | 0.73 | +170.27 .. +172.08 |
| srpt | HTB+migrate (T3) | 5 | +2.13 | 0.76 | +0.87 .. +2.96 |
| srpt | qdisc in-band, matched | 5 | +0.44 | 0.11 | +0.34 .. +0.60 |
| srpt | simulator | 5 | +0.74 | 0.19 | +0.52 .. +1.03 |
| edf | HTB+migrate (T3) | 5 | +73.54 | 8.57 | +63.14 .. +86.84 |
| edf | qdisc in-band, matched | 5 | +69.37 | 4.39 | +64.41 .. +74.86 |
| edf | simulator | 5 | +165.01 | 2.83 | +160.27 .. +167.62 |
| atc | HTB+migrate (T3) | 5 | +11.45 | 0.75 | +10.56 .. +12.53 |
| atc | qdisc in-band, matched | 5 | +4.13 | 2.64 | +2.50 .. +8.81 |
| atc | simulator | 5 | -7.42 | 0.32 | -7.74 .. -6.95 |
