import heapq
import math

from .model import GatingEvent, Op

GBPS10 = 1.25e9


class Engine:
    def __init__(self, policy, B=GBPS10, epoch=1e-3):
        self.policy = policy
        self.B = B
        self.epoch = epoch
        self.t = 0.0
        self.heap = []
        self.seq = 0
        self.active = []
        self.jobs = {}
        self.events = []
        self.n_ops = 0
        self.hook = None  # called after each allocation, e.g. for timeseries
        self.tick_all = False  # epoch ticks for every policy (timeseries sampling only)

    def at(self, t, fn):
        heapq.heappush(self.heap, (t, self.seq, fn))
        self.seq += 1

    def new_event(self, job, kind, A, n_total, unreleased, iter=-1):
        ev = GatingEvent(len(self.events), job, kind, A, n_total, unreleased, iter)
        self.events.append(ev)
        return ev

    def new_op(self, ev, kind, size, cap=None, lead=0.0, on_done=None):
        op = Op(self.n_ops, ev, kind, size, self.B if cap is None else cap, lead, on_done)
        self.n_ops += 1
        return op

    def release(self, op):
        op.release = self.t
        op.remaining = op.size
        op.event.unreleased -= op.size
        self.active.append(op)

    def add_job(self, job):
        self.jobs[job.id] = job

    def run(self):
        for job in self.jobs.values():
            job.start(self)
        while self.active or self.heap:
            for job in self.jobs.values():
                job.refresh_dues(self.t)
            if self.active:
                self.policy.allocate(self.active, self)
                if self.hook:
                    self.hook(self)
            t_next = self.heap[0][0] if self.heap else math.inf
            first = None
            for op in self.active:
                if op.rate > 0:
                    tc = self.t + op.remaining / op.rate
                    if tc < t_next:
                        t_next, first = tc, op
            if self.active and (self.policy.dynamic or self.tick_all):
                tick = (math.floor(self.t / self.epoch + 1e-6) + 1) * self.epoch
                if tick < t_next:
                    t_next, first = tick, None
            if t_next == math.inf:
                raise RuntimeError('deadlock: active ops with zero rate')
            dt = t_next - self.t
            for op in self.active:
                op.remaining -= op.rate * dt
            self.t = t_next
            done = [op for op in self.active if op is first or op.remaining <= 1e-9 * op.size
                    or (op.rate > 0 and op.remaining <= op.rate * 1e-12)]
            if done:
                ids = {op.id for op in done}
                self.active = [op for op in self.active if op.id not in ids]
                for op in done:
                    self.op_done(op)
            while self.heap and self.heap[0][0] <= self.t + 1e-12:
                _, _, fn = heapq.heappop(self.heap)
                fn()

    def op_done(self, op):
        op.remaining = 0.0
        op.rate = 0.0
        op.done_at = self.t
        if op.on_done:
            op.on_done()
        ev = op.event
        ev.n_done += 1
        if ev.n_done == ev.n_total:
            ev.done_at = self.t
            if ev.on_done:
                ev.on_done()


def run_static(policy, inst, B=GBPS10, epoch=1e-3):
    """inst: list of (A, due, [op bytes]); all ops released at t=0. Returns (cost, engine)."""
    eng = Engine(policy, B, epoch)
    for e, (A, due, sizes) in enumerate(inst):
        ev = eng.new_event(e, 'static', A, n_total=len(sizes), unreleased=sum(sizes))
        ev.due = ev.due_oracle = due
        for b in sizes:
            eng.release(eng.new_op(ev, 'other', b))
    eng.run()
    cost = sum(ev.A * max(0.0, ev.done_at - ev.due) for ev in eng.events)
    return cost, eng
