#!/usr/bin/env python3
"""RF RX chain NF point (lna_close.chain_point, unchanged; LNA rext view as published) with the mixer netlist swapped.
  RFRX_LNA_SRC=rext python3 chain_rc.py <tag> <rxmix_i netlist or 'pub'> [point index 0..2]  -> x/chain/<tag>.json"""
import os, sys, json
from pathlib import Path
os.environ.setdefault('RFRX_LNA_SRC', 'rext')
R = Path('/home/ubuntu/svalbard/projects/programmable_transceiver_platform/analog/rf_rx'); sys.path.insert(0, str(R))
import rfrx_flow as flow
X = Path(__file__).resolve().parent / 'x' / 'chain'
tag, mix = sys.argv[1], sys.argv[2]; k = int(sys.argv[3]) if len(sys.argv) > 3 else 0
g = X / f'gen_{tag}'; g.mkdir(parents=True, exist_ok=True)
for f in (R / 'generated').iterdir():
    d = g / f.name
    if not d.exists(): d.symlink_to(f)
if mix != 'pub':
    for q in ('rxmix_i', 'rxmix_q'):          # the I and Q mixer share the same layout family; both get the R+C view of their own GDS if given
        p = Path(mix.replace('rxmix_i', q))
        if p.exists():
            (g / f'{q}.ext.spice').unlink(); (g / f'{q}.ext.spice').symlink_to(p.resolve())
flow.GENERATED = g; flow.SCRATCH = X / f'scr_{tag}'
import lna_close as lc, tb, re
# R+C netlists carry extresist sub-node names (atb_vcm.t3, XX6_tail.t2): the bench's flat-OTA lookup matches on exact names.
# Same logic on base names (the gate tap of the input pair is moved onto nref<k>; no other change).
_B = lambda n: re.sub(r'\.(t|n)\d+$', '', n)
def _owners(text, sub):
    owners, inside = set(), False
    for line in text.splitlines():
        tok = line.split()
        if tok and tok[0].lower() == '.subckt':
            inside = tok[1] == sub
        if inside and len(tok) > 5 and _B(tok[2]) == 'atb_vcm' and 'pfet' in line:
            owners.update(_B(x)[:-5] for x in (tok[1], tok[3]) if _B(x).endswith('_tail'))
    return sorted(owners)
def _line(line, owners):
    tok = line.split()
    tl = [_B(x) for x in (tok[1:2] + tok[3:4]) if _B(x).endswith('_tail') and _B(x)[:-5] in owners] if len(tok) > 5 else []
    if owners and tl and _B(tok[2]) == 'atb_vcm':
        k = owners.index(tl[0][:-5]) + 1; tok[2] = f'nref{k}'
        return ' '.join(tok), k
    return line, 0
tb._flat_ota_owners = _owners; tb._flat_ota_line = _line
lc.OUT = X / f'out_{tag}'
r = lc.chain_point(*lc.CHAIN_POINTS[k])
(X / f'{tag}_{k}.json').write_text(json.dumps(r, indent=1, default=str))
print(json.dumps(r, default=str)[:800])
