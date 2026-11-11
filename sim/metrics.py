import pandas as pd


def events_df(eng):
    return pd.DataFrame([{
        'event': ev.id, 'job': ev.job, 'type': ev.kind, 'iter': ev.iter, 'A': ev.A,
        'due': ev.due, 'due_oracle': ev.due_oracle, 'completion': ev.done_at,
        'stall': ev.stall, 'cost': ev.A * ev.stall,
    } for ev in eng.events])


def jobs_df(eng):
    return pd.DataFrame([{
        'job': j.id, 'A': j.A, 'T_c': j.T_c, 'n_iter': j.n_iter, 'iters_done': j.c,
        'finish': j.finish, 'coll_stall': j.coll_stall, 'data_stall': j.data_stall,
        'wasted_coll': j.A * j.coll_stall, 'wasted_data': j.A * j.data_stall,
        'wasted': j.A * (j.coll_stall + j.data_stall),
    } for j in eng.jobs.values()])


def offered_load(jobs, B):
    return sum(j.bytes_per_iter / j.T_c for j in jobs) / B


def jain(xs):
    xs = list(xs)
    return sum(xs) ** 2 / (len(xs) * sum(x * x for x in xs))
