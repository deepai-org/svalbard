#!/usr/bin/env python3
"""Publish-time LVPWELL step for blocks whose generator cannot be rerun (INT-37, 2026-11-29).

Same rule as the pads' publish step (integration/assembly/pad_cup.py diode_lvpwell, PAD-17): every n+ diode
(COMP & NPLUS & DIODE_MK 115/5, outside NWELL / DNWELL) that is not in LVPWELL gets the PDK device's LVPWELL: the
diffusion plus its p+ taps within TAP_REACH, enclosed by LVPW_ENC, never over NWELL, joined into one well per diode
group, drawn in the cell that holds the diode (bottom-up over the hierarchy, so each subcell is clean on its own).

  diode_lvpwell_fix.py <in.gds> <out.gds> [top]  prints the number of diodes covered per cell
Runs KLayout from the analog image (docker).  Check the result with diode_lvpwell_check.py, the KLayout DRC decks and
read-back LVS before publishing."""
import os, subprocess, sys, tempfile
from pathlib import Path

IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
INNER = r'''
import klayout.db as db, sys
LVPW_ENC, TAP_REACH = 0.88, 3.0
ly = db.Layout(); ly.read('/w/in.gds')
TOP = open('/w/top').read().strip()
top = ly.cell(TOP) if TOP else ly.top_cell()
um = lambda v: int(round(v / ly.dbu))
def reg(c, l, d):
    li = ly.find_layer(l, d)
    if li is None: return db.Region()
    it = c.begin_shapes_rec(li)
    for g in ('*CDNS*', 'gf180mcu_fd_io__*'): it.unselect_cells(g)      # never over foundry IO cells' diodes
    return db.Region(it)
keep = set(top.called_cells()) | {top.cell_index()}
lvp = ly.layer(204, 0)
for ci in ly.each_cell_bottom_up():
    if ci not in keep: continue
    c = ly.cell(ci)
    if 'CDNS' in c.name or c.name.startswith('gf180mcu_fd_io__'): continue      # foundry IO cells stay byte-equal to the PDK (kl_abstract template check)
    comp, npl, pp, mk = reg(c, 22, 0), reg(c, 32, 0), reg(c, 31, 0), reg(c, 115, 5)
    nw, dnw, lw = reg(c, 21, 0), reg(c, 12, 0), reg(c, 204, 0)
    bare = (((comp & npl & mk) - nw - dnw) - lw).merged()
    if bare.is_empty(): continue
    taps = ((comp & pp) - nw - dnw).merged()
    near = taps.interacting(bare.sized(um(TAP_REACH)))
    well = (bare + near).merged().sized(um(LVPW_ENC)).merged()
    well = (well - nw).merged().interacting(bare)
    c.shapes(lvp).insert(well)
    print('LVPWELL', c.name, bare.count())
ly.write('/w/out.gds')
'''


def run(src, dst, top=''):
    with tempfile.TemporaryDirectory() as td:
        os.chmod(td, 0o777)
        Path(td, 'fix.py').write_text(INNER)
        Path(td, 'in.gds').write_bytes(Path(src).read_bytes()); Path(td, 'top').write_text(top)
        r = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--user', f'{os.getuid()}:{os.getgid()}', '-v', f'{td}:/w',
                            '--entrypoint', '/bin/bash', IMAGE, '-c',
                            'export LD_LIBRARY_PATH=/foss/tools/klayout PYTHONPATH=/foss/tools/klayout/pymod; python3 /w/fix.py'],
                           capture_output=True, text=True, timeout=3600)
        if r.returncode or not Path(td, 'out.gds').exists():
            raise RuntimeError(r.stdout + r.stderr)
        Path(dst).write_bytes(Path(td, 'out.gds').read_bytes())
        return r.stdout


if __name__ == '__main__':
    print(run(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else ''), end='')
