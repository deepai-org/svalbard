"""Grid MIM decap connectivity (kl_place 'grid MIM'): every MIM top plate (FuseTop 75/0 in pt_pdn) on VDD, every bottom plate
(pt_pdn Metal4 island under a FuseTop) on VSS, and VDD / VSS distinct. Extraction as top_lvs.py: Via4 on a FuseTop joins Metal5
to the plate, any other Via4 joins Metal4 to Metal5 (so the FuseTop exclusion cannot hide a real short).
    klayout -b -zz -r mim_check.py -rd inp=<placed or chip GDS, run-dir relative> [-rd out=mim_check.json]
Probe points: place.json grid_probe (a pad-fed Metal4 point per net). Negative controls (must FAIL):
    NEG_V4SHORT=1   a plain Via4 planted at grid_probe.cross_vdd4_vss5 (VDD Metal4 x VSS Metal5, no FuseTop): VDD = VSS
    a placement made with MIM_NEG=wrongtie (kl_place): one top plate tied to VSS, its island floating"""
import json, os, sys
import klayout.db as db
G = globals(); R = '/run/'
inp = G.get('inp', 'placed.gds'); out = G.get('out', 'mim_check.json')
man = json.load(open(R + 'place.json')); gp = man.get('grid_probe', {})
ly = db.Layout(); ly.read(R + inp); top = ly.top_cell(); u = lambda v: int(round(v / ly.dbu))
if os.environ.get('NEG_V4SHORT') == '1' and 'cross_vdd4_vss5' in gp:
    x, y = gp['cross_vdd4_vss5']; top.shapes(ly.layer(41, 0)).insert(db.Box(u(x) - 130, u(y) - 130, u(x) + 130, u(y) + 130))
l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, top, []))
m4 = l2n.make_polygon_layer(ly.layer(46, 0), 'm4'); m5 = l2n.make_polygon_layer(ly.layer(81, 0), 'm5')
v4 = l2n.make_polygon_layer(ly.layer(41, 0), 'v4'); ft = l2n.make_polygon_layer(ly.layer(75, 0), 'ft')
v4mim = v4 & ft; v4std = v4 - ft
l2n.register(v4mim, 'v4mim'); l2n.register(v4std, 'v4std')
for x_ in (m4, m5, ft, v4mim, v4std): l2n.connect(x_)
l2n.connect(m4, v4std); l2n.connect(v4std, m5); l2n.connect(m5, v4mim); l2n.connect(v4mim, ft)
l2n.extract_netlist()
def net_at(layer, x, y):
    n = l2n.probe_net(layer, db.DPoint(x, y)); return n.cluster_id if n else None
nid = {k: net_at(m4, v[1], v[2]) for k, v in gp.items() if k in ('VDD', 'VSS')}
pdn = ly.cell('pt_pdn'); res = dict(gds=inp, probe=gp, nets=nid, top_plates=0, bottom_plates=0, bad_top=[], bad_bottom=[])
fail = []
if None in nid.values() or len(nid) < 2: fail.append('no VDD / VSS probe net')
elif nid['VDD'] == nid['VSS']: fail.append('VDD and VSS are one net (short)')
if pdn is not None:
    FT = db.Region(pdn.begin_shapes_rec(ly.layer(75, 0))).merged()
    M4 = db.Region(pdn.begin_shapes_rec(ly.layer(46, 0))).merged()
    inner = lambda poly: poly.decompose_trapezoids(1)[0].bbox().center()      # a trapezoid is convex: its centre is inside
    for p in FT.each():
        c = inner(p); res['top_plates'] += 1
        n = net_at(ft, c.x * ly.dbu, c.y * ly.dbu)
        if n != nid.get('VDD'): res['bad_top'].append([round(c.x * ly.dbu, 1), round(c.y * ly.dbu, 1)])
    for p in M4.interacting(FT).each():
        res['bottom_plates'] += 1
        q = (db.Region(p) - FT.sized(u(0.2))).merged()
        pt = inner(next(q.each())) if not q.is_empty() else inner(p)
        n = net_at(m4, pt.x * ly.dbu, pt.y * ly.dbu)
        if n != nid.get('VSS'): res['bad_bottom'].append([round(pt.x * ly.dbu, 1), round(pt.y * ly.dbu, 1)])
# VDD_LO island (lo_island.py, cell pt_island_bar): its top plates on the island net (probe: lo_vreg VOUT), bottoms on VSS,
# the island net distinct from VDD and VSS
li = man.get('lo_island', {}); isl = ly.cell('pt_island_bar')
if li.get('probe') and isl is not None:
    nlo = net_at(m4, li['probe'][1], li['probe'][2]); res['island'] = dict(net=li.get('net'), id=nlo, top_plates=0, bottom_plates=0, bad_top=[], bad_bottom=[])
    if nlo is None or nlo in nid.values(): fail.append(f"island net {li.get('net')} missing or shorted to VDD / VSS")
    FTi = db.Region(isl.begin_shapes_rec(ly.layer(75, 0))).merged(); M4i = db.Region(isl.begin_shapes_rec(ly.layer(46, 0))).merged()
    inner_ = lambda poly: poly.decompose_trapezoids(1)[0].bbox().center()
    for p in FTi.each():
        c = inner_(p); res['island']['top_plates'] += 1
        if net_at(ft, c.x * ly.dbu, c.y * ly.dbu) != nlo: res['island']['bad_top'].append([round(c.x * ly.dbu, 1), round(c.y * ly.dbu, 1)])
    for p in M4i.interacting(FTi).each():
        res['island']['bottom_plates'] += 1
        q = (db.Region(p) - FTi.sized(u(0.2))).merged(); pt = inner_(next(q.each())) if not q.is_empty() else inner_(p)
        if net_at(m4, pt.x * ly.dbu, pt.y * ly.dbu) != nid.get('VSS'): res['island']['bad_bottom'].append([round(pt.x * ly.dbu, 1), round(pt.y * ly.dbu, 1)])
    if res['island']['bad_top']: fail.append(f"{len(res['island']['bad_top'])} island top plates not on {li.get('net')}")
    if res['island']['bad_bottom']: fail.append(f"{len(res['island']['bad_bottom'])} island bottom plates not on VSS")
if res['bad_top']: fail.append(f"{len(res['bad_top'])} top plates not on VDD")
if res['bad_bottom']: fail.append(f"{len(res['bad_bottom'])} bottom plates not on VSS")
res['fail'] = fail; res['pass'] = not fail
json.dump(res, open(R + out, 'w'), indent=1)
print('MIM CHECK', 'PASS' if not fail else 'FAIL', f"top {res['top_plates']} bottom {res['bottom_plates']}", '; '.join(fail))
