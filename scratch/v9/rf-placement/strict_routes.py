"""Compare unrounded protected-net measurements of a run to the signed v8 DEF."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

integration = Path(__file__).resolve().parents[3] / 'projects/programmable_transceiver_platform/integration'
sys.path.insert(0, str(integration / 'release'))
import route_regress as gate

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('chip', choices=['wired', 'rf'])
parser.add_argument('v8_bundle', type=Path)
parser.add_argument('candidate_run', type=Path)
args = parser.parse_args()
base_dir, signed_hash = gate.source_run(args.v8_bundle)
limits = 'route_rc_ratchet_v2.txt'
expected = {line.split()[2] for raw in (integration / 'chips' / args.chip / limits).read_text().splitlines()
            if (line := raw.partition('#')[0].strip())}


def measure(run):
    with tempfile.TemporaryDirectory() as scratch:
        output = Path(scratch) / 'report.json'
        proc = subprocess.run([sys.executable, str(gate.GATE), str(run), args.chip, '--limits', limits,
                               '--full-precision', '--json', str(output)], capture_output=True,
                              text=True, env=dict(os.environ, PYTHONHASHSEED='0', OPENBLAS_NUM_THREADS='1'))
        if not output.exists():
            raise RuntimeError(proc.stderr or proc.stdout)
        rows = json.loads(output.read_text())
        nets = {row['net']: row for row in rows}
        if len(rows) != len(nets):
            raise ValueError('duplicate protected net')
        return nets


def def_hash(run):
    return hashlib.sha256((run / 'route/routed.def').read_bytes()).hexdigest()


baseline = Path(base_dir)
if def_hash(baseline) != signed_hash:
    raise ValueError('baseline routed DEF differs from v8 source.txt')
base, cur = measure(baseline), measure(args.candidate_run)
alarms, _, missing, increases = gate.compare(cur, base, {}, expected)
unreached = {n: r['unreached_pins'] for n, r in cur.items() if r.get('unreached_pins')}
failures = alarms + increases + missing
rows = {n: {m: [base.get(n, {}).get(m), cur.get(n, {}).get(m)] for m in gate.METRICS}
        for n in sorted(expected | cur.keys() | base.keys())}
print(json.dumps(dict(v8_def_sha256=signed_hash, candidate_def_sha256=def_hash(args.candidate_run),
                      metrics_v8_candidate=rows, failures=failures, unreached_pins=unreached,
                      passed=not (failures or unreached)), indent=2))
sys.exit(bool(failures or unreached))
