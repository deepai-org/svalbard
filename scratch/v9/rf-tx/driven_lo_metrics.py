"""Measure differential 2.44 GHz carrier magnitude and quadrature at the buffer and mixer pins."""
import argparse
import json
from pathlib import Path

import numpy as np

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('waveform', type=Path)
args = parser.parse_args()
data = np.loadtxt(args.waveform, ndmin=2)
if data.shape[1] != 6 or not np.isfinite(data).all() or not np.all(np.diff(data[:,0]) > 0) or data[-1,0] < 15.99e-9:
    raise ValueError('incomplete driven LO transient')
freq = 2.44e9
periods = 8
times = data[-1,0] + np.arange(-2048,0)*(periods/freq/2048)
if times[0] < data[0,0]:
    raise ValueError('insufficient recorded cycles')
ref = np.exp(-2j*np.pi*freq*(times-times[0]))
phasors = [2*np.mean(np.interp(times,data[:,0],v)*ref) for v in data[:,1:].T]
result = {'carrier_Hz':freq,'cycles':periods,'end_s':float(data[-1,0]),'output_Vpk':abs(phasors[-1])}
for key, (i, q) in zip(('buffer','mixer'), (phasors[:2],phasors[2:4])):
    result[key] = dict(i_Vpk=abs(i),q_Vpk=abs(q),q_minus_i_deg=float(np.angle(q*np.conj(i),deg=True)))
print(json.dumps(result,indent=2))
