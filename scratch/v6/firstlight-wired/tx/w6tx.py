"""v5 WTX-08 wrapper: s16 chain16 bench (rate from measured WORD_CLK40, 097acb3a), extra bond corners l1/l2/l3 = 1/2/3 nH.
usage: python3 w5.py '<chain16 json>'  (keys as chain16 plus ringfile/ringlabel)"""
import sys, json, re
from pathlib import Path
H = Path(__file__).resolve().parent
S16 = H.parents[2] / 'wired_tx' / 's16'
sys.path.insert(0, str(S16))
import chain16, chain14
from chain14 import C13
C13.CH.BOND.update(l1=1e-9, l2=2e-9, l3=3e-9)
# v6: the bench's ngspice-47 run inside the analog image container under docker --memory 16g (host ngspice under prlimit --as 16G hit malloc failure on the
# data pass: address space, not resident memory); PDK copy mounted read-only at its host path
import subprocess
from chain14 import tools
IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
PDKD = '/home/ubuntu/svalbard/scratch/transceiver-pad-pdk'
NGD = '/home/ubuntu/svalbard/scratch/pad-ngspice47'     # the bench's own ngspice-47 (host build), run inside the container
def _dock(work, deck, timeout=7200):
    w = str(Path(work).resolve())
    subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--cpus', '3', '--memory', '16g', '--memory-swap', '16g',
                    '-e', 'OMP_NUM_THREADS=1', '--entrypoint', '/bin/sh', '--mount', f'type=bind,src={w},dst={w}',
                    '--mount', f'type=bind,src={PDKD},dst={PDKD},readonly', '--mount', f'type=bind,src={NGD},dst={NGD},readonly',
                    '-w', w, IMAGE, '-c', f'{NGD}/ngspice-47/src/ngspice -b {deck} > {deck}.log 2>&1'], timeout=timeout)
    return None, (Path(w) / f'{deck}.log').read_text(errors='replace')
import os
if os.environ.get('W6_DOCK') == '1':
    tools.ngspice_host = _dock     # NOTE: inside the container the ss 3.50 V phase deck fails at t=0.2 ps (timestep too small, d.xrg.d1); host run used instead
_d = C13.deck
LEV = {}   # optional pad levers: vcm (TERM_VCM V), vcas (CASCODE source V)
def _deck(work, **kw):
    if not kw.get('full'): kw['tstop'] = kw['tstop'] + 60e-9
    n = _d(work, **kw)
    tb = Path(work) / 'tb.sp'
    if LEV and tb.exists():
        t = tb.read_text()
        if 'vcm' in LEV: t, k = re.subn(r'^VTV TERM_VCM 0 \S+', f"VTV TERM_VCM 0 {LEV['vcm']}", t, flags=re.M); assert k == 1 or not kw.get('full')
        if 'vcas' in LEV: t, k = re.subn(r'^VCAS CAS_SRC 0 \S+', f"VCAS CAS_SRC 0 {LEV['vcas']}", t, flags=re.M); assert k == 1 or not kw.get('full')
        tb.write_text(t)
    return n
C13.deck = _deck
C13.RUNS = H / 'runs'; chain14.RES = H / 'results'
(H / 'runs').mkdir(exist_ok=True); (H / 'results').mkdir(exist_ok=True)
if __name__ == '__main__':
    kw = json.loads(sys.argv[1])
    for k in ('vcm', 'vcas'):
        if k in kw: LEV[k] = kw.pop(k)
    rf = kw.pop('ringfile', None)
    if rf: C13.RINGFILE['layout'] = Path(rf); C13.RINGLABEL['layout'] = kw.pop('ringlabel', Path(rf).name)
    o = chain16.run(**kw)
    if LEV:
        rp = H / 'results' / f"{o['tag']}.json"; d = json.loads(rp.read_text()); d['pad_levers'] = LEV; rp.write_text(json.dumps(d, indent=1))
    print(C13.summ(o), flush=True)
