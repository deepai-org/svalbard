"""Estimate per-tone IIP3 from coherent 4/6 MHz downconverted outputs."""
import argparse
import json
from pathlib import Path

import numpy as np


def measure(path):
    rows = np.loadtxt(path if path.exists() else path.with_suffix(".dat.gz"), skiprows=1)
    time = rows[:, 0]
    if time[0] > 50.02e-9 or time[-1] < 549.98e-9 or np.any(np.diff(time) <= 0):
        raise ValueError(f'incomplete or nonmonotonic transient in {path}')
    sample = 50e-9 + np.arange(50000)*10e-12
    outputs = np.stack([np.interp(sample, time, rows[:, col]) for col in (1, 2)])
    tones = {}
    for mhz in (2, 4, 6, 8):
        coef = 2*np.mean(outputs*np.exp(-2j*np.pi*mhz*1e6*sample), axis=1)
        tones[mhz] = float(np.linalg.norm(coef))
    fund = np.sqrt(tones[4]*tones[6])
    im3 = max(tones[2], tones[8])
    dbc = 20*np.log10(im3/fund)
    return {'tone_Vpk_IQ_norm': tones, 'fund_Vpk': fund, 'im3_dBc': dbc}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dir', type=Path)
    parser.add_argument('--levels', nargs='+', type=int, default=(-36, -30, -24))
    args = parser.parse_args()
    if len(set(args.levels)) != len(args.levels):
        parser.error('duplicate input level')
    result = {}
    previous = None
    for dbm in sorted(args.levels):
        row = measure(args.dir/f'rx{dbm}.dat')
        row['apparent_iip3_dBm'] = dbm-row['im3_dBc']/2
        if previous is not None:
            prior = result[previous]
            delta = dbm-previous
            tones, earlier = row['tone_Vpk_IQ_norm'], prior['tone_Vpk_IQ_norm']
            row['slope_dB_per_input_dB'] = {
                mhz: float(20*np.log10(tones[mhz]/earlier[mhz])/delta)
                for mhz in tones}
        result[dbm] = row
        previous = dbm
    print(json.dumps(result, indent=2))
