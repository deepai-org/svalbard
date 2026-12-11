#!/usr/bin/env python3
"""K2 IR part (PDN-13), from the chip GDS: k2_hookir.py <rf|wired> <run dir> <heavy.json> <out.json>   (KLayout python, image)
For every supply hook pin (nets.json VDD__HKn / VSS__HKn ends) and every heavy pin in heavy.json ({"inst.pin": mA}, the
island_trunks.HEAVY design currents): extract Metal1-5/Via1-4 of the chip WITHOUT the pt_pdn grid cell, take the piece
the pin label sits on (pin metal + router hook + landing), and count its joint to the grid: grid vias landing on the piece's
metal + piece vias landing on grid metal (cuts), and same-layer piece/grid metal overlap (direct, um2). Joint capacity
  = 5.6 mA per cut (MANDATE short-life prompt-damage cap) + 20.9 mA/um x sqrt(overlap um2) (a wire end resting on a strap
  carries about its width; a plate >= 1 um2 counts as a plate), joint drop = I x 4.5 ohm / cuts when there is no plate.
FAIL: I > joint capacity, or a joint drop > 10 mV; a hook pin whose piece has no joint at all (0 cuts, 0 overlap, no shared edge: not on
the grid). Wire resistance of the hook is NOT included (lower bound on the drop).
An abutting edge confirms continuity only. It adds no current capacity.
NEG=onecut: the heaviest plated pin's joint is replaced by a single cut (its direct overlap and all but one cut dropped)
-> must FAIL."""
import json, os, sys, collections
import klayout.db as db
from k2_joint import shared_dbu, status
CHIP, RUN, HV, OUT = sys.argv[1:5]; NEG = os.environ.get('NEG', '')
ly = db.Layout(); ly.read(os.path.join(RUN, 'chip/pt_chip_top.gds')); top = ly.cell('pt_chip_top'); dbu = ly.dbu
NETS = json.load(open(os.path.join(RUN, 'nets.json'))); HEAVY = json.load(open(HV))
sys.argv = [sys.argv[0], CHIP, RUN, '/dev/null']; os.environ['NEG'] = ''
MET = {'M1': 34, 'M2': 36, 'M3': 42, 'M4': 46, 'M5': 81}; VIA = {'V1': 35, 'V2': 38, 'V3': 40, 'V4': 41}
ADJ = {'V1': ('M1', 'M2'), 'V2': ('M2', 'M3'), 'V3': ('M3', 'M4'), 'V4': ('M4', 'M5')}
# pin sites: reuse k2_supply's label/LEF locator (import its functions without running its checks)
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'k2_supply.py')).read().split('# ---- seeded defects')[0]
g = {'__name__': 'k2lib'}; exec(compile(src, 'k2_supply.py', 'exec'), g); sites = g['sites']
pdn = ly.cell('pt_pdn').cell_index()
def it(sel_grid, li=None):
    r = db.RecursiveShapeIterator(ly, top, [] if li is None else li)
    if sel_grid: r.unselect_all_cells(); r.select_cells([pdn])
    else: r.unselect_cells([pdn])
    return r
l2n = db.LayoutToNetlist(it(False)); lay = {}
for n, gg in list(MET.items()) + list(VIA.items()):
    li = ly.find_layer(gg, 0); lay[n] = l2n.make_layer(li, n)
ft = ly.find_layer(75, 0)
if ft is not None: lay['V4'] = lay['V4'] - l2n.make_layer(ft, 'fusetop'); l2n.register(lay['V4'], 'V4x')
for v, (a, b) in ADJ.items():
    for x in (a, v, b): l2n.connect(lay[x])
    l2n.connect(lay[a], lay[v]); l2n.connect(lay[v], lay[b])
l2n.extract_netlist()
LI = {n: ly.find_layer(gg, 0) for n, gg in list(MET.items()) + list(VIA.items())}
def gridwin(box):      # grid (pt_pdn) shapes near one piece: indexed region query, cuts kept unmerged
    g_ = {}
    for n, li in LI.items():
        r_ = db.RecursiveShapeIterator(ly, top, li, box, False); r_.unselect_all_cells(); r_.select_cells([pdn])
        g_[n] = db.Region(r_); g_[n].merged_semantics = False
    if ft is not None: g_['V4'] = g_['V4'].not_interacting(db.Region(top.begin_shapes_rec_touching(ft, box)))
    return g_
pins = collections.OrderedDict()
for n, v in NETS.items():
    if v.get('cls') == 'hook':
        for i, p in v['ends']:
            if i != 'pdn': pins[(i, p)] = n.split('__')[0]
for k in HEAVY: i, p = k.split('.'); pins.setdefault((i, p), p)
rows = []; fails = []; seen = {}
for (i, p), net in pins.items():
    s, how = sites(i, p)
    if not s: rows.append(dict(pin=f'{i}.{p}', status=how)); continue
    nets = {}
    for L, x, y in s:
        path = []; nn = l2n.probe_net(lay[L], db.Point(x, y), path)
        if nn is None: continue
        tr = db.ICplxTrans()
        for sc in path: tr = tr * sc.trans.to_itrans(dbu) if hasattr(sc.trans, 'to_itrans') else tr * db.ICplxTrans(sc.trans, dbu)
        nets[(nn.circuit().name, nn.cluster_id, str(tr))] = (nn, tr)      # a pin piece inside its block is a sub-circuit net: shapes come back
        # in that circuit's frame, so map them to chip coordinates with the sub-circuit path
    cuts = 0; direct = 0.0; shared = 0
    for cid, (nn, tr) in nets.items():
        if cid in seen:
            c, d, e = seen[cid]
            cuts += c; direct += d; shared = max(shared, e)
            continue
        pm = {m: l2n.shapes_of_net(nn, lay[m], True, tr) for m in MET}
        pv = {v: l2n.shapes_of_net(nn, lay[v], True, tr) for v in VIA}
        bb = db.Box()
        for r_ in list(pm.values()) + list(pv.values()): bb += r_.bbox()
        grid = gridwin(bb.enlarged(1000, 1000)); c = 0
        for v, (a, b) in ADJ.items():
            c += grid[v].interacting(pm[a] + pm[b]).count() + pv[v].interacting(grid[a] + grid[b]).count()
        d = sum((pm[m] & grid[m]).area() for m in MET) * dbu * dbu
        e = shared_dbu(pm, grid) if not c and not d else 0
        cuts += c; direct += d; shared = max(shared, e); seen[cid] = (c, d, e)
    I = HEAVY.get(f'{i}.{p}', 0.0)
    if NEG == 'onecut' and I and (direct > 0 or cuts > 1) and not any(r.get('neg') for r in rows): cuts, direct = 1, 0.0; neg = True
    else: neg = False
    r = dict(pin=f'{i}.{p}', net=net, via=how, mA=I, joint_cuts=cuts, direct_um2=round(direct, 2), neg=neg)
    cap = 5.6 * cuts + 20.9 * direct ** 0.5; r['joint_cap_mA'] = round(cap, 1)
    if shared: r['shared_edge_um'] = shared * dbu
    if cuts: r['joint_drop_mV'] = round(I * 4.5 / cuts, 2) if direct < 1.0 else 0.0
    r['status'] = status(cuts, direct, shared, I, cap, r.get('joint_drop_mV', 0))
    if r['status'] in ('OVER', 'NO JOINT'): fails.append(f"{r['status']} {r['pin']} ({net}) {I} mA, {cuts} cuts, direct {r['direct_um2']} um2")
    rows.append(r)
rep = dict(chip=CHIP, neg=NEG, pins=len(rows), fails=fails, rows=rows, result='PASS' if not fails else 'FAIL')
json.dump(rep, open(OUT, 'w'), indent=1)
print('\n'.join(fails)); print('unlocated', sum(1 for r in rows if 'joint_cuts' not in r))
print('K2IR', CHIP, NEG or 'real', rep['result'], len(fails), 'of', len(rows))
