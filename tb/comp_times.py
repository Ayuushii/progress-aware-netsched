"""Write one job's per-iteration compute times, drawn exactly as the simulator draws them.

Usage: python3 tb/comp_times.py <job.conf> <seed> <job_index> <out_file>
job_index is the job's 0-based position in the scenario (the simulator seeds its RNG with [seed, index]).
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from sim.workload import make_job  # noqa: E402


def main():
    path, seed, idx, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    with open(path) as f:
        conf = dict(line.strip().split('=', 1) for line in f if line.strip() and not line.startswith('#'))
    spec = {'A': float(conf['A']), 'T_c': float(conf['T_c']), 'n_iter': int(conf['N_iter']),
            'sigma': float(conf.get('sigma', 0.05))}
    job = make_job(idx, spec, np.random.default_rng([seed, idx]))
    with open(out, 'w') as f:
        f.write(''.join(f'{x!r}\n' for x in job.comp))


if __name__ == '__main__':
    main()
