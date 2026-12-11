"""Reconstruct interleaved ADC completion edges and registers from the 180 ns capture."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def audit(folder):
    names = ['diagnostic.dat', 'frames.json', 'adc-capture-vectors.txt']
    hashes = {name: digest(folder/name) for name in names}
    vectors = (folder/names[2]).read_text().lower().splitlines()
    with (folder/names[0]).open() as f:
        if len(set(vectors)) != 55 or f.readline().lower().split() != ['time'] + [f'v({v})' for v in vectors]:
            raise ValueError('capture channels')
        data = np.loadtxt(f)
    t = data[:, 0]
    if (data.shape[1] != 56 or not np.isfinite(data).all() or not 0 <= t[0] <= 20e-12
            or abs(t[-1]-180e-9) > 1e-12 or np.any(np.diff(t) <= 0) or np.max(np.diff(t)) > 20.1e-12):
        raise ValueError('capture interval or samples')
    high = dict(zip(vectors, data[:, 1:].T > 1.65))
    frames = json.loads((folder/names[1]).read_text())
    if set(frames) != {'I', 'Q'}:
        raise ValueError('channel set')
    result = {}
    for channel, rows in frames.items():
        if len(rows) != 4:
            raise ValueError('conversion count')
        prefix = 'adc' + channel.lower() + '_'
        edges = {}
        for bank in ('', 'b'):
            done = high[prefix+'done'+bank]
            edges[bank] = np.flatnonzero(done[1:] & ~done[:-1])+1
        first = min(edges, key=lambda k: edges[k][0] if edges[k].size else len(t))
        completed = 0
        for i, frame in enumerate(rows):
            bank = first if i % 2 == 0 else ('b' if first == '' else '')
            start = 40e-9 + i*25e-9 + 6e-9
            stop = 40e-9 + (i+2)*25e-9
            idx = edges[bank]
            rises = t[idx[(t[idx-1] >= start) & (t[idx] <= stop)]]
            if len(rises) > 1:
                raise ValueError('multiple completion edges')
            sample = t.searchsorted(stop + 3e-9)
            word = sum(int(high[f'{prefix}code{bank}[{bit}]'][sample]) << bit for bit in range(10))
            signed = (word+512) % 1024 - 512
            observed = bool(len(rises))
            expected = dict(core='B' if bank else 'A', code=signed if observed else None,
                            completion_observed=observed, overload=bool(high[prefix+'ovl'+bank][sample]),
                            t_done_after_sample_fall_ns=round(float(rises[0]-start)*1e9, 3) if observed else None)
            if not observed:
                expected['sampled_register_code'] = signed
            if expected != frame:
                raise ValueError((channel, i, expected, frame))
            completed += int(observed)
        result[channel] = completed
    if any(digest(folder/n) != hashes[n] for n in names):
        raise ValueError('capture changed')
    return dict(sha256=hashes, samples=len(t), completed=result)


if __name__ == '__main__':
    print(json.dumps(audit(Path(sys.argv[1])), indent=2))
