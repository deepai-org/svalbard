# Negative-control layout of the CUP gate (cup_audit.py): three openings. KLayout python:
#   klayout -b -r cup_negctl.py -rd ref=<gf180mcu_fd_io.gds> -rd out=<gds>
# Bondpad_5LM at R90 (must be clean), PADA = Bondpad_5LM + COMP under the opening (must report COMP),
# PADC = custom 50 um opening with Metal5 and a Metal1 strip under it (must report Metal1 only); PADD, PADE below.
import pya
rl = pya.Layout(); rl.read(ref)
ly = pya.Layout(); ly.dbu = 0.001; top = ly.create_cell('NEGCTL')
bp = ly.create_cell('Bondpad_5LM'); bp.copy_tree(rl.cell('Bondpad_5LM'))
top.insert(pya.DCellInstArray(bp.cell_index(), pya.DCplxTrans(1, 90, False, 0, 0)))
a = ly.create_cell('PADA'); a.insert(pya.DCellInstArray(bp.cell_index(), pya.DCplxTrans(1, 0, False, 0, 0)))
a.shapes(ly.layer(22, 0)).insert(pya.DBox(20, 20, 30, 25)); top.insert(pya.DCellInstArray(a.cell_index(), pya.DCplxTrans(200, 0)))
c = ly.create_cell('PADC'); c.shapes(ly.layer(37, 0)).insert(pya.DBox(0, 0, 50, 50)); c.shapes(ly.layer(81, 0)).insert(pya.DBox(-2, -2, 52, 52))
c.shapes(ly.layer(34, 0)).insert(pya.DBox(40, 10, 60, 20)); top.insert(pya.DCellInstArray(c.cell_index(), pya.DCplxTrans(400, 0)))
# PADD: custom 40 um opening on a proper stack (solid Metal2-5 plates, Via2-4 arrays on the reference cut and pitch): clean
# PADE: custom 40 um opening, Metal5 plate over fine Metal2 wiring (0.5 um lines): must report Metal2 only
w = 260; pitch = 260 + 1000    # Bondpad_5LM cut 0.26 um, plain grid at 1 um gap (sparser than the reference)
d = ly.create_cell('PADD'); d.shapes(ly.layer(37, 0)).insert(pya.DBox(0, 0, 40, 40))
for l in (36, 42, 46, 81): d.shapes(ly.layer(l, 0)).insert(pya.DBox(-3, -3, 43, 43))
n = 44000 // pitch
for l in (38, 40, 41):
    s = d.shapes(ly.layer(l, 0))
    for i in range(n):
        for j in range(n): s.insert(pya.Box(-2000 + i * pitch, -2000 + j * pitch, -2000 + i * pitch + w, -2000 + j * pitch + w))
top.insert(pya.DCellInstArray(d.cell_index(), pya.DCplxTrans(600, 0)))
e = ly.create_cell('PADE'); e.shapes(ly.layer(37, 0)).insert(pya.DBox(0, 0, 40, 40)); e.shapes(ly.layer(81, 0)).insert(pya.DBox(-3, -3, 43, 43))
for i in range(20): e.shapes(ly.layer(36, 0)).insert(pya.DBox(1 + 2 * i, -5, 1.5 + 2 * i, 45))
top.insert(pya.DCellInstArray(e.cell_index(), pya.DCplxTrans(800, 0)))
ly.write(out)
