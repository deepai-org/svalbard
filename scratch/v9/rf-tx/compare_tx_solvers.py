"""Compare identical TX drive decks with Gear and trapezoidal integration."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('rcx', type=Path)
parser.add_argument('--partial', action='store_true')
a = parser.parse_args()
levels = '0 0.03 0.1 0.2 0.4 0.7 0.9 1.0 1.2 1.5 1.8'.split()
arms = ['qp','qn'] + ['tx-'+level for level in levels]
results = {}


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def measure(p, count):
    values = np.loadtxt(p, ndmin=2)
    t, v = values[:,0], values[:,-1]
    if (values.shape[1] != count or not np.isfinite(values).all() or t[0] != 0 or
            abs(t[-1]-16e-9) > 1e-15 or not np.all(np.diff(t)>0)):
        raise ValueError(p)
    frequency = 2.44e9
    def carrier(end):
        ti = end + (np.arange(1200)/1200-1)*6/frequency
        return 2*np.mean(np.interp(ti,t,v)*np.exp(-2j*np.pi*frequency*ti))
    z = carrier(t[-1])
    return z, abs(z-carrier(t[-1]-1/frequency)), len(t)


for arm in arms:
    gear, trap = (a.rcx/sub for sub in ('fine-sweep','trap-sweep'))
    if a.partial and any(not (d/(arm+'.json')).exists() for d in (gear,trap)):
        continue
    src = a.rcx/'carrier'/(arm+'.sp')
    before = (gear/src.name).read_text()
    after = (trap/src.name).read_text()
    if before.count('method=gear') != 1 or before.replace('method=gear','method=trap') != after:
        raise ValueError(arm+' non-solver difference')
    if 'tran 2p 16n 0 2p' not in before:
        raise ValueError(arm+' timestep')
    info = {}
    phasors = []
    for method, d in [('gear',gear), ('trap',trap)]:
        wave = d/('probes/'+arm[3:]+'.dat' if arm.startswith('tx-') else 'signed-settled/'+arm+'.dat')
        trace = json.loads((d/(arm+'.json')).read_text())
        z, drift, rows = measure(wave, 5 if arm.startswith('tx-') else 2)
        if (trace['source'],trace['deck'],trace['wave'],trace['rows']) != (digest(src),digest(d/src.name),digest(wave),rows):
            raise ValueError(arm+' provenance')
        info[method] = dict(trace=trace, output_mVpk=1000*abs(z), phase_deg=np.angle(z,deg=True),
                            adjacent_window_delta_uV=1e6*drift)
        phasors.append(z)
    x,y = phasors
    info.update(delta_uV=1e6*abs(x-y), delta_dB=20*np.log10(abs(y/x)), delta_deg=np.angle(y/x,deg=True))
    results[arm] = info
if not results:
    raise ValueError('no matched results')
print(json.dumps(dict(comparisons=results, pending=sorted(set(arms)-results.keys()),
                      excluded='Negative I is analyzed separately because the Gear run slowed near 1.078 ns.'),
                 indent=2,allow_nan=False))
