from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np


@dataclass(eq=False)
class GatingEvent:
    id: int
    job: int
    kind: str  # sync, batch, static
    A: float
    n_total: int
    unreleased: float  # bytes of ops not yet released
    iter: int = -1
    due: float = 0.0
    due_oracle: float = 0.0
    n_done: int = 0
    done_at: Optional[float] = None
    stall: float = 0.0
    on_done: Optional[Callable] = None
    A_est: Optional[float] = None  # scheduler's estimate of A (noise experiments); None = A


@dataclass(eq=False)
class Op:
    id: int
    event: GatingEvent
    kind: str  # coll, meta, read, other
    size: float
    cap: float
    lead: float = 0.0  # op due = event due - lead
    on_done: Optional[Callable] = None
    remaining: float = 0.0
    release: float = 0.0
    done_at: Optional[float] = None
    rate: float = 0.0

    @property
    def job(self):
        return self.event.job

    @property
    def due(self):
        return self.event.due - self.lead

    @property
    def due_oracle(self):
        return self.event.due_oracle - self.lead


@dataclass
class DataSpec:
    R: int
    read_bytes: float
    meta_bytes: float = 4096.0
    Q: int = 4
    P: int = 2
    q0: Optional[int] = None
    T_pre: float = 0.005

    @property
    def batch_bytes(self):
        return self.meta_bytes + self.R * self.read_bytes


@dataclass(eq=False)
class Job:
    id: int
    A: float
    T_c: float
    comp: np.ndarray  # sampled compute time per iteration
    buckets: list = field(default_factory=list)  # (bytes, frac)
    f_bwd: float = 0.6
    data: Optional[DataSpec] = None

    def __post_init__(self):
        self.n_iter = len(self.comp)
        self.cum = np.concatenate([[0.0], np.cumsum(self.comp)])
        self.tc_est = None  # scheduler's per-iteration compute-time estimates (noise experiments); None = T_c
        self.A_est = None  # scheduler's estimate of A (noise experiments); None = A

    def set_estimates(self, tc_est=None, A_est=None):
        self.tc_est = None if tc_est is None else np.asarray(tc_est, dtype=float)
        self.tc_cum = None if tc_est is None else np.concatenate([[0.0], np.cumsum(self.tc_est)])
        self.A_est = A_est

    def est_T(self, i):
        return self.T_c if self.tc_est is None else self.tc_est[i]

    def est_ahead(self, m, n):
        """Estimated compute time of iterations m .. n-1."""
        return (n - m) * self.T_c if self.tc_est is None else self.tc_cum[n] - self.tc_cum[m]

    @property
    def bytes_per_iter(self):
        return sum(b for b, _ in self.buckets) + (self.data.batch_bytes if self.data else 0.0)

    @property
    def crux_prio(self):
        return self.A * self.T_c / (self.bytes_per_iter / self.eng.B)

    def start(self, eng):
        self.eng = eng
        self.c = 0
        self.state = 'ready'
        self.wait_from = 0.0
        self.iter_start = 0.0
        self.coll_stall = 0.0
        self.data_stall = 0.0
        self.finish = None
        self.sync_ev = None
        self.batch_ev = {}
        self.inflight = {}
        if self.data:
            q0 = self.data.Q if self.data.q0 is None else self.data.q0
            self.queue = set(range(min(q0, self.n_iter)))
            self.next_fetch = len(self.queue)
            self.try_fetch()
        self.try_start()

    # data loader

    def try_fetch(self):
        d = self.data
        while (len(self.inflight) < d.P and len(self.queue) + len(self.inflight) < d.Q
               and self.next_fetch < self.n_iter):
            self.fetch(self.next_fetch)
            self.next_fetch += 1

    def fetch(self, n):
        eng, d = self.eng, self.data
        ev = eng.new_event(self.id, 'batch', self.A, n_total=d.R + (d.meta_bytes > 0),
                           unreleased=d.batch_bytes, iter=n)
        ev.A_est = self.A_est
        ev.on_done = lambda: eng.at(eng.t + d.T_pre, lambda: self.batch_ready(n))
        self.inflight[n] = ev
        self.batch_ev[n] = ev
        self.refresh_dues(eng.t)

        def reads():
            for _ in range(d.R):
                eng.release(eng.new_op(ev, 'read', d.read_bytes))

        if d.meta_bytes > 0:
            d_hat = d.R * d.read_bytes / eng.B
            eng.release(eng.new_op(ev, 'meta', d.meta_bytes, lead=d_hat, on_done=reads))
        else:
            reads()

    def batch_ready(self, n):
        del self.inflight[n]
        self.queue.add(n)
        self.try_fetch()
        if self.state == 'wait_data' and self.c == n:
            self.try_start()

    def refresh_dues(self, t):
        if not self.inflight:
            return
        if self.state == 'compute':
            m = self.c + 1
            tf = max(t, self.iter_start + self.est_T(self.c))
            tfo = self.iter_start + self.comp[self.c]
        elif self.state == 'wait_sync':
            m, tf, tfo = self.c + 1, t, t
        else:
            m, tf, tfo = self.c, t, t
        for n, ev in self.inflight.items():
            if ev.done_at is None:
                ev.due = tf + self.est_ahead(m, n) - self.data.T_pre
                ev.due_oracle = tfo + self.cum[n] - self.cum[m] - self.data.T_pre

    # iteration loop

    def try_start(self):
        eng = self.eng
        if self.c >= self.n_iter:
            self.state = 'done'
            self.finish = eng.t
            return
        if self.data and self.c not in self.queue:
            if self.state != 'wait_data':
                self.state = 'wait_data'
                self.wait_from = eng.t
            return
        if self.state == 'wait_data':
            stall = eng.t - self.wait_from
            self.data_stall += stall
            if self.c in self.batch_ev:
                self.batch_ev[self.c].stall = stall
        if self.data:
            self.queue.remove(self.c)
            self.try_fetch()
        self.compute()

    def compute(self):
        eng = self.eng
        T, s = self.comp[self.c], eng.t
        self.iter_start = s
        self.state = 'compute'
        if self.buckets:
            ev = eng.new_event(self.id, 'sync', self.A, n_total=len(self.buckets),
                               unreleased=sum(b for b, _ in self.buckets), iter=self.c)
            ev.due, ev.due_oracle = s + self.est_T(self.c), s + T
            ev.A_est = self.A_est
            ev.on_done = self.sync_done
            self.sync_ev = ev
            for b, frac in self.buckets:
                at = s + (1 - self.f_bwd) * T + frac * self.f_bwd * T
                eng.at(at, lambda b=b: eng.release(eng.new_op(ev, 'coll', b)))
        eng.at(s + T, self.compute_done)

    def compute_done(self):
        if self.sync_ev is None or self.sync_ev.done_at is not None:
            self.next_iter()
        else:
            self.state = 'wait_sync'
            self.wait_from = self.eng.t

    def sync_done(self):
        if self.state == 'wait_sync':
            stall = self.eng.t - self.wait_from
            self.coll_stall += stall
            self.sync_ev.stall = stall
            self.next_iter()

    def next_iter(self):
        self.c += 1
        self.sync_ev = None
        self.state = 'ready'
        self.try_start()
