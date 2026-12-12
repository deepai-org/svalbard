"""Reconstruct interleaved ADC captures and 240 mixer-switch periods."""
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

if not __debug__:
    raise RuntimeError('Assertions required')
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
from check_rx_frames import audit,digest
from rx_window import render

def read(path):
    return json.loads(path.read_text())

def manifest(path):
    return {Path(p).name:h for h,p in map(str.split,path.read_text().splitlines())}

def verify():
    routes=manifest(here/'ideal/route-inputs.sha256')
    loads=read(here/'rx-baseband-loads.json')
    rx=here.parents[1]/'rf-tx/rx-spacing-eco'
    screen=read(rx/'screen.json')
    assert routes['rx-30.sp']==screen['inputs']['rx-30']['sp']
    assert routes['rx-loads.json']==digest(rx/'rx-loads.json')
    assert loads['routed_def_sha256']==screen['def_sha256']
    assert loads['spef_sha256']==routes['top_max.spef']==screen['spef_sha256']
    for filename in ('rx-baseband-loads.json','rx-baseband-coupled.spice'):
        assert routes[filename]==digest(here/filename)
    ideal=manifest(here/'ideal/capture-inputs.sha256')
    lo=manifest(here/'contact/lo-inputs.sha256')
    assert lo['candidate.spice']==ideal['candidate.spice']==digest(here/'ideal/candidate.spice')
    assert digest(here/'contact/contact.spice')==manifest(here/'contact/simulation.sha256')['contact.spice']
    with tempfile.TemporaryDirectory() as directory:
        for case in ('ideal','contact'):
            src=here/case
            out=Path(directory)/case
            out.mkdir()
            for name in ('adc-capture-vectors.txt','frames.json','capture-replay.json'):
                shutil.copyfile(src/name,out/name)
            assert digest(out/'adc-capture-vectors.txt')==ideal['adc-capture-vectors.txt']
            with gzip.open(src/'diagnostic.dat.gz','rb') as inp,(out/'diagnostic.dat').open('wb') as target:
                shutil.copyfileobj(inp,target)
            checked=audit(out)
            assert checked==read(out/'capture-replay.json')
            frames=read(out/'frames.json')
            print(case,checked['completed'],{k:[r['code'] for r in v] for k,v in frames.items()})
        for name in ('drive-replay.json','contact.spice','switch-metrics.json'):
            shutil.copyfile(src/name,out/name)
        with gzip.open(src/'mixer-switches.dat.gz','rb') as inp,(out/'mixer-switches.dat').open('wb') as target:
            shutil.copyfileobj(inp,target)
        report=json.loads(subprocess.check_output([sys.executable,here/'verify_drive.py',out,out/'switch-metrics.json']))
        assert report==read(out/'drive-replay.json')
        print(render(out,read(out/'switch-metrics.json'),checked,frames))

if __name__=='__main__':
    verify()
