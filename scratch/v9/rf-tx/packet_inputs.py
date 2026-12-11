"""Prepare two-column packet inputs from completed routed carrier and signed sweeps."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

parser = argparse.ArgumentParser(description=__doc__)
for argument in ('sweep', 'signed', 'output'):
    parser.add_argument(argument, type=Path)
args = parser.parse_args()
levels = ['0', '0.03', '0.1', '0.2', '0.4', '0.7', '0.9', '1.0', '1.2', '1.5', '1.8']
inputs = [(args.sweep / (level + '.dat'), f'tx-{level}.dat', 5) for level in levels]
inputs.extend((args.signed / name, name, 2) for name in ('in.dat', 'qp.dat', 'qn.dat'))
args.output.mkdir(exist_ok=True, parents=True)
manifest = {}
for source, name, columns in inputs:
    data = np.loadtxt(source, ndmin=2)
    if (data.shape[1] != columns or len(data) < 2 or not np.isfinite(data).all()
            or not np.all(np.diff(data[:, 0]) > 0) or data[-1, 0] < 15.99e-9):
        raise ValueError(f'incomplete or invalid waveform: {source}')
    output = args.output / name
    np.savetxt(output, data[:, [0, -1]])
    manifest[name] = dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                          output_sha256=hashlib.sha256(output.read_bytes()).hexdigest())
(args.output / 'waveforms.json').write_text(json.dumps(manifest, indent=2) + '\n')
