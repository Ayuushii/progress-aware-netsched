"""Per-job comparison of static_qos, atc and fair on the testbed results: wasted, stall seconds, stalled batches,
retransmits and qdisc band changes. Source of Tables 3 and 4 and the E1a band-change numbers.
Usage (repo root): python3 analysis/tb_compare.py
"""
import glob, re, os, pandas as pd
R = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'results', 'testbed')
def load(d):
    e=pd.read_csv(f'{R}/{d}/events.csv') if os.path.exists(f'{R}/{d}/events.csv') else pd.read_csv(f'{R}/{d}/events.csv.gz')
    j=pd.read_csv(f'{R}/{d}/jobs.csv'); r=pd.read_csv(f'{R}/{d}/runs.csv'); return e,j,r
def bandchg(d,scen,pol):
    v=[]
    for f in glob.glob(f'{R}/{d}/atcq/{scen}_{pol}_*_stats.txt'):
        m=re.search(r'band_changes inband (\d+) oob (\d+)',open(f).read()); v.append(int(m.group(1))+int(m.group(2)))
    return sum(v)/len(v) if v else None
for d in ['Q_final_inband','Q_final_oob','MIX_inband']:
    e,j,r=load(d)
    for scen in e.scenario.unique():
        print(f'\n### {d} {scen}')
        for pol in ['static_qos','atc','fair']:
            ee=e[(e.scenario==scen)&(e.policy==pol)]; jj=j[(j.scenario==scen)&(j.policy==pol)]; rr=r[(r.scenario==scen)&(r.policy==pol)]
            ns=rr.seed.nunique()
            print(f'{pol}: wasted/seed {jj.wasted.sum()/ns:.1f}  retrans/run {rr.retrans_segs.mean():.0f}  bandchg/run {bandchg(d,scen,pol)}')
            for jid,g in ee.groupby('job'):
                name=jj[jj.job==jid].name.iloc[0]; A=g.A.iloc[0]
                st=g[g.stall>1e-6]
                print(f'   {name:8s} A={A:3d} {g.type.iloc[0]:5s} events/seed {len(g)/ns:6.0f} stalled {len(st)/len(g)*100:5.1f}%  stall_s/seed {g.stall.sum()/ns:6.3f}  mean stall when stalled {st.stall.mean()*1e3 if len(st) else 0:6.2f} ms  wasted/seed {g.cost.sum()/ns:7.1f}')
