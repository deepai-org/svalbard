"""Run both TX stages from scratch, saving only the specified vectors."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import numpy as np

here = Path(__file__).resolve().parent
sys.path.insert(0, '/home/ubuntu/svalbard-coord/scratch/wired_tx/s16')
import chain16

original = chain16.tools.ngspice_host


def digest(path):
    with path.open('rb') as fd:
        return hashlib.file_digest(fd, 'sha256').hexdigest()


def simulate(work, deck, **kwargs):
    work = Path(work)
    path = work/deck
    text = path.read_text()
    if work.name == 'data':
        option = '.option savecurrents=0\n'
        assert text.count(option) == 1 and text.count('Rtxroute') == 66
        path.write_text(text.replace(option, ''))
    vectors, = [line.split()[1:] for line in text.splitlines() if line.startswith('save ')]
    stop, = [float(line.split()[2]) for line in text.splitlines() if line.startswith('.tran ')]
    original(work, deck, **kwargs)
    wave = work/'wave.txt'
    data = np.loadtxt(wave)
    assert data.shape[1] == 1 + len(vectors) and np.isfinite(data).all()
    assert (np.diff(data[:, 0]) > 0).all() and abs(data[-1, 0] - stop) < 1.1e-11
    record = dict(stop=stop, endpoint=data[-1, 0], vectors=vectors,
                  hashes={p.name: digest(p) for p in [Path(__file__),path,wave,*work.glob('*.spice')]})
    (work/'completion.json').write_text(json.dumps(record, indent=2))


chain16.tools.ngspice_host = simulate
state = runpy.run_path(str(here/'run_tx.py'))
assert state['result'].get('far') and state['result']['far']['ui_ps'] > 0
