#!/usr/bin/env python3
"""pt_refbuf nominal deck (converters/benches.refbuf_deck, unchanged) on the C-only and the R+C netlist.  -> x/refbuf/bench.json"""
import sys, json, shutil
from pathlib import Path
C = Path('/home/ubuntu/svalbard/projects/programmable_transceiver_platform/analog/converters'); sys.path.insert(0, str(C)); sys.path.insert(0, str(C / 'lib'))
import benches as B
X = Path(__file__).resolve().parent / 'x' / 'refbuf'; out = {}
for v, net in (('conly', C / 'generated/refbuf.ext.spice'), ('rc', X / 'pt_refbuf.rc.spice')):
    w = X / f'w_{v}'; w.mkdir(parents=True, exist_ok=True); shutil.copy(net, w / 'ext.spice')
    r = B.run_decks(w, {'nominal': B.refbuf_deck('ext.spice', *B.NOMINAL, top='pt_refbuf')})
    out[v] = r['nominal'][0]; print(v, json.dumps(out[v], default=str)[:600], flush=True)
json.dump(out, open(X / 'bench.json', 'w'), indent=1, default=str)
