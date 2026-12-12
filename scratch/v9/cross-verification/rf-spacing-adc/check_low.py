"""Replay the 10–20 ns external drive control for nominal and max LO wiring."""
from pathlib import Path
import sys,json,tempfile,gzip,shutil,subprocess
from low_drive import build
from replay import digest,read,manifest
here=Path(__file__).resolve().parent

def verify(tag,base,source=None):
    dest=here/'low'/tag
    if tag=='routed-max':
        assert digest(base/'contact.spice')==(here/'distributed/max.sha256').read_text().strip()
    if source:
        src=source/('low-'+tag)
        dest.mkdir(exist_ok=True,parents=True)
        for name in ('inputs.sha256','results.sha256'):
            subprocess.run(['sha256sum','--quiet','-c',name],cwd=src,check=True)
        for name in ('inputs.sha256','results.sha256','contact.spice','switch-metrics.json'):
            shutil.copyfile(src/name,dest/name)
        (dest/'mixer-switches.dat.gz').write_bytes(gzip.compress((src/'mixer-switches.dat').read_bytes(),mtime=0))
    hashes={p:h for h,p in map(str.split,(dest/'inputs.sha256').read_text().splitlines())}
    assert hashes['../'+tag+'/contact.spice']==digest(base/'contact.spice')
    assert hashes['contact.spice']==digest(dest/'contact.spice')
    assert hashes['../low_drive.py']==digest(here/'low_drive.py')
    assert build((base/'contact.spice').read_text())==(dest/'contact.spice').read_text()
    models=manifest(dest/'inputs.sha256')
    for name in ('rxmix_i_det.spice','rxmix_q_det.spice','rx-baseband-coupled.spice'):
        assert models[name]==digest(here/name)
    outputs=manifest(dest/'results.sha256')
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)
        for name in ('contact.spice','switch-metrics.json'):
            shutil.copyfile(dest/name,path/name)
        (path/'mixer-switches.dat').write_bytes(gzip.decompress((dest/'mixer-switches.dat.gz').read_bytes()))
        for name in ('mixer-switches.dat','switch-metrics.json'):
            assert outputs[name]==digest(path/name)
        report=json.loads(subprocess.check_output([sys.executable,here/'verify_drive.py',path,path/'switch-metrics.json','--early']))
    out=dest/'drive.json'
    if source:out.write_text(json.dumps(report,indent=2)+'\n')
    assert report==read(out)
    rows=[r['last_24'] for r in report['switches'].values()]
    print(tag,min(r['lowest_cycle_peak_V'] for r in rows),[r['off_limit_missed_cycles'] for r in rows])

if __name__=='__main__':
    assert __debug__ and (len(sys.argv)==1 or (len(sys.argv)==3 and sys.argv[1]=='--capture'))
    for tag,base in [('clean-contact-run','contact'),('routed-max','distributed/max')]:
        verify(tag,here/base,Path(sys.argv[2]) if len(sys.argv)>1 else None)
    models=[]
    for tag in ('clean-contact-run','routed-max'):
        hashes=manifest(here/'low'/tag/'inputs.sha256')
        del hashes['contact.spice']
        models.append(hashes)
    assert models[0]==models[1]
