# Phase Q: E2_value

Wasted accelerator-seconds, mean ± std over seeds. Utilization in Mbps.

| policy | mechanism | seeds | wasted | coll / data | retransmits per run | utilization |
|---|---|---|---|---|---|---|
| fair | HTB+migrate (T3) | 5 | 42.37 ± 0.48 | 42.37 / 0.00 | 1 | 709 |
| fair | qdisc in-band pre-fix | 5 | 41.35 ± 0.28 | 41.35 / 0.00 | 0 | 715 |
| fair | qdisc in-band | 5 | 41.35 ± 0.29 | 41.35 / 0.00 | 0 | 715 |
| fair | qdisc out-of-band | 5 | 41.27 ± 0.17 | 41.27 / 0.00 | 0 | 716 |
| fair | simulator (fair_job, 934 Mbps) | 5 | 41.30 ± 0.33 | 41.30 / 0.00 |  |  |
| static_qos | HTB+migrate (T3) | 5 | 236.63 ± 4.59 | 26.05 / 210.57 | 1 | 813 |
| static_qos | qdisc in-band pre-fix | 5 | 222.23 ± 4.19 | 24.24 / 197.99 | 0 | 825 |
| static_qos | qdisc in-band | 5 | 221.09 ± 1.88 | 24.24 / 196.85 | 0 | 826 |
| static_qos | qdisc out-of-band | 5 | 223.19 ± 3.45 | 24.26 / 198.94 | 0 | 824 |
| static_qos | simulator (static_qos, 934 Mbps) | 5 | 212.65 ± 1.03 | 24.50 / 188.15 |  |  |
| srpt | HTB+migrate (T3) | 5 | 44.49 ± 0.48 | 44.49 / 0.00 | 819 | 697 |
| srpt | qdisc in-band pre-fix | 5 | 41.79 ± 0.28 | 41.79 / 0.00 | 62 | 712 |
| srpt | qdisc in-band | 5 | 41.83 ± 0.34 | 41.83 / 0.00 | 59 | 712 |
| srpt | qdisc out-of-band | 5 | 41.82 ± 0.44 | 41.82 / 0.00 | 39 | 712 |
| srpt | simulator (srpt, 934 Mbps) | 5 | 42.04 ± 0.25 | 42.04 / 0.00 |  |  |
| edf | HTB+migrate (T3) | 5 | 115.91 ± 8.40 | 31.73 / 84.18 | 809 | 777 |
| edf | qdisc in-band pre-fix | 5 | 110.72 ± 4.44 | 28.68 / 82.04 | 20 | 798 |
| edf | qdisc in-band | 5 | 130.56 ± 15.37 | 27.85 / 102.70 | 50 | 804 |
| edf | qdisc out-of-band | 5 | 194.51 ± 6.21 | 28.33 / 166.18 | 166 | 800 |
| edf | simulator (edf, 934 Mbps) | 5 | 206.31 ± 2.81 | 24.81 / 181.50 |  |  |
| atc | HTB+migrate (T3) | 5 | 53.82 ± 0.72 | 38.59 / 15.23 | 451 | 731 |
| atc | qdisc in-band pre-fix | 5 | 45.47 ± 2.63 | 38.03 / 7.44 | 21 | 735 |
| atc | qdisc in-band | 5 | 38.37 ± 0.69 | 35.73 / 2.64 | 44 | 749 |
| atc | qdisc out-of-band | 5 | 37.76 ± 0.52 | 37.69 / 0.07 | 149 | 737 |
| atc | simulator (atc, 934 Mbps) | 5 | 33.88 ± 0.38 | 33.88 / 0.00 |  |  |

## Paired per-seed differences (policy minus fair, same seed and mechanism)

| policy | mechanism | seeds | mean diff | std | range | seeds won |
|---|---|---|---|---|---|---|
| static_qos | HTB+migrate (T3) | 5 | +194.26 | 4.15 | +188.11 .. +198.71 | 0/5 |
| static_qos | qdisc in-band pre-fix | 5 | +180.88 | 4.14 | +176.88 .. +187.88 | 0/5 |
| static_qos | qdisc in-band | 5 | +179.74 | 1.69 | +177.21 .. +181.80 | 0/5 |
| static_qos | qdisc out-of-band | 5 | +181.93 | 3.37 | +177.59 .. +187.02 | 0/5 |
| static_qos | simulator | 5 | +171.35 | 0.73 | +170.27 .. +172.08 | 0/5 |
| srpt | HTB+migrate (T3) | 5 | +2.13 | 0.76 | +0.87 .. +2.96 | 0/5 |
| srpt | qdisc in-band pre-fix | 5 | +0.44 | 0.11 | +0.34 .. +0.60 | 0/5 |
| srpt | qdisc in-band | 5 | +0.47 | 0.21 | +0.26 .. +0.79 | 0/5 |
| srpt | qdisc out-of-band | 5 | +0.55 | 0.31 | +0.20 .. +0.91 | 0/5 |
| srpt | simulator | 5 | +0.74 | 0.19 | +0.52 .. +1.03 | 0/5 |
| edf | HTB+migrate (T3) | 5 | +73.54 | 8.57 | +63.14 .. +86.84 | 0/5 |
| edf | qdisc in-band pre-fix | 5 | +69.37 | 4.39 | +64.41 .. +74.86 | 0/5 |
| edf | qdisc in-band | 5 | +89.20 | 15.48 | +76.29 .. +114.66 | 0/5 |
| edf | qdisc out-of-band | 5 | +153.25 | 6.18 | +146.37 .. +160.78 | 0/5 |
| edf | simulator | 5 | +165.01 | 2.83 | +160.27 .. +167.62 | 0/5 |
| atc | HTB+migrate (T3) | 5 | +11.45 | 0.75 | +10.56 .. +12.53 | 0/5 |
| atc | qdisc in-band pre-fix | 5 | +4.13 | 2.64 | +2.50 .. +8.81 | 0/5 |
| atc | qdisc in-band | 5 | -2.99 | 0.96 | -4.02 .. -2.04 | 5/5 |
| atc | qdisc out-of-band | 5 | -3.51 | 0.46 | -4.28 .. -3.16 | 5/5 |
| atc | simulator | 5 | -7.42 | 0.32 | -7.74 .. -6.95 | 5/5 |

## atc against the other priority policies (paired per seed)

| comparison | mechanism | seeds | mean diff | std | range | seeds atc wins |
|---|---|---|---|---|---|---|
| atc - static_qos | HTB+migrate (T3) | 5 | -182.81 | 4.30 | -188.15 .. -177.12 | 5/5 |
| atc - static_qos | qdisc in-band pre-fix | 5 | -176.75 | 1.83 | -179.07 .. -173.94 | 5/5 |
| atc - static_qos | qdisc in-band | 5 | -182.72 | 2.41 | -185.82 .. -179.25 | 5/5 |
| atc - static_qos | qdisc out-of-band | 5 | -185.44 | 3.07 | -190.35 .. -181.87 | 5/5 |
| atc - static_qos | simulator | 5 | -178.77 | 0.97 | -179.68 .. -177.22 | 5/5 |
| atc - edf | HTB+migrate (T3) | 5 | -62.10 | 8.14 | -75.06 .. -52.57 | 5/5 |
| atc - edf | qdisc in-band pre-fix | 5 | -65.24 | 5.66 | -72.36 .. -58.58 | 5/5 |
| atc - edf | qdisc in-band | 5 | -92.19 | 15.05 | -117.22 .. -80.32 | 5/5 |
| atc - edf | qdisc out-of-band | 5 | -156.76 | 6.58 | -165.06 .. -149.59 | 5/5 |
| atc - edf | simulator | 5 | -172.43 | 2.91 | -175.21 .. -167.51 | 5/5 |
