"""Run the CDR with the wired candidate's simulated TX and receiver waveform."""
from pathlib import Path
import hashlib, json, re, shutil, sys
import numpy as np

sys.path.insert(0, '/home/ubuntu/svalbard-coord/scratch/v6/firstlight-wired')
import fl6

here = Path(__file__).resolve().parent
cdr = here.parent/'cdr/flat'
front = here/'word-max'
name = sys.argv[1]
assert name in ('FL_tt','NEG_swap_tt','FL_tt_slrc')
out = here/('word-loop-'+name)


def digest(path):
    with Path(path).open('rb') as fd:
        return hashlib.file_digest(fd, 'sha256').hexdigest()


def load(path):
    return json.loads(path.read_text())


files = [front/'inputs.json', here/'source-word/inputs.json', cdr/'settled/trim.json',
         cdr/'calibration/inputs.json', front/'runs/sl_FE_tt.npz', front/'runs/FE_tt/result.json',
         front/'runs/FE_tt/tb.cir', Path(__file__), Path(fl6.C.__file__), Path(fl6.__file__)]
cal = load(files[3])
trim = load(files[2])
assert cal['image'] == load(files[0])['image']
for group in (cal['inputs'], trim['hashes'], load(files[0])['inputs'], load(files[1])):
    for p, h in group.items():
        assert digest(p) == h, p
        files.append(Path(p))
assert not load(files[5]).get('error')
fl6.f.ANALOG_IMAGE = cal['image']
fl6.f.DOCKER_LIMITS = ['--network','none','--cpus','1','--memory','6g','--memory-swap','6g','-e','OMP_NUM_THREADS=1']
fl6.H = fl6.C.H = out
fl6.C.RING = cdr/'calibration/pll_ring_v9.spice'
fl6.C.CASES['G7_tt_2g4_rp0']['vstart_cal'] = trim['trim']
if name == 'FL_tt_slrc':
    files.append(fl6.C.P/'analog/wired_rx/generated/slicer.rc.spice')
out.mkdir()
for path in files[4:6]:
    dest = out/path.relative_to(front)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, dest)
    assert digest(dest) == digest(path)
before = {str(p):digest(p) for p in files}
(out/'inputs.json').write_text(json.dumps(dict(inputs=before, trim=trim['trim'], image=cal['image']), indent=2))
r = fl6.run(name)
assert all(digest(p) == h for p,h in before.items())
work = out/'runs'/name
deck = (work/'tb.cir').read_text()
assert '.include pll_ring_v9.spice' in deck and digest(work/fl6.C.RING.name) == digest(fl6.C.RING)
stop = float(re.search(r'^tran 5p (\S+)', deck, re.M)[1])
t = np.loadtxt(work/'tran.txt', usecols=0)
assert np.isfinite(t).all() and (np.diff(t)>0).all() and abs(t[-1]-stop)<1e-12
assert not r.get('error') and r['bits_checked']>=2000 and r['f_prevote_err_ppm'] is not None
assert r['vstart_cal'] == trim['trim']
record = dict(case=name, endpoint_s=t[-1], expected_pass=name!='NEG_swap_tt',
              hashes={str(p):digest(p) for p in (work/'tb.cir',work/'tran.txt',work/'result.json',out/'inputs.json')})
(out/'completion.json').write_text(json.dumps(record,indent=2))
assert r['pass'] == record['expected_pass']
