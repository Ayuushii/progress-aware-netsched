# LADDER

Rungs (same allocator and fairness floors; same jobs, seeds and compute samples):

- L0 network-only: event membership and remaining bytes of its released ops; key W_e/B (A = 1, no slack)
- L1 + role: op class first (collective > metadata > read), then L0
- L2 + slack: ATC form, A = 1; metadata uses its batch due (no lead); W_e = released ops only
- L3 + accelerators: L2 with real A
- L4 + dependencies: full ATC (metadata lead, unreleased buckets and reads in W_e)
- L5 oracle: atc_oracle (true due times)

## Wasted accelerator-seconds (mean ± std over 10 seeds); E3 row: mean cost/OPT over 600 static instances

| scenario | L0 | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|---|
| E0_mix | 35.08 ± 0.91 | 32.96 ± 0.17 | 32.96 ± 0.17 | 32.96 ± 0.17 | 32.96 ± 0.17 | 32.96 ± 0.17 |
| E1a | 98.67 ± 5.62 | 70.26 ± 0.00 | 70.26 ± 0.00 | 70.26 ± 0.00 | 70.26 ± 0.00 | 70.26 ± 0.00 |
| E1b | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| E2_slack | 78.21 ± 1.13 | 71.66 ± 0.65 | 71.66 ± 0.65 | 71.66 ± 0.65 | 71.66 ± 0.65 | 71.66 ± 0.65 |
| E2_value | 32.99 ± 0.42 | 176.84 ± 1.45 | 52.40 ± 1.69 | 30.04 ± 0.42 | 30.15 ± 0.45 | 29.72 ± 0.38 |
| E3 static (mean cost/OPT) | 4.276 | 4.276 | 1.682 | 1.197 | 1.197 | 1.197 |

## Share of the L0 -> L5 gap closed by each rung

| scenario | L0 | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|---|
| E0_mix | - | +100% | +0% | +0% | +0% | +0% |
| E1a | - | +100% | -0% | +0% | +0% | +0% |
| E1b | - | - | - | - | - | - |
| E2_slack | - | +100% | +0% | +0% | +0% | +0% |
| E2_value | - | -4401% | +3807% | +684% | -3% | +13% |
| E3 static | - | +0% | +84% | +16% | +0% | +0% |

## Config

```python
{'ladder': True,
 'H': 10.0,
 'seeds': 10,
 'alpha': 0.2,
 'k': 2.0,
 'job_types': {'coll': {'A': 64,
                        'T_c': 0.2,
                        'buckets': {'n': 4, 'bytes': 12500000.0}},
               'data': {'A': 8,
                        'T_c': 0.05,
                        'data': {'R': 6,
                                 'read_bytes': 2000000.0,
                                 'Q': 4,
                                 'meta_bytes': 4096}},
               'L': {'A': 64,
                     'T_c': 0.2,
                     'buckets': {'n': 4, 'bytes': 25000000.0}},
               'S': {'A': 8,
                     'T_c': 0.05,
                     'data': {'R': 19,
                              'read_bytes': 2000000.0,
                              'Q': 4,
                              'meta_bytes': 4096}},
               'M': {'A': 32,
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
                              'meta_bytes': 4096}},
               'C': {'A': 32,
                     'T_c': 0.1,
                     'buckets': {'n': 4, 'bytes': 20000000.0}},
               'D_slack': {'A': 32,
                           'T_c': 0.1,
                           'data': {'R': 10,
                                    'read_bytes': 4000000.0,
                                    'Q': 2,
                                    'q0': 2,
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
 'scenarios': {'E0_mix': ['coll', 'data'],
               'E1a': ['L', 'S'],
               'E1b': ['M', 'K'],
               'E2_slack': ['C', 'D_slack'],
               'E2_value': ['C_value', 'D_value']},
 'rungs': {'L0': 'L0',
           'L1': 'L1',
           'L2': 'L2',
           'L3': 'L3',
           'L4': 'L4',
           'L5': 'atc_oracle'},
 'static': {'seed': 0,
            'n_instances': 200,
            'n_values': [4, 6, 8],
            'opt_from': 'results/raw/E3/costs.csv'},
 'rung_info': ['L0 network-only: event membership and remaining bytes of its '
               'released ops; key W_e/B (A = 1, no slack)',
               'L1 + role: op class first (collective > metadata > read), then '
               'L0',
               'L2 + slack: ATC form, A = 1; metadata uses its batch due (no '
               'lead); W_e = released ops only',
               'L3 + accelerators: L2 with real A',
               'L4 + dependencies: full ATC (metadata lead, unreleased buckets '
               'and reads in W_e)',
               'L5 oracle: atc_oracle (true due times)']}
```
