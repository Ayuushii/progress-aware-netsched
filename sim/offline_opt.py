from itertools import permutations


def opt_cost(inst, B):
    """Best permutation of events, each served contiguously at full rate. inst: list of (A, due, [bytes])."""
    work = [sum(sizes) / B for _, _, sizes in inst]
    best, best_perm = float('inf'), None
    for perm in permutations(range(len(inst))):
        t = cost = 0.0
        for e in perm:
            t += work[e]
            A, due, _ = inst[e]
            cost += A * max(0.0, t - due)
            if cost >= best:
                break
        else:
            best, best_perm = cost, perm
    return best, best_perm
