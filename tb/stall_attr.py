"""Stall attribution for the data job (job 2) from a trace=1 testbed run (E2-value, atc).

Usage: python3 tb/stall_attr.py <exp dir> [simulator events.csv]
  e.g. python3 tb/stall_attr.py results/testbed/T3_attr results/raw/T3/events.csv
With the simulator's events (same scaled config and compute samples), it also compares C's per-iteration
stall with the simulator's and splits C's stall windows by what D was doing.

For every stalled D batch, each 1 ms trace sample is classified (overlap allowed):
  backlog    an op of the batch has sent-but-unacked bytes on a connection it migrated away from
  tcp_block  an op still writing is in TCP CWR/recovery/loss, or cwnd-limited with cwnd below the path BDP
  lag        D's slowest op is in a worse band than C's best op, but D's freshly estimated key already ranks above C;
             split into lag_promotion (the worker has decided a promotion that waits for a chunk boundary or a free
             connection: want < band) and lag_controller (stale published keys / cut points: want == band)
  estimate   band and fresh estimate rank D below C, but the key from true due times ranks D above
  policy     band, fresh estimate and true key all rank D below C
Windows per batch: pre-stall (release .. stall start), stall while still transferring (stall start .. completion),
and the T_pre tail (completion .. ready), which is stall caused by completing late.
"""
import os
import sys

import pandas as pd

T_PRE, BDP, FLOOR = 0.005, 46000, 0.2 * 934e6 / 8 / 2  # floor: alpha * B / N, bytes/s
CATS = ['backlog', 'tcp_block', 'lag_promotion', 'lag_controller', 'estimate', 'policy']


def classify(tr, ev, tev):
    c_ops = tr[tr.job == 1]
    c_ops = c_ops[c_ops.band >= 0].assign(k=lambda d: (d.t * 1000).round().astype(int))
    cbest = c_ops.groupby('k').agg(c_band=('band', 'min'), c_pub=('key_pub', 'max'),
                                   c_fresh=('key_fresh', 'max'), c_true=('key_true', 'max'))
    d = tr[tr.job == 2].assign(k=lambda x: (x.t * 1000).round().astype(int))
    rate = d.groupby('k').job_acked.first().sort_index()
    rate = (rate.diff() / 0.001).rename('rate')
    rel = tev[(tev.job == 2) & (tev.type == 'release')].groupby('event').t.min()
    rows = []
    for b in ev[(ev.job == 2) & (ev.type == 'batch') & (ev.stall > 0)].itertuples():
        ready, done = b.completion + T_PRE, b.completion
        s0 = ready - b.stall
        x = d[d.event == b.event]
        g = x.groupby('k').agg(d_band=('band', 'max'), d_fresh=('key_fresh', 'min'), d_true=('key_true', 'min'),
                               backlog=('old_unacked', lambda v: (v > 0).any()))
        g['pending'] = g.index.isin(x[x.want < x.band].k)
        blk = x[(x.writing == 1) & ((x.ca_state >= 2) | ((x.unacked >= x.cwnd) & (x.cwnd * x.mss < BDP)))]
        g['tcp_block'] = g.index.isin(blk.k)
        g = g.join(cbest, how='left').join(rate, how='left')
        comp = g.c_band.notna()
        below = comp & (g.d_band > g.c_band)
        fresh_below, true_below = comp & (g.d_fresh < g.c_fresh), comp & (g.d_true < g.c_true)
        g['lag_promotion'] = below & ~fresh_below & g.pending
        g['lag_controller'] = below & ~fresh_below & ~g.pending
        g['estimate'] = below & fresh_below & ~true_below
        g['policy'] = below & fresh_below & true_below
        g['no_comp'] = ~comp
        g['d_ahead'] = comp & ~below
        t0 = rel.get(b.event, x.t.min())
        k = g.index.to_series() / 1000
        g['window'] = 'pre'
        g.loc[k >= s0, 'window'] = 'stall'
        g = g[(k >= t0 - 0.0005) & (k <= done + 0.0005)]
        rows.append(g.assign(batch=b.event, stall=b.stall, tpre_tail=min(b.stall, max(0.0, ready - max(s0, done)))))
    return pd.concat(rows) if rows else pd.DataFrame()


def main():
    d = sys.argv[1]
    csv = lambda f: pd.read_csv(f'{d}/{f}.csv.gz' if os.path.exists(f'{d}/{f}.csv.gz') else f'{d}/{f}.csv')
    ev, tr, tev = (csv(f) for f in ('events', 'trace', 'trace_events'))
    allg = pd.concat(classify(tr[tr.seed == s], ev[ev.seed == s], tev[tev.seed == s]).assign(seed=s)
                     for s in sorted(ev.seed.unique()))
    stalls = allg.groupby(['seed', 'batch']).agg(stall=('stall', 'first'), tpre_tail=('tpre_tail', 'first'))
    total_stall, tail = stalls.stall.sum() * 1000, stalls.tpre_tail.sum() * 1000
    db = ev[(ev.job == 2) & (ev.type == 'batch')]
    print(f'D batches: {len(db)}, stalled: {len(stalls)} ({100 * len(stalls) / len(db):.1f}%), '
          f'total D stall {total_stall:.0f} ms over {ev.seed.nunique()} seeds\n')
    st, pre = allg[allg.window == 'stall'], allg[allg.window == 'pre']
    print('| category | in stall window (ms) | % of D stall | in pre-stall window (ms) | % of pre-stall time |')
    print('|---|---|---|---|---|')
    for cat in CATS:
        print(f'| {cat} | {st[cat].sum():.0f} | {100 * st[cat].sum() / total_stall:.1f}% | '
              f'{pre[cat].sum():.0f} | {100 * pre[cat].sum() / len(pre):.1f}% |')
    unres_st, unres_pre = ~st[CATS].any(axis=1), ~pre[CATS].any(axis=1)
    print(f'| unresolved | {unres_st.sum():.0f} | {100 * unres_st.sum() / total_stall:.1f}% | '
          f'{unres_pre.sum():.0f} | {100 * unres_pre.sum() / len(pre):.1f}% |')
    for name, m in (('  of which: D in same or better band than C', 'd_ahead'), ('  of which: no C op active', 'no_comp')):
        print(f'| {name} | {(unres_st & st[m]).sum():.0f} | {100 * (unres_st & st[m]).sum() / total_stall:.1f}% | '
              f'{(unres_pre & pre[m]).sum():.0f} | {100 * (unres_pre & pre[m]).sum() / len(pre):.1f}% |')
    print(f'| T_pre tail (batch done, preprocessing) | {tail:.0f} | {100 * tail / total_stall:.1f}% | | |')
    print(f'| (stall window total) | {len(st)} | {100 * len(st) / total_stall:.1f}% | {len(pre)} | 100% |')
    pol = allg[allg.policy & allg.rate.notna()]
    if len(pol):
        r = pol.rate / 1e6
        print(f'\nD rate during policy samples: mean {r.mean():.1f} MB/s, median {r.median():.1f} MB/s '
              f'(fairness floor {FLOOR / 1e6:.1f} MB/s); {100 * (pol.rate <= 1.1 * FLOOR).mean():.0f}% of '
              f'samples at or below 1.1x floor')
    pend = tr[(tr.job == 2) & (tr.want < tr.band)]
    if len(pend):
        print(f'D op-samples with a promotion pending: {len(pend)}; {100 * (pend.writing == 0).mean():.0f}% are ops with '
              f'every chunk already written to the socket, which migration cannot move')
    mig = tev[(tev.job == 2) & (tev.type == 'migrate')]
    if len(mig):
        print(f'D migrations: {len(mig)}; new connection cwnd at migration: median {mig.cwnd.median():.0f}, '
              f'min {mig.cwnd.min()}, 10th pct {mig.cwnd.quantile(0.1):.0f} packets (path BDP ~32)')
    if len(sys.argv) > 2:
        c_gap(tr, ev, pd.read_csv(sys.argv[2]))


def c_gap(tr, ev, sim_ev):
    """C's sync stalls vs the simulator's, and what D was doing during C's stall windows."""
    t = ev[(ev.job == 1) & (ev.type == 'sync')]
    s = sim_ev[(sim_ev.scenario == 'E2_value') & (sim_ev.policy == 'atc') & (sim_ev.job == 0) & (sim_ev.type == 'sync')]
    m = t.merge(s[['seed', 'iter', 'stall']], on=['seed', 'iter'], suffixes=('', '_sim'))
    print(f'\nC (collective) stall: testbed {1e3 * m.stall.sum():.0f} ms, simulator {1e3 * m.stall_sim.sum():.0f} ms over '
          f'{len(m)} iterations; mean excess per iteration {1e3 * (m.stall - m.stall_sim).mean():.2f} ms; '
          f'testbed worse in {100 * (m.stall > m.stall_sim).mean():.0f}% of iterations')
    tr = tr.assign(k=lambda x: (x.t * 1000).round().astype(int))
    d = tr[(tr.job == 2) & (tr.band >= 0)].groupby(['seed', 'k']).band.min().rename('d_best')
    c = tr[(tr.job == 1) & (tr.band >= 0)].groupby(['seed', 'k']).band.max().rename('c_worst')
    g = pd.concat([c, d], axis=1)
    counts = {'D in a better band than C': 0, 'D active, behind C (floor share only)': 0, 'no D op active': 0}
    total = 0
    for r in m.itertuples():
        ks = range(int(round(1e3 * (r.completion - r.stall))), int(round(1e3 * r.completion)))
        for k in ks:
            if (r.seed, k) not in g.index:
                continue
            x = g.loc[(r.seed, k)]
            total += 1
            if x.d_best != x.d_best:
                counts['no D op active'] += 1
            elif x.d_best < x.c_worst:
                counts['D in a better band than C'] += 1
            else:
                counts['D active, behind C (floor share only)'] += 1
    print('| during C stall windows | ms | share |')
    print('|---|---|---|')
    for name, v in counts.items():
        print(f'| {name} | {v} | {100 * v / max(total, 1):.1f}% |')


if __name__ == '__main__':
    main()
