# KLayout: remove the fill script's dummies from the protected boxes, then the post-fill assertion (INT-40).
#   kl.sh fill/strip_fill.py -rd inp=fill/<k>_filled.gds -rd boxes=fill/<k>_ko.json [-rd out=<gds>]
# inp: output of fill_wrap.rb (dummies are instances under the top-level *_FILL cells). boxes: keepout.py's json.
# With out: every *_FILL instance (array element) whose box overlaps a protected box is deleted and the result written to out (the
# PMNDMY/NDMY markers keep metal, Poly2 and most COMP out; this removes the COMP in the 20 um NDMY tile lanes and any rest).
# Always: counts the *_FILL dummy polygons overlapping each protected box in the (stripped) layout ->
# <inp or out>.assert.json {total, per_box}; keepouts_check.py --fill-assert <json> requires total 0.
import json
import klayout.db as db
ly = db.Layout(True); ly.read("/run/" + inp); top = ly.top_cell()   # editable: Instance.delete keeps the other references valid
B = json.load(open('/run/' + boxes))['boxes']
um = lambda v: int(round(v * 1000))
fills = [c for c in ly.each_cell() if c.name.endswith('_FILL')]
if not fills: raise SystemExit('no *_FILL cells: not a filled layout')
def placements(c): return [i.cplx_trans for i in top.each_inst() if i.cell_index == c.cell_index()]
removed = 0
if globals().get('out'):
    for c in fills:
        for t in placements(c):
            ti = t.inverted()
            for b in B:       # fresh queries per box (boxes overlap; the fill places some identical arrays twice)
                bx = ti * db.Box(um(b[2]), um(b[3]), um(b[4]), um(b[5]))
                for i in list(c.each_overlapping_inst(bx)):      # arrays run up to ~200 um: keep the elements outside
                    if i.is_regular_array(): i.explode()
                for i in list(c.each_overlapping_inst(bx)): c.erase(i); removed += 1
    nd_layer = ly.find_layer(111, 5); cd_layer = ly.find_layer(22, 4)
    if nd_layer is not None and nd_layer >= 0 and cd_layer is not None and cd_layer >= 0:
        dcf11a = db.Region(top.begin_shapes_rec(cd_layer)).separation_check(db.Region(top.begin_shapes_rec(nd_layer)), um(3.5)).count()
        if dcf11a: raise SystemExit(f'strip_fill: DCF.11a violations remain: {dcf11a}')
    ly.write('/run/' + out)
per = {}; total = 0
for b in B:
    bx = db.Box(um(b[2]), um(b[3]), um(b[4]), um(b[5])); n = 0
    for c in fills:
        for t in placements(c):
            for i in c.each_overlapping_inst(t.inverted() * bx):
                it = db.RecursiveShapeIterator(ly, ly.cell(i.cell_index), ly.layer_indexes())
                n += sum(1 for _ in it) if i.size() == 1 else i.size()
    if n: per[b[0]] = n
    total += n
res = dict(input=inp, stripped=bool(globals().get('out')), removed_instances=removed, boxes=len(B), total=total, per_box=per)
json.dump(res, open('/run/' + (globals().get('out') or inp).replace('.gds', '.assert.json'), 'w'), indent=0)
print(f'strip_fill: removed {removed} fill instances; dummy polygons in {len(B)} protected boxes: {total}', per if per else '')
