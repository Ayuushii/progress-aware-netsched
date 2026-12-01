# NOISE

Policy atc; noise model: factor uniform in [1-x, 1+x]: drawn per iteration for the compute-time estimate T_c (due times and slack), once per job for A; own RNG stream [seed, job, 1000], so compute samples are unchanged.

| noise on | level | E1a wasted | E2_value wasted | E1a vs no noise | E2_value vs no noise |
|---|---|---|---|---|---|
| none | - | 70.26 ± 0.00 | 30.15 ± 0.45 | 1.000 | 1.000 |
| T_c | ±10% | 70.26 ± 0.00 | 29.52 ± 0.42 | 1.000 | 0.979 |
| T_c | ±25% | 70.26 ± 0.00 | 29.48 ± 0.41 | 1.000 | 0.978 |
| T_c | ±50% | 70.51 ± 0.36 | 30.48 ± 0.57 | 1.004 | 1.011 |
| A | ±10% | 70.26 ± 0.00 | 30.02 ± 0.42 | 1.000 | 0.996 |
| A | ±25% | 70.26 ± 0.00 | 29.85 ± 0.82 | 1.000 | 0.990 |
| A | ±50% | 70.26 ± 0.00 | 30.13 ± 0.84 | 1.000 | 0.999 |
| both | ±10% | 70.26 ± 0.00 | 29.65 ± 0.28 | 1.000 | 0.984 |
| both | ±25% | 70.26 ± 0.00 | 29.45 ± 0.50 | 1.000 | 0.977 |
| both | ±50% | 70.52 ± 0.36 | 30.89 ± 1.47 | 1.004 | 1.025 |

## Config

```python
{'noise': True,
 'H': 10.0,
 'seeds': 10,
 'alpha': 0.2,
 'k': 2.0,
 'policy': 'atc',
 'job_types': {'L': {'A': 64,
                     'T_c': 0.2,
                     'buckets': {'n': 4, 'bytes': 25000000.0}},
               'S': {'A': 8,
                     'T_c': 0.05,
                     'data': {'R': 19,
                              'read_bytes': 2000000.0,
                              'Q': 4,
                              'meta_bytes': 4096}},
               'C_value': {'A': 8,
                           'T_c': 0.1,
                           'buckets': {'n': 4, 'bytes': 20000000.0}},
               'D_value': {'A': 64,
                           'T_c': 0.025,
                           'data': {'R': 4,
                                    'read_bytes': 3125000.0,
                                    'Q': 2,
                                    'q0': 2,
                                    'meta_bytes': 4096}}},
 'scenarios': {'E1a': ['L', 'S'], 'E2_value': ['C_value', 'D_value']},
 'levels': [0.1, 0.25, 0.5],
 'targets': ['T_c', 'A', 'both'],
 'noise_model': 'factor uniform in [1-x, 1+x]: drawn per iteration for the '
                'compute-time estimate T_c (due times and slack), once per job '
                'for A; own RNG stream [seed, job, 1000], so compute samples '
                'are unchanged'}
```
