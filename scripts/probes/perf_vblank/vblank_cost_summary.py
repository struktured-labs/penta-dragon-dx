#!/usr/bin/env python3
"""Issue #52: summarize/compare probe_vblank_cost.lua TSVs.
usage: vblank_cost_summary.py BASE.tsv [VARIANT.tsv ...]"""
import sys, statistics as st
def load(p):
    rows=[l.rstrip("\n").split("\t") for l in open(p)][1:]
    return [(int(r[0]),r[1],r[2],int(r[3]),int(r[4]),int(r[5])) for r in rows]
def summ(rows,label):
    by={}
    for fr,sc,h,n,t,o in rows:
        if n: by.setdefault(sc,[]).append((t,t-o,n))
    out=[]
    for sc,v in sorted(by.items(), key=lambda kv:-len(kv[1])):
        if len(v)<60: continue
        tot=[t/n for t,_,n in v]; non=[x/n for _,x,n in v]
        out.append(f"  scene {sc}: frames {len(v):5d} mean {st.mean(tot):7.1f} non-OAM mean {st.mean(non):7.1f} median {st.median(non):7.1f}")
    print(label); print("\n".join(out))
base=load(sys.argv[1]); summ(base,"BASE "+sys.argv[1])
for p in sys.argv[2:]:
    v=load(p); summ(v,"VAR "+p)
    n=min(len(base),len(v)); same=sum(1 for i in range(n) if base[i][2]==v[i][2]); 
    first=next((base[i][0] for i in range(n) if base[i][2]!=v[i][2]), None)
    sc=lambda r: [x[0] for x in r if x[1] not in (base[0][1],)]
    print(f"  identical frames {same}/{n}; first diff frame {first}")
