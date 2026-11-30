D batches: 1990, stalled: 61 (3.1%), total D stall 450 ms over 5 seeds

| category | in stall window (ms) | % of D stall | in pre-stall window (ms) | % of pre-stall time |
|---|---|---|---|---|
| backlog | 0 | 0.0% | 0 | 0.0% |
| tcp_block | 0 | 0.0% | 27 | 0.9% |
| lag_promotion | 59 | 13.1% | 1257 | 43.4% |
| lag_controller | 0 | 0.0% | 152 | 5.3% |
| estimate | 0 | 0.0% | 60 | 2.1% |
| policy | 1 | 0.2% | 765 | 26.4% |
| unresolved | 146 | 32.4% | 658 | 22.7% |
|   of which: D in same or better band than C | 0 | 0.0% | 164 | 5.7% |
|   of which: no C op active | 146 | 32.4% | 494 | 17.1% |
| T_pre tail (batch done, preprocessing) | 241 | 53.5% | | |
| (stall window total) | 206 | 45.8% | 2894 | 100% |

D rate during policy samples: mean 26.5 MB/s, median 11.6 MB/s (fairness floor 11.7 MB/s); 56% of samples at or below 1.1x floor
D op-samples with a promotion pending: 19290; 100% are ops with every chunk already written to the socket, which migration cannot move

C (collective) stall: testbed 24046 ms, simulator 21177 ms over 500 iterations; mean excess per iteration 5.74 ms; testbed worse in 65% of iterations
| during C stall windows | ms | share |
|---|---|---|
| D in a better band than C | 7349 | 30.6% |
| D active, behind C (floor share only) | 6354 | 26.4% |
| no D op active | 10346 | 43.0% |
