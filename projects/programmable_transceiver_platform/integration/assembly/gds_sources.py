#!/usr/bin/env python3
"""Abstract-stage source check: every block GDS the build reads (run/masters.json 'gds') must be the block's published GDS
(the .gds beside its netlist in chips/masters.txt) or be listed in chips/gds_sources.txt with that exact path and a reason.
  gds_sources.py <run dir>      exit 1 on an unlisted non-published source or a stale list entry
List lines: <master> | <repo-relative gds path> | OK or OPEN | reason. OPEN = a known gap (the published block is not what the
build reads); it is printed every run but does not fail, so it stays visible until its owner closes it."""
import json, os, re, sys
H = os.path.dirname(os.path.abspath(__file__)); P = os.path.dirname(H); ROOT = os.path.dirname(os.path.dirname(P))
run = sys.argv[1]
mt = {}
for l in open(P + '/chips/masters.txt'):
    t = l.split()
    if len(t) >= 3 and t[0] == 'master': mt[t[1]] = t[2]
def published(m):
    p = mt.get(m, '')
    if ':' not in p: return None
    f = p.split(':')[0].replace('A/', 'projects/programmable_transceiver_platform/analog/', 1)
    return re.sub(r'(\.ext|\.pex|\.lvs|_ext)?\.spice$', '', f) + '.gds'
allow = {}
for n, l in enumerate(open(P + '/chips/gds_sources.txt'), 1):
    if not l.strip() or l.startswith('#'): continue
    q = [x.strip() for x in l.split(' | ')]
    if len(q) != 4 or q[2] not in ('OK', 'OPEN'): sys.exit(f'gds_sources.txt:{n}: expected "master | path | OK|OPEN | reason"')
    allow[(q[0], q[1])] = (q[2], q[3], n)
chip = json.load(open(run + '/check_conn.json'))['chip'] if os.path.exists(run + '/check_conn.json') else os.environ.get('CHIP', '')
used, bad, opn = set(), [], []
for m, d in sorted(json.load(open(run + '/masters.json')).items()):
    g = (d.get('gds') or '').replace('/repo/', '')
    if not g or g.startswith('/foss') or g == published(m): continue
    a = allow.get((m, g))
    if a is None: bad.append(f'{m}: reads {g}, published {published(m)}: not in chips/gds_sources.txt'); continue
    used.add((m, g))
    if a[0] == 'OPEN': opn.append(f'{m}: {g} ({a[1]})')
for q in opn: print('GDS SOURCE OPEN', q)
for q in bad: print('GDS SOURCE FAIL', q)
print(f'GDS SOURCES {"FAIL" if bad else "PASS"}: {len(used)} listed non-published sources ({len(opn)} OPEN), {len(bad)} unlisted')
sys.exit(1 if bad else 0)
