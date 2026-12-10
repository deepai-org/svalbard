"""List Metal1 wire lengths on every declared SIGW or SIGW_LNA net in a routed DEF."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ASSEMBLY = Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform/integration/assembly'
sys.path.insert(0,str(ASSEMBLY))
from route_rc_gate import parse_def


def measure(run):
    expected = {}
    for rule,filename in [('SIGW','sigw.txt'),('SIGW_LNA','sigw_lna.txt')]:
        f=run/filename
        if f.exists():
            for net in f.read_text().split():
                if net in expected:
                    raise ValueError(f'duplicate wide-net declaration for {net}')
                expected[net]=rule
    if not expected:
        raise ValueError('no declared wide nets')
    deff=run/'route/routed.def'
    _,nets=parse_def(str(deff),set(expected))
    if set(nets)!=set(expected):
        raise ValueError(f'missing declared nets: {sorted(set(expected)-nets.keys())}')
    lengths={}
    for net,rule in sorted(expected.items()):
        rec=nets[net]
        if rec['rule']!=rule:
            raise ValueError(f'{net} has {rec["rule"]}, expected {rule}')
        length=sum(abs(a[0]-b[0])+abs(a[1]-b[1]) for layer,a,b,_ in rec['segs'] if layer=='Metal1')
        lengths[net]=length/1000
    return dict(routed_def_sha256=hashlib.sha256(deff.read_bytes()).hexdigest(),
                net_count=len(lengths),nets_with_m1=sum(x>0 for x in lengths.values()),metal1_um=lengths)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    print(json.dumps(measure(parser.parse_args().run),indent=2))
