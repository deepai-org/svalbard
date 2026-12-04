# K5(a) top-level hierarchical connectivity, straight from the chip GDS (KLayout python, run by k5_floating.py in the tool image).
#   python3 k5_top.py <gds> <out.json> [NEGCUT=x1,y1,x2,y2]
# Metal1-5 + Via1-4 hierarchical extraction, child-cell nets named by their own labels (purpose 10 / 0 texts); every
# top-level instance of the GDS is a subcircuit, its pins are the child nets that reach top-level metal. The flow's DEF,
# LVS and check_conn outputs are not read. Dumps instances + subcircuit pin -> top net id; k5_floating.py judges.
# NEGCUT=x1,y1,x2,y2 (um): seeded defect, erases all Metal1-5/Via1-4 shapes of the top cell and pt_top_wiring in that box
import json, re, sys, collections
import klayout.db as db
gds, outp = sys.argv[1:3]
ly = db.Layout(); ly.read(gds); top = ly.cell('pt_chip_top')
# the provider pad ring wrapper is opened one level so every pad cell is its own subcircuit at the top
for i in list(top.each_inst()):
    if i.cell.name == 'retained_provider_ring': i.flatten(1)
M = [('M1', 34), ('V1', 35), ('M2', 36), ('V2', 38), ('M3', 42), ('V3', 40), ('M4', 46), ('V4', 41), ('M5', 81)]
for a in sys.argv[3:]:
    if a.startswith('NEGCUT='):
        x1, y1, x2, y2 = [float(v) for v in a[7:].split(',')]
        box = db.DBox(x1, y1, x2, y2).to_itype(ly.dbu)
        wc = ly.cell('pt_top_wiring') or top
        n = 0
        for _, g in M:
            li = ly.find_layer(g, 0)
            if li is None: continue
            for c in [wc, top]:
                rm = [s for s in c.shapes(li).each_overlapping(box)]
                for s in rm: s.delete(); n += 1
        print('NEGCUT erased', n, 'shapes')
l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, top, []))
lay = {}
for n, g in M:
    li = ly.find_layer(g, 0)
    lay[n] = l2n.make_layer(li, n) if li is not None else l2n.make_layer(n)
for n, g in M:
    if n.startswith('M'):
        for p in (10, 0):
            li = ly.find_layer(g, p)
            if li is None: continue
            t = l2n.make_text_layer(li, n + 'T%d' % p); l2n.connect(lay[n], t)
for a, v, b in (('M1', 'V1', 'M2'), ('M2', 'V2', 'M3'), ('M3', 'V3', 'M4'), ('M4', 'V4', 'M5')):
    for x in (a, v, b): l2n.connect(lay[x])
    l2n.connect(lay[a], lay[v]); l2n.connect(lay[v], lay[b])
l2n.extract_netlist()
nl = l2n.netlist(); tc = nl.circuit_by_name('pt_chip_top')
# raw dump: every top-level GDS instance (cell, transform in um) and, when it is a subcircuit, pin name -> top net id
gi = [{'cell': i.cell.name, 'trans': str(i.dcplx_trans), 'disp': [i.dcplx_trans.disp.x, i.dcplx_trans.disp.y]} for i in top.each_inst()]
sub = []
for sc in tc.each_subcircuit():
    pins = collections.defaultdict(list)
    for p in sc.circuit_ref().each_pin():
        n = sc.net_for_pin(p.id()); pins[p.name()].append(None if n is None else n.cluster_id)
    t = sc.trans
    sub.append({'cell': sc.circuit_ref().name, 'trans': str(t), 'disp': [t.disp.x, t.disp.y], 'pins': pins})
tn = {n.cluster_id: n.name for n in tc.each_net() if n.name}
json.dump({'gds_instances': gi, 'subcircuits': sub, 'top_net_names': tn}, open(outp, 'w'))
print('K5TOP dumped', len(gi), 'instances', len(sub), 'subcircuits')
