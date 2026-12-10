"""Isolate RX cross-products by subtracting matched single-tone and idle responses."""
import argparse
import json
from pathlib import Path

import numpy as np


def phasors(path):
    table = np.loadtxt(path, skiprows=1)
    t = table[:, 0]
    if t[0] > 50.02e-9 or t[-1] < 549.98e-9 or not np.all(np.diff(t) > 0):
        raise ValueError(f'incomplete or nonmonotonic transient in {path}')
    sample = 50e-9 + np.arange(50000) * 10e-12
    outputs = np.stack([np.interp(sample, t, col) for col in table[:, 1:].T])
    frequencies = np.array([2, 4, 6, 8]) * 1e6
    basis = np.exp(-2j * np.pi * frequencies[:, None] * sample)
    return 2 * basis @ outputs.T / len(sample)


def evaluate(directory, levels):
    zero = phasors(directory/'zero.dat.gz')
    result = {}
    for level in levels:
        both = phasors(directory/f'rx{level}.dat.gz')
        four = phasors(directory/f'tone4{level}.dat.gz')
        six = phasors(directory/f'wanted{level}.dat.gz')
        mixed = np.linalg.norm((both - four - six + zero)[[0, 3]], axis=1)
        fundamentals = np.linalg.norm(both[[1, 2]], axis=1)
        reference = np.sqrt(np.prod(fundamentals))
        result[level] = dict(fundamental_Vpk=reference, mixed_2_8_MHz_Vpk=mixed.tolist(),
                             mixed_2_8_MHz_dBc=(20*np.log10(mixed/reference)).tolist())
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--levels', nargs='+', type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.directory, args.levels), indent=2))
