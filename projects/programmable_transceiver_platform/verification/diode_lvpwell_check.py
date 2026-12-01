#!/usr/bin/env python3
"""Published-block check (INT-37, 2026-11-28): every n+ diode must sit in LVPWELL.

The KLayout GF180 LVS deck extracts diode_nd2ps_03v3 / _06v0 only with N = COMP & NPLUS & DIODE_MK (outside NWELL /
DNWELL) and P on an LVPWELL contact; a bare n+ diode in the substrate is invisible to read-back LVS (PAD-17, INT-37).

  diode_lvpwell_check.py [--masters] [gds ...]        exit 1 on any FAIL
    --masters   every published block GDS named by integration/chips/masters.txt (the .gds beside each master's
                netlist; masters without one are listed as 'no gds')
    --selftest  must-fail case (bare diode) and must-pass case (diode in LVPWELL) on generated GDS

Per GDS: the top cell is checked FLATTENED (FAIL if any n+ diode lies outside LVPWELL); every subcell is also checked
on its own subtree and reported as WARN when it is bare there but covered in the flattened top (LVPWELL drawn in a
parent cell: correct as assembled, fragile if the subcell is reused).
Foundry IO cells (*CDNS* leaf cells, gf180mcu_fd_io__*) are exempt: their ESD diodes are the foundry's and the cells must match
the PDK template (kl_abstract checks that); 2804bb03 drew LVPWELL into them and broke the abstract stage.
Runs KLayout from the analog image (docker), so the host needs no KLayout."""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PROJ = ROOT / 'projects/programmable_transceiver_platform'
IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'

INNER = r'''
import klayout.db as db, json, sys
L = dict(comp=(22, 0), nplus=(32, 0), mk=(115, 5), nwell=(21, 0), dnwell=(12, 0), lvpwell=(204, 0))
FOUNDRY = ('*CDNS*', 'gf180mcu_fd_io__*')      # foundry IO cells: their ESD diodes are the foundry's (no LVPWELL), and the cells must stay byte-equal to the PDK
def region(ly, cell, key):
    li = ly.find_layer(*L[key])
    if li is None: return db.Region()
    it = cell.begin_shapes_rec(li)
    for g in FOUNDRY: it.unselect_cells(g)
    return db.Region(it)
def bare(ly, cell):
    nd = (region(ly, cell, 'comp') & region(ly, cell, 'nplus') & region(ly, cell, 'mk')) - region(ly, cell, 'nwell') - region(ly, cell, 'dnwell')
    b = (nd - region(ly, cell, 'lvpwell')).merged()
    return nd.merged().count(), b.count(), [str(p.bbox().to_dtype(ly.dbu)) for p in list(b.each())[:3]]
out = []
for f in sys.argv[1:]:
    ly = db.Layout(); ly.read(f)
    for top in ly.top_cells():
        n, nb, ex = bare(ly, top)
        rec = dict(gds=f, top=top.name, diodes=n, bare_flat=nb, examples=ex, warn_cells=[])
        for ci in top.called_cells():
            cell = ly.cell(ci)
            if 'CDNS' in cell.name or cell.name.startswith('gf180mcu_fd_io__'): continue
            c_n, c_b, _ = bare(ly, cell)
            if c_b:
                rec['warn_cells'].append(dict(cell=cell.name, diodes=c_n, bare=c_b))
        out.append(rec)
print('DIODECHK ' + json.dumps(out))
'''


def run(paths):
    paths = [Path(p).resolve() for p in paths]
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / 'chk.py').write_text(INNER)
        mounts = []
        args = []
        for i, p in enumerate(paths):
            mounts += ['-v', f'{p}:/g/{i}.gds:ro']
            args.append(f'/g/{i}.gds')
        cmd = ['docker', 'run', '--rm', '--network', 'none', '--user', f'{os.getuid()}:{os.getgid()}', '-v', f'{td}:/w', *mounts,
               '--entrypoint', '/bin/bash', IMAGE, '-c',
               'export LD_LIBRARY_PATH=/foss/tools/klayout PYTHONPATH=/foss/tools/klayout/pymod; python3 /w/chk.py ' + ' '.join(args)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    line = next((l for l in r.stdout.splitlines() if l.startswith('DIODECHK ')), None)
    if line is None:
        raise RuntimeError('diode check failed to run: ' + (r.stdout + r.stderr)[-1500:])
    recs = json.loads(line[9:])
    for rec in recs:
        rec['gds'] = str(paths[int(Path(rec['gds']).stem)])
    return recs


def masters():
    out, missing = [], []
    for l in (PROJ / 'integration/chips/masters.txt').read_text().splitlines():
        t = l.split()
        if len(t) < 3 or t[0] != 'master' or ':' not in t[2] or t[2] in ('inline', 'demand'):
            continue
        rel = t[2].split(':')[0].replace('A/', 'analog/', 1)
        g = PROJ / re.sub(r'\.(ext|lvs|pex)?\.?spice$', '.gds', rel)
        if g.exists():
            out.append((t[1], g))
        else:
            missing.append((t[1], str(g.relative_to(PROJ))))
    return out, missing


def selftest():
    inner = r'''
import klayout.db as db
for name, lpw in (('bare', False), ('ok', True)):
    ly = db.Layout(); ly.dbu = 0.001; c = ly.create_cell('t')
    for l, d in ((22, 0), (32, 0), (115, 5)):
        c.shapes(ly.layer(l, d)).insert(db.Box(0, 0, 1000, 1000))
    if lpw: c.shapes(ly.layer(204, 0)).insert(db.Box(-500, -500, 1500, 1500))
    ly.write(f'/w/{name}.gds')
'''
    with tempfile.TemporaryDirectory() as td:
        os.chmod(td, 0o777)
        (Path(td) / 'mk.py').write_text(inner)
        subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--user', f'{os.getuid()}:{os.getgid()}', '-v', f'{td}:/w',
                        '--entrypoint', '/bin/bash', IMAGE, '-c',
                        'export LD_LIBRARY_PATH=/foss/tools/klayout PYTHONPATH=/foss/tools/klayout/pymod; python3 /w/mk.py'], check=True)
        r = run([Path(td) / 'bare.gds', Path(td) / 'ok.gds'])
    ok = r[0]['bare_flat'] == 1 and r[1]['bare_flat'] == 0 and r[1]['diodes'] == 1
    print('selftest', 'PASS' if ok else 'FAIL', [(x['diodes'], x['bare_flat']) for x in r])
    return ok


def main(argv):
    if '--selftest' in argv:
        return 0 if selftest() else 1
    named, missing = [], []
    if '--masters' in argv:
        named, missing = masters()
    named += [(Path(p).stem, Path(p)) for p in argv if not p.startswith('--')]
    recs = run([g for _, g in named]) if named else []
    bad = 0
    for rec in recs:      # records carry their own path (run() maps them back); the inner script's order is not the input order
        name = Path(rec['gds']).stem
        state = 'FAIL' if rec['bare_flat'] else ('WARN' if rec['warn_cells'] else 'PASS')
        bad += state == 'FAIL'
        print(f'{state:4} {name:28} {rec["top"]:28} n+ diodes {rec["diodes"]:4} outside LVPWELL {rec["bare_flat"]:4}'
              + (f'  per-cell bare: {[(w["cell"], w["bare"]) for w in rec["warn_cells"]][:4]}' if rec['warn_cells'] else ''))
    for name, g in missing:
        print(f'---- {name:28} no gds ({g})')
    print(f'diode_lvpwell_check: {len(recs)} GDS, {bad} FAIL')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
