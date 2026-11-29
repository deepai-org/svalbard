#!/usr/bin/env python3
"""Timing-family block on its published bench (run_timing.simulate + TB[block], unchanged, nominal tt 27 C) for the C-only and
an R+C netlist.   python3 timing_rc.py <block> <rc.spice> [kwargs-json]  -> x/<block>/bench.json"""
import sys, json, shutil
from pathlib import Path
T = Path('/home/ubuntu/svalbard/projects/programmable_transceiver_platform/analog/timing'); sys.path.insert(0, str(T))
import run_timing as rt
tf = rt.tf
_ng0 = tf.ngspice
tf.ngspice = lambda work, name, deck, timeout=7200: _ng0(work, name, deck, timeout=max(timeout, 43200))   # R+C transients are long
rt.tf.ngspice = tf.ngspice
blk, rc = sys.argv[1], Path(sys.argv[2]).resolve()
kw = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
X = Path(__file__).resolve().parent / 'x' / blk
_stage = tf.stage_sources
out = {}
for view in (sys.argv[4].split(',') if len(sys.argv) > 4 else ('conly', 'rc')):
    tf.SCRATCH = X / f'sim_{view}'
    def stage(work, block, _v=view):
        _stage(work, block)
        if _v == 'rc':
            shutil.copy(rc, Path(work) / f'{block}.ext.spice')
    tf.stage_sources = stage
    out[view] = rt.simulate(blk, f'{view}', rt.TB[blk], kw, extracted=True)
    print(view, json.dumps(out[view], default=str)[:1500], flush=True)
json.dump(out, open(X / 'bench.json', 'w'), indent=1, default=str)
