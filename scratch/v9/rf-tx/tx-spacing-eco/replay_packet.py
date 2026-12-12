"""Rebuild the packet carrier inputs and repeat all six command and boundary evaluations."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import subprocess
import sys
import tempfile
import gzip
from pathlib import Path
import packet_tx
from replay import here, tools, verify, read, digest

def run(extra=None):
    subprocess.run(['sha256sum','--quiet','-c','candidate-filters/results.sha256'],cwd=here,check=True)
    for src in (tools/'power-boundary.py',tools/'baseline-replay.json',tools.parents[1]/'v8/rf-chain/tx_metrics.py'):
        assert digest(src)==packet_tx.lookup(here/'boundary-inputs.sha256',src.name)
    assert packet_tx.render(here).strip()==(here/'tx.md').read_text().strip()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        sweep=root/'trap-sweep'
        probes=sweep/'probes'
        signed=sweep/'signed-settled'
        probes.mkdir(parents=True)
        signed.mkdir()
        (root/'carrier').symlink_to(here/'carrier')
        (root/'candidate-filters').symlink_to(here/'candidate-filters')
        (sweep/'routed-command').symlink_to(here/'routed-command')
        for src in (here/'trap-sweep').glob('tx-*.*'):
            (sweep/src.name).symlink_to(src)
        for sub in (probes,signed):
            for src in (here/'trap-sweep'/sub.name).glob('*.dat.gz'):
                (sub/src.stem).write_bytes(gzip.decompress(src.read_bytes()))
        for f in probes.glob('*.dat'):
            verify(root,f.stem)
        run=[sys.executable,tools/'packet_inputs.py',probes,signed,sweep/'packet']
        subprocess.run(run,check=True)
        manifest=read(sweep/'packet/waveforms.json')
        assert len(manifest)==14 and manifest==read(here/'waveforms.json')
        for name,record in manifest.items():
            assert record['output_sha256']==packet_tx.lookup(here/'packet-inputs.sha256',name)
        for axis in ('i','q'):
            dac=tools.parents[1]/f'v8/rf-chain/dac/released-dac-{axis}.json'
            assert digest(dac)==packet_tx.lookup(here/'packet-inputs.sha256',dac.name)
        result=subprocess.check_output([sys.executable,tools/'power-boundary.py',root])
        assert result==(here/'power-boundary.jsonl').read_bytes()
        if extra is not None:
            extra(sweep/"packet")
    print('All six fixed commands and six power targets reproduced')
if __name__=='__main__':
    run()
