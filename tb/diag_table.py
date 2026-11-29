"""Usage: python3 tb/diag_table.py <results/testbed> <exp>...  (E2-value runs with migrations.csv)
Diagnostic table: wasted, retransmits, D stalled-batch fraction, and the share of D (batch) and C (sync)
stall spent waiting on data left on an old connection after a migration."""
import os
import statistics as st
import sys

import pandas as pd

T_PRE = 0.005
root = sys.argv[1]


def union_overlap(intervals, lo, hi):
    """Length of (union of intervals) intersected with [lo, hi]."""
    segs = sorted((max(a, lo), min(b, hi)) for a, b in intervals if min(b, hi) > max(a, lo))
    total, cur_a, cur_b = 0.0, None, None
    for a, b in segs:
        if cur_b is None or a > cur_b:
            if cur_b is not None:
                total += cur_b - cur_a
            cur_a, cur_b = a, b
        else:
            cur_b = max(cur_b, b)
    return total + (cur_b - cur_a if cur_b is not None else 0.0)


def straggler_share(ev, mig, seed, job, kind):
    e = ev[(ev.seed == seed) & (ev.job == job) & (ev.type == kind) & (ev.stall > 0)]
    m = mig[(mig.seed == seed) & (mig.job == job)] if len(mig) else mig
    by_ev = {k: list(zip(g.last_ack_new, g.last_ack_old)) for k, g in m.groupby('event')} if len(m) else {}
    stall = held = 0.0
    for r in e.itertuples():
        end = r.completion + (T_PRE if kind == 'batch' else 0.0)
        stall += r.stall
        held += union_overlap([(a, b) for a, b in by_ev.get(r.event, []) if b > a], end - r.stall, end)
    return held, stall


def ms(x):
    return f'{st.mean(x):.1f} ± {st.stdev(x):.1f}' if len(x) > 1 else f'{x[0]:.1f}'


print('| config | policy | wasted | C | D | retransmits | D stalled batches | D stall on old-conn data | C stall on old-conn data |')
print('|---|---|---|---|---|---|---|---|---|')
for name in sys.argv[2:]:
    d = os.path.join(root, name)
    j, r, ev = (pd.read_csv(os.path.join(d, f)) for f in ('jobs.csv', 'runs.csv', 'events.csv'))
    mp = os.path.join(d, 'migrations.csv')
    mig = pd.read_csv(mp) if os.path.exists(mp) else pd.DataFrame()
    for pol in sorted(set(r.policy)):
        rr = r[r.policy == pol]
        seeds = sorted(rr.seed)
        jj, ee = j[j.policy == pol], ev[ev.policy == pol]
        mm = mig[mig.policy == pol] if len(mig) else mig
        w = [jj[jj.seed == s].wasted.sum() for s in seeds]
        c = [jj[(jj.seed == s) & (jj.job == 1)].wasted.sum() for s in seeds]
        dd = [jj[(jj.seed == s) & (jj.job == 2)].wasted.sum() for s in seeds]
        db = ee[(ee.job == 2) & (ee.type == 'batch')]
        frac = (db.stall > 0).sum() / len(db)
        hd = [straggler_share(ee, mm, s, 2, 'batch') for s in seeds]
        hc = [straggler_share(ee, mm, s, 1, 'sync') for s in seeds]
        share = lambda h: f'{100 * sum(a for a, _ in h) / sum(b for _, b in h):.0f}%' if sum(b for _, b in h) else '-'
        print(f'| {name} | {pol} | {ms(w)} | {st.mean(c):.1f} | {st.mean(dd):.1f} | {st.mean(rr.retrans_segs):.0f} | '
              f'{100 * frac:.1f}% | {share(hd)} | {share(hc)} |')
