# Phase Q: E1a_mix

Wasted accelerator-seconds, mean ± std over seeds. Utilization in Mbps.

| policy | mechanism | seeds | wasted | coll / data | retransmits per run | utilization |
|---|---|---|---|---|---|---|
| fair | HTB+migrate (T3) | 5 | 202.83 ± 7.54 | 200.63 / 2.20 | 81 | 792 |
| fair | qdisc in-band, matched | 5 | 191.64 ± 1.31 | 191.64 / 0.00 | 0 | 800 |
| fair | simulator (fair_job, 934 Mbps) | 5 | 191.29 ± 1.14 | 191.29 / 0.00 |  |  |
| static_qos | HTB+migrate (T3) | 5 | 89.67 ± 2.77 | 78.81 / 10.86 | 1497 | 912 |
| static_qos | qdisc in-band, matched | 5 | 81.23 ± 2.10 | 76.20 / 5.02 | 0 | 929 |
| static_qos | simulator (static_qos, 934 Mbps) | 5 | 78.79 ± 0.31 | 75.53 / 3.26 |  |  |
| srpt | HTB+migrate (T3) | 5 | 312.81 ± 11.17 | 312.81 / 0.00 | 152 | 699 |
| srpt | qdisc in-band, matched | 5 | 299.27 ± 4.04 | 299.27 / 0.00 | 9 | 709 |
| srpt | simulator (srpt, 934 Mbps) | 5 | 301.12 ± 3.26 | 301.12 / 0.00 |  |  |
| edf | HTB+migrate (T3) | 5 | 99.27 ± 3.03 | 86.90 / 12.36 | 1074 | 896 |
| edf | qdisc in-band, matched | 5 | 81.52 ± 1.79 | 78.15 / 3.37 | 12 | 926 |
| edf | simulator (edf, 934 Mbps) | 5 | 80.96 ± 1.39 | 77.87 / 3.08 |  |  |
| atc | HTB+migrate (T3) | 5 | 112.87 ± 3.25 | 105.47 / 7.40 | 894 | 892 |
| atc | qdisc in-band, matched | 5 | 104.74 ± 4.87 | 101.23 / 3.50 | 267 | 897 |
| atc | simulator (atc, 934 Mbps) | 5 | 80.56 ± 0.98 | 77.45 / 3.11 |  |  |

## Paired per-seed differences (policy minus fair, same seed and mechanism)

| policy | mechanism | seeds | mean diff | std | range |
|---|---|---|---|---|---|
| static_qos | HTB+migrate (T3) | 5 | -113.16 | 9.16 | -124.73 .. -102.07 |
| static_qos | qdisc in-band, matched | 5 | -110.41 | 1.64 | -112.51 .. -108.04 |
| static_qos | simulator | 5 | -112.50 | 1.23 | -113.78 .. -110.69 |
| srpt | HTB+migrate (T3) | 5 | +109.98 | 16.73 | +90.08 .. +133.10 |
| srpt | qdisc in-band, matched | 5 | +107.63 | 3.52 | +104.20 .. +112.31 |
| srpt | simulator | 5 | +109.83 | 4.19 | +104.76 .. +114.68 |
| edf | HTB+migrate (T3) | 5 | -103.56 | 6.64 | -110.19 .. -94.46 |
| edf | qdisc in-band, matched | 5 | -110.12 | 1.48 | -111.23 .. -107.60 |
| edf | simulator | 5 | -110.33 | 2.02 | -113.12 .. -107.95 |
| atc | HTB+migrate (T3) | 5 | -89.96 | 7.41 | -97.72 .. -79.09 |
| atc | qdisc in-band, matched | 5 | -86.91 | 4.40 | -93.27 .. -82.39 |
| atc | simulator | 5 | -110.73 | 1.56 | -113.12 .. -108.97 |
