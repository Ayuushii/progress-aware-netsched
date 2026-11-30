import argparse
import copy
import os
import pprint

import numpy as np
import pandas as pd

from .engine import GBPS10, Engine, run_static
from .metrics import events_df, jobs_df, offered_load
from .offline_opt import opt_cost
from .policies import POLICIES, Policy
from .workload import make_job, random_static

MB = 1e6

CONFIGS = {
    'E0': {
        'H': 10.0, 'seeds': 10, 'alpha': 0.2, 'k': 2.0,
        'job_types': {
            'coll': {'A': 64, 'T_c': 0.2, 'buckets': {'n': 4, 'bytes': 12.5 * MB}},
            'data': {'A': 8, 'T_c': 0.05, 'data': {'R': 6, 'read_bytes': 2 * MB, 'Q': 4, 'meta_bytes': 4096}},
            'both': {'A': 32, 'T_c': 0.1, 'buckets': {'n': 4, 'bytes': 5 * MB},
                     'data': {'R': 4, 'read_bytes': 2 * MB, 'Q': 4, 'meta_bytes': 4096}},
        },
        'scenarios': {'coll_alone': ['coll'], 'data_alone': ['data'], 'both_alone': ['both'],
                      'mix': ['coll', 'data']},
        'changes': ["Job types are E1a's L and S scaled down (L buckets 25 MB -> 12.5 MB, S reads R 8 -> 6) "
                    "so the coll+data mix sits at rho ~0.4."],
    },
    'E1a': {
        'H': 10.0, 'seeds': 10, 'alpha': 0.2, 'k': 2.0,
        'job_types': {
            'L': {'A': 64, 'T_c': 0.2, 'buckets': {'n': 4, 'bytes': 25 * MB}},
            'S': {'A': 8, 'T_c': 0.05, 'data': {'R': 19, 'read_bytes': 2 * MB, 'Q': 4, 'meta_bytes': 4096}},
        },
        'scenarios': {'mix': ['L', 'S']},
        'changes': ['S: R 8 -> 19 (each read kept at 2 MB) to raise rho from 0.66 to ~1.0.'],
    },
    'E1b': {
        'H': 10.0, 'seeds': 10, 'alpha': 0.2, 'k': 2.0,
        'job_types': {
            'M': {'A': 32, 'T_c': 0.09, 'data': {'R': 4, 'read_bytes': 16 * MB, 'Q': 2, 'meta_bytes': 4096}},
            'K': {'A': 8, 'T_c': 0.125, 'data': {'R': 1, 'read_bytes': 64 * MB, 'Q': 8, 'meta_bytes': 4096}},
        },
        'scenarios': {'mix': ['M', 'K']},
        'changes': ['PLAN gives no T_c: M uses 90 ms and K uses 125 ms, giving rho ~0.98.'],
    },
    'E2': {
        'H': 10.0, 'seeds': 10, 'alpha': 0.2, 'k': 2.0,
        'job_types': {
            'C': {'A': 32, 'T_c': 0.1, 'buckets': {'n': 4, 'bytes': 20 * MB}},
            'D_drain': {'A': 32, 'T_c': 0.1,
                        'data': {'R': 16, 'read_bytes': 4 * MB, 'Q': 8, 'q0': 8, 'meta_bytes': 4096}},
            'D_slack': {'A': 32, 'T_c': 0.1,
                        'data': {'R': 10, 'read_bytes': 4 * MB, 'Q': 2, 'q0': 2, 'meta_bytes': 4096}},
            'C_value': {'A': 8, 'T_c': 0.1, 'buckets': {'n': 4, 'bytes': 20 * MB}},
            'D_value': {'A': 64, 'T_c': 0.025,
                        'data': {'R': 4, 'read_bytes': 3.125 * MB, 'Q': 2, 'q0': 2, 'meta_bytes': 4096}},
        },
        'scenarios': {'drain': ['C', 'D_drain'], 'slack': ['C', 'D_slack'],
                      'value': ['C_value', 'D_value']},
        'timeseries': {'scenario': 'drain', 'seed': 0, 'job': 'D_drain', 'other': 'C',
                       'policies': ['atc', 'static_qos', 'fair_flow']},
        'changes': ['drain: Q raised 4 -> 8 so D can start at q0 = 8.',
                    'slack: same C; D reads R 16 -> 10 (4 MB each) for total rho ~0.95, Q = q0 = 2.',
                    'value: C A = 8; D A = 64, T_c = 25 ms, Q = q0 = 2, 4 x 3.125 MB reads (rho_D ~0.40). '
                    'One run, no tuning.'],
    },
    'E3': {
        'static': True, 'seed': 0, 'n_instances': 200, 'n_values': [4, 6, 8], 'k': 2.0,
        'excluded': {'crux_like': 'its priority needs job-level T_c and bytes per iteration; static '
                                  'instances have no jobs (not aliased to atc_noslack)'},
        'labels': {'static_qos': 'FIFO (no classes in static mode)'},
    },
}


def scaled(spec, f=0.1, meta=410):
    """Job spec with bytes scaled by f (metadata set to `meta` bytes) for the 1 Gbps testbed."""
    s = copy.deepcopy(spec)
    if 'buckets' in s:
        s['buckets']['bytes'] *= f
    if 'data' in s:
        s['data']['read_bytes'] *= f
        s['data']['meta_bytes'] = meta
    return s


T3_JOBS = {'E0': ['coll', 'data', 'both'], 'E1a': ['L', 'S'], 'E2': ['C', 'D_slack', 'C_value', 'D_value']}
CONFIGS['T3'] = {
    'H': 10.0, 'seeds': 5, 'alpha': 0.2, 'k': 2.0, 'B': 934e6 / 8,
    'job_types': {n: scaled(CONFIGS[e]['job_types'][n]) for e, names in T3_JOBS.items() for n in names},
    'scenarios': {'E0_coll_alone': ['coll'], 'E0_data_alone': ['data'], 'E0_both_alone': ['both'],
                  'E0_mix': ['coll', 'data'], 'E1a_mix': ['L', 'S'], 'E2_slack': ['C', 'D_slack'],
                  'E2_value': ['C_value', 'D_value']},
    'changes': ['Testbed comparison (PLAN T3): E0/E1a/E2 job types with bytes scaled by 0.1 (metadata 410 B), '
                'B = measured testbed goodput 934 Mbps.'],
}


def md_table(header, rows):
    lines = ['| ' + ' | '.join(header) + ' |', '|' + '---|' * len(header)]
    lines += ['| ' + ' | '.join(str(x) for x in r) + ' |' for r in rows]
    return '\n'.join(lines)


def build_jobs(specs, seed, H):
    return [make_job(i, s, np.random.default_rng([seed, i]), H) for i, s in enumerate(specs)]


def stall_floor(jobs, B):
    """Last bucket is released at end of compute, so its transfer is always exposed."""
    return sum(j.A * j.n_iter * j.buckets[-1][0] / B for j in jobs if j.buckets)


def run_once(policy, jobs, cfg, B, hook=None):
    eng = Engine(Policy(policy, k=cfg.get('k', 2.0), alpha=cfg.get('alpha', 0.2)), B,
                 cfg.get('epoch', 1e-3))
    if hook:
        eng.hook, eng.tick_all = hook, True
    for j in jobs:
        eng.add_job(j)
    eng.run()
    return eng


def timeseries_hook(rows, jid, other):
    """One sample per epoch: job jid's queue depth and rate share, max index of both jobs' ops."""
    last = [None]

    def hook(eng):
        b = round(eng.t / eng.epoch, 6) // 1
        if b == last[0]:
            return
        last[0] = b
        pol, ops = eng.policy, eng.active
        idx = [None] * len(ops) if pol.name in ('fair_flow', 'fair_job') else [-k[0] for k in pol.keys(ops, eng)]

        def max_idx(j):
            v = [x for o, x in zip(ops, idx) if o.job == j and x is not None]
            return max(v) if v else float('nan')

        rows.append({'policy': pol.name, 't': eng.t, 'D_queue': len(eng.jobs[jid].queue),
                     'D_inflight': len(eng.jobs[jid].inflight),
                     'D_rate_share': sum(o.rate for o in ops if o.job == jid) / eng.B,
                     'C_max_index': max_idx(other), 'D_max_index': max_idx(jid)})
    return hook


def run_jobs_exp(cfg, policies, seeds, out_raw):
    B = cfg.get('B', GBPS10)
    H = cfg.get('H', 10.0)
    types = cfg['job_types']
    ts = cfg.get('timeseries')
    sections, all_events, all_jobs, ts_rows = [], [], [], []
    for scen, names in cfg['scenarios'].items():
        specs = [types[n] for n in names]
        rows = []
        for seed in range(seeds):
            for p in policies:
                jobs = build_jobs(specs, seed, H)
                hook = None
                if ts and scen == ts['scenario'] and seed == ts['seed'] and p in ts['policies']:
                    hook = timeseries_hook(ts_rows, names.index(ts['job']), names.index(ts['other']))
                eng = run_once(p, jobs, cfg, B, hook)
                jdf = jobs_df(eng)
                jdf.insert(1, 'name', names)
                for df in (jdf, edf := events_df(eng)):
                    df.insert(0, 'seed', seed)
                    df.insert(0, 'policy', p)
                    df.insert(0, 'scenario', scen)
                all_jobs.append(jdf)
                all_events.append(edf)
                row = {'policy': p, 'seed': seed, 'wasted': jdf.wasted.sum(),
                       'coll': jdf.wasted_coll.sum(), 'data': jdf.wasted_data.sum(),
                       'floor': stall_floor(jobs, B)}
                for n, w in zip(names, jdf.wasted):
                    row[f'w_{n}'] = w
                rows.append(row)
        df = pd.DataFrame(rows)
        sections.append(scenario_section(scen, names, df, policies, offered_load(jobs, B)))
    pd.concat(all_events).to_csv(os.path.join(out_raw, 'events.csv'), index=False)
    pd.concat(all_jobs).to_csv(os.path.join(out_raw, 'jobs.csv'), index=False)
    if ts_rows:
        pd.DataFrame(ts_rows).to_csv(os.path.join(out_raw, 'timeseries.csv'), index=False)
    return '\n\n'.join(sections)


def scenario_section(scen, names, df, policies, rho):
    g = df.drop(columns='seed').groupby('policy')
    m, s = g.mean(), g.std()
    floor = m['floor'].iloc[0]
    ref, ref_x = m.loc['fair_flow', 'wasted'], m.loc['fair_flow', 'wasted'] - floor
    header = ['policy', 'wasted accel-s (mean ± std)', 'norm. to fair_flow', 'above min. stall',
              'above min. stall norm.', 'collective', 'data'] + [f'job {n}' for n in names]
    rows = []
    for p in policies:
        x = m.loc[p, 'wasted'] - floor
        rows.append([p, f"{m.loc[p, 'wasted']:.3f} ± {s.loc[p, 'wasted']:.3f}",
                     f"{m.loc[p, 'wasted'] / ref:.3f}" if ref > 0 else '-',
                     f'{x:.3f}', f'{x / ref_x:.3f}' if ref_x > 1e-9 else '-',
                     f"{m.loc[p, 'coll']:.3f}", f"{m.loc[p, 'data']:.3f}"]
                    + [f"{m.loc[p, f'w_{n}']:.3f}" for n in names])
    return (f'### {scen} (jobs: {", ".join(names)})\n\nrho = {rho:.3f}  \n'
            f'minimum stall (last bucket's transfer time): {floor:.3f} accel-s\n\n' + md_table(header, rows))


def run_static_exp(cfg, policies, out_raw):
    B = cfg.get('B', GBPS10)
    k = cfg.get('k', 2.0)
    excluded = cfg.get('excluded', {})
    pols = [p for p in policies if p not in excluded]
    rng = np.random.default_rng(cfg.get('seed', 0))
    rows = []
    for n in cfg['n_values']:
        for i in range(cfg['n_instances']):
            inst = random_static(rng, n, B)
            opt, _ = opt_cost(inst, B)
            row = {'n': n, 'instance': i, 'opt': opt}
            for p in pols:
                row[p], _ = run_static(Policy(p, k=k, alpha=0.0), inst, B, cfg.get('epoch', 1e-3))
            rows.append(row)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(out_raw, 'costs.csv'), index=False)
    sections = []
    for n, d in [(n, df[df.n == n]) for n in cfg['n_values']] + [('all', df)]:
        zero = d.opt <= 1e-12
        pos = d[~zero]
        header = ['policy', 'mean cost/OPT', 'p95 cost/OPT', 'frac = OPT', 'frac = 0 when OPT = 0']
        tab = []
        for p in pols:
            r = pos[p] / pos.opt
            eq = (d[p] <= d.opt * (1 + 1e-6) + 1e-9).mean()
            z = (d[zero][p] <= 1e-9).mean() if zero.any() else float('nan')
            tab.append([cfg.get('labels', {}).get(p, p), f'{r.mean():.3f}', f'{np.percentile(r, 95):.3f}', f'{eq:.3f}', f'{z:.3f}'])
        sections.append(f'### n = {n}\n\ninstances: {len(d)}, OPT = 0 (excluded from ratios): '
                        f'{int(zero.sum())}\n\n' + md_table(header, tab))
    notes = '\n'.join(f'- {p} excluded: {why}' for p, why in excluded.items())
    return notes + '\n\n' + '\n\n'.join(sections)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', required=True)
    ap.add_argument('--seeds', type=int)
    ap.add_argument('--policies', nargs='*', default=POLICIES)
    args = ap.parse_args()
    cfg = CONFIGS[args.exp]
    out_raw = os.path.join('results', 'raw', args.exp)
    os.makedirs(out_raw, exist_ok=True)
    os.makedirs(os.path.join('results', 'tables'), exist_ok=True)
    if cfg.get('static'):
        body = run_static_exp(cfg, args.policies, out_raw)
    else:
        body = run_jobs_exp(cfg, args.policies, args.seeds or cfg.get('seeds', 10), out_raw)
    text = (f'# {args.exp}\n\n{body}\n\n## Config\n\n```python\n'
            f'{pprint.pformat(cfg, sort_dicts=False)}\n```\n')
    with open(os.path.join('results', 'tables', f'{args.exp}.md'), 'w') as f:
        f.write(text)
    print(text)


if __name__ == '__main__':
    main()
