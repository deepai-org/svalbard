"""Replay settled v8 decks while probing mixer, summer, driver input and load."""
import argparse
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('output', type=Path)
args = p.parse_args()
out = args.output.resolve()
out.mkdir(exist_ok=True, parents=True)
v8 = Path(__file__).resolve().parents[2] / 'v8/rf-chain/tx-settling'
lo = out/'lo_pwl.inc'
with gzip.open(v8/'lo_pwl.inc.gz','rb') as source:
    lo.write_bytes(source.read())
for level in ['0','0.03','0.4','0.7','1.2','1.8']:
    source = v8/f'tx-{level}.sp'
    template = source.read_text()
    template = template.replace('/tmp/v8b-rf8/released-tx/settled/lo_pwl.inc',str(lo))
    deck = out/f'{level}.sp'
    raw = out/f'{level}.dat'
    deck.write_text(template[:template.index('wrdata ')] +
                    f'set wr_singlescale\nwrdata {raw} v(ip_TXI_P,in_TXI_N) v(sp,sn) v(sp_TXS_P,sn_TXS_N) out\nquit\n.endc\n.end\n')
    with (out/f'{level}.log').open('w') as log:
        subprocess.run(['ngspice','-b',deck],stdout=log,stderr=subprocess.STDOUT,check=True)
    if not raw.exists() or float(raw.read_text().splitlines()[-1].split()[0]) < 15.99e-9:
        raise RuntimeError(f'Incomplete {level} V transient')
    print(json.dumps(dict(level=level,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                          waveform_sha256=hashlib.sha256(raw.read_bytes()).hexdigest())),flush=True)
