"""Verify the complete open-bias control, including the solver-only deck change."""
from pathlib import Path
import hashlib
import io
import json
import subprocess
import numpy as np
from check_eye import check

if not __debug__:
    raise RuntimeError("Assertions required")
here = Path(__file__).resolve().parent
root = here/'sparse-off'
def read(name):
    return json.loads((root/name).read_text())
def digest(data):
    return hashlib.sha256(data).hexdigest()

report = read('FE_ctleoff_tt/result.json')
assert report['fe']['neg']=='ctleoff' and report['fe']['cm']==10
assert read('inputs.json')['route']==read('../max-FE_tt/inputs.json')['route']
retry = read('retry.json')
deck = (root/'tb.cir').read_bytes()
assert deck.count(b'.options sparse')==1 and b'RIBC ibc 0 1G' in deck.splitlines()
assert digest(deck.replace(b'.options sparse',b'.options klu'))==retry['max-FE_ctleoff_tt/runs/FE_ctleoff_tt/tb.cir']
raw = subprocess.check_output(['zstd','-dc',root/'fe.txt.zst'])
for row in (root/'source.sha256').read_text().splitlines():
    h,name = row.split()
    assert digest(raw if name=='fe.txt' else (root/name).read_bytes())==h
data = np.loadtxt(io.BytesIO(raw))
t = data[:,0]
assert data.shape==(259679,7) and np.isfinite(data).all()
assert t[0]<8.1e-12 and abs(t[-1]*1e9-report['T_ns'])<.001
assert np.diff(t).min()>0 and np.diff(t).max()<8.1e-12
with np.load(root/'sl_FE_ctleoff_tt.npz') as samples:
    grid = (381*1.2+np.arange(381*64)/64)*float(samples['ui'])
    assert grid[-1]<t[-1]
    for col,key in [(5,'p'),(6,'n')]:
        np.testing.assert_allclose(samples[key],np.interp(grid,t,data[:,col]),atol=1e-10,rtol=0)
    bits = np.tile((samples['p']>samples['n']).reshape(381,64),(2,1))
errors = np.count_nonzero(bits[7:]^(bits[:-7]^bits[1:-6]),axis=0)
assert errors.min()==report['sl_ideal_errors_best']==6
assert check(root)==read('eye.json') and check(root)['min_bit_errors']==1
assert len(check(here/'max-FE_tt')['exact_phases'])==39
print('CTLE bias open, 349.145 ns, 0/64 exact phases, minimum 1/381 bit errors')
