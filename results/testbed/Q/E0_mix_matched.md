# Phase Q: E0_mix

Wasted accelerator-seconds, mean ± std over seeds. Utilization in Mbps.

| policy | mechanism | seeds | wasted | coll / data | retransmits per run | utilization |
|---|---|---|---|---|---|---|
| fair | HTB+migrate (T3) | 5 | 41.75 ± 1.09 | 41.75 / 0.00 | 0 | 380 |
| fair | qdisc in-band, matched | 5 | 39.62 ± 1.45 | 39.62 / 0.00 | 0 | 381 |
| fair | simulator (fair_job, 934 Mbps) | 5 | 40.37 ± 0.55 | 40.37 / 0.00 |  |  |
| static_qos | HTB+migrate (T3) | 5 | 37.00 ± 0.58 | 37.00 / 0.00 | 1 | 383 |
| static_qos | qdisc in-band, matched | 5 | 35.01 ± 0.22 | 35.01 / 0.00 | 0 | 384 |
| static_qos | simulator (static_qos, 934 Mbps) | 5 | 35.25 ± 0.21 | 35.25 / 0.00 |  |  |
| srpt | HTB+migrate (T3) | 5 | 42.29 ± 1.03 | 42.29 / 0.00 | 47 | 380 |
| srpt | qdisc in-band, matched | 5 | 40.26 ± 1.06 | 40.26 / 0.00 | 0 | 381 |
| srpt | simulator (srpt, 934 Mbps) | 5 | 41.37 ± 0.90 | 41.37 / 0.00 |  |  |
| edf | HTB+migrate (T3) | 5 | 41.99 ± 0.81 | 41.99 / 0.00 | 63 | 380 |
| edf | qdisc in-band, matched | 5 | 39.03 ± 0.85 | 39.03 / 0.00 | 0 | 382 |
| edf | simulator (edf, 934 Mbps) | 5 | 35.25 ± 0.21 | 35.25 / 0.00 |  |  |
| atc | HTB+migrate (T3) | 5 | 41.46 ± 0.92 | 41.46 / 0.00 | 34 | 380 |
| atc | qdisc in-band, matched | 5 | 38.86 ± 0.91 | 38.86 / 0.00 | 0 | 382 |
| atc | simulator (atc, 934 Mbps) | 5 | 35.25 ± 0.21 | 35.25 / 0.00 |  |  |

## Paired per-seed differences (policy minus fair, same seed and mechanism)

| policy | mechanism | seeds | mean diff | std | range |
|---|---|---|---|---|---|
| static_qos | HTB+migrate (T3) | 5 | -4.74 | 0.63 | -5.25 .. -4.01 |
| static_qos | qdisc in-band, matched | 5 | -4.61 | 1.24 | -6.28 .. -3.57 |
| static_qos | simulator | 5 | -5.12 | 0.66 | -6.04 .. -4.49 |
| srpt | HTB+migrate (T3) | 5 | +0.54 | 0.59 | -0.16 .. +1.35 |
| srpt | qdisc in-band, matched | 5 | +0.64 | 0.88 | -0.26 .. +1.65 |
| srpt | simulator | 5 | +1.00 | 0.87 | +0.01 .. +1.94 |
| edf | HTB+migrate (T3) | 5 | +0.24 | 0.59 | -0.45 .. +1.15 |
| edf | qdisc in-band, matched | 5 | -0.59 | 1.09 | -2.52 .. +0.03 |
| edf | simulator | 5 | -5.12 | 0.66 | -6.04 .. -4.49 |
| atc | HTB+migrate (T3) | 5 | -0.29 | 1.42 | -2.63 .. +1.24 |
| atc | qdisc in-band, matched | 5 | -0.77 | 1.80 | -2.87 .. +1.51 |
| atc | simulator | 5 | -5.12 | 0.66 | -6.04 .. -4.49 |
