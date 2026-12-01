import math
from collections import defaultdict

POLICIES = ['fair_flow', 'fair_job', 'srpt', 'edf', 'static_qos', 'safs_like', 'crux_like',
            'coflow', 'atc_noslack', 'atc', 'atc_oracle']
DYNAMIC = {'edf', 'safs_like', 'atc', 'atc_oracle', 'L2', 'L3', 'L4'}
RANK = {'coll': 3, 'meta': 2, 'read': 1}
# RQ2 semantic ladder: what the scheduler knows grows by rung; all use index_alloc with the same floors.
#   L0 network-only: event membership + remaining bytes of its released ops; key W_e / B (A = 1, no slack)
#   L1 + role: op class first (collective > metadata > read), then L0's key
#   L2 + slack: ATC form with A = 1; metadata gets its batch's due (no lead); W_e = released ops only
#   L3 + accelerators: L2 with the event's real A
#   L4 + dependencies: full ATC (metadata lead, unreleased future work in W_e) = 'atc'
#   L5 oracle: 'atc_oracle'
LADDER = ['L0', 'L1', 'L2', 'L3', 'L4']


def A_of(ev):
    """The scheduler's estimate of an event's accelerators (noise experiments set A_est)."""
    return ev.A if ev.A_est is None else ev.A_est


def waterfill(caps, capacity):
    """Max-min fair rates with per-item caps."""
    rates = [0.0] * len(caps)
    left, m = capacity, len(caps)
    for i in sorted(range(len(caps)), key=caps.__getitem__):
        r = min(caps[i], left / m)
        rates[i] = r
        left -= r
        m -= 1
    return rates


class Policy:
    def __init__(self, name, k=2.0, alpha=0.2):
        if name not in POLICIES and name not in LADDER:
            raise ValueError(f'unknown policy {name}')
        self.name, self.k, self.alpha = name, k, alpha
        self.dynamic = name in DYNAMIC

    def allocate(self, ops, eng):
        if self.name == 'fair_flow':
            rates = waterfill([o.cap for o in ops], eng.B)
        elif self.name == 'fair_job':
            rates = self.fair_job(ops, eng.B)
        else:
            rates = self.index_alloc(ops, eng)
        for o, r in zip(ops, rates):
            o.rate = r

    @staticmethod
    def fair_job(ops, B):
        by_job = defaultdict(list)
        for i, o in enumerate(ops):
            by_job[o.job].append(i)
        groups = list(by_job.values())
        job_rates = waterfill([sum(ops[i].cap for i in g) for g in groups], B)
        rates = [0.0] * len(ops)
        for g, jr in zip(groups, job_rates):
            for i, r in zip(g, waterfill([ops[i].cap for i in g], jr)):
                rates[i] = r
        return rates

    def index_alloc(self, ops, eng):
        keys = self.keys(ops, eng)
        order = sorted(range(len(ops)), key=lambda i: keys[i] + (ops[i].release, ops[i].id))
        rates = [0.0] * len(ops)
        left = eng.B
        if self.alpha > 0:
            by_job = defaultdict(list)
            for i in order:
                by_job[ops[i].job].append(i)
            share = self.alpha * eng.B / len(by_job)
            for idxs in by_job.values():
                f = min(share, sum(ops[i].cap for i in idxs))
                for i in idxs:
                    r = min(ops[i].cap, f)
                    rates[i] += r
                    f -= r
                    left -= r
        for i in order:
            if left <= 0:
                break
            r = min(ops[i].cap - rates[i], left)
            rates[i] += r
            left -= r
        return rates

    def keys(self, ops, eng):
        """Sort keys, ascending = served first (i.e. negated index)."""
        n, t, B = self.name, eng.t, eng.B
        if n == 'srpt':
            return [(o.remaining,) for o in ops]
        if n == 'edf':
            return [(o.due, o.remaining) for o in ops]
        if n == 'static_qos':
            return [(-RANK.get(o.kind, 0),) for o in ops]
        if n == 'safs_like':
            return [(0, o.due) if o.due - t - o.remaining / B <= 0
                    else (1, 0 if o.kind == 'coll' else 1, o.due) for o in ops]
        if n == 'crux_like':
            if not eng.jobs:
                raise ValueError('crux_like needs jobs')
            return [(-eng.jobs[o.job].crux_prio,) for o in ops]
        W = defaultdict(float)
        for o in ops:
            W[o.event] += o.remaining
        if n in ('L0', 'L1', 'L2', 'L3'):
            return self.ladder_keys(ops, t, B, {ev: w / B for ev, w in W.items()})
        p_e = {ev: (ev.unreleased + w) / B for ev, w in W.items()}
        if n == 'coflow':
            return [(p_e[o.event],) for o in ops]
        if n == 'L4':
            n = 'atc'
        if n == 'atc_noslack' or math.isinf(self.k):
            return [(-A_of(o.event) / p_e[o.event],) for o in ops]
        p_bar = sum(o.remaining for o in ops) / len(ops) / B
        oracle = n == 'atc_oracle'
        keys = []
        for o in ops:
            d = o.due_oracle if oracle else o.due
            slack = max(0.0, d - t - o.remaining / B)
            keys.append((-(math.log(A_of(o.event) / p_e[o.event]) - slack / (self.k * p_bar)),))
        return keys

    def ladder_keys(self, ops, t, B, p_e):
        """L0-L3: p_e counts released ops only; due is the event's due (no metadata lead)."""
        n = self.name
        if n == 'L0':
            return [(p_e[o.event],) for o in ops]
        if n == 'L1':
            return [(-RANK.get(o.kind, 0), p_e[o.event]) for o in ops]
        p_bar = sum(o.remaining for o in ops) / len(ops) / B
        keys = []
        for o in ops:
            A = 1.0 if n == 'L2' else A_of(o.event)
            slack = max(0.0, o.event.due - t - o.remaining / B)
            keys.append((-(math.log(A / p_e[o.event]) - slack / (self.k * p_bar)),))
        return keys
