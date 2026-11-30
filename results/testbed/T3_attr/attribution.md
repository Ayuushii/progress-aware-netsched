D batches: 1990, stalled: 181 (9.1%), total D stall 1293 ms over 5 seeds

| category | in stall window (ms) | % of D stall | in pre-stall window (ms) | % of pre-stall time |
|---|---|---|---|---|
| backlog | 144 | 11.1% | 2054 | 23.6% |
| tcp_block | 28 | 2.2% | 402 | 4.6% |
| lag_promotion | 138 | 10.7% | 3762 | 43.2% |
| lag_controller | 0 | 0.0% | 276 | 3.2% |
| estimate | 0 | 0.0% | 109 | 1.3% |
| policy | 9 | 0.7% | 2716 | 31.2% |
| unresolved | 298 | 23.0% | 1192 | 13.7% |
|   of which: D in same or better band than C | 12 | 0.9% | 163 | 1.9% |
|   of which: no C op active | 286 | 22.1% | 1029 | 11.8% |
| T_pre tail (batch done, preprocessing) | 701 | 54.2% | | |
| (stall window total) | 584 | 45.2% | 8700 | 100% |

D rate during policy samples: mean 25.8 MB/s, median 11.6 MB/s (fairness floor 11.7 MB/s); 53% of samples at or below 1.1x floor
D op-samples with a promotion pending: 50754; 94% are ops with every chunk already written to the socket, which migration cannot move
D migrations: 348; new connection cwnd at migration: median 84, min 10, 10th pct 36 packets (path BDP ~32)
