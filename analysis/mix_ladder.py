"""Semantic ladder on the mixed workloads (simulator, 10 seeds): static_qos, L0..L4 (atc), L5 (atc_oracle).
Writes analysis/results/ladder_<mix>.csv (one row per policy, seed, job). Each run takes a few seconds.
Usage (repo root): python3 analysis/mix_ladder.py mixA   (or mixB)
"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'analysis', 'results')
sys.path.insert(0, ROOT)
import pandas as pd
from sim.run import CONFIGS, build_jobs, run_once
from sim.metrics import jobs_df
cfg=CONFIGS['MIXED']; scen=sys.argv[1]; names=cfg['scenarios'][scen]; rows=[]
for seed in range(10):
    for p in ['static_qos','L0','L1','L2','L3','atc','atc_oracle']:
        jobs=build_jobs([cfg['job_types'][n] for n in names],seed,cfg['H']); eng=run_once(p,jobs,cfg,cfg['B'])
        jd=jobs_df(eng)
        for n,w in zip(names,jd.wasted): rows.append({'scen':scen,'policy':p,'seed':seed,'job':n.split('_',1)[1],'wasted':w})
    pd.DataFrame(rows).to_csv(os.path.join(OUT,f'ladder_{scen}.csv'),index=False)
