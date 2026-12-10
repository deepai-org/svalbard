"""Measure the loaded 2.44 GHz fundamental and the incremental gain at each probe."""
import argparse
import json
from pathlib import Path

import numpy as np

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('run',type=Path)
p.add_argument('--levels',nargs='+',default=['0','0.03','0.4','0.7','1.2','1.8'])
args=p.parse_args()
baseline=json.loads(Path(__file__).with_name('baseline-replay.json').read_text())
freq=2.44e9
names=('mixer_output','summer_output','driver_input','loaded_output')
rows={}
for level in args.levels:
    dat=np.loadtxt(args.run/f'{level}.dat')
    if dat.shape[1]!=5 or dat[-1,0]<15.99e-9:
        raise ValueError(f'Incomplete carrier probes at {level} V')
    t=dat[:,0]
    ti=t[-1]-6/freq+np.arange(1200)*6/freq/1200
    z=2*np.asarray([np.mean(np.interp(ti,t,col)*np.exp(-2j*np.pi*freq*ti)) for col in dat[:,1:].T])
    expected=complex(*baseline['carrier_Vpk'][baseline['vin_V'].index(float(level))])
    rows[level]=dict(phasors_Vpk={n:[v.real,v.imag] for n,v in zip(names,z)},
                     v8_output_delta_Vpk=abs(z[-1]-expected))
if '0.03' in rows and '0' in rows:
    def delta(level,name):
        return complex(*rows[level]['phasors_Vpk'][name])-complex(*rows['0']['phasors_Vpk'][name])
    for level in args.levels:
        if float(level)<=0: continue
        # Normalize each stage gain to the small-signal measured transfer.
        prev='baseband'
        gains={}
        for name in names:
            def gain(v):
                return delta(v,name)/(float(v) if prev=='baseband' else delta(v,prev))
            norm=gain(level)/gain('0.03')
            gains[name]=dict(gain_change_dB=20*np.log10(abs(norm)),phase_change_deg=np.angle(norm,deg=True))
            prev=name
        rows[level]['normalized_gains']=gains
print(json.dumps(rows,indent=2))
