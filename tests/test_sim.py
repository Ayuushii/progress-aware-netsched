import unittest

import numpy as np

from sim.engine import Engine, run_static
from sim.model import Job
from sim.offline_opt import opt_cost
from sim.policies import POLICIES, Policy
from sim.workload import make_job, random_static

STATIC_POLICIES = [p for p in POLICIES if p != 'crux_like']  # crux_like needs job attributes


def run_jobs(policy, specs, seed=0, alpha=0.2, hook=None, H=2.0):
    eng = Engine(Policy(policy, alpha=alpha))
    eng.hook = hook
    for jid, spec in enumerate(specs):
        eng.add_job(make_job(jid, spec, np.random.default_rng([seed, jid]), H))
    eng.run()
    return eng


COLL = {'A': 64, 'T_c': 0.2, 'buckets': {'n': 4, 'bytes': 25e6}}
DATA = {'A': 8, 'T_c': 0.05, 'data': {'R': 8, 'read_bytes': 2e6, 'Q': 4}}


class TestSim(unittest.TestCase):
    def test_single_op(self):
        b = 10e6
        for p in POLICIES:
            eng = Engine(Policy(p))
            eng.add_job(Job(0, 1, 0.1, np.array([0.1]), [(b, 1.0)]))
            eng.run()
            ev = eng.events[0]
            self.assertAlmostEqual(ev.done_at - 0.1, b / eng.B, places=9, msg=p)

    def test_two_ops(self):
        inst = [(1, 0.0, [1.0]), (1, 0.0, [1.0])]
        expect = {'fair_flow': 4.0, 'srpt': 3.0, 'atc': 3.0}
        for p, c in expect.items():
            cost, _ = run_static(Policy(p, alpha=0), inst, B=1.0)
            self.assertAlmostEqual(cost, c, places=9, msg=p)

    def test_gating_counts_once(self):
        b, B, A = 1e6, 1e9, 8
        inst = [(A, 3 * b / B - 0.010, [b, b, b])]
        for p in STATIC_POLICIES:
            cost, eng = run_static(Policy(p, alpha=0), inst, B=B)
            self.assertAlmostEqual(cost, A * 0.010, places=9, msg=p)

    def test_capacity_and_floors(self):
        for p in POLICIES:
            for alpha in (0.0, 0.2, 0.7):
                def check(eng):
                    B = eng.B
                    self.assertLessEqual(sum(o.rate for o in eng.active), B * (1 + 1e-9))
                    for o in eng.active:
                        self.assertLessEqual(o.rate, o.cap * (1 + 1e-9))
                    if alpha > 0 and p not in ('fair_flow', 'fair_job'):
                        jobs = {o.job for o in eng.active}
                        for j in jobs:
                            ops = [o for o in eng.active if o.job == j]
                            floor = min(alpha * B / len(jobs), sum(o.cap for o in ops))
                            self.assertGreaterEqual(sum(o.rate for o in ops), floor * (1 - 1e-9))
                run_jobs(p, [COLL, DATA], alpha=alpha, hook=check, H=1.0)

    def test_batch_dues_refreshed(self):
        spec = {'A': 8, 'T_c': 0.05, 'data': {'R': 40, 'read_bytes': 2e6, 'Q': 4}}  # overloaded, so S stalls
        seen = []

        def check(eng):
            j = eng.jobs[1]
            for n, ev in j.inflight.items():
                if ev.done_at is not None:
                    continue
                if j.state == 'compute':
                    m, tf = j.c + 1, max(eng.t, j.iter_start + j.T_c)
                elif j.state == 'wait_sync':
                    m, tf = j.c + 1, eng.t
                else:
                    m, tf = j.c, eng.t
                self.assertAlmostEqual(ev.due, tf + (n - m) * j.T_c - j.data.T_pre, places=12)
                seen.append((eng.t, n, ev.due, j.state))

        run_jobs('atc', [COLL, spec], hook=check, H=1.0)
        times = {}
        for t, n, _, _ in seen:
            times.setdefault(n, []).append(t)
        gaps = [b - a for ts in times.values() for a, b in zip(ts, ts[1:])]
        self.assertLessEqual(max(gaps), 1e-3 + 1e-9)
        waiting = [(n, d) for _, n, d, s in seen if s == 'wait_data']
        self.assertTrue(waiting)
        by_batch = {}
        for n, d in waiting:
            by_batch.setdefault(n, set()).add(round(d, 12))
        self.assertTrue(any(len(ds) > 1 for ds in by_batch.values()))

    def test_opt_lower_bound(self):
        rng = np.random.default_rng(1)
        B = 1.25e9
        for _ in range(50):
            inst = random_static(rng, int(rng.integers(2, 7)), B)
            opt, _ = opt_cost(inst, B)
            for p in STATIC_POLICIES:
                cost, _ = run_static(Policy(p, alpha=0), inst, B=B)
                self.assertLessEqual(opt, cost + 1e-9 * max(1.0, cost), msg=p)

    def test_no_contention(self):
        for spec in (COLL, DATA):
            wasted = {p: run_jobs(p, [spec]).jobs[0] for p in POLICIES}
            ref = wasted['fair_flow']
            for p, j in wasted.items():
                self.assertAlmostEqual(j.coll_stall, ref.coll_stall, places=9, msg=p)
                self.assertAlmostEqual(j.data_stall, ref.data_stall, places=9, msg=p)
                self.assertAlmostEqual(j.finish, ref.finish, places=9, msg=p)


if __name__ == '__main__':
    unittest.main()
