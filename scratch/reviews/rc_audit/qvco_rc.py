#!/usr/bin/env python3
"""QVCO RF cell on run_qvco_r5_ext.extremes (unchanged deck), TT corner, band codes 0 / 15: the published RC netlist
(rft9f: extresist tolerance 10, supplies ignored) vs this audit's (diag recipe, supplies resisted). SIM/RES redirected.
  python3 qvco_rc.py  -> x/qvco_rf/design.json"""
import sys, shutil
from pathlib import Path
L = Path('/home/ubuntu/svalbard/projects/programmable_transceiver_platform/analog/timing/lcvco'); sys.path.insert(0, str(L))
import run_qvco_r5_ext as q
import timing_flow as _tf
_h = _tf.header
_tf.header = lambda *a, **k: _h(*a, **k).replace('.options klu\n', '')   # KLU: OP does not converge on the supply-resisted QVCO deck (audit 2026-11-29)
X = Path(__file__).resolve().parent / 'x' / 'qvco_rf'
q.SIM = X / 'sim'; q.RES = X / 'design.json'; q.PAR = 1
pub = X / 'pub'; pub.mkdir(exist_ok=True)
shutil.copy('/home/ubuntu/svalbard/scratch/lo/r4_qvco2/rft9f/pt_lc_qvco_rf.rc.spice', pub / 'pt_lc_qvco_rf.rc.spice')
# pub done: see design.json ext_pub_RC
q.extremes(str(X), 'RC', ['TT'], 'sup')
