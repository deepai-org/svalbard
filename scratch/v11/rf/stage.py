"""Create a fresh RF working directory from the checked v9 route inputs."""
import hashlib, json, shutil, subprocess, sys
from pathlib import Path
if not __debug__:raise RuntimeError('assertions required')
here=Path(__file__).resolve().parent
eco=here.parents[2]/'projects/programmable_transceiver_platform/integration/signoff/eco/rf-ground-link.sha256'
extras=here/'stage-inputs.sha256'
changes={'chip/pt_chip_top.gds','fill/analog_filled.gds','obs/filled.json','obs/unfilled.json'}

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def stage(old,d):
    assert (old/'route/eco.sha256').read_bytes()==eco.read_bytes()
    assert shutil.disk_usage(d.parent).free>30*2**30
    for reference in [eco,extras]:
        subprocess.run(['sha256sum','--quiet','--check',reference],cwd=old,check=True)
    d.mkdir()
    for row in (eco.read_text()+extras.read_text()).splitlines():
        sha,name=row.split('  ')
        if name in changes or name=='chip/cell_owner.json':continue
        target=d/name
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(old/name,target)
        assert digest(target)==sha
    assert json.loads((d/'chip/manifest.json').read_text())['top']=='pt_chip_top'

def propose(d):
    lines=[]
    for line in eco.read_text().splitlines():
        before,name=line.split('  ')
        after=digest(d/name)
        assert (before!=after)==(name in changes),name
        lines.append(f'{after}  {name}')
    for name in ['unfilled','filled']:
        probe=json.loads((d/'obs'/f'{name}.json').read_text())
        stream='chip/pt_chip_top.gds' if name=='unfilled' else 'fill/analog_filled.gds'
        assert probe['sha256']==digest(d/stream) and len(probe['markers'])==6
        assert all(row['gap_dbu2']==row['margin10nm_gap_dbu2']==0 for row in probe['markers'])
    with (d/'route/eco.sha256').open('x') as f:f.write('\n'.join(lines)+'\n')

if __name__=='__main__':
    if sys.argv[1]=='stage':stage(Path(sys.argv[2]),Path(sys.argv[3]))
    elif sys.argv[1]=='propose':propose(Path(sys.argv[2]))
    else:raise ValueError('expected stage or propose')
