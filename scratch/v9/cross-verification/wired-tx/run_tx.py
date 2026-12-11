from pathlib import Path
import json,hashlib,sys
from txroutes import build
here=Path(__file__).resolve().parent
root=Path('/home/ubuntu/svalbard-coord')
sys.path.insert(0,str(root/'scratch/wired_tx/s16'))
import chain16
from chain16 import chain14,C13
corner=sys.argv[1]
out=here/('tx-'+corner)
out.mkdir(exist_ok=False)
C13.RUNS=out/'runs'
chain14.RES=out/'results'
chain14.RES.mkdir()
C13.CH.BOND.update(l2=2e-9)
ring=root/'projects/programmable_transceiver_platform/analog/timing/generated/pll_ring_core.rc.spice'
C13.RINGFILE['layout']=ring
C13.RINGLABEL['layout']='v9 ring RC 368bcc40'
pad=Path('/home/ubuntu/svalbard-v6a-sim/scratch/v6/firstlight-wired/tx/a16_rtyp.spice')
top=here/'net/pt_wiredtx8.fullfix16.rc.spice'
spef=here/'../../killers/k4/wired/bootpath/spef'/f'top_{corner}.spef'
lines,totals=build(spef)
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
assert digest(ring).startswith('368bcc4032208ef9') and digest(top).startswith('a148bb60a01fddcd')
baseline=root/'scratch/v5/wtx08/results/A_tt25_c255_l2.json'
ref=json.loads(baseline.read_text())
assert digest(pad)==ref['pad_sha256']
inputs=[top,pad,ring,spef,baseline,Path(__file__),here/'txroutes.py',Path(C13.__file__),Path(chain16.__file__),Path(chain14.__file__),chain16.tools.PAD_NGSPICE]
hashes={str(p):digest(p) for p in inputs}
(out/'inputs.json').write_text(json.dumps(dict(routes=totals,inputs=hashes),indent=2))
original=C13.deck
def deck(work, **kw):
    if not kw['full']:kw['tstop']+=60e-9
    names=original(work,**kw)
    if kw['full']:
        path=work/'tb.sp'
        text=path.read_text().splitlines()
        i,=[i for i,l in enumerate(text) if l.startswith('XPAD ')]
        pins=text[i].split()
        for p in totals:
            assert pins.count(p)==1
            pins[pins.index(p)]='remote_'+p
        text[i:i+1]=[' '.join(pins),*lines]
        path.write_text('\n'.join(text)+'\n')
    return names
C13.deck=deck
kw={k:ref[k] for k in ('corner','temp','vdd','vring','vctrl','band','codes','main_code','post_code','en_post','pol')}
result=chain16.run(**kw,tag='v9tt',rate=ref['target_rate'],bond='l2',pad_file=str(pad),top_ext=str(top),keep=True,edge_probe=True)
assert hashes=={str(p):digest(p) for p in inputs}
print(C13.summ(result))
