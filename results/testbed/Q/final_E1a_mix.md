# Phase Q: E1a_mix

Wasted accelerator-seconds, mean ± std over seeds. Utilization in Mbps.

| policy | mechanism | seeds | wasted | coll / data | retransmits per run | utilization |
|---|---|---|---|---|---|---|
| fair | HTB+migrate (T3) | 5 | 202.83 ± 7.54 | 200.63 / 2.20 | 81 | 792 |
| fair | qdisc in-band pre-fix | 5 | 191.64 ± 1.31 | 191.64 / 0.00 | 0 | 800 |
| fair | qdisc in-band | 5 | 191.47 ± 1.24 | 191.47 / 0.00 | 0 | 800 |
| fair | qdisc out-of-band | 5 | 191.45 ± 1.34 | 191.45 / 0.00 | 0 | 800 |
| fair | simulator (fair_job, 934 Mbps) | 5 | 191.29 ± 1.14 | 191.29 / 0.00 |  |  |
| static_qos | HTB+migrate (T3) | 5 | 89.67 ± 2.77 | 78.81 / 10.86 | 1497 | 912 |
| static_qos | qdisc in-band pre-fix | 5 | 81.23 ± 2.10 | 76.20 / 5.02 | 0 | 929 |
| static_qos | qdisc in-band | 5 | 81.15 ± 1.35 | 75.68 / 5.47 | 0 | 929 |
| static_qos | qdisc out-of-band | 5 | 80.34 ± 2.07 | 75.96 / 4.38 | 1 | 929 |
| static_qos | simulator (static_qos, 934 Mbps) | 5 | 78.79 ± 0.31 | 75.53 / 3.26 |  |  |
| srpt | HTB+migrate (T3) | 5 | 312.81 ± 11.17 | 312.81 / 0.00 | 152 | 699 |
| srpt | qdisc in-band pre-fix | 5 | 299.27 ± 4.04 | 299.27 / 0.00 | 9 | 709 |
| srpt | qdisc in-band | 5 | 297.05 ± 5.48 | 297.05 / 0.00 | 12 | 710 |
| srpt | qdisc out-of-band | 5 | 299.33 ± 3.49 | 299.33 / 0.00 | 15 | 709 |
| srpt | simulator (srpt, 934 Mbps) | 5 | 301.12 ± 3.26 | 301.12 / 0.00 |  |  |
| edf | HTB+migrate (T3) | 5 | 99.27 ± 3.03 | 86.90 / 12.36 | 1074 | 896 |
| edf | qdisc in-band pre-fix | 5 | 81.52 ± 1.79 | 78.15 / 3.37 | 12 | 926 |
| edf | qdisc in-band | 5 | 82.33 ± 2.11 | 79.68 / 2.66 | 65 | 924 |
| edf | qdisc out-of-band | 5 | 86.16 ± 1.72 | 84.02 / 2.15 | 682 | 919 |
| edf | simulator (edf, 934 Mbps) | 5 | 80.96 ± 1.39 | 77.87 / 3.08 |  |  |
| atc | HTB+migrate (T3) | 5 | 112.87 ± 3.25 | 105.47 / 7.40 | 894 | 892 |
| atc | qdisc in-band pre-fix | 5 | 104.74 ± 4.87 | 101.23 / 3.50 | 267 | 897 |
| atc | qdisc in-band | 5 | 88.64 ± 1.03 | 84.28 / 4.35 | 326 | 918 |
| atc | qdisc out-of-band | 5 | 83.66 ± 2.10 | 81.25 / 2.41 | 969 | 922 |
| atc | simulator (atc, 934 Mbps) | 5 | 80.56 ± 0.98 | 77.45 / 3.11 |  |  |

## Paired per-seed differences (policy minus fair, same seed and mechanism)

| policy | mechanism | seeds | mean diff | std | range | seeds won |
|---|---|---|---|---|---|---|
| static_qos | HTB+migrate (T3) | 5 | -113.16 | 9.16 | -124.73 .. -102.07 | 5/5 |
| static_qos | qdisc in-band pre-fix | 5 | -110.41 | 1.64 | -112.51 .. -108.04 | 5/5 |
| static_qos | qdisc in-band | 5 | -110.31 | 2.28 | -112.87 .. -107.75 | 5/5 |
| static_qos | qdisc out-of-band | 5 | -111.11 | 3.30 | -114.04 .. -105.73 | 5/5 |
| static_qos | simulator | 5 | -112.50 | 1.23 | -113.78 .. -110.69 | 5/5 |
| srpt | HTB+migrate (T3) | 5 | +109.98 | 16.73 | +90.08 .. +133.10 | 0/5 |
| srpt | qdisc in-band pre-fix | 5 | +107.63 | 3.52 | +104.20 .. +112.31 | 0/5 |
| srpt | qdisc in-band | 5 | +105.58 | 5.44 | +101.04 .. +113.15 | 0/5 |
| srpt | qdisc out-of-band | 5 | +107.88 | 4.15 | +101.56 .. +112.02 | 0/5 |
| srpt | simulator | 5 | +109.83 | 4.19 | +104.76 .. +114.68 | 0/5 |
| edf | HTB+migrate (T3) | 5 | -103.56 | 6.64 | -110.19 .. -94.46 | 5/5 |
| edf | qdisc in-band pre-fix | 5 | -110.12 | 1.48 | -111.23 .. -107.60 | 5/5 |
| edf | qdisc in-band | 5 | -109.14 | 2.12 | -112.40 .. -107.13 | 5/5 |
| edf | qdisc out-of-band | 5 | -105.29 | 2.19 | -107.67 .. -101.87 | 5/5 |
| edf | simulator | 5 | -110.33 | 2.02 | -113.12 .. -107.95 | 5/5 |
| atc | HTB+migrate (T3) | 5 | -89.96 | 7.41 | -97.72 .. -79.09 | 5/5 |
| atc | qdisc in-band pre-fix | 5 | -86.91 | 4.40 | -93.27 .. -82.39 | 5/5 |
| atc | qdisc in-band | 5 | -102.83 | 0.51 | -103.33 .. -102.00 | 5/5 |
| atc | qdisc out-of-band | 5 | -107.79 | 2.55 | -111.91 .. -105.63 | 5/5 |
| atc | simulator | 5 | -110.73 | 1.56 | -113.12 .. -108.97 | 5/5 |

## atc against the other priority policies (paired per seed)

| comparison | mechanism | seeds | mean diff | std | range | seeds atc wins |
|---|---|---|---|---|---|---|
| atc - static_qos | HTB+migrate (T3) | 5 | +23.20 | 3.98 | +19.38 .. +29.90 | 0/5 |
| atc - static_qos | qdisc in-band pre-fix | 5 | +23.51 | 4.29 | +17.88 .. +29.32 | 0/5 |
| atc - static_qos | qdisc in-band | 5 | +7.48 | 2.22 | +4.41 .. +9.94 | 0/5 |
| atc - static_qos | qdisc out-of-band | 5 | +3.32 | 2.39 | +0.11 .. +6.52 | 0/5 |
| atc - static_qos | simulator | 5 | +1.78 | 0.68 | +0.66 .. +2.47 | 0/5 |
| atc - edf | HTB+migrate (T3) | 5 | +13.60 | 5.55 | +8.22 .. +22.28 | 0/5 |
| atc - edf | qdisc in-band pre-fix | 5 | +23.21 | 4.35 | +17.96 .. +27.74 | 0/5 |
| atc - edf | qdisc in-band | 5 | +6.31 | 2.27 | +3.79 .. +9.46 | 0/5 |
| atc - edf | qdisc out-of-band | 5 | -2.50 | 1.81 | -4.24 .. +0.00 | 4/5 |
| atc - edf | simulator | 5 | -0.39 | 0.87 | -1.96 .. +0.08 | 4/5 |
