"""Repeat matched-power TX substitutions from the archived routed inputs."""
import gzip
import os
import sys
import tempfile
from pathlib import Path
import subprocess
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
from replay import here,tools,digest,read

def replay():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for name in ['tx-route-loads.json','boundary-inputs.sha256','power-boundary.jsonl','candidate-filters']:
            (root/name).symlink_to(here/name)
        (root/'trap-sweep').mkdir()
        (root/'trap-sweep/routed-command').symlink_to(here/'routed-command')
        (root/'top_max.spef').write_bytes(gzip.decompress((here/'top_max.spef.gz').read_bytes()))
        hashes={name:h for h,name in map(str.split,(here/'stages/inputs.sha256').read_text().splitlines())}
        for name in ['boundary-inputs.sha256','power-boundary.jsonl','tx-route-loads.json','candidate-filters/results.sha256','trap-sweep/routed-command/results.sha256']:
            assert digest(root/name)==hashes[name]
        for code in range(4):
            result=subprocess.check_output([sys.executable,tools/'stage_boundary.py',str(code),'--rcx',root])
            path=here/'stages'/f'code-{code}.json'
            assert result==path.read_bytes()
            data=read(path)
            assert len(data)==7
            for stage,row in data.items():
                if row.get('unbracketed'):
                    assert code==3 and stage=='linear_mixer_driver_transfer' and row['upper_command_dBm'] < -10
                else:
                    assert abs(row['pout_dBm']+10)<1e-5
            print('code',code,'matched',flush=True)
if __name__=='__main__':
    replay()
