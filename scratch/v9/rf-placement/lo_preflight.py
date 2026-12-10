"""Measure the complete four-terminal-branch LO drawing against signed v8 before routing."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

p=argparse.ArgumentParser(description=__doc__)
for arg in ('placement','tracks','fanout','signed_bundle','output'):p.add_argument(arg,type=Path)
a=p.parse_args()
assembly=Path(__file__).resolve().parents[3]/'projects/programmable_transceiver_platform/integration'
sys.path.insert(0,str(assembly/'release'))
import route_regress

names={'LO_IP','LO_IN','LO_QP','LO_QN'}
base,sha=route_regress.source_run(a.signed_bundle)
def digest(f):
    with f.open('rb') as src:return hashlib.file_digest(src,'sha256').hexdigest()
if digest(Path(base)/'route/routed.def')!=sha:raise ValueError('baseline DEF does not match signed metadata')
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    trial=d/'trial'
    (trial/'route').mkdir(parents=True)
    for f in ('place.json','nets.json','lef'):(trial/f).symlink_to((a.placement/f).resolve())
    out=trial/'route/routed.def'
    subprocess.run([sys.executable,str(Path(__file__).with_name('apply_lo.py')),str(a.placement/'design.def'),str(a.tracks),str(a.fanout),str(out)],check=True)
    measures=[]
    for i,run in enumerate((base,trial)):
        report=d/f'{i}.json'
        proc=subprocess.run([sys.executable,str(assembly/'assembly/route_rc_gate.py'),str(run),'rf','--limits','route_rc_ratchet_v2.txt','--full-precision','--json',str(report)],capture_output=True,text=True)
        if not report.exists():raise ValueError(proc.stderr or proc.stdout)
        rows={r['net']:r for r in json.loads(report.read_text()) if r['net'] in names}
        if set(rows)!=names:raise ValueError('incomplete LO net measurements')
        measures.append(rows)
    rows={};failures=[]
    for n in sorted(names):
        ref,new=[m[n] for m in measures]
        rows[n]={k:[ref[k],new[k]] for k in ('r_ohm','m1_um','single_cut')}
        rows[n]['unreached_pins']=new['unreached_pins']
        if new['unreached_pins'] or new['m1_um'] or any(new[k]>ref[k] for k in ('r_ohm','m1_um','single_cut')):failures.append(n)
    a.output.write_text(json.dumps(dict(source_def_sha256=sha,drawn_def_sha256=digest(out),nets=rows,failed=failures),indent=2))
raise SystemExit(bool(failures))
