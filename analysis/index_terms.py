"""Logs both jobs' best ATC index terms (log A/p_e, slack discount) at every allocation, atc, seed 0,
for E1a and E2-value; prints who leads and why. Writes analysis/results/index_terms.csv.
Usage (repo root): python3 analysis/index_terms.py
"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'analysis', 'results')
sys.path.insert(0, ROOT)
import math
import pandas as pd
from collections import defaultdict
from sim.run import CONFIGS, build_jobs, run_once
cfg=CONFIGS['T3']; B=cfg['B']; rows=[]
def hook(eng):
    ops=eng.active; t=eng.t
    if not ops: return
    W=defaultdict(float)
    for o in ops: W[o.event]+=o.remaining
    pbar=sum(o.remaining for o in ops)/len(ops)/B
    best={}
    for o in ops:
        pe=(o.event.unreleased+W[o.event])/B
        sl=max(0.0,o.due-t-o.remaining/B)
        a=math.log(o.event.A/pe); d=sl/(2*pbar); I=a-d
        if o.job not in best or I>best[o.job][0]: best[o.job]=(I,a,d,pe,sl,o.kind)
    if len(best)==2:
        rows.append({'scen':S,'t':t,'pbar_ms':pbar*1e3,**{f'{k}{j}':v for j,b in best.items() for k,v in zip(['I','logAp','disc','pe','slack','kind'],b)}})
for S,names in [('E1a_mix',['L','S']),('E2_value',['C_value','D_value'])]:
    jobs=build_jobs([cfg['job_types'][n] for n in names],0,cfg['H'])
    eng=run_once('atc',jobs,cfg,B,hook)
df=pd.DataFrame(rows); df.to_csv(os.path.join(OUT,'index_terms.csv'),index=False)
for S in ['E1a_mix','E2_value']:
    d=df[df.scen==S].copy(); d['lead1']=d.I1>d.I0
    print(S,'n',len(d),'data job leads',round(d.lead1.mean(),3))
    for lead,g in d.groupby('lead1'):
        print('  data leads' if lead else '  coll leads', 'median: coll logA/p',round(g.logAp0.median(),2),'disc',round(g.disc0.median(),2),'pe_ms',round(g.pe0.median()*1e3,1),
              '| data logA/p',round(g.logAp1.median(),2),'disc',round(g.disc1.median(),2),'pe_ms',round(g.pe1.median()*1e3,2),'slack_ms',round(g.slack1.median()*1e3,1),'| pbar_ms',round(g.pbar_ms.median(),2))
