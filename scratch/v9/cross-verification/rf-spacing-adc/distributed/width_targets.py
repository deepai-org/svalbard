from pathlib import Path
import sys,json,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[5]/'projects/programmable_transceiver_platform/integration/assembly'))
from route_rc_gate import parse_def,parse_lef,pin_rects,Net
root=Path(sys.argv[1])
deff=root/'route/routed.def'
strict=json.loads((root/'strict.json').read_text())
assert strict['candidate_def_sha256']==hashlib.sha256(deff.read_bytes()).hexdigest()
lef=parse_lef([str(f) for f in (root/'lef').glob('*.lef')])
comps,nets=parse_def(str(deff),{'LO_'+x for x in ('IP','IN','QP','QN')})
out={}
for n in sorted(nets):
    d=nets[n];g=Net(d)
    nodes={}
    for i,p in d['conn']:
        t=('T',i,p)
        assert g.attach(t,pin_rects(comps,lef,i,p))
        nodes[i]=t
    assert len(nodes)==3
    g.solve()
    a,b,c=nodes['lo_ext'],nodes['lo_txbuf'],nodes['rxmix_'+n[-2].lower()]
    tx,rx,across=[g.R(u,v) for u,v in ((a,b),(a,c),(b,c))]
    assert abs(max(tx,rx,across)-strict['metrics_v8_candidate'][n]['r_ohm'][1])<.001
    out[n]=dict(tx=tx,rx=rx,across=across)
print(json.dumps(out,indent=2))
