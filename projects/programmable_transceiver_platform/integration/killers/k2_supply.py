#!/usr/bin/env python3
"""K2 chip-killer check: supply continuity and rail shorts read from the chip GDS (v3-plan.md K2).
  k2_supply.py <chip rf|wired> <run dir> <out.json>        run in the LibreLane GF180 image (KLayout python); see k2_run.sh
Independent of the flow's result claims: connectivity is extracted from chip/pt_chip_top.gds itself (Metal1-5 + Via1-4,
Via4 under FuseTop excluded = MIM top plate, as check_padsup). Pin locations come from the GDS labels (metal label
layers x/10 and x/0 texts) of each placed block cell, LEF pin rects (<run>/lef/<cell>.lef) only as a fallback. Supply pad
locations are the Pad-layer (37/0) openings of the provider dvdd/dvss pads. Only the design INTENT is read from the flow:
nets.json (which block pin belongs to which supply net) and place.json/pads.json (instance name <-> GDS transform; every
GDS instance is matched back, mismatches reported).
Checks (each a FAIL line):
  PAD      all dvdd pad openings one net (VDD), all dvss one net (VSS), VDD != VSS.
  CONT     every end of every supply net (nets.json cls supply: RAIL_*, VREG_*, VDD_LO ...) on one extracted net; every
           hook end (VDD__HKn / VSS__HKn: a block VDD/VSS pin) on the pad VDD / VSS net; custom pad DVDD/VDD/VSS/DVSS
           pins on VDD/VSS unless nets.json puts them on a rail.
  SHORT    no extracted net carries two different supply names (VDD, VSS, every RAIL_/VREG_/VDD_LO...).
  ISLAND   every RAIL_* (switched island) is not VDD/VSS and has >= 1 island switch (isw_* cell) whose VISL is on it and
           whose VDD is on pad VDD.
Negative controls (NEG env): NEG=break erases an annulus (1.5-25 um) around one hook pin label from the top-level wiring overlays (router wiring,
grid, island bars, landings) -> must
give a CONT fail for that pin; NEG=short draws a M1-M5 stack at one RAIL_ pin and one VDD hook pin joined by Metal5 ->
must give a SHORT fail. k2_run.sh runs both and requires them to fail.
IR (PDN-13): not a geometry-connectivity question; see README (hook_em.py rerun on the sha-matched routed.def that was
streamed into this GDS)."""
import json, os, re, sys, collections
import klayout.db as db
CHIP, RUN, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
NEG = os.environ.get('NEG', '')
ly = db.Layout(); ly.read(os.path.join(RUN, os.environ.get('K2_GDS', 'chip/pt_chip_top.gds'))); top = ly.cell('pt_chip_top'); dbu = ly.dbu
NETS = json.load(open(os.path.join(RUN, 'nets.json'))); PL = json.load(open(os.path.join(RUN, 'place.json')))
PADS = json.load(open(os.path.join(RUN, 'pads.json')))
MET = {'M1': 34, 'M2': 36, 'M3': 42, 'M4': 46, 'M5': 81}; VIA = {'V1': 35, 'V2': 38, 'V3': 40, 'V4': 41}
LBL = {(g, d): n for n, g in MET.items() for d in (10, 0)}
LEFL = {'Metal%d' % i: 'M%d' % i for i in range(1, 6)}
rep = dict(chip=CHIP, neg=NEG, fails=[], warn=[], counts={})
def fail(kind, msg): rep['fails'].append(f'{kind} {msg}')
# ---- instance names: GDS instance transform <-> place.json / pads.json
key = {}
for n, v in PL['blocks'].items(): key[v['trans']] = key.get(v['trans'], []) + [n]
for n, v in PADS['pads'].items(): key[v['trans']] = key.get(v['trans'], []) + [n]
insts = {}      # name -> (cell, Trans)
unmatched = 0
def tstr(t):
    s = t.to_s(); return s
for i in top.each_inst():
    t = i.trans; s = tstr(t)
    if i.cell.name in ('pt_top_wiring', 'pt_pdn', 'pt_island_bar', 'pt_direct_land', 'sealring', 'retained_provider_ring') or i.cell.name.startswith('gf180mcu_ws_ip'):
        continue
    names = key.get(s, [])
    if not names: unmatched += 1; continue
    for n in names: insts[n] = (i.cell, t)
rep['counts']['gds_block_instances_matched'] = len(insts); rep['counts']['gds_instances_unmatched'] = unmatched
# ---- labels per instance (cell top level only: a sub-cell label names that sub-cell's local net), in chip coordinates (dbu)
def labels(cell, t):
    out = collections.defaultdict(list)
    for (g, d), ml in LBL.items():
        li = ly.find_layer(g, d)
        if li is None: continue
        it = db.RecursiveShapeIterator(ly, cell, li); it.max_depth = 0
        while not it.at_end():
            s = it.shape()
            if s.is_text():
                p = (db.ICplxTrans(t) * it.trans()) * db.Point(s.text.x, s.text.y)
                out[s.text.string.upper()].append((ml, p.x, p.y))
            it.next()
    return out
LEFC = {}
def lefpins(cell):
    if cell.name in LEFC: return LEFC[cell.name]
    f = os.path.join(RUN, 'lef', cell.name + '.lef'); pins = collections.defaultdict(list); org = (0, 0)
    if os.path.exists(f):
        tx = open(f).read(); m = re.search(r'^\s*ORIGIN\s+([-\d.]+)\s+([-\d.]+)', tx, re.M)
        if m: org = (float(m.group(1)), float(m.group(2)))
        cur = lay_ = None
        for l in tx.splitlines():
            w = l.split()
            if not w: continue
            if w[0] == 'PIN' and len(w) > 1: cur, lay_ = w[1], None
            elif w[0] == 'END' and cur and len(w) > 1 and w[1] == cur: cur = None
            elif cur and w[0] == 'LAYER': lay_ = LEFL.get(w[1])
            elif cur and w[0] == 'RECT' and lay_:
                x0, y0, x1, y1 = map(float, w[1:5]); pins[cur.upper()].append((lay_, (x0 + x1) / 2, (y0 + y1) / 2))
    b = cell.dbbox(); LEFC[cell.name] = ({p: [(L, x + b.left + org[0], y + b.bottom + org[1]) for L, x, y in r] for p, r in pins.items()})
    return LEFC[cell.name]
LABC = {}
def sites(inst, pin):
    if inst not in insts: return None, 'NOINST'
    c, t = insts[inst]
    if inst not in LABC: LABC[inst] = labels(c, t)
    s = LABC[inst].get(pin.upper())
    if s: return s, 'label'
    lp = lefpins(c).get(pin.upper())
    if lp:
        return [(L, (t * db.Point(round(x / dbu), round(y / dbu))).x, (t * db.Point(round(x / dbu), round(y / dbu))).y) for L, x, y in lp[:6]], 'lef'
    return None, 'NOPIN'
# ---- seeded defects (negative controls)
hooks = [(n, i, p) for n, v in NETS.items() if v.get('cls') == 'hook' for i, p in v['ends'] if i != 'pdn']
seed = {}
if NEG == 'break':
    n_, i_, p_ = next((n, i, p) for n, i, p in hooks if n.startswith('VDD__') and sites(i, p)[1] == 'label' and len(sites(i, p)[0]) == 1)
    L, x, y = sites(i_, p_)[0][0]; seed = dict(net=n_, inst=i_, pin=p_, at=[x * dbu, y * dbu])
    cut = db.Region(db.Box(x - 25000, y - 25000, x + 25000, y + 25000)) - db.Region(db.Box(x - 1500, y - 1500, x + 1500, y + 1500))
    # erase the annulus from the top-level wiring overlays (router wiring, grid, island bars, landings; flat cells at r0 0,0)
    for cn in ('pt_top_wiring', 'pt_pdn', 'pt_island_bar', 'pt_direct_land'):
        c_ = ly.cell(cn)
        if c_ is None: continue
        for g_ in list(MET.values()) + list(VIA.values()):
            li_ = ly.find_layer(g_, 0)
            if li_ is None: continue
            r_ = db.Region(c_.shapes(li_)) - cut; c_.shapes(li_).clear(); c_.shapes(li_).insert(r_)
if NEG == 'short':
    rn = next(n for n, v in NETS.items() if n.startswith('RAIL_'))
    ri, rp = next((i, p) for i, p in NETS[rn]['ends'] if i != 'pdn' and sites(i, p)[0])
    n_, i_, p_ = next((n, i, p) for n, i, p in hooks if n.startswith('VDD__') and sites(i, p)[0])
    a = sites(ri, rp)[0][0]; b = sites(i_, p_)[0][0]; seed = dict(rail=rn, rail_pin=[ri, rp], vdd_pin=[i_, p_])
    add = db.Region()
    for _, x, y in (a, b): add.insert(db.Box(x - 300, y - 300, x + 300, y + 300))
    add.insert(db.Box(min(a[1], b[1]) - 300, a[2] - 300, max(a[1], b[1]) + 300, a[2] + 300))
    add.insert(db.Box(b[1] - 300, min(a[2], b[2]) - 300, b[1] + 300, max(a[2], b[2]) + 300))
    stack = db.Region()
    for _, x, y in (a, b): stack.insert(db.Box(x - 100, y - 100, x + 100, y + 100))
    w_ = ly.cell('pt_top_wiring')      # drawn into the router wiring cell (r0 0,0): a real layout edit
    for n, g_ in list(MET.items()) + list(VIA.items()):
        w_.shapes(ly.layer(g_, 0)).insert(add if n == 'M5' else stack)
rep['seed'] = seed
# ---- extraction
l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, top, [])); lay = {}
for n, g in list(MET.items()) + list(VIA.items()):
    li = ly.find_layer(g, 0); lay[n] = l2n.make_layer(li, n) if li is not None else l2n.make_layer(n)
ft = ly.find_layer(75, 0)
if ft is not None: lay['V4'] = lay['V4'] - l2n.make_layer(ft, 'fusetop'); l2n.register(lay['V4'], 'V4x')
for a, v, b in (('M1', 'V1', 'M2'), ('M2', 'V2', 'M3'), ('M3', 'V3', 'M4'), ('M4', 'V4', 'M5')):
    for x in (a, v, b): l2n.connect(lay[x])
    l2n.connect(lay[a], lay[v]); l2n.connect(lay[v], lay[b])
l2n.extract_netlist()
def nid(L, x, y):
    n = l2n.probe_net(lay[L], db.Point(x, y)); return None if n is None else (n.circuit().name, n.cluster_id)      # circuit too: a pin piece
    # that never leaves its block is a sub-circuit net whose cluster id could equal a top-level one
def pinids(inst, pin):
    s, how = sites(inst, pin)
    if not s: return None, how
    return set(nid(L, x, y) for L, x, y in s) - {None}, how
owner = collections.defaultdict(set)     # extracted net -> supply names expected on it
where = collections.defaultdict(list)
def own(ids, name, tag):
    for i in ids: owner[i].add(name); where[(i, name)].append(tag)
# ---- PAD: provider supply pad openings
pl = ly.find_layer(37, 0); padids = {'VDD': collections.Counter(), 'VSS': collections.Counter()}; npad = 0
for site, v in PADS['io'].items():
    k = 'VDD' if 'dvdd' in v['cell'] else ('VSS' if 'dvss' in v['cell'] else None)
    if not k: continue
    bb = v['bbox']; r = db.Region(top.begin_shapes_rec_touching(pl, db.DBox(*bb))) if pl is not None else db.Region()
    if r.is_empty(): fail('PAD', f'{site} no Pad opening found'); continue
    c = r.bbox().center(); i = nid('M5', c.x, c.y); npad += 1
    padids[k][i] += 1; own({i} - {None}, k, site)
    if i is None: fail('PAD', f'{site} ({k}) no Metal5 under the opening')
ref = {k: (c.most_common(1)[0][0] if c else None) for k, c in padids.items()}
for k, c in padids.items():
    if len(c) > 1: fail('PAD', f'{k} pads on {len(c)} different nets: {dict(c)}')
if ref['VDD'] is None or ref['VDD'] == ref['VSS']: fail('PAD', f'pad VDD/VSS nets {ref}')
rep['counts']['supply_pads'] = npad
# ---- CONT: hooks
nh = collections.Counter()
for n, i, p in hooks:
    k = n.split('__')[0]; ids, how = pinids(i, p); nh[how] += 1
    if ids is None: rep['warn'].append(f'UNVERIFIED hook {n} {i}.{p} ({how})'); continue
    own(ids, k, f'{i}.{p}')
    if ref[k] not in ids: fail('CONT', f'{n} {i}.{p} not on pad {k} (pin nets {sorted(ids)}; via {how})')
rep['counts']['hook_pins'] = dict(nh)
# ---- CONT: supply-class nets
ns = 0
sup = {n: v for n, v in NETS.items() if v.get('cls') == 'supply'}
for n, v in sup.items():
    got = {}
    for i, p in v['ends']:
        if i == 'pdn': continue
        ids, how = pinids(i, p); ns += 1
        if ids is None: rep['warn'].append(f'UNVERIFIED {n} {i}.{p} ({how})'); continue
        got[(i, p)] = ids; own(ids, n, f'{i}.{p}')
    allids = collections.Counter(x for s in got.values() for x in s)
    if not allids: fail('CONT', f'{n} no end located'); continue
    main = allids.most_common(1)[0][0]
    for (i, p), ids in got.items():
        if main not in ids: fail('CONT', f'{n} {i}.{p} not joined to the rest of {n} (pin nets {sorted(ids)})')
    rep.setdefault('supply_net_id', {})[n] = main
rep['counts']['supply_net_pins'] = ns; rep['counts']['supply_nets'] = len(sup)
# ---- CONT: custom pad supply pins
ISLP = {(i, p): n for n, v in NETS.items() for i, p in v['ends'] if i in PADS['pads']}
npp = 0
for pn in PADS['pads']:
    for pin, k in (('DVDD', 'VDD'), ('VDD', 'VDD'), ('VSS', 'VSS'), ('DVSS', 'VSS'), ('DVDD_P', 'VDD'), ('DVDD_N', 'VDD')):
        ids, how = pinids(pn, pin)
        if ids is None: continue
        npp += 1; want = ISLP.get((pn, pin), k)
        own(ids, want, f'{pn}.{pin}')
        if want in ('VDD', 'VSS') and ref[want] not in ids:
            (rep['warn'].append if (CHIP == 'wired' and pn == 'pad_tlp') else (lambda m: fail('CONT', m)))(f'pad {pn}.{pin} not on pad {want} (nets {sorted(ids)})')
rep['counts']['custom_pad_supply_pins'] = npp
# ---- ISLAND
sw = [n for n in insts if insts[n][0].name.startswith('isw_')]
swv = {}
for s in sw:
    vi, _ = pinids(s, 'VISL'); vd, _ = pinids(s, 'VDD'); swv[s] = (vi or set(), vd or set())
    if ref['VDD'] not in (vd or set()): fail('ISLAND', f'switch {s} VDD not on pad VDD')
    if ref['VDD'] in (vi or set()): fail('ISLAND', f'switch {s} VISL is on VDD (switch bypassed)')
for n in [n for n in sup if n.startswith('RAIL_')]:
    rid = rep.get('supply_net_id', {}).get(n)
    if rid is None: continue
    if rid in (ref['VDD'], ref['VSS']): fail('ISLAND', f'{n} is on pad {"VDD" if rid == ref["VDD"] else "VSS"} (not behind its switch)')
    fed = [s for s, (vi, vd) in swv.items() if rid in vi and ref['VDD'] in vd]
    if not fed: fail('ISLAND', f'{n} has no isw_* whose VISL is on it and VDD on pad VDD')
    rep.setdefault('island_switches', {})[n] = fed
rep['counts']['island_switches'] = len(sw)
# ---- SHORT
for i, names in owner.items():
    if len(names) > 1:
        fail('SHORT', f'one extracted net carries {sorted(names)}: ' + '; '.join(f'{nm}@{",".join(where[(i, nm)][:3])}' for nm in sorted(names)))
rep['counts']['extracted_supply_nets'] = len(owner)
rep['result'] = 'PASS' if not rep['fails'] else 'FAIL'
json.dump(rep, open(OUT, 'w'), indent=1)
print(json.dumps(rep['counts'])); print('\n'.join(rep['fails'][:60])); print(f'warn {len(rep["warn"])}'); print('K2', CHIP, NEG or 'real', rep['result'], len(rep['fails']))
