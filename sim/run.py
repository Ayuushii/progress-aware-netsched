import argparse
import copy
import os
import pprint

import numpy as np
import pandas as pd

from .engine import GBPS10, Engine, run_static
from .metrics import events_df, jobs_df, offered_load
from .offline_opt import opt_cost
from .policies import LADDER, POLICIES, Policy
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

LADDER_JOBS = {'E0': ['coll', 'data'], 'E1a': ['L', 'S'], 'E1b': ['M', 'K'], 'E2': ['C', 'D_slack', 'C_value', 'D_value']}
CONFIGS['LADDER'] = {
    'ladder': True, 'H': 10.0, 'seeds': 10, 'alpha': 0.2, 'k': 2.0,
    'job_types': {n: CONFIGS[e]['job_types'][n] for e, names in LADDER_JOBS.items() for n in names},
    'scenarios': {'E0_mix': ['coll', 'data'], 'E1a': ['L', 'S'], 'E1b': ['M', 'K'], 'E2_slack': ['C', 'D_slack'],
                  'E2_value': ['C_value', 'D_value']},
    'rungs': {'L0': 'L0', 'L1': 'L1', 'L2': 'L2', 'L3': 'L3', 'L4': 'L4', 'L5': 'atc_oracle'},
    'static': {'seed': 0, 'n_instances': 200, 'n_values': [4, 6, 8], 'opt_from': 'results/raw/E3/costs.csv'},
    'rung_info': ['L0 network-only: event membership and remaining bytes of its released ops; key W_e/B (A = 1, no slack)',
                  'L1 + role: op class first (collective > metadata > read), then L0',
                  'L2 + slack: ATC form, A = 1; metadata uses its batch due (no lead); W_e = released ops only',
                  'L3 + accelerators: L2 with real A',
                  'L4 + dependencies: full ATC (metadata lead, unreleased buckets and reads in W_e)',
                  'L5 oracle: atc_oracle (true due times)'],
}

NOISE_JOBS = {'E1a': ['L', 'S'], 'E2': ['C_value', 'D_value']}
CONFIGS['NOISE'] = {
    'noise': True, 'H': 10.0, 'seeds': 10, 'alpha': 0.2, 'k': 2.0, 'policy': 'atc',
    'job_types': {n: CONFIGS[e]['job_types'][n] for e, names in NOISE_JOBS.items() for n in names},
    'scenarios': {'E1a': ['L', 'S'], 'E2_value': ['C_value', 'D_value']},
    'levels': [0.1, 0.25, 0.5], 'targets': ['T_c', 'A', 'both'],
    'noise_model': 'factor uniform in [1-x, 1+x]: drawn per iteration for the compute-time estimate T_c '
                   '(due times and slack), once per job for A; own RNG stream [seed, job, 1000], so compute '
                   'samples are unchanged',
}


B_REF = 50e9  # reference per-node NIC (bits/s) the real jobs are placed on; sets the total load (sum rho ~0.92)
F_MIX = 934e6 / B_REF  # every byte count scaled by this, T_c kept: each job's comm/compute ratio is unchanged
CONFIGS['MIXED'] = {
    'H': 20.0, 'seeds': 10, 'alpha': 0.2, 'k': 2.0, 'B': 934e6 / 8,
    'job_types': {
        # ResNet-50 DDP, 4 nodes x 8 A100: 25.6M params fp32 = 102.2 MB grads, 25 MB DDP buckets -> 4;
        # ring all-reduce sends 2(N-1)/N = 1.5x per node; 256 img/GPU at 2470 img/s (AMP) -> 0.1036 s
        'rn50': {'A': 32, 'T_c': 256 / 2470, 'f_bwd': 0.67,
                 'buckets': {'n': 4, 'bytes': 102.2e6 / 4 * 1.5 * F_MIX}},
        # BERT-large phase 1, 8 nodes x 8 A100: 330M params fp32 = 1.32 GB grads, 25 MB buckets -> 53; ring 1.75x;
        # 256 seq/GPU x 4 accumulation steps at 4591/8 seq/s per GPU -> 1.784 s; buckets only in the last micro-step
        'bert': {'A': 64, 'T_c': 256 * 4 / (4591 / 8), 'f_bwd': 0.17,
                 'buckets': {'n': 53, 'bytes': 1.32e9 / 53 * 1.75 * F_MIX}},
        # GPT-2 124M (nanoGPT), 2 nodes x 8 A100: 124M params fp32 = 496 MB grads, 25 MB buckets -> 20; ring 1.0x;
        # nanoGPT's per-GPU work (12 x 1024 tokens x 5 micro-steps) at 4 days / 600k iters -> 0.576 s
        'gpt2': {'A': 16, 'T_c': 4 * 86400 / 600000, 'f_bwd': 0.13,
                 'buckets': {'n': 20, 'bytes': 496e6 / 20 * 1.0 * F_MIX}},
        # Data-heavy vision: ResNet-50 on 1 node x 8 A100 (all-reduce stays on NVLink), JPEGs from remote storage:
        # one read per GPU per batch = 256 x ~108 KB; DataLoader prefetch_factor default 2 -> Q = q0 = 2
        'vis': {'A': 8, 'T_c': 256 / 2470,
                'data': {'R': 8, 'read_bytes': 256 * 108e3 * F_MIX, 'Q': 2, 'q0': 2, 'meta_bytes': 410}},
    },
    'scenarios': {'mixed': ['rn50', 'bert', 'gpt2', 'vis']},
    'changes': ['Design only (not run). Real-model jobs; bytes scaled by 934 Mbps / 50 Gbps, T_c kept.'],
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
            f'minimum stall (last-bucket transfer time): {floor:.3f} accel-s\n\n' + md_table(header, rows))


def gap_shares(vals):
    """Share of the L0 -> L5 gap closed by each rung after L0, in percent."""
    gap = vals[0] - vals[-1]
    return [f'{100 * (vals[i - 1] - vals[i]) / gap:+.0f}%' if abs(gap) > 1e-9 else '-' for i in range(1, len(vals))]


def run_ladder_exp(cfg, out_raw):
    B, H, seeds = cfg.get('B', GBPS10), cfg['H'], cfg['seeds']
    types, rungs = cfg['job_types'], cfg['rungs']
    all_jobs, all_events, mean = [], [], {}
    for scen, names in cfg['scenarios'].items():
        specs = [types[n] for n in names]
        for rung, pol in rungs.items():
            w = []
            for seed in range(seeds):
                eng = run_once(pol, build_jobs(specs, seed, H), cfg, B)
                jdf, edf = jobs_df(eng), events_df(eng)
                jdf.insert(1, 'name', names)
                for df in (jdf, edf):
                    df.insert(0, 'seed', seed)
                    df.insert(0, 'policy', pol)
                    df.insert(0, 'rung', rung)
                    df.insert(0, 'scenario', scen)
                all_jobs.append(jdf)
                all_events.append(edf)
                w.append(jdf.wasted.sum())
            mean[scen, rung] = (np.mean(w), np.std(w, ddof=1))
    pd.concat(all_jobs).to_csv(os.path.join(out_raw, 'jobs.csv'), index=False)
    pd.concat(all_events).to_csv(os.path.join(out_raw, 'events.csv'), index=False)

    st = cfg['static']
    opt = pd.read_csv(st['opt_from']).set_index(['n', 'instance'])
    rng = np.random.default_rng(st['seed'])
    rows = []
    for n in st['n_values']:
        for i in range(st['n_instances']):
            inst = random_static(rng, n, B)
            row = {'n': n, 'instance': i, 'opt': opt.loc[(n, i), 'opt']}
            for rung, pol in rungs.items():
                row[rung], _ = run_static(Policy(pol, k=cfg['k'], alpha=0.0), inst, B, cfg.get('epoch', 1e-3))
            if abs(row['L4'] - opt.loc[(n, i), 'atc']) > 1e-6 * max(1.0, row['L4']):
                raise RuntimeError(f'static instance ({n}, {i}) differs from E3')
            rows.append(row)
    sdf = pd.DataFrame(rows)
    sdf.to_csv(os.path.join(out_raw, 'static_costs.csv'), index=False)
    pos = sdf[sdf.opt > 1e-12]
    ratio = {r: (pos[r] / pos.opt).mean() for r in rungs}

    header = ['scenario'] + list(rungs)
    body = [[scen] + [f'{mean[scen, r][0]:.2f} ± {mean[scen, r][1]:.2f}' for r in rungs] for scen in cfg['scenarios']]
    body.append(['E3 static (mean cost/OPT)'] + [f'{ratio[r]:.3f}' for r in rungs])
    share = [[scen, '-'] + gap_shares([mean[scen, r][0] for r in rungs]) for scen in cfg['scenarios']]
    share.append(['E3 static', '-'] + gap_shares([ratio[r] for r in rungs]))
    info = '\n'.join(f'- {x}' for x in cfg['rung_info'])
    return (f'Rungs (same allocator and fairness floors; same jobs, seeds and compute samples):\n\n{info}\n\n'
            f'## Wasted accelerator-seconds (mean ± std over {seeds} seeds); E3 row: mean cost/OPT over '
            f'{len(pos)} static instances\n\n' + md_table(header, body) +
            '\n\n## Share of the L0 -> L5 gap closed by each rung\n\n' + md_table(header, share))


def run_noise_exp(cfg, out_raw):
    B, H, seeds, pol = cfg.get('B', GBPS10), cfg['H'], cfg['seeds'], cfg['policy']
    variants = [('none', 0.0)] + [(t, x) for t in cfg['targets'] for x in cfg['levels']]
    rows = []
    for scen, names in cfg['scenarios'].items():
        specs = [cfg['job_types'][n] for n in names]
        for target, x in variants:
            for seed in range(seeds):
                jobs = build_jobs(specs, seed, H)
                for j in jobs:
                    r = np.random.default_rng([seed, j.id, 1000])
                    f_t, f_a = 1 + r.uniform(-x, x, j.n_iter), 1 + r.uniform(-x, x)
                    j.set_estimates(tc_est=j.T_c * f_t if target in ('T_c', 'both') else None,
                                    A_est=j.A * f_a if target in ('A', 'both') else None)
                jdf = jobs_df(run_once(pol, jobs, cfg, B))
                rows.append({'scenario': scen, 'target': target, 'level': x, 'seed': seed, 'wasted': jdf.wasted.sum(),
                             'coll': jdf.wasted_coll.sum(), 'data': jdf.wasted_data.sum()})
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(out_raw, 'runs.csv'), index=False)
    g = df.groupby(['scenario', 'target', 'level']).wasted.agg(['mean', 'std'])
    header = ['noise on', 'level'] + [f'{s} wasted' for s in cfg['scenarios']] + [f'{s} vs no noise' for s in cfg['scenarios']]
    body = []
    for target, x in variants:
        cells = [f'{g.loc[(s, target, x), "mean"]:.2f} ± {g.loc[(s, target, x), "std"]:.2f}' for s in cfg['scenarios']]
        rel = [f'{g.loc[(s, target, x), "mean"] / g.loc[(s, "none", 0.0), "mean"]:.3f}' for s in cfg['scenarios']]
        body.append([target, f'±{100 * x:.0f}%' if x else '-'] + cells + rel)
    return f'Policy {pol}; noise model: {cfg["noise_model"]}.\n\n' + md_table(header, body)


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
    if cfg.get('ladder'):
        body = run_ladder_exp(cfg, out_raw)
    elif cfg.get('noise'):
        body = run_noise_exp(cfg, out_raw)
    elif cfg.get('static'):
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
