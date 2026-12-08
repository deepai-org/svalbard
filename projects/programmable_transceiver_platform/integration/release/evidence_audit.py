#!/usr/bin/env python3
"""MOD-05 audit: for every block GDS a run ships (<run>/masters.json), list the committed records that name
its exact sha (first 16 hex) and say whether a DRC, an LVS and a function/sim record exist.
usage: evidence_audit.py <run_dir> [<run_dir> ...]   (run from the repo root; reads git-tracked files only)"""
import json, subprocess, sys, re, collections, hashlib, os
files = subprocess.run(['git', 'ls-files', 'projects/programmable_transceiver_platform'], capture_output=True, text=True).stdout.split()
files = [f for f in files if f.endswith(('.json', '.md', '.txt', '.log', '.csv'))]
text = {}
for f in files:
    try: text[f] = open(f, errors='replace').read().lower()
    except OSError: pass
def kind(f, t):
    k = set(); n = f.lower()
    if 'drc' in n or '"drc' in t: k.add('drc')
    if 'lvs' in n or '"lvs' in t: k.add('lvs')
    if any(w in n for w in ('sim', 'bench', 'evidence', 'char', 'report')) or 'ngspice' in t or '"sim"' in t: k.add('sim')
    return k
for run in sys.argv[1:]:
    m = json.load(open(f'{run}/masters.json'))
    print(f'== {run}')
    short = []
    for blk, v in sorted(m.items()):
        sha = str(v.get('sha', '')).replace('sha256:', '').lower()[:16]
        g = v.get('gds', '') if str(v.get('gds', '')).startswith('/') else run.split('/scratch/')[0] + '/' + v.get('gds', '')
        if not sha and os.path.isfile(g):   # staged/provider masters carry no sha: hash the bytes the run read
            sha = hashlib.sha256(open(g, 'rb').read()).hexdigest()[:16]
        if not sha: print(f'{blk:28s} NO-SHA'); short.append(blk); continue
        hits = [f for f, t in text.items() if sha in t]
        ks = set().union(*[kind(f, text[f]) for f in hits]) if hits else set()
        miss = [x for x in ('drc', 'lvs', 'sim') if x not in ks]
        if miss: short.append(blk)
        print(f'{blk:28s} {sha[:8]} records {len(hits):3d} missing {",".join(miss) or "-"}')
    print(f'shortlist ({len(short)}): {" ".join(short)}')
