"""Recheck the archived extraction control and matched new-rc waveforms."""
import gzip, hashlib, io, json
from pathlib import Path
import numpy as np

root = Path(__file__).resolve().parent
startup = root / 'startup'
comparison = json.loads((startup / 'signed-rc-comparison.json').read_text())
baseline = json.loads((startup / 'new-rc/startup.json').read_text())
for name, ring, prefix in [('new-rc', 'pt_pll_ring.rc.spice', '788b33e8'),
                           ('signed-rc', 'pll_ring.rc.spice', '54eaa5c8')]:
    case = startup / name
    report = json.loads((case / 'startup.json').read_text())
    record = comparison[name]
    assert record['model'] == report['inputs'][ring] and record['model'].startswith(prefix)
    assert report['image'] == baseline['image']
    for dep in ('cdr.rcfix.spice', 'ptrim.ext.spice', 'slicer.ext.spice'):
        assert report['inputs'][dep] == baseline['inputs'][dep]
    if name == 'signed-rc':
        assert report['cli_timeout']
        assert hashlib.sha256((root / 'recover_control.py').read_bytes()).hexdigest() == report['collector']
    deck = (case / 'tb.cir').read_bytes()
    assert hashlib.sha256(deck).hexdigest() == record['deck'] == report['inputs']['tb.cir']
    assert deck.replace(b'.include ' + ring.encode(), b'.include pt_pll_ring.rc.spice', 1) == (startup / 'new-rc/tb.cir').read_bytes()
    wave = gzip.decompress((case / 'tran.txt.gz').read_bytes())
    assert hashlib.sha256(wave).hexdigest() == record['wave']
    data = np.loadtxt(io.BytesIO(wave))
    t = data[:, 0]
    assert data.shape[1] == 12 and np.isfinite(data).all() and (np.diff(t) > 0).all()
    assert abs(t[-1] - 45e-9) < 1e-13
    mask = (t >= 20e-9) & (t < 45e-9)
    for signal, col, level in [('ph0', 9, 1.475), ('ckp0', 11, 1.65)]:
        y = data[:, col]
        rises = np.flatnonzero((y[:-1] <= level) & (y[1:] > level)) + 1
        assert mask[rises].sum() == record[signal]['rises']
        assert abs(np.ptp(y[mask])*1000 - record[signal]['swing_mV']) < 1e-8
        np.testing.assert_allclose(t[rises]*1e9, report[signal]['edges_ns'], atol=1e-8, rtol=0)
        print(name, signal, record[signal])
