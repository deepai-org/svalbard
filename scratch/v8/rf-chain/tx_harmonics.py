"""Carrier and harmonic powers across the simulated 50 ohm B17 load."""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np


def measure(path):
    with gzip.open(path, 'rt') as stream:
        t, v = np.loadtxt(stream).T
    frequency = 2.44e9
    if t[-1] < 7.99e-9 or np.any(np.diff(t)<=0):
        raise ValueError(f'incomplete or nonmonotonic transient in {path}')
    duration = 6/frequency
    sample = t[-1]-duration+np.arange(2400)*duration/2400
    volts = np.interp(sample,t,v)
    peak = np.array([2*abs(np.mean(volts*np.exp(-2j*np.pi*n*frequency*sample))) for n in (1,2,3)])
    return dict(carrier_dBm=10*np.log10(peak[0]**2/.1), h2_dBc=20*np.log10(peak[1]/peak[0]),
                h3_dBc=20*np.log10(peak[2]/peak[0]))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dir',type=Path)
    args=parser.parse_args()
    print(json.dumps({p.name.split('.dat')[0]:measure(p) for p in sorted(args.dir.glob('tx-*.dat.gz'))},indent=2))
