from .model import DataSpec, Job


def make_job(jid, spec, rng, H=10.0):
    """spec keys: A, T_c, [n_iter], [sigma], [f_bwd], [buckets: {n, bytes}], [data: DataSpec kwargs]."""
    T_c = spec['T_c']
    n_iter = spec.get('n_iter') or max(1, round(H / T_c))
    comp = T_c * rng.lognormal(0.0, spec.get('sigma', 0.05), n_iter)
    buckets = []
    if spec.get('buckets'):
        n = spec['buckets']['n']
        buckets = [(spec['buckets']['bytes'], (k + 1) / n) for k in range(n)]
    data = DataSpec(**spec['data']) if spec.get('data') else None
    return Job(jid, spec['A'], T_c, comp, buckets, spec.get('f_bwd', 0.6), data)


def random_static(rng, n, B, A_choices=(8, 16, 32, 64), op_bytes=(1e6, 50e6)):
    """n events, 1-3 ops each, dues uniform over [0, total work / B]."""
    events = []
    for _ in range(n):
        sizes = [float(x) for x in rng.uniform(*op_bytes, rng.integers(1, 4))]
        events.append([float(rng.choice(A_choices)), 0.0, sizes])
    horizon = sum(sum(s) for _, _, s in events) / B
    for e in events:
        e[1] = float(rng.uniform(0, horizon))
    return [tuple(e) for e in events]
