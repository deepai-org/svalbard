"""Screen extracted filter bandwidth settings with unchanged routed loading at tt."""
import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('output',type=Path)
p.add_argument('--loads',type=Path,help='Replace all eight I/Q route pi networks with measured v9 values')
p.add_argument('--codes',type=int,nargs='+',default=[0,1,3,7,15])
p.add_argument('--pga-fine',type=int,choices=(4,6,8),default=4,
               help='Physical fine code for host PGA indices 2, 3 or 4; coarse code remains zero')
args=p.parse_args()
v8=Path(__file__).resolve().parents[2]/'v8/rf-chain'
results={}
for code in args.codes:
    if not 0<=code<16: raise ValueError('Four-bit bandwidth')
    work=args.output.resolve()/str(code)
    work.mkdir(exist_ok=True,parents=True)
    results[code]={}
    for axis in 'iq':
        deck=(v8/'decks'/f'filter_{axis}_ac.sp').read_text()
        if args.loads:
            loads=json.loads(args.loads.read_text())['loads']
            for prefix in ('DAC'+axis.upper(),'BB'+axis.upper()+'_TX'):
                for leg in ('P','N'):
                    name=prefix+'_'+leg
                    load=loads[name]
                    if load['strap_only']:raise ValueError(name)
                    for tag,value in [('R',load['series_ohm']),('C1',load['total_shunt_fF']*5e-16),
                                      ('C2',load['total_shunt_fF']*5e-16)]:
                        if not np.isfinite(value) or value<=0:raise ValueError(name)
                        pattern=rf'(?m)^({tag}_{name} +\S+ +\S+ +)\S+$'
                        deck,n=re.subn(pattern,lambda match:match[1]+str(value),deck)
                        if n!=1:raise ValueError(tag+'_'+name)
        for bit in range(4):
            deck,n=re.subn(rf'(?m)^Vbw{bit} bw{bit} 0 \S+$',f'Vbw{bit} bw{bit} 0 {3.30 if code&(1<<bit) else 0}',deck)
            if n!=1: raise ValueError('Missing bandwidth control')
        for bit in range(6):
            deck,n=re.subn(rf'(?m)^Vgain{bit} gain{bit} 0 \S+$',f'Vgain{bit} gain{bit} 0 {3.30 if args.pga_fine&(1<<bit) else 0}',deck)
            if n!=1: raise ValueError('Missing PGA control')
        path=work/f'{axis}.sp'
        path.write_text(deck)
        with (work/f'{axis}.log').open('w') as log:
            subprocess.run(['ngspice','-b',path],cwd=work,stdout=log,stderr=subprocess.STDOUT,check=True)
        f,re_,im=np.loadtxt(work/f'bbfilter_{axis}.dat').T
        if f[0]>1001 or f[-1]<290e6:raise ValueError('Incomplete AC sweep')
        gain=20*np.log10(np.hypot(re_,im))
        if not args.loads and code==0 and args.pga_fine==4:
            ref=np.loadtxt(v8/'filter'/f'bbfilter_{axis}.dat')
            if not np.allclose(np.c_[f,re_,im],ref,rtol=1e-5,atol=1e-8):
                raise ValueError('Default does not reproduce v8')
        results[code][axis]={str(m):float(np.interp(m*1e6,f,gain)-gain[0]) for m in (8,10,20,30.859375,40)}
    (args.output/'summary.json').write_text(json.dumps(results,indent=2)+'\n')
