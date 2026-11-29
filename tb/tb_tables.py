"""T3 tables: testbed wasted accel-s next to the simulator for the same policy and scaled config.

Usage: python3 tb/tb_tables.py <testbed exp dir> <simulator raw dir> <out.md>
  e.g. python3 tb/tb_tables.py results/testbed/T3 results/raw/T3 results/testbed/T3/tables.md
Testbed fair is compared with the simulator's fair_job (HTB shares per job).
"""
import sys

import pandas as pd

POLICIES = ['fair', 'static_qos', 'srpt', 'edf', 'atc']
SIM_NAME = {'fair': 'fair_job'}


def per_seed(jobs):
    g = jobs.groupby('seed')
    return pd.DataFrame({'wasted': g.wasted.sum(), 'coll': g.wasted_coll.sum(), 'data': g.wasted_data.sum()})


def ms(x):
    return f'{x.mean():.2f} ± {x.std():.2f}' if len(x) > 1 else f'{x.mean():.2f}'


def main():
    tb_dir, sim_dir, out = sys.argv[1:4]
    tj, tr = pd.read_csv(f'{tb_dir}/jobs.csv'), pd.read_csv(f'{tb_dir}/runs.csv')
    sj = pd.read_csv(f'{sim_dir}/jobs.csv')
    sections = []
    for scen in dict.fromkeys(tj.scenario):
        rows = []
        for p in POLICIES:
            t = tj[(tj.scenario == scen) & (tj.policy == p)]
            if t.empty:
                continue
            sp = SIM_NAME.get(p, p)
            s = sj[(sj.scenario == scen) & (sj.policy == sp)]
            ts, ss = per_seed(t), per_seed(s)
            r = tr[(tr.scenario == scen) & (tr.policy == p)].retrans_segs
            rows.append([p if sp == p else f'{p} (sim {sp})', len(ts), ms(ts.wasted), ms(ss.wasted) if len(ss) else '-',
                         f'{ts.coll.mean():.2f} / {ts.data.mean():.2f}',
                         f'{ss.coll.mean():.2f} / {ss.data.mean():.2f}' if len(ss) else '-',
                         f'{r.mean():.0f} ± {r.std():.0f}' if len(r) > 1 else f'{r.mean():.0f}'])
        header = ['policy', 'seeds', 'testbed wasted', 'simulator wasted', 'testbed coll / data',
                  'simulator coll / data', 'retransmits per run']
        lines = ['| ' + ' | '.join(header) + ' |', '|' + '---|' * len(header)]
        lines += ['| ' + ' | '.join(str(x) for x in row) + ' |' for row in rows]
        names = ', '.join(dict.fromkeys(tj[tj.scenario == scen].sort_values('job').name))
        sections.append(f'## {scen} (jobs: {names})\n\n' + '\n'.join(lines))
    with open(out, 'w') as f:
        f.write('# T3: testbed vs simulator\n\nWasted accelerator-seconds, mean ± std over seeds. Simulator: same '
                'scaled configs and compute samples, B = 934 Mbps (`results/tables/T3.md`).\n\n'
                + '\n\n'.join(sections) + '\n')


if __name__ == '__main__':
    main()
