#!/usr/bin/env python3
"""Abstract-stage data-tree guard (v3 lesson: the s2 builds read v1-era block GDS from a stale shared checkout).
  data_tree_check.py <run dir>     exit 1 if any block GDS the build read differs from origin/main
  data_tree_check.py --selftest    negative control: a one-byte-changed copy of a tracked GDS must FAIL, the original PASS
For every run/masters.json 'gds' (PDK /foss files skipped) the file in the data tree (ASM_DATA if set, else this tree) must
have the same git blob sha as <ref>:<path> in this tree (ref: DATA_REF, default origin/main; fetch first). A <path>.gz tracked at
<ref> (large GDS, unpack_gds.sh) is compared by the sha256 of its content. A file not tracked at <ref> fails too. Prints one line per mismatch."""
import gzip, hashlib, json, os, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(H, '..', '..', '..', '..'))
DATA = os.environ.get('ASM_DATA') or ROOT; REF = os.environ.get('DATA_REF', 'origin/main')
git = lambda *a: subprocess.run(['git', '-C', ROOT, *a], capture_output=True, text=True)
if sys.argv[1] == '--selftest':
    import shutil, tempfile
    g = 'projects/programmable_transceiver_platform/analog/island_support/generated/views/layout/iso_clamp.gds'
    t = tempfile.mkdtemp(); os.makedirs(os.path.join(t, 'run')); json.dump({'iso_clamp': {'gds': '/repo/' + g}}, open(os.path.join(t, 'run', 'masters.json'), 'w'))
    os.makedirs(os.path.dirname(os.path.join(t, 'data', g))); shutil.copy(os.path.join(ROOT, g), os.path.join(t, 'data', g))
    run = lambda: subprocess.run([sys.executable, __file__, os.path.join(t, 'run')], env=dict(os.environ, ASM_DATA=os.path.join(t, 'data')), capture_output=True, text=True).returncode
    pos = run(); open(os.path.join(t, 'data', g), 'ab').write(b'\0'); neg = run(); shutil.rmtree(t)
    print(f'DATA TREE SELFTEST {"PASS" if (pos, neg) == (0, 1) else "FAIL"}: original rc {pos} (want 0), changed byte rc {neg} (want 1)')
    sys.exit(0 if (pos, neg) == (0, 1) else 1)
bad, n, gz = [], 0, {}
for m, d in sorted(json.load(open(os.path.join(sys.argv[1], 'masters.json'))).items()):
    g = (d.get('gds') or '').replace('/repo/', '')
    if not g or g.startswith('/foss'): continue
    n += 1; f = os.path.join(DATA, g)
    want = git('rev-parse', '--verify', '-q', f'{REF}:{g}').stdout.strip()
    have = git('hash-object', f).stdout.strip() if os.path.exists(f) else ''
    if not want and git('rev-parse', '--verify', '-q', f'{REF}:{g}.gz').stdout.strip():     # large GDS: tracked as .gds.gz (unpack_gds.sh)
        if g not in gz: gz[g] = hashlib.sha256(gzip.decompress(subprocess.run(['git', '-C', ROOT, 'show', f'{REF}:{g}.gz'], capture_output=True).stdout)).hexdigest()
        want = gz[g]; have = hashlib.sha256(open(f, 'rb').read()).hexdigest() if os.path.exists(f) else ''
    if not want: bad.append(f'{m}: {g} not tracked at {REF}')
    elif have != want: bad.append(f'{m}: {g} in {DATA} is {have[:8] or "missing"}, {REF} has {want[:8]}')
for b in bad: print('DATA TREE FAIL', b)
print(f'DATA TREE {"FAIL" if bad else "PASS"}: {n} block GDS checked against {REF} (data tree {DATA}), {len(bad)} mismatched')
sys.exit(1 if bad else 0)
