"""Rebuild matched-port decks and rescore the complete differential reflection sweeps."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import numpy as np
from sweep import build, sha

if not __debug__:
    raise RuntimeError('Assertions required')
here=Path(__file__).resolve().parent
cross=here.parents[1]
pad=here.parents[4]/'projects/programmable_transceiver_platform/analog/pads/generated/stress-safe-families/wired-receive-hs'

def read(p):
    return json.loads(p.read_text())

def digest(b):
    return hashlib.sha256(b).hexdigest()

def score(raw,plane):
    f,r,i=np.loadtxt(io.BytesIO(raw)).T
    assert np.array_equal(f,np.arange(1,1251)*2.5e6)
    gamma=r+1j*i
    z=(100+2/(2j*np.pi*f*1e-3))*(1+gamma)/(1-gamma)
    gamma=(z-100)/(z+100)
    if plane.isdigit():
        expected=(int(plane)-100)/(int(plane)+100)
        error=float(np.max(abs(gamma-expected)))
        assert error<1e-6
        return dict(standard_ohm=int(plane),expected_gamma=expected,max_error=error)
    assert (0<abs(gamma)).all() and (abs(gamma)<1).all()
    rl=-20*np.log10(abs(gamma))
    mhz=f/1e6
    xa=10-10*np.log10(np.maximum(mhz/625,1))
    def worst(mask,values):
        idx=np.flatnonzero(mask)[values[mask].argmin()]
        return dict(dB=float(values[idx]),MHz=float(mhz[idx]))
    return dict(dp_min=worst(mhz<=1350,rl),xaui_min_margin=worst(mhz>=100,rl-xa),
                samples_dB={str(m):float(rl[mhz==m].item()) for m in (600,625,1200,1250,1350,1562.5,2400,3125)})

def audit(src=None):
    width=read(cross/'wired-tx/width-audit/summary.json')['native']
    streams=read(cross/'wired-stream/filled.json')
    binding=read(cross/'wired-review/loop/binding.json')
    assert streams['stream']==binding['release']
    assert streams['manifest']==binding['inputs']['chip/manifest.json']
    assert width['def_sha256']==binding['inputs']['route/routed.def']
    master=streams['instances']['pad_hs_rx']
    record=read(pad/'pc47-hspad-a6.json')['sha256']
    assert master['sha256']==record['pad_hspad.gds']==sha(pad/'pad_hspad.gds')
    assert master['deltas']=={} and master['streamed']=='pad_hspad'
    models={'physical-r-typ-rail.spice':record['physical-r-typ-rail.spice']}
    assert sha(pad/'physical-r-typ-rail.spice')==models['physical-r-typ-rail.spice']
    results={}
    for corner in ('min','max'):
        op=(here/f'{corner}.cir').read_text()
        lines=''.join(row for row in op.splitlines(True) if row.startswith(('Rhs','Chs')))
        route=read(here.parent/'route-evidence.json')[f'top_{corner}.spef']
        assert digest(lines.encode())==route['circuit_sha256']
        original=read(here.parent/f'{corner}-FE_tt/inputs.json')
        inputs={Path(p).name:h for p,h in original['inputs'].items()}
        assert inputs[f'top_{corner}.spef']==route['spef_sha256']
        for name in ('pt_ctle.rc.spice','rxselect.ext.spice'):
            assert models.setdefault(name,inputs[name])==inputs[name]
        for mode in ('rail','width'):
            sheet=width['sheet_ohm'] if mode=='width' else None
            for plane in (['100','300'] if corner=='min' else [])+['die','board']:
                case=f'{mode}-{corner}-{plane}'
                deck=build(op,plane,sheet).encode()
                dest=here/(case+'.dat.gz')
                if src:
                    job=src/mode/f'{corner}-{plane}'
                    assert deck==(job/'ac.cir').read_bytes()
                    for name,h in models.items():
                        assert sha(job/name)==h
                    log=(job/'ac.log').read_text()
                    assert 'No. of Data Rows : 1250' in log and 'aborted' not in log
                    dest.write_bytes(gzip.compress((job/'gamma.dat').read_bytes(),mtime=0))
                raw=gzip.decompress(dest.read_bytes())
                results[case]=dict(deck=digest(deck),trace=digest(raw),**score(raw,plane))
    return dict(cell='pad_hspad',gds_sha256=master['sha256'],stream=streams['stream'],
                routed_def=width['def_sha256'],models=models,image=original['image'],results=results)

if __name__=='__main__':
    path=here/'summary.json'
    if len(sys.argv)==3 and sys.argv[1]=='--capture':
        path.write_text(json.dumps(audit(Path(sys.argv[2])),indent=2)+'\n')
    report=audit()
    assert report==read(path)
    for case,r in report['results'].items():
        if 'dp_min' in r:
            print(case, *(round(x,3) for x in [r['dp_min']['dB'],r['xaui_min_margin']['dB'],r['samples_dB']['2400']]))
