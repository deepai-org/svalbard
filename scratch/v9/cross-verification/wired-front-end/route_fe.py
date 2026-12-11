"""Replay v6 TX stimulus through the v9 distributed HSRX pair. External aggressors held at AC ground."""
from pathlib import Path
import sys, json, hashlib, shutil, os, re

import numpy as np


def pair(spef):
    raw = spef.read_text()
    if '*C_UNIT 1 PF' not in raw or '*R_UNIT 1 OHM' not in raw:
        raise ValueError('SPEF units')
    nodes, resistors, caps, totals = {}, [], {}, {}
    for side in 'PN':
        key, = re.findall(r'^(\*\d+) HSRX_'+side+'$', raw, re.M)
        body = raw.split('*D_NET '+key+' ')[1].split('*END')[0]
        header, body = body.split('*CAP')
        cap, res = body.split('*RES')
        pins = [x.split() for x in header.splitlines() if x.startswith('*I ')]
        assert len(pins)==2 and {x[-1] for x in pins}=={'pt_ctle','pad_hspad'}
        for x in pins:
            assert x[1].endswith(':RX_'+side)
            nodes[x[1]] = ('rx' if x[-1]=='pt_ctle' else 'hs') + side.lower()
        ohms = 0.
        for row in res.strip().splitlines():
            _,a,b,value = row.split()
            for node in (a,b):
                if node not in nodes:
                    assert node.startswith(key+':')
                    nodes[node] = 'hs'+side.lower()+'_'+node.split(':')[1]
            ohms += float(value)
            resistors.append(f'Rhs{len(resistors)} {nodes[a]} {nodes[b]} {value}')
        total = 0.
        for row in cap.strip().splitlines():
            _,a,*other,value = row.split()
            b = other[0] if other else '0'
            pin = tuple(sorted((a,b)))
            total += float(value)
            if pin in caps and caps[pin] != value:
                raise ValueError(pin)
            caps[pin] = value
        declared = float(header.split()[0])
        if abs(total-declared)>1e-5:
            raise ValueError((total,declared))
        totals[side] = dict(resistance_sum_ohm=ohms,capacitance_pF=total)
    lines = list(resistors)
    for (a,b),value in caps.items():
        x,y = nodes.get(a,'0'),nodes.get(b,'0')
        assert x!=y
        if float(value)>0:
            lines.append(f'Chs{len(lines)} {x} {y} {value}p')
    return lines, totals


def main(root, spef, out, case):
    sys.path.insert(0,str(root))
    import fl6
    out.mkdir(parents=True,exist_ok=False)
    for name in ('emf_tt_10cm.npz','prep_tt_10cm.json'):
        shutil.copyfile(root/name,out/name)
    fl6.H = out
    fl6.f.ANALOG_IMAGE='sha256:490e0fc74972de2e995f1fd70e4ae3ed7f4a7457e1d922a999e270d7ec0460d7'
    fl6.f.DOCKER_LIMITS=['--network','none','--cpus','1','--memory','6g','--memory-swap','6g','-e','OMP_NUM_THREADS=1']
    lines, totals = pair(spef)
    paths = [root/'fl6.py',root/'emf_tt_10cm.npz',fl6.CTLE,fl6.PAD,fl6.RXSEL,spef,Path(__file__)]
    def hashes():
        return {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    inputs=hashes()
    (out/'inputs.json').write_text(json.dumps(dict(route=totals,inputs=inputs,image=fl6.f.ANALOG_IMAGE),indent=2))
    old = fl6.fe_lines
    def connected(*args):
        deck = old(*args)
        assert 'CHRP rxp 0 20f' in deck and 'CHRN rxn 0 20f' in deck
        assert sum(l.startswith('XPAD ') and ' rxp rxn ' in l for l in deck)==1
        return [l.replace(' rxp rxn ',' hsp hsn ') if l.startswith('XPAD ') else l
                for l in deck if not l.startswith(('CHRP ','CHRN '))]+lines
    fl6.fe_lines=connected
    result=fl6.run_fe(case)
    assert not result.get('error') and inputs==hashes()
    data=np.loadtxt(out/'runs'/case/'fe.txt')
    assert data.shape[1]==7 and np.isfinite(data).all() and (np.diff(data[:,0])>0).all()
    assert abs(data[-1,0]*1e9-result['T_ns'])<0.01


if __name__=='__main__':
    main(*(Path(s).resolve() for s in sys.argv[1:4]),sys.argv[4])
