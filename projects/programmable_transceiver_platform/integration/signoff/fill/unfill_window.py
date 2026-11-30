# Negative control of the post-fill density gate: a copy of a filled chip with every dummy-fill instance and shape
# (cells *_FILL written by the PDK fill_all.rb) removed in one window, so the density deck must report DCF/density errors.
#   kl.sh fill/unfill_window.py -rd inp=<filled gds, rel. to run> -rd out=<gds> [-rd size=500]   (window side, um)
# The window is centred on the median COMP_FILL instance (always a filled spot). Prints the window and removed count.
import pya, statistics
ly = pya.Layout(); ly.read(inp)
top = ly.top_cell(); s = float(globals().get('size', '500'))
fills = [c for c in ly.each_cell() if c.name.endswith('_FILL')]
if not fills: raise SystemExit('no *_FILL cells: not a filled layout')
def placements(c):   # top-level transformations of a fill cell (fill_all.rb places each once in the top)
    return [i.dcplx_trans for i in top.each_inst() if i.cell_index == c.cell_index()]
comp = [c for c in fills if c.name == 'COMP_FILL'][0]
t0 = placements(comp)[0]
pts = [t0 * i.dbbox().center() for i in comp.each_inst()] or [t0 * sh.dbbox().center() for sh in comp.each_shape(ly.layer(22, 4))]
cx = statistics.median(p.x for p in pts); cy = statistics.median(p.y for p in pts)
win = pya.DBox(cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2)
n = 0
for c in fills:
    for t in placements(c):
        w = t.inverted() * win
        for i in [i for i in c.each_inst() if i.dbbox().overlaps(w)]: i.delete(); n += 1
        for li in ly.layer_indexes():
            sh = [x for x in c.shapes(li).each() if x.dbbox().overlaps(w)]
            for x in sh: c.shapes(li).erase(x); n += 1
ly.write(out)
print(f'unfill window {win} removed {n} fill instances/shapes -> {out}')
