#!/usr/bin/env python3
"""Qualification of the Magic extresist recipe (rcx.py 'diag') on the suite in qual.gds: terminal-to-terminal R vs hand formulas.
  python3 run_qual.py  -> qual.json.  Magic 8.3.678 (analog image bd7a702b). Two port names on one net make extresist write each
  resistor twice (res.ext lists the net once per port): identical duplicates are counted and removed before the solve."""
import json, subprocess, shutil, re, collections
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent
IMG = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
RC = '/foss/pdks/gf180mcuD/libs.tech/magic/gf180mcuD.magicrc'
RSH = dict(M1=0.090, M2=0.090, M3=0.090, M4=0.090, M5=0.040)     # Magic tech values (ohm/sq); shuttle check separately
RCUT = 4.5
cases = json.load(open(H / 'cases.json'))
extra = [dict(cell='w_M2_2p0_r90', kind='wire', metal='M2', L=100.0, W=2.0), dict(cell='w_M3_0p5_h2', kind='wire', metal='M3', L=100.0, W=0.5)]
def extract(cell):
    w = H / 'runs' / cell
    if w.exists(): shutil.rmtree(w)
    w.mkdir(parents=True); shutil.copy(H / 'qual.gds', w)
    (w / 't.tcl').write_text((H / 'one.tcl').read_text().replace('CELL', cell))
    subprocess.run(['docker', 'run', '--rm', '--network', 'none', '-v', f'{w}:/w', '-w', '/w', '--entrypoint', '/bin/sh', IMG, '-c',
                    f'export PATH=/foss/tools/bin:$PATH; magic -dnull -noconsole -rcfile {RC} t.tcl > log 2>&1'], check=True)
    return (w / f'{cell}.rc.spice').read_text()
def solve(txt, a, b):
    # a net with k port names is written k times (one copy per port root, internal nodes <port>.nK): keep the copy rooted at a
    hdr = next(l for l in txt.splitlines() if l.startswith('.subckt')).split()[2:]
    full = lambda x: next((h for h in hdr if h == x or h.endswith('.' + x)), x)
    a, b = full(a), full(b)
    R, allr = [], 0
    for l in txt.splitlines():
        if l.startswith('R'):
            t = l.split(); allr += 1
            if all(n in hdr or n.startswith(a + '.') for n in t[1:3]): R.append((t[1], t[2], float(t[3])))
    if not any(n.startswith(a + '.') for r in R for n in r[:2]):      # single resistor nets: identical copies, keep one
        R = R[:1] if len({(tuple(sorted(r[:2])), r[2]) for r in R}) == 1 else R
    dup = allr - len(R)
    nodes = sorted({x for r in R for x in r[:2]}); ix = {n: i for i, n in enumerate(nodes)}; N = len(nodes)
    G = np.zeros((N, N))
    for p, q, v in R:
        i, j = ix[p], ix[q]; g = 1 / v; G[i, i] += g; G[j, j] += g; G[i, j] -= g; G[j, i] -= g
    keep = [i for i in range(N) if i != ix[b]]; I = np.zeros(N); I[ix[a]] = 1
    V = np.linalg.solve(G[np.ix_(keep, keep)], I[keep])
    return float(V[keep.index(ix[a])]), len(R), dup
out = []
for c in cases + extra:
    txt = extract(c['cell'])
    if c['kind'] == 'wire':
        hand = RSH[c['metal']] * (c['L'] - 0.2) / c['W']; pairs = [('A', 'B')]
    elif c['kind'] == 'via':
        sz = c['lead_lo'][2]; lead = RSH[c['lead_lo'][0]] * 9.9 / sz + RSH[c['lead_hi'][0]] * 9.9 / sz
        hand = lead + len(c['stack']) * RCUT / c['n']; pairs = [('A', 'B')]
    else:
        hand = None; pairs = [('A', 'T1'), ('A', 'T2'), ('A', 'T3')]
    rs = []
    for a, b in pairs:
        try:
            r, n, dup = solve(txt, a, b); rs.append(dict(pair=f'{a}-{b}', r_ohm=round(r, 3), resistors=n, duplicates_removed=dup))
        except Exception as e:
            rs.append(dict(pair=f'{a}-{b}', error=repr(e)[:200]))
    if c['kind'] == 'branch':     # hand: trunk 2 um wide to x, tap 1 um x 19.9 um (label 0.1 from the end); half-overlap ignored
        for r, x in zip(rs, (25, 50, 75)):
            r['hand_ohm'] = round(RSH['M2'] * ((x - 0.1) / 2.0 + 19.9 / 1.0), 3)
    rec = dict(c, results=rs, hand_ohm=round(hand, 3) if hand else None)
    if hand and 'r_ohm' in rs[0]: rec['ratio'] = round(rs[0]['r_ohm'] / hand, 3)
    out.append(rec); print(c['cell'], rs, rec.get('hand_ohm'), rec.get('ratio'), flush=True)
json.dump(out, open(H / 'qual.json', 'w'), indent=1)
