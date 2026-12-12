"""Compare the nominal wire assumption with both extracted LO corners."""
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from phase_balance import controls,measure

if not __debug__:
    raise RuntimeError('Assertions required')
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from replay import read,manifest,digest,audit,render

def replay_one(src):
    with tempfile.TemporaryDirectory() as work:
        out=Path(work)
        for name in ('contact.spice','adc-capture-vectors.txt','frames.json','capture-replay.json',
                     'switch-metrics.json','drive-replay.json'):
            shutil.copyfile(src/name,out/name)
        for name in ('diagnostic.dat','mixer-switches.dat'):
            with gzip.open(src/(name+'.gz'),'rb') as data,(out/name).open('wb') as target:
                shutil.copyfileobj(data,target)
        checked=audit(out)
        drive=json.loads(subprocess.check_output([sys.executable,here/'verify_drive.py',out,out/'switch-metrics.json']))
        assert drive==read(out/'drive-replay.json')
        txt=render(out,read(out/'switch-metrics.json'),checked,read(out/'frames.json'))
        balance=measure(out/'mixer-switches.dat')
        assert balance['wave_sha256']==drive['inputs']['mixer-switches.dat']
        legs=[v['last_240'] for v in drive['switches'].values()]
        return dict(balance=balance,lowest_cycle_peak_V=min(l['lowest_cycle_peak_V'] for l in legs),summary=txt)

def capture(folder,src):
    assert (src/'done.exit').read_text().strip()=='0'
    for name in ('inputs.sha256','results.sha256'):
        subprocess.run(['sha256sum','--quiet','-c',name],cwd=src,check=True)
    folder.mkdir(exist_ok=True)
    for name in ('contact.spice','adc-capture-vectors.txt','frames.json','capture-replay.json','drive-replay.json',
                 'switch-metrics.json','inputs.sha256','results.sha256','capture-verify.log'):
        shutil.copyfile(src/name,folder/name)
    for name in ('diagnostic.dat','mixer-switches.dat'):
        (folder/(name+'.gz')).write_bytes(gzip.compress((src/name).read_bytes(),mtime=0))

def verify(source=None):
    controls()
    dist=here/'distributed'
    subprocess.run([sys.executable,dist/'check.py'],check=True)
    results={'nominal':replay_one(here/'contact')}
    for corner in ('min','max'):
        folder=dist/corner
        if source:
            capture(folder,source/('routed-'+corner))
        inputs=manifest(folder/'inputs.sha256')
        assert digest(folder/'contact.spice')==inputs['contact.spice']==(dist/(corner+'.sha256')).read_text().strip()
        assert inputs['network.json']==digest(dist/(corner+'.json'))
        assert inputs['routed_lo.py']==digest(dist/'routed_lo.py')
        assert inputs['top_'+corner+'.spef']==read(dist/(corner+'.json'))['spef']
        assert inputs['adc-capture-vectors.txt']==digest(folder/'adc-capture-vectors.txt')==digest(here/'contact/adc-capture-vectors.txt')
        for name,h in manifest(folder/'results.sha256').items():
            if name.endswith('.dat'):
                import hashlib
                assert hashlib.sha256(gzip.decompress((folder/(name+'.gz')).read_bytes())).hexdigest()==h
            else:
                assert digest(folder/name)==h
        results[corner]=replay_one(folder)
    summary=dist/'measurements.json'
    if source:
        summary.write_text(json.dumps(results,indent=2)+'\n')
    assert results==read(summary)
    return results

if __name__=='__main__':
    assert len(sys.argv)==1 or (len(sys.argv)==3 and sys.argv[1]=='--capture')
    print(json.dumps(verify(Path(sys.argv[2]) if len(sys.argv)>1 else None),indent=2))
