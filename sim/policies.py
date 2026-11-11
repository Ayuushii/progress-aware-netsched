import math
from collections import defaultdict

POLICIES = ['fair_flow', 'fair_job', 'srpt', 'edf', 'static_qos', 'safs_like', 'crux_like',
            'coflow', 'atc_noslack', 'atc', 'atc_oracle']
DYNAMIC = {'edf', 'safs_like', 'atc', 'atc_oracle'}
RANK = {'coll': 3, 'meta': 2, 'read': 1}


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
        if name not in POLICIES:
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
        p_e = {ev: (ev.unreleased + w) / B for ev, w in W.items()}
        if n == 'coflow':
            return [(p_e[o.event],) for o in ops]
        if n == 'atc_noslack' or math.isinf(self.k):
            return [(-o.event.A / p_e[o.event],) for o in ops]
        p_bar = sum(o.remaining for o in ops) / len(ops) / B
        oracle = n == 'atc_oracle'
        keys = []
        for o in ops:
            d = o.due_oracle if oracle else o.due
            slack = max(0.0, d - t - o.remaining / B)
            keys.append((-(math.log(o.event.A / p_e[o.event]) - slack / (self.k * p_bar)),))
        return keys
