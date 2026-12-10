"""Independent per-cycle phase spacing and exact block DRC marker comparison."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from xml.etree import ElementTree as ET
import numpy as np

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('directory',type=Path)
args=p.parse_args()
root=args.directory
def measure(wave):
    table=np.loadtxt(wave)
    time=table[:,0]*1e12
    edges=[]
    for signal in table[:,1:].T:
        i=np.flatnonzero((signal[:-1]<1.475)&(signal[1:]>=1.475))
        edges.append(time[i]+(1.475-signal[i])*np.diff(time)[i]/np.diff(signal)[i])
    cycles=[]
    for a,b in zip(edges[0],edges[0][1:]):
        if a<10000:continue
        within=[t[(t>=a)&(t<b)] for t in edges]
        if any(len(e)!=1 for e in within):raise ValueError('missing or duplicate phase crossing')
        phase=np.sort(np.concatenate(within))
        widths=np.diff(np.r_[phase,b])
        cycles.append((a/1000,1e6/(b-a),float(np.max(abs(widths-(b-a)/8)))))
    if len(cycles)<2:raise ValueError('insufficient complete cycles')
    start,f,err=np.array(cycles).T
    return dict(sha256=hashlib.sha256(wave.read_bytes()).hexdigest(),cycles=len(cycles),
                median_MHz=np.median(f),median_error_ps=np.median(err),max_error_ps=max(err),worst_cycle_start_ns=start[np.argmax(err)],final_cycle_error_ps=err[-1])
def markers(filename):
    items=ET.parse(filename).findall('./items/item')
    if not items:raise ValueError('missing DRC markers')
    return Counter((item.findtext('cell'),item.findtext('category'),
                    tuple(sorted(v.text or '' for v in item.findall('values/value')))) for item in items)
out={'phase':{},'block_drc':{}}
for label,wave in [('control','wave_q_pll_ring_core'),('candidate','wave_q_pll_ring_core.v9'),('slow','wave_q9_ss'),('fast','wave_q9_ff')]:
    out['phase'][label]=measure(root/(wave+'.txt'))
for block in ('pll_ring','pll_ring_core'):
    old,new=[markers(root/(block+s+'.gds.lyrdb')) for s in ('','.v9')]
    out['block_drc'][block]=dict(control_count=old.total(),candidate_count=new.total(),added=(new-old).total(),
                               removed=(old-new).total(),added_categories=sorted({k[1] for k in new-old}))
print(json.dumps(out,indent=2))
