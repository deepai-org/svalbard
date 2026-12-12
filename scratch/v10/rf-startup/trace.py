"""Archive intact v10 RF transient data and remeasure edges without ngspice."""
from pathlib import Path
import argparse
import gzip
import hashlib
import io
import json
import re
import shutil
import numpy as np

here = Path(__file__).resolve().parent
repo = here.parents[2]
v9 = repo / 'scratch/v9'
ring = v9 / 'cross-verification/ring'
analog = repo / 'projects/programmable_transceiver_platform/analog'
models = {
    'pt_pll_ring.rc.spice': ring/'new/rcx/pt_pll_ring.rc.spice',
    'cdr.rcfix.spice': repo/'scratch/v6/wrx01/xk/cdr.rcfix.spice',
    'prescale.ext.spice': analog/'timing/generated/prescale.ext.spice',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate(work):
    info = json.loads((work/'inputs.json').read_text())
    hashes = info['hashes']
    assert info['image'] == json.loads((ring/'startup/new-rc/startup.json').read_text())['image']
    for file, want in hashes.items():
        path = Path(file)
        if file.endswith('/startup/new-rc/tb.cir'):
            source = ring/'startup/new-rc/tb.cir'
        elif path.name == 'top_max.spef':
            source = v9/'rf-tx/tx-spacing-eco/top_max.spef.gz'
            spef = gzip.decompress(source.read_bytes())
            assert digest(spef) == want
            raw = spef.decode()
            for name, cap in info['cap_pF'].items():
                idx, = re.findall(r'^(\*\d+) '+re.escape(name)+'$',raw,re.M)
                assert float(raw.split('*D_NET '+idx+' ')[1].splitlines()[0]) == cap
            continue
        elif path.name in models:
            source = models[path.name]
        elif path.suffix == '.py':
            source = here / path.name
        elif path.name == 'tim40_r3_rc.json':
            source = repo/'scratch/v6/vreg2/tim40_r3_rc.json'
        else:
            assert path.name == 'tb.cir'
            source = work / path.name
        assert digest(source.read_bytes()) == want, file
    return info


def load(work):
    validate(work)
    deck = (work/'tb.cir').read_text()
    stop = float(re.search(r'^tran 5p ([0-9]+)n ', deck, re.M)[1])
    data = gzip.decompress((work/'tran.txt.gz').read_bytes())
    values = np.loadtxt(io.BytesIO(data))
    assert values.shape[1] == 11 and np.isfinite(values).all()
    t = values[:,0] * 1e9
    assert t[0] < .01 and np.all(np.diff(t) > 0) and abs(t[-1]-stop) < .0001
    rail = float(re.search(r'^VREG vreg 0 (\S+)',deck,re.M)[1])
    vdd = float(re.search(r'^VDD vdd 0 (\S+)',deck,re.M)[1])
    watch = max(stop-40, 25)
    late = t >= watch
    assert np.diff(t[late]).max() < .0041
    assert values[late,8:10].min() > .9*vdd
    result = dict(sha256=digest(data),rows=len(t),stop_ns=stop,window_start_ns=watch)
    names = 'ph0 ph1 hf fbck refp holdp vctrl en enr ribias'.split()
    for col, name in enumerate(names,1):
        v = values[:,col]
        threshold = (rail if name in ('ph0','ph1','fbck') else vdd)/2
        i = np.flatnonzero((v[:-1]<=threshold)&(v[1:]>threshold))
        edges = t[i] + (threshold-v[i])*np.diff(t)[i]/np.diff(v)[i]
        result[name] = dict(rises_ns=edges.round(6).tolist(),late_rises=int(sum(edges>=watch)),
                            swing_V=float(np.ptp(v[late])),final_V=float(v[-1]))
    return result


def archive(src, dst):
    assert (src/'sim.exit').read_text().strip() == '0'
    assert 'No. of Data Rows' in (src/'tb.cir.log').read_text()
    validate(src)
    for name, file in models.items():
        assert (src/name).read_bytes()==file.read_bytes()
    dst.mkdir(parents=True,exist_ok=True)
    for name in ['inputs.json','tb.cir']:
        shutil.copyfile(src/name,dst/name)
    (dst/'tran.txt.gz').write_bytes(gzip.compress((src/'tran.txt').read_bytes(),mtime=0))
    (dst/'metrics.json').write_text(json.dumps(load(dst),indent=2)+'\n')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Checks need assertions')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',type=Path)
    p.add_argument('--prepare',nargs=2,type=Path,metavar=('CASE','NEW_WORKDIR'))
    args=p.parse_args()
    if args.archive:
        archive(args.archive,here/'evidence'/args.archive.name)
    if args.prepare:
        case,dest=args.prepare
        src=here/'evidence'/case
        validate(src)
        dest.mkdir()
        for name,path in models.items():
            shutil.copyfile(path,dest/name)
        for name in ('inputs.json','tb.cir'):
            shutil.copyfile(src/name,dest/name)
    # Only these C6 cases have this vector layout. Regulator waveforms and
    # board clock captures have separate parsers and acceptance checks.
    cases={'rf-tt1','rf-ss1','rf-brief'}
    if args.archive:cases.add(args.archive.name)
    for case in sorted(cases):
        file=here/'evidence'/case/'metrics.json'
        got=load(file.parent)
        assert got == json.loads(file.read_text())
        print(file.parent.name, {key:got[key]['late_rises'] for key in ['ph0','hf','refp']})
