# T3: testbed vs simulator

Wasted accelerator-seconds, mean ± std over seeds. Simulator: same scaled configs and compute samples, B = 934 Mbps (`results/tables/T3.md`).

## E0_coll_alone (jobs: coll)

| policy | seeds | testbed wasted | simulator wasted | testbed coll / data | simulator coll / data | retransmits per run |
|---|---|---|---|---|---|---|
| fair (sim fair_job) | 5 | 35.26 ± 0.50 | 34.26 ± 0.00 | 35.26 / 0.00 | 34.26 / 0.00 | 0 ± 0 |
| static_qos | 5 | 35.87 ± 0.16 | 34.26 ± 0.00 | 35.87 / 0.00 | 34.26 / 0.00 | 0 ± 1 |
| srpt | 5 | 36.05 ± 1.05 | 34.26 ± 0.00 | 36.05 / 0.00 | 34.26 / 0.00 | 0 ± 1 |
| edf | 5 | 36.28 ± 0.96 | 34.26 ± 0.00 | 36.28 / 0.00 | 34.26 / 0.00 | 0 ± 0 |
| atc | 5 | 35.65 ± 0.42 | 34.26 ± 0.00 | 35.65 / 0.00 | 34.26 / 0.00 | 0 ± 0 |

## E0_data_alone (jobs: data)

| policy | seeds | testbed wasted | simulator wasted | testbed coll / data | simulator coll / data | retransmits per run |
|---|---|---|---|---|---|---|
| fair (sim fair_job) | 5 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0 ± 0 |
| static_qos | 5 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0 ± 0 |
| srpt | 5 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 17 ± 38 |
| edf | 5 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0 ± 0 |
| atc | 5 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 / 0.00 | 0.00 / 0.00 | 0 ± 0 |

## E0_both_alone (jobs: both)

| policy | seeds | testbed wasted | simulator wasted | testbed coll / data | simulator coll / data | retransmits per run |
|---|---|---|---|---|---|---|
| fair (sim fair_job) | 5 | 14.07 ± 0.03 | 13.70 ± 0.00 | 14.07 / 0.00 | 13.70 / 0.00 | 0 ± 0 |
| static_qos | 5 | 14.33 ± 0.11 | 13.70 ± 0.00 | 14.33 / 0.00 | 13.70 / 0.00 | 0 ± 0 |
| srpt | 5 | 14.36 ± 0.24 | 13.70 ± 0.00 | 14.36 / 0.00 | 13.70 / 0.00 | 0 ± 0 |
| edf | 5 | 14.29 ± 0.05 | 13.70 ± 0.00 | 14.29 / 0.00 | 13.70 / 0.00 | 0 ± 1 |
| atc | 5 | 14.25 ± 0.11 | 13.70 ± 0.00 | 14.25 / 0.00 | 13.70 / 0.00 | 7 ± 13 |

## E0_mix (jobs: coll, data)

| policy | seeds | testbed wasted | simulator wasted | testbed coll / data | simulator coll / data | retransmits per run |
|---|---|---|---|---|---|---|
| fair (sim fair_job) | 5 | 41.75 ± 1.09 | 40.37 ± 0.55 | 41.75 / 0.00 | 40.37 / 0.00 | 0 ± 1 |
| static_qos | 5 | 37.00 ± 0.58 | 35.25 ± 0.21 | 37.00 / 0.00 | 35.25 / 0.00 | 1 ± 1 |
| srpt | 5 | 42.29 ± 1.03 | 41.37 ± 0.90 | 42.29 / 0.00 | 41.37 / 0.00 | 47 ± 14 |
| edf | 5 | 41.99 ± 0.81 | 35.25 ± 0.21 | 41.99 / 0.00 | 35.25 / 0.00 | 63 ± 68 |
| atc | 5 | 41.46 ± 0.92 | 35.25 ± 0.21 | 41.46 / 0.00 | 35.25 / 0.00 | 34 ± 58 |

## E1a_mix (jobs: L, S)

| policy | seeds | testbed wasted | simulator wasted | testbed coll / data | simulator coll / data | retransmits per run |
|---|---|---|---|---|---|---|
| fair (sim fair_job) | 5 | 202.83 ± 7.54 | 191.29 ± 1.14 | 200.63 / 2.20 | 191.29 / 0.00 | 81 ± 55 |
| static_qos | 5 | 89.67 ± 2.77 | 78.79 ± 0.31 | 78.81 / 10.86 | 75.53 / 3.26 | 1497 ± 164 |
| srpt | 5 | 312.81 ± 11.17 | 301.12 ± 3.26 | 312.81 / 0.00 | 301.12 / 0.00 | 152 ± 30 |
| edf | 5 | 99.27 ± 3.03 | 80.96 ± 1.39 | 86.90 / 12.36 | 77.87 / 3.08 | 1074 ± 124 |
| atc | 5 | 112.87 ± 3.25 | 80.56 ± 0.98 | 105.47 / 7.40 | 77.45 / 3.11 | 894 ± 97 |

## E2_slack (jobs: C, D_slack)

| policy | seeds | testbed wasted | simulator wasted | testbed coll / data | simulator coll / data | retransmits per run |
|---|---|---|---|---|---|---|
| fair (sim fair_job) | 5 | 134.86 ± 2.30 | 126.54 ± 1.79 | 134.86 / 0.00 | 126.54 / 0.00 | 1 ± 1 |
| static_qos | 5 | 112.31 ± 8.45 | 87.54 ± 0.45 | 96.78 / 15.53 | 87.54 / 0.00 | 74 ± 23 |
| srpt | 5 | 156.69 ± 3.92 | 141.66 ± 3.62 | 156.13 / 0.56 | 141.66 / 0.00 | 1219 ± 225 |
| edf | 5 | 108.85 ± 3.28 | 87.54 ± 0.45 | 104.55 / 4.31 | 87.54 / 0.00 | 1055 ± 79 |
| atc | 5 | 115.53 ± 2.32 | 87.54 ± 0.45 | 113.08 / 2.45 | 87.54 / 0.00 | 520 ± 293 |

## E2_value (jobs: C_value, D_value)

| policy | seeds | testbed wasted | simulator wasted | testbed coll / data | simulator coll / data | retransmits per run |
|---|---|---|---|---|---|---|
| fair (sim fair_job) | 5 | 42.37 ± 0.48 | 41.30 ± 0.33 | 42.37 / 0.00 | 41.30 / 0.00 | 1 ± 1 |
| static_qos | 5 | 236.63 ± 4.59 | 212.65 ± 1.03 | 26.05 / 210.57 | 24.50 / 188.15 | 1 ± 3 |
| srpt | 5 | 44.49 ± 0.48 | 42.04 ± 0.25 | 44.49 / 0.00 | 42.04 / 0.00 | 819 ± 243 |
| edf | 5 | 115.91 ± 8.40 | 206.31 ± 2.81 | 31.73 / 84.18 | 24.81 / 181.50 | 809 ± 75 |
| atc | 5 | 53.82 ± 0.72 | 33.88 ± 0.38 | 38.59 / 15.23 | 33.88 / 0.00 | 451 ± 253 |
