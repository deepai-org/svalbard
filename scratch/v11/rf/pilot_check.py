"""Replay the R5 deck and check the short, pre-ADC cost pilot."""
import gzip,hashlib,io,json,sys,tempfile
from pathlib import Path
import numpy as np
from rx_chain import build,here
if not __debug__:raise ValueError('assertions required')
out=here/'evidence/chain-pilot'
archive=len(sys.argv)>1
d=Path(sys.argv[1]) if archive else out
if archive:
    assert (d/'sim.exit').read_text().strip()=='0'
    assert 'No. of Data Rows : 501' in (d/'tb.cir.log').read_text()
    out.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    deck=Path(tmp)/'fresh'
    build(deck,'plus','pilot')
    for p in deck.iterdir():
        if archive or p.name in ['inputs.json','tb.cir','adc-control.spice']:
            assert p.read_bytes()==(d/p.name).read_bytes(),p
            if archive and p.name in ['inputs.json','tb.cir','adc-control.spice']:
                (out/p.name).write_bytes(p.read_bytes())
meta=json.loads((d/'inputs.json').read_text())
report={'clock':'disabled during the pilot','stimulus_MHz':2405}
for label,key in [('analog','analog_nodes'),('tran','codes')]:
    name=label+'.txt'
    path=out/(name+'.gz')
    data=(d/name).read_bytes() if archive else gzip.decompress(path.read_bytes())
    report[label+'_sha256']=hashlib.sha256(data).hexdigest()
    a=np.loadtxt(io.BytesIO(data))
    assert np.isfinite(a).all() and np.allclose(a[:,0]*1e9,np.arange(501)*.008,atol=1e-7,rtol=0)
    x=dict(zip(meta[key],a[:,1:].T,strict=True))
    if label=='tran':assert np.max(abs(x['clk']))<1e-6
    else:assert x['s'].max()>.028 and x['s'].min()<-.028
    report[label]={n:[float(v.min()),float(v.max())] for n,v in x.items()}
    if archive:path.write_bytes(gzip.compress(data,mtime=0))
path=out/'metrics.json'
if archive:path.write_text(json.dumps(report,indent=2)+'\n')
else:assert report==json.loads(path.read_text())
print('4 ns buffered LO plus input, VCM range',report['analog']['VCM_MASTER'],'V. No sample clocks.')
