# E1b

### mix (jobs: M, K)

rho = 0.979  
minimum stall (last bucket's transfer time): 0.000 accel-s

| policy | wasted accel-s (mean ± std) | norm. to fair_flow | above min. stall | above min. stall norm. | collective | data | job M | job K |
|---|---|---|---|---|---|---|---|---|
| fair_flow | 0.000 ± 0.000 | - | 0.000 | - | 0.000 | 0.000 | 0.000 | 0.000 |
| fair_job | 0.000 ± 0.000 | - | 0.000 | - | 0.000 | 0.000 | 0.000 | 0.000 |
| srpt | 0.000 ± 0.000 | - | 0.000 | - | 0.000 | 0.000 | 0.000 | 0.000 |
| edf | 0.000 ± 0.000 | - | 0.000 | - | 0.000 | 0.000 | 0.000 | 0.000 |
| static_qos | 0.000 ± 0.000 | - | 0.000 | - | 0.000 | 0.000 | 0.000 | 0.000 |
| safs_like | 0.000 ± 0.000 | - | 0.000 | - | 0.000 | 0.000 | 0.000 | 0.000 |
| crux_like | 0.000 ± 0.000 | - | 0.000 | - | 0.000 | 0.000 | 0.000 | 0.000 |
| coflow | 0.000 ± 0.000 | - | 0.000 | - | 0.000 | 0.000 | 0.000 | 0.000 |
| atc_noslack | 0.000 ± 0.000 | - | 0.000 | - | 0.000 | 0.000 | 0.000 | 0.000 |
| atc | 0.000 ± 0.000 | - | 0.000 | - | 0.000 | 0.000 | 0.000 | 0.000 |
| atc_oracle | 0.000 ± 0.000 | - | 0.000 | - | 0.000 | 0.000 | 0.000 | 0.000 |

## Config

```python
{'H': 10.0,
 'seeds': 10,
 'alpha': 0.2,
 'k': 2.0,
 'job_types': {'M': {'A': 32,
                     'T_c': 0.09,
                     'data': {'R': 4,
                              'read_bytes': 16000000.0,
                              'Q': 2,
                              'meta_bytes': 4096}},
               'K': {'A': 8,
                     'T_c': 0.125,
                     'data': {'R': 1,
                              'read_bytes': 64000000.0,
                              'Q': 8,
                              'meta_bytes': 4096}}},
 'scenarios': {'mix': ['M', 'K']},
 'changes': ['PLAN gives no T_c: M uses 90 ms and K uses 125 ms, giving rho '
             '~0.98.']}
```
