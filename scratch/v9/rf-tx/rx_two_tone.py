"""Fit the four baseband tones over the full 500 ns RX measurement window."""
import argparse
import json
from pathlib import Path

import numpy as np

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('waveforms', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--levels', nargs='+', type=int, choices=(-36, -30, -24), default=(-36, -30, -24))
args = parser.parse_args()
results = {}
for level in args.levels:
    wave = np.loadtxt(args.waveforms / f'rx{level}.dat', skiprows=1)
    t = wave[:, 0]
    if (wave.shape[1] != 3 or not np.isfinite(wave).all() or
            not np.all(np.diff(t) > 0) or abs(t[0] - 50e-9) > 10e-12 or
            abs(t[-1] - 550e-9) > 10e-12):
        raise ValueError(f'Incomplete I/Q waveform at {level} dBm')
    columns = [np.ones_like(t)]
    for freq in (2, 4, 6, 8):
        phase = 2 * np.pi * freq * 1e6 * t
        columns.extend((np.cos(phase), np.sin(phase)))
    coefficients = np.linalg.lstsq(np.column_stack(columns), wave[:, 1:], rcond=None)[0]
    amplitudes = np.linalg.norm(coefficients[1:].reshape(4, 4), axis=1)
    fundamental = np.sqrt(amplitudes[1] * amplitudes[2])
    im3_dbc = 20 * np.log10(max(amplitudes[0], amplitudes[3]) / fundamental)
    results[level] = dict(tone_Vpk_IQ_norm=dict(zip((2, 4, 6, 8), amplitudes)),
                          fund_Vpk=fundamental, im3_dBc=im3_dbc,
                          apparent_iip3_dBm=level - im3_dbc / 2)
args.output.write_text(json.dumps(results, indent=2) + '\n')
