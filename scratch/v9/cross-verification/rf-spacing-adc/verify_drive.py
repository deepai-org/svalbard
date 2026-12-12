"""Derive mixer gates and diffusions from both netlists. Check four periods and a longer window."""
import sys,json,hashlib
from collections import Counter
from pathlib import Path
import numpy as np
src=Path(sys.argv[1])
startup=src.name=='contact-startup'
deck=src/('startup.spice' if startup else 'contact.spice')
wave=src/'mixer-switches.dat'
metrics=Path(sys.argv[2])
early=len(sys.argv)==4 and sys.argv[3]=='--early'
end=(4 if startup else 20 if early else 180)*1e-9
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
with wave.open() as f:
    names=f.readline().lower().split()
    data=np.loadtxt(f)
assert data.shape[1]==len(set(names))==len(names)==13 and names[0]=='time'
t=data[:,0]
assert np.isfinite(data).all() and t[0]<8.1e-12 and abs(t[-1]-end)<1e-14
assert np.all(np.diff(t)>0) and np.diff(t).max()<10.4e-12
arr=dict(zip(names,data.T))
rows=[s.split() for s in deck.read_text().splitlines() if s.strip()]
expected=json.loads(metrics.read_text())['switches']
files=[wave,deck,metrics]
results={}
for ch in ('i','q'):
    cell='pt_rxmix_'+ch
    inst,=[s for s in rows if s[-1]==cell]
    net,=[Path(s[1]) for s in rows if s[0]=='.include' and s[1].endswith('/rxmix_'+ch+'_det.spice')]
    net=Path(__file__).resolve().parent/net.name
    files.append(net)
    lines=[s.split() for s in net.read_text().replace('\n+',' ').splitlines() if s.strip()]
    formal,=[s[2:] for s in lines if s[:2]==['.subckt',cell]]
    ports=dict(zip(formal,inst[1:-1],strict=True))
    def v(pin):return arr['v('+ports.get(pin,inst[0].lower()+'.'+pin)+')']
    paths=Counter()
    for s in lines:
        if s[0].startswith('X') and s[2] in ('lo_p','lo_n'):
            assert s[4:6]==['VSS','nfet_03v3']
            rf,x=sorted([s[1],s[3]])
            assert rf in ('rf_p','rf_n') and x in ('x_p','x_n')
            paths[s[2],rf,x]+=1
    assert len(paths)==4 and set(paths.values())=={6}
    for (lo,rf,x),count in sorted(paths.items()):
        label=ch+'_'+lo[-1]+'_rf'+rf[-1]
        y=np.maximum(v(lo)-v(rf),v(lo)-v(x))
        def stats(n):
            bounds=np.searchsorted(t,end-np.arange(n,-1,-1)*(1/2.4e9))
            segs=[y[a:b] for a,b in zip(bounds,bounds[1:])]
            assert min(map(len,segs))>=39
            return dict(lowest_cycle_peak_V=float(min(map(max,segs))),highest_cycle_minimum_V=float(max(map(min,segs))),off_limit_missed_cycles=sum(bool(min(z)>.5) for z in segs))
        assert stats(4)==expected[label]
        results[label]=dict(gate=lo,diffusions=[rf,x],devices=count,last_four=stats(4))
        if early:results[label]['last_24']=stats(24)
        elif not startup:results[label]['last_240']=stats(240)
assert set(results)==set(expected)
print(json.dumps(dict(inputs={p.name:sha(p) for p in files},samples=len(t),switches=results),indent=2))
