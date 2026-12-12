"""Check the wire-resistance intervention and replay the two loaded receiver runs."""
import gzip,hashlib,json,subprocess,sys
from pathlib import Path
from replay_balance import here,manifest,digest,read,replay_one,capture,controls

if not __debug__:
    raise RuntimeError('Assertions required')
dist=here/'distributed'

def check_inputs(folder,c):
    original=dist/c
    data=manifest(folder/'inputs.sha256')
    ref=manifest(original/'inputs.sha256')
    assert {k for k in ref if data.get(k)!=ref[k]}=={'contact.spice','run-routed.sh'}
    assert set(data)-set(ref)=={'ngspice','width_targets.py','width-targets.json','match_paths.py','run-matched.sh'}
    for name in ('width_targets.py','width-targets.json','match_paths.py','run-matched.sh'):
        assert data[name]==digest(dist/name)
    assert data['ngspice']==manifest(here/'low/routed-max/inputs.sha256')['ngspice']
    lines={p:h for h,p in map(str.split,(folder/'inputs.sha256').read_text().splitlines())}
    assert lines[f'../routed-{c}/contact.spice']==digest(original/'contact.spice')
    assert lines['contact.spice']==digest(folder/'contact.spice')==(dist/f'matched-{c}.sha256').read_text().strip()
    assert digest(folder/'adc-capture-vectors.txt')==data['adc-capture-vectors.txt']

def verify(source=None):
    controls()
    subprocess.run([sys.executable,dist/'check_match.py'],check=True)
    results={}
    for c in ('min','max'):
        folder=dist/('matched-'+c)
        if source:
            check_inputs(source/folder.name,c)
            capture(folder,source/folder.name)
        check_inputs(folder,c)
        files=manifest(folder/'results.sha256')
        assert set(files)=={'frames.json','diagnostic.dat','mixer-switches.dat','capture-verify.log',
                            'switch-metrics.json','drive-replay.json','capture-replay.json'}
        for name,h in files.items():
            if name.endswith('.dat'):
                assert hashlib.sha256(gzip.decompress((folder/(name+'.gz')).read_bytes())).hexdigest()==h
            else:
                assert digest(folder/name)==h
        results[c]=replay_one(folder)
    summary=dist/'matched.json'
    if source:
        summary.write_text(json.dumps(results,indent=2)+'\n')
    assert results==read(summary)
    return results

if __name__=='__main__':
    assert len(sys.argv)==1 or (len(sys.argv)==3 and sys.argv[1]=='--capture')
    print(json.dumps(verify(Path(sys.argv[2]) if len(sys.argv)>1 else None),indent=2))
