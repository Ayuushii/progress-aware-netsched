"""Phase Q tables for one scenario: the qdisc (in-band and out-of-band) next to T3 (HTB + migrate) and the simulator.

Usage: python3 tb/q_tables.py <scenario> <out.md> [mode=dir ...]
  e.g. python3 tb/q_tables.py E2_value results/testbed/Q/E2_value.md \\
         'HTB+migrate (T3)=results/testbed/T3' 'qdisc in-band=results/testbed/Q_E2_inband' \\
         'qdisc out-of-band=results/testbed/Q_E2_oob'
Utilization: bytes sent by the root qdisc (tc dump) over the run's duration (last job's finish).
Paired differences: each policy minus fair, same seed and same mechanism, with the number of seeds where the
policy wastes less; then atc minus static_qos and atc minus edf.
"""
import re
import sys

import pandas as pd

POLICIES = ['fair', 'static_qos', 'srpt', 'edf', 'atc']
SIM_NAME = {'fair': 'fair_job'}
SIM_DIR = 'results/raw/T3'


def ms(x):
    return f'{x.mean():.2f} ± {x.std():.2f}' if len(x) > 1 else f'{x.mean():.2f}'


def per_seed(j):
    g = j.groupby('seed')
    return pd.DataFrame({'wasted': g.wasted.sum(), 'coll': g.wasted_coll.sum(), 'data': g.wasted_data.sum(),
                         'finish': g.finish.max()})


def sent_bytes(path):
    text = open(path).read()  # htb: root class 1:1; atcq: the first qdisc listed, the tbf root
    m = re.search(r'class htb 1:1 [^\n]*\n Sent (\d+) bytes', text) or re.search(r' Sent (\d+) bytes', text)
    return int(m.group(1)) if m else float('nan')


def load(d, scen):
    j, r = pd.read_csv(f'{d}/jobs.csv'), pd.read_csv(f'{d}/runs.csv')
    return j[j.scenario == scen], r[r.scenario == scen]


def main():
    scen, out = sys.argv[1], sys.argv[2]
    modes = [a.split('=', 1) for a in sys.argv[3:]]
    sim = pd.read_csv(f'{SIM_DIR}/jobs.csv')
    sim = sim[sim.scenario == scen]
    rows, diffs = [], []
    for p in POLICIES:
        s = per_seed(sim[sim.policy == SIM_NAME.get(p, p)])
        added = False
        for name, d in modes:
            j, r = load(d, scen)
            t = per_seed(j[j.policy == p])
            if t.empty:
                continue
            added = True
            rr = r[r.policy == p].set_index('seed')
            util = pd.Series({sd: sent_bytes(f'{d}/tc/{scen}_{p}_{sd}.txt') * 8 / t.finish[sd] / 1e6 for sd in t.index})
            rows.append([p, name, len(t), ms(t.wasted), f'{t.coll.mean():.2f} / {t.data.mean():.2f}',
                         f'{rr.retrans_segs.mean():.0f}', f'{util.mean():.0f}'])
            if p != 'fair':
                f = per_seed(j[j.policy == 'fair'])
                dd = (t.wasted - f.wasted).dropna()
                if len(dd):
                    diffs.append([p, name, len(dd), f'{dd.mean():+.2f}', f'{dd.std():.2f}' if len(dd) > 1 else '-',
                                  f'{dd.min():+.2f} .. {dd.max():+.2f}', f'{(dd < 0).sum()}/{len(dd)}'])
        if added and len(s):
            rows.append([p, f'simulator ({SIM_NAME.get(p, p)}, 934 Mbps)', len(s), ms(s.wasted),
                         f'{s.coll.mean():.2f} / {s.data.mean():.2f}', '', ''])
            if p != 'fair':
                f = per_seed(sim[sim.policy == 'fair_job'])
                dd = (s.wasted - f.wasted).dropna()
                diffs.append([p, 'simulator', len(dd), f'{dd.mean():+.2f}', f'{dd.std():.2f}', f'{dd.min():+.2f} .. {dd.max():+.2f}',
                              f'{(dd < 0).sum()}/{len(dd)}'])
    vs = []
    for other in ('static_qos', 'edf'):
        for name, d in modes + [('simulator', None)]:
            if d is None:
                a, o = per_seed(sim[sim.policy == 'atc']), per_seed(sim[sim.policy == other])
            else:
                j, _ = load(d, scen)
                a, o = per_seed(j[j.policy == 'atc']), per_seed(j[j.policy == other])
            dd = (a.wasted - o.wasted).dropna()
            if len(dd):
                vs.append([f'atc - {other}', name, len(dd), f'{dd.mean():+.2f}', f'{dd.std():.2f}' if len(dd) > 1 else '-',
                           f'{dd.min():+.2f} .. {dd.max():+.2f}', f'{(dd < 0).sum()}/{len(dd)}'])

    def table(header, body):
        return '\n'.join(['| ' + ' | '.join(header) + ' |', '|' + '---|' * len(header)] +
                         ['| ' + ' | '.join(str(x) for x in r) + ' |' for r in body])

    with open(out, 'w') as fh:
        fh.write(f'# Phase Q: {scen}\n\nWasted accelerator-seconds, mean ± std over seeds. Utilization in Mbps.\n\n'
                 + table(['policy', 'mechanism', 'seeds', 'wasted', 'coll / data', 'retransmits per run', 'utilization'], rows)
                 + '\n\n## Paired per-seed differences (policy minus fair, same seed and mechanism)\n\n'
                 + table(['policy', 'mechanism', 'seeds', 'mean diff', 'std', 'range', 'seeds won'], diffs)
                 + '\n\n## atc against the other priority policies (paired per seed)\n\n'
                 + table(['comparison', 'mechanism', 'seeds', 'mean diff', 'std', 'range', 'seeds atc wins'], vs) + '\n')


if __name__ == '__main__':
    main()
