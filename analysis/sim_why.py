"""Per-epoch trace of E2-value and E1a (T3 config, 934 Mbps, seed 0) under static_qos and atc.
Writes analysis/results/trace_E2_E1a.csv. Source of Figure 2 and the buffer-empty numbers.
Usage (repo root): python3 analysis/sim_why.py
"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'analysis', 'results')
sys.path.insert(0, ROOT)
import time
import numpy as np, pandas as pd
from sim.run import CONFIGS, build_jobs, run_once
from sim.engine import GBPS10

def hook_factory(rows, jid, other, tag):
    last=[None]
    def hook(eng):
        b=round(eng.t/eng.epoch,6)//1
        if b==last[0]: return
        last[0]=b
        pol,ops=eng.policy,eng.active
        keys=pol.keys(ops,eng)
        idx=[-k[0] for k in keys]
        def mx(j):
            v=[x for o,x in zip(ops,idx) if o.job==j]; return max(v) if v else float('nan')
        rows.append({'tag':tag,'policy':pol.name,'t':eng.t,'D_queue':len(eng.jobs[jid].queue),
            'D_inflight':len(eng.jobs[jid].inflight),
            'D_share':sum(o.rate for o in ops if o.job==jid)/eng.B,
            'C_share':sum(o.rate for o in ops if o.job==other)/eng.B,
            'C_active':any(o.job==other for o in ops),'D_active':any(o.job==jid for o in ops),
            'C_idx':mx(other),'D_idx':mx(jid),
            'D_rem':sum(o.remaining for o in ops if o.job==jid)+sum(ev.unreleased for ev in set(o.event for o in ops if o.job==jid)),
        })
    return hook

cfg=CONFIGS['T3']; B=cfg['B']; types=cfg['job_types']
rows=[]
for scen,(dn,cn) in {'E2_value':('D_value','C_value'),'E1a_mix':('S','L')}.items():
    names=cfg['scenarios'][scen]
    for p in ['static_qos','atc']:
        jobs=build_jobs([types[n] for n in names],0,cfg['H'])
        t0=time.time()
        eng=run_once(p,jobs,cfg,B,hook_factory(rows,names.index(dn),names.index(cn),scen))
        print(scen,p,'ran',round(time.time()-t0,1),'s', file=sys.stderr)
df=pd.DataFrame(rows); df.to_csv(os.path.join(OUT,'trace_E2_E1a.csv'),index=False)
