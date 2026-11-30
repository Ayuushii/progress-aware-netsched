"""Out-of-band stale-band check for the data job's reads (Phase Q, E2-value, oob=1, trace>=1).

Usage: python3 tb/oob_stale.py <exp dir>      e.g. python3 tb/oob_stale.py results/testbed/Q_E2_oob_check

For each read of job 2: its start and completion (worker trace events), the band the worker gave it,
and the band the router held for its connection at the start. The router band is reconstructed from
the controller's per-update log: the last update sent for that local port, counted as applied half a
measured round trip after sending; with no earlier update, the band the flow was created with (the
first op on that connection, from its first marked packet). A read "started stale" if that router
band came from a previous op on the reused connection and differs from the worker's band. Its
correcting update is the controller's first update naming this op; it "arrived in time" if it was
applied before the read completed.
"""
import bisect
import glob
import sys

import pandas as pd


def per_seed(d, seed):
    tev = pd.read_csv(f'{d}/trace_events.csv')
    tev = tev[(tev.seed == seed) & (tev.job == 2)]
    ev = pd.read_csv(f'{d}/events.csv')
    ev = ev[(ev.seed == seed) & (ev.job == 2) & (ev.type == 'batch')]
    ul = pd.read_csv(f'{d}/atcq/E2_value_atc_{seed}_update_log.csv')
    up = pd.read_csv(f'{d}/atcq/E2_value_atc_{seed}_updates.csv')
    half = ((up.t_ack - up.t_send) / 2).median()
    start = tev[tev.type == 'start'].set_index('op')
    done = tev[tev.type == 'done'].set_index('op').t
    first_band = start.sort_values('t').groupby('sport').to_band.first()
    by_port = {p: g.sort_values('t_send') for p, g in ul.groupby('sport')}
    rows = []
    for op, s in start[start.kind == 'read'].iterrows():
        if op not in done.index:
            continue
        g = by_port.get(s.sport)
        router_band, src_op = first_band.get(s.sport), None
        if g is not None:
            i = bisect.bisect_left(list(g.t_send + half), s.t) - 1
            if i >= 0:
                router_band, src_op = g.band.iloc[i], g.op.iloc[i]
        first_op_on_port = start[start.sport == s.sport].t.idxmin()
        inherited = (src_op is not None and src_op != op) or (src_op is None and first_op_on_port != op)
        mine = g[(g.op == op)] if g is not None else pd.DataFrame()
        t_upd = mine.t_send.iloc[0] if len(mine) else float('nan')
        rows.append(dict(seed=seed, op=op, event=s.event, t0=s.t, t1=done[op], worker_band=s.to_band,
                         router_band=router_band, inherited=inherited,
                         stale=inherited and router_band != s.to_band,
                         stale_worse=inherited and router_band > s.to_band,
                         t_update=t_upd, in_time=t_upd + half < done[op] if t_upd == t_upd else False))
    r = pd.DataFrame(rows)
    stalled = ev[ev.stall > 0][['event', 'stall']]
    b = r.groupby('event').agg(stale=('stale', 'any'), stale_late=('stale', lambda x: False))
    late = r[r.stale & ~r.in_time].groupby('event').size()
    b['stale_late'] = b.index.isin(late.index)
    stalled = stalled.join(b, on='event')
    return r, stalled, half


def main():
    d = sys.argv[1]
    seeds = sorted(int(f.split('E2_value_atc_')[1].split('_')[0]) for f in glob.glob(f'{d}/atcq/E2_value_atc_*_update_log.csv'))
    reads, stalls, halves = [], [], []
    for s in seeds:
        r, st, h = per_seed(d, s)
        reads.append(r), stalls.append(st), halves.append(h)
    r, st = pd.concat(reads), pd.concat(stalls)
    n = len(r)
    dur = (r.t1 - r.t0) * 1e3
    print(f'seeds {seeds}; D reads {n}; median read duration {dur.median():.2f} ms; '
          f'one-way update delay (half RTT) median {1e3 * pd.Series(halves).median():.3f} ms\n')
    print('| reads | count | share of reads |')
    print('|---|---|---|')
    for name, m in [('started on a reused connection with a band inherited from a previous op', r.inherited),
                    ('... and that band differed from the worker\'s band (stale)', r.stale),
                    ('... stale and worse (lower priority) than the worker\'s band', r.stale_worse),
                    ('stale, correcting update applied before the read finished', r.stale & r.in_time),
                    ('stale, correcting update not applied before the read finished', r.stale & ~r.in_time)]:
        print(f'| {name} | {m.sum()} | {100 * m.mean():.1f}% |')
    tot = st.stall.sum()
    print(f'\nD stall: {1e3 * tot:.0f} ms in {len(st)} stalled batches')
    print('| stalled batches | stall (ms) | share of D stall |')
    print('|---|---|---|')
    for name, m in [('containing a stale read', st.stale.fillna(False)),
                    ('containing a stale read whose update came too late', st.stale_late.fillna(False))]:
        print(f'| {name} | {1e3 * st.stall[m].sum():.0f} | {100 * st.stall[m].sum() / tot:.1f}% |')
    s = r[r.stale]
    held = (pd.concat([s.t_update + pd.Series(halves).median(), s.t1], axis=1).min(axis=1) - s.t0).clip(lower=0) * 1e3
    print(f'\nStale reads ran with the inherited band for median {held.median():.2f} ms '
          f'(read duration median {dur[r.stale].median():.2f} ms)')


if __name__ == '__main__':
    main()
