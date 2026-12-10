"""Evaluate real extracted filter settings at the same packet output power as v8."""
import argparse
import functools
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from scipy.optimize import brentq

v8=Path(__file__).resolve().parents[2]/'v8/rf-chain'
sys.path.insert(0,str(v8))
import tx_metrics as tx

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('run',type=Path)
p.add_argument('--carrier', type=Path, default=v8/'tx-settling', help='measured RF carrier transient directory')
p.add_argument('--output', type=Path, help='write packet results to this file')
p.add_argument('--linear-transfer',action='store_true')
p.add_argument('--residual',type=float,help='fraction of measured complex nonlinearity retained in diagnostic transfer')
p.add_argument('--extra-level',type=float,action='append',default=[],help='additional measured carrier amplitudes')
args=p.parse_args()
if args.residual is not None and not 0<=args.residual<=1: p.error('residual must be in [0,1]')
base=json.loads(Path(__file__).with_name('baseline-replay.json').read_text())
target=base['cases'][0]['pout_dBm']
levels=sorted(set(base['vin_V']+args.extra_level))
if any(v<=max(base['vin_V']) for v in args.extra_level):p.error('extra level must extend the released range')
tx.fundamental=functools.lru_cache(None)(tx.fundamental)
if args.linear_transfer or args.residual is not None:
    measured=tx.fundamental
    carrier=args.carrier
    leak,_=measured(carrier/'tx-0.dat')
    small,_=measured(carrier/'tx-0.03.dat')
    def linear(path):
        actual,previous=measured(path)
        if not path.name.startswith('tx-'):
            return actual,previous
        level=float(path.stem[3:])
        z=leak+(small-leak)*level/.03
        z += (args.residual or 0)*(actual-z)
        return z,z
    tx.fundamental=linear
result={}
for code in json.loads((args.run/'summary.json').read_text()):
    opt=SimpleNamespace(dir=args.carrier,dac_i=v8/'dac/released-dac-i.json',dac_q=v8/'dac/released-dac-q.json',
                        levels=levels,calibrate_iq=True,filters=args.run/code)
    @functools.lru_cache(None)
    def run(rms):
        opt.rms=[rms]
        return tx.evaluate(opt)['cases'][0]
    lo,hi=.15,1.1
    if run(lo)['pout_dBm']>target or run(hi)['pout_dBm']<target:
        result[code]=dict(unbracketed=True,low=run(lo),high=run(hi))
    else:
        root=brentq(lambda x:run(x)['pout_dBm']-target,lo,hi,xtol=2e-6)
        result[code]=run(root)
    (args.output or args.run/(f'residual-{args.residual:g}.json' if args.residual is not None else 'linear-packets.json' if args.linear_transfer else 'packets.json')).write_text(json.dumps(result,indent=2)+'\n')
