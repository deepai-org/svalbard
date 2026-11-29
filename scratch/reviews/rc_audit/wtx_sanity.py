#!/usr/bin/env python3
"""pt_wiredtx8 s16 sanity deck (scratch/wired_tx/s16/chain16.py sanity(), unchanged) on a given top netlist.
  python3 wtx_sanity.py <tag> <netlist>  -> x/wiredtx8/s16/results/<tag>.json"""
import sys
from pathlib import Path
S = Path('/home/ubuntu/svalbard/scratch/wired_tx/s16'); sys.path.insert(0, str(S))
import chain16 as c
X = Path(__file__).resolve().parent / 'x' / 'wiredtx8' / 's16'; X.mkdir(parents=True, exist_ok=True)
c.H = X; c.C13.RUNS = X / 'runs'; c.chain14.RES = X / 'results'; c.NET = Path(sys.argv[2]).resolve()
if len(sys.argv) > 3: c.C13.PADFILE['C'] = Path(sys.argv[3]).resolve()   # pad model override (adapter)
_ng = c.tools.ngspice_host
def ng(work, deck, timeout=40000):
    r = _ng(work, deck, timeout); (X / f'{sys.argv[1]}.ngspice.log').write_text(r[1][-20000:]); return r
c.tools.ngspice_host = ng
print(c.sanity(sys.argv[1]), flush=True)
