"""Mixed-workload tables for one mix: testbed mechanisms next to the simulator (results/raw/MIXED).

Usage: python3 tb/mix_tables.py <mix> <out.md> [mode=dir ...]
  e.g. python3 tb/mix_tables.py mixA results/testbed/MIX/mixA.md \\
         'qdisc in-band=results/testbed/MIX_inband' 'qdisc out-of-band=results/testbed/MIX_oob'
Available accel-s: sum over jobs of A x the job's finish time (the accelerators it holds while it runs).
Utilization: testbed, bytes sent by the root qdisc over the last job's finish (headers included);
simulator, payload bytes of all completed iterations over the last job's finish.
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from tb.q_tables import sent_bytes  # noqa: E402

POLICIES = ['fair', 'static_qos', 'srpt', 'edf', 'atc']
SIM_NAME = {'fair': 'fair_job'}
SIM_DIR = 'results/raw/MIXED'
JOBS = ['rn50', 'bert', 'gpt2', 'vis']


def iter_bytes(mix):
    from sim.run import CONFIGS
    t = CONFIGS['MIXED']['job_types']
    out = {}
    for n in JOBS:
        s = t[f'{mix}_{n}']
        out[n] = (s['buckets']['n'] * s['buckets']['bytes'] if 'buckets' in s else 0) + \
                 (s['data']['R'] * s['data']['read_bytes'] + s['data']['meta_bytes'] if 'data' in s else 0)
    return out


def ms(x):
    return f'{x.mean():.1f} ± {x.std():.1f}' if len(x) > 1 else f'{x.mean():.1f}'


def table(header, body):
    return '\n'.join(['| ' + ' | '.join(header) + ' |', '|' + '---|' * len(header)] +
                     ['| ' + ' | '.join(str(x) for x in r) + ' |' for r in body])


def main():
    mix, out = sys.argv[1], sys.argv[2]
    modes = [a.split('=', 1) for a in sys.argv[3:]]
    sim = pd.read_csv(f'{SIM_DIR}/jobs.csv')
    sim = sim[sim.scenario == mix].assign(name=lambda d: d.name.str.split('_', n=1).str[1])
    ib = iter_bytes(mix)
    src = [(name, d) for name, d in modes] + [('simulator', None)]
    data = {}
    for name, d in src:
        if d is None:
            j = sim.assign(policy=sim.policy.replace({v: k for k, v in SIM_NAME.items()}))
            r = None
        else:
            j, r = pd.read_csv(f'{d}/jobs.csv'), pd.read_csv(f'{d}/runs.csv')
            j, r = j[j.scenario == mix], r[r.scenario == mix]
        data[name] = (j, r, d)

    tot, per_w, per_s, diffs = [], [], [], []
    for p in POLICIES:
        for name, (j, r, d) in data.items():
            jp = j[j.policy == p]
            if jp.empty:
                continue
            g = jp.groupby('seed')
            w, avail, fin = g.wasted.sum(), g.apply(lambda x: (x.A * x.finish).sum()), g.finish.max()
            if d is None:
                util = g.apply(lambda x: sum(ib[n] * k for n, k in zip(x['name'], x.iters_done))) * 8 / fin / 1e6
                retr = ''
            else:
                util = pd.Series({sd: sent_bytes(f'{d}/tc/{mix}_{p}_{sd}.txt') * 8 / fin[sd] / 1e6 for sd in w.index})
                retr = f'{r[r.policy == p].retrans_segs.mean():.0f}'
            tot.append([p, name, len(w), ms(w), f'{100 * (w / avail).mean():.2f}%', retr, f'{util.mean():.0f}'])
            pj = jp.groupby('name')
            per_w.append([p, name] + [f'{pj.wasted.mean().get(n, float("nan")):.1f}' for n in JOBS])
            done = pj.apply(lambda x: f'{x.iters_done.min()}/{x.n_iter.max()}')
            slow = pj.apply(lambda x: (x.finish / (x.n_iter * x.T_c)).mean())
            per_s.append([p, name] + [f'{done.get(n, "-")}, {slow.get(n, float("nan")):.3f}' for n in JOBS])
    for other in ('fair', 'static_qos'):
        for name, (j, r, d) in data.items():
            a = j[j.policy == 'atc'].groupby('seed').wasted.sum()
            o = j[j.policy == other].groupby('seed').wasted.sum()
            dd = (a - o).dropna()
            if len(dd):
                diffs.append([f'atc - {other}', name, len(dd), f'{dd.mean():+.1f}', f'{dd.std():.1f}' if len(dd) > 1 else '-',
                              f'{dd.min():+.1f} .. {dd.max():+.1f}', f'{(dd < 0).sum()}/{len(dd)}'])
            for n in JOBS:
                aj = j[(j.policy == 'atc') & (j.name == n)].set_index('seed').wasted
                oj = j[(j.policy == other) & (j.name == n)].set_index('seed').wasted
                dj = (aj - oj).dropna()
                if len(dj) and other == 'fair':
                    diffs.append([f'  job {n}: atc - fair', name, len(dj), f'{dj.mean():+.1f}', '', '', ''])

    with open(out, 'w') as fh:
        fh.write(f'# Mixed workload: {mix}\n\nProfile-inspired, bandwidth-scaled emulations (`CONFIGS["MIXED"]` in sim/run.py). '
                 'Wasted accelerator-seconds; mean ± std over seeds. Wasted / available: wasted over sum of A x finish time. '
                 'Utilization in Mbps (testbed: on the wire; simulator: payload).\n\n'
                 + table(['policy', 'mechanism', 'seeds', 'wasted', 'wasted / available', 'retransmits per run', 'utilization'], tot)
                 + '\n\n## Per-job wasted accel-s (mean over seeds)\n\n'
                 + table(['policy', 'mechanism'] + JOBS, per_w)
                 + '\n\n## Per-job iterations completed (min over seeds / target) and slowdown (finish / (n_iter x T_c), mean)\n\n'
                 + table(['policy', 'mechanism'] + JOBS, per_s)
                 + '\n\n## Paired per-seed differences (negative: atc wastes less)\n\n'
                 + table(['comparison', 'mechanism', 'seeds', 'mean diff', 'std', 'range', 'seeds atc wins'], diffs) + '\n')


if __name__ == '__main__':
    main()
