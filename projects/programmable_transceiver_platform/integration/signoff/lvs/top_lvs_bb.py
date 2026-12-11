# KLayout: top-level LVS, black-box-pin-accurate, power pins included. Runs on the GDS as it is on disk.
#   kl.sh -c 2 lvs/top_lvs_bb.py -rd gds=<path> -rd ref=<spice> -rd manifest=<json> -rd out=<dir>   (paths: absolute in the
#        container, e.g. /repo/..., or relative to /run)   [-rd top=pt_chip_top] [-rd flatten=<globs>] [-rd railmap=<..>]
#        [-rd bridge=layer/dt:x1,y1,x2,y2]   negative control: a box drawn on the top cell before extraction (um)
# Wrapper with both negative controls: run_top_lvs_bb.sh.
#
# Model. Every direct child of the top cell after flattening the wiring wrappers is a black box: the pin-out of a box is its set
# of block nets that the level above touches, named by the box's own text labels (power pins included, they are labelled in
# every block and pad cell). Metal1..5, Via1..4 and the MIM top plate are extracted through ALL cells, the inside of the boxes
# included, so a top wire landing on block metal joins whatever that metal is in the block.
# Expectation of each box pin:
#   - instances of the manifest (placed blocks, pad macros): label -> net of the chip.conn reference netlist (by pin name);
#   - provider pad-ring cells (gf180mcu_fd_io__*, the ring rail cells), not instances of the conn: their rail labels by the
#     rail map (default DVDD->VDD, DVSS->VSS, VDD->VDD, VSS->VSS); their signal pins (PAD, Y, A, ...) carry no expectation.
# Findings (each with a location in um, top-cell coordinates):
#   short     one layout net carries pins expected on two or more reference nets. The locator grows both sides over the
#             top-level geometry of the net (metal polygons, vias, pin contacts) and reports the shortest bridge: the pin
#             contacts and shapes where the two sides meet.
#   open      one reference net is split over several layout nets: every piece with its pins and bounding box.
#   internal  a top wire lands on block metal that has no label (or a label that is not a pin of the block).
#   joined    two pins of one block expected on different nets are one net inside the block (DC paths by design are listed).
#   (a bound instance whose reference master has no VDD / VSS pin: its VDD / VSS labels are expected on chip VDD / VSS)
#   missing   a pin of a bound instance that nothing touches although its reference net has other pins.
# Exit 0 only if there are no findings. Verdict also in <out>/lvs_bb.json ("pass").
import fnmatch, json, os, sys, time, collections
import klayout.db as db

t0 = time.time(); G = dict(globals())
def P(p): return p if p.startswith('/') else '/run/'+p
top = G.get('top', 'pt_chip_top')
outdir = P(G['out']); os.makedirs(outdir, exist_ok=True)
FLAT = G.get('flatten', 'pt_pdn,pt_direct_land,pt_antdiode,pt_top_wiring,pt_island_bar,VIA_*,via_*').split(',')
RING = 'retained_provider_ring'
RAILCELLS = ['gf180mcu_fd_io__*', '5LM_METAL_RAIL*']
RAILMAP = dict(x.split('=') for x in G.get('railmap', 'DVDD=VDD,DVSS=VSS,VDD=VDD,VSS=VSS').split(','))
DC_JOINED = {'pt_lna_deg': [('A', 'B')], 'pt_lna_ind': [('A', 'B')], 'pt_lc_qvco5': [('IN', 'IP'), ('QN', 'QP')]}
UM = 1e-3
# internal landings accepted by name, on one net only: pad_txpad p+ substrate taps without the VSS text (global substrate,
# no DNWELL in the cell; risk PAD-15, post-tapeout label fix). Anything else, or the same pin on another net, stays a finding.
INTERNAL_OK = {('VSS', 'pad_wire_tx', frozenset({'DNV0.SUB', 'DNV1.SUB'})), ('VSS', 'pad_wire_tx', frozenset({'DPV0.SUB', 'DPV1.SUB'}))}
def internal_ok(net, inst, lab): return (net, inst, frozenset(lab)) in INTERNAL_OK
assert internal_ok('VSS', 'pad_wire_tx', ['DNV0.SUB', 'DNV1.SUB'])                    # negative controls of the exemption
assert not internal_ok('VDD', 'pad_wire_tx', ['DNV0.SUB', 'DNV1.SUB'])
assert not internal_ok('VSS', 'pad_wire_tx', ['DNV0.SUB']) and not internal_ok('VSS', 'por', [])
SUPPLY = ('VDD', 'VSS')
IMPLICIT_SUPPLY_MASTERS = set(filter(None, G.get('implicit_supply', 'pt_digital_macro').split(',')))

ly = db.Layout(); ly.read(P(G['gds'])); topc = ly.cell(top)
for inst in list(topc.each_inst()):          # pad ring: one level (pad cells stay boxes); wiring wrappers: fully
    n = inst.cell.name
    if n == RING: inst.flatten(1)
    elif any(fnmatch.fnmatch(n, p) for p in FLAT): inst.flatten()
for inst in list(topc.each_inst()):           # via cells the ring flatten exposed
    if any(fnmatch.fnmatch(inst.cell.name, p) for p in FLAT): inst.flatten()
if G.get('bridge'):
    l, box = G['bridge'].split(':'); a = [float(x) for x in box.split(',')]
    topc.shapes(ly.layer(int(l.split('/')[0]), int(l.split('/')[1]))).insert(db.DBox(*a))

# ---------------------------------------------------------------- reference
def read_spice(path):
    lines = []
    for ln in open(path):
        ln = ln.rstrip('\n')
        if ln.startswith('+') and lines: lines[-1] += ' '+ln[1:]
        else: lines.append(ln)
    sub, cur = {}, None
    for ln in lines:
        s = ln.split('$')[0].strip()
        if not s or s[0] == '*': continue
        t = s.split()
        if t[0].lower() == '.subckt': cur = dict(pins=[p for p in t[2:] if '=' not in p], x=[]); sub[t[1]] = cur
        elif t[0].lower() == '.ends': cur = None
        elif t[0][0] in 'xX' and cur is not None:
            pos = [p for p in t[1:] if '=' not in p]; cur['x'].append((t[0][1:], pos[:-1], pos[-1]))
    return sub
ref = read_spice(P(G['ref']))
man = json.load(open(P(G['manifest'])))
# Adjacent mirrored decaps can have identical origins. KLayout uses
# quarter-turns for Trans and degrees for extracted DCplxTrans objects.
def instance_key(cell, tr, extracted=False):
    scale = ly.dbu if extracted else 1
    degrees = tr.angle if extracted else tr.angle * 90
    return (cell, round(tr.disp.x / scale), round(tr.disp.y / scale),
            round(degrees) % 360, tr.is_mirror())

at = {}
for i in man['instances']:
    if i.get('cell'):
        key = instance_key(i['cell'], db.Trans.from_s(i['trans']))
        if key in at:
            raise ValueError(f'duplicate manifest transform: {key}')
        at[key] = i
refx = {name: dict(zip(ref[m]['pins'], nets)) for name, nets, m in ref[top]['x']}
refmaster = {name: m for name, nets, m in ref[top]['x']}

# ---------------------------------------------------------------- extraction
l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, topc, [])); l2n.threads = int(G.get('threads', '2'))
def poly(l, d, n): return l2n.make_polygon_layer(ly.layer(l, d), n)
M = [poly(34, 0, 'm1'), poly(36, 0, 'm2'), poly(42, 0, 'm3'), poly(46, 0, 'm4'), poly(81, 0, 'm5')]
V = [poly(35, 0, 'v1'), poly(38, 0, 'v2'), poly(40, 0, 'v3')]
v4 = poly(41, 0, 'v4'); ft = poly(75, 0, 'fusetop')
v4mim = v4 & ft; v4std = v4 - ft
l2n.register(v4mim, 'v4mim'); l2n.register(v4std, 'v4std')
for x in M+V+[ft, v4mim, v4std]: l2n.connect(x)
for k in range(3): l2n.connect(M[k], V[k]); l2n.connect(V[k], M[k+1])
l2n.connect(M[3], v4std); l2n.connect(v4std, M[4]); l2n.connect(M[4], v4mim); l2n.connect(v4mim, ft)
for k, (l, n) in enumerate(((34, 'm1'), (36, 'm2'), (42, 'm3'), (46, 'm4'), (81, 'm5'))):
    for d in (10, 0): l2n.connect(M[k], l2n.make_text_layer(ly.layer(l, d), f'{n}_t{d}'))
l2n.extract_netlist(); nl = l2n.netlist(); ctop = nl.circuit_by_name(top)
t_ext = time.time()-t0
LAYERS = [('m1', M[0]), ('v1', V[0]), ('m2', M[1]), ('v2', V[1]), ('m3', M[2]), ('v3', V[2]), ('m4', M[3]), ('v4', v4std), ('m5', M[4]),
          ('v4mim', v4mim), ('mimtop', ft)]
LID = {l2n.layer_of(r): n for n, r in LAYERS}
CONN = [('m1', 'v1'), ('v1', 'm2'), ('m2', 'v2'), ('v2', 'm3'), ('m3', 'v3'), ('v3', 'm4'), ('m4', 'v4'), ('v4', 'm5'), ('m5', 'v4mim'), ('v4mim', 'mimtop')]
def labels(net): return [x for x in (net.name or '').split(',') if x] if net is not None else []
def ub(b): return [round(b.left*UM, 2), round(b.bottom*UM, 2), round(b.right*UM, 2), round(b.top*UM, 2)]

# ---------------------------------------------------------------- pin expectations
res = dict(gds=G['gds'], ref=G['ref'], top=top, extract_s=round(t_ext, 1), railmap=RAILMAP); FIND = []
pinexp = {}          # (subcircuit id, pin id) -> (instance name, [labels], expected ref nets set)
instname = {}; unbound = collections.Counter(); ring_cells = collections.Counter()
joined = []
for sc in ctop.each_subcircuit():
    c = sc.circuit_ref(); cn = c.name; tr = sc.trans
    i = at.get(instance_key(cn, tr, extracted=True))
    isring = any(fnmatch.fnmatch(cn, p) for p in RAILCELLS)
    if i and i['name'] in refx:
        nm = i['name']; emap = dict(refx[nm])
        for sup in (SUPPLY if refx and refmaster[nm] in IMPLICIT_SUPPLY_MASTERS else ()):      # master without supply pins in the reference (e.g. the digital macro): its supply label is
            emap.setdefault(sup, sup)   # expected on the chip net of the same name, so it is checked, not skipped
    elif isring: nm = f'{cn}@{round(tr.disp.x/ly.dbu*UM, 1)},{round(tr.disp.y/ly.dbu*UM, 1)}'; emap = RAILMAP; ring_cells[cn] += 1
    else: nm = f'{cn}@{round(tr.disp.x/ly.dbu*UM, 1)},{round(tr.disp.y/ly.dbu*UM, 1)}'; emap = None; unbound[cn] += 1
    instname[sc.id()] = (nm, emap is not None and not isring, isring)
    for p in c.each_pin():
        lab = labels(c.net_for_pin(p.id()))
        exp = {emap[x] for x in lab if emap and x in emap and not emap[x].startswith('NC_')}
        pinexp[(sc.id(), p.id())] = (nm, lab, exp)
        if emap and not isring and len(exp) > 1:
            pins = sorted(x for x in lab if x in emap)
            ok = any({a, b} <= set(pins) for a, b in DC_JOINED.get(refmaster.get(nm), [])) and len(pins) == 2
            (res.setdefault('joined_by_design', []) if ok else joined).append(dict(inst=nm, pins=pins, nets=sorted(exp)))
for j in joined:
    FIND.append(dict(kind='joined', **j, where=None))
# reference nets joined by design through a DC block path (inductor / tank terminals) are one net for the comparison
UF = {}
def fnd(x):
    while UF.get(x, x) != x: x = UF[x]
    return x
for j in res.get('joined_by_design', []):
    a = sorted(j['nets']); [UF.__setitem__(fnd(b), fnd(a[0])) for b in a[1:] if fnd(b) != fnd(a[0])]
if UF:
    for k, (nm, lab, exp) in list(pinexp.items()): pinexp[k] = (nm, lab, {fnd(x) for x in exp})
    res['dc_joined_ref_nets'] = sorted({'+'.join(sorted(n for n in UF.keys() | set(UF.values()) if fnd(n) == r)) for r in {fnd(x) for x in UF}})

# ---------------------------------------------------------------- per layout net
seen_ref = collections.defaultdict(list)     # ref net -> [top net]
pin_on = {}                                  # (inst, label) -> top net
nets = list(ctop.each_net())
for net in nets:
    for pr in net.each_subcircuit_pin():
        nm, lab, exp = pinexp[(pr.subcircuit().id(), pr.pin().id())]
        for x in lab: pin_on[(nm, x)] = net
def net_pins(net):
    out = []
    for pr in net.each_subcircuit_pin():
        nm, lab, exp = pinexp[(pr.subcircuit().id(), pr.pin().id())]
        out.append((pr, nm, lab, exp))
    return out
def net_bbox(net):
    b = db.Box()
    for n, r in LAYERS: b += l2n.shapes_of_net(net, r, False).bbox()
    return b

def locate_short(net, colors):
    """Grow every expected net's side over the top-level geometry of `net` (pin contacts seed it, vias and same-layer touch
    grow it; unlabelled box pins act as connectors). Return where two sides meet: the shapes and pin contacts at the
    minimum combined distance."""
    geo = {n: l2n.shapes_of_net(net, r, False).merged() for n, r in LAYERS}
    pins = net_pins(net)
    contact = []
    for pr, nm, lab, exp in pins:
        sh = l2n.shapes_of_pin(pr, db.ICplxTrans())
        d = {LID[k]: v for k, v in sh.items() if k in LID}
        contact.append((nm, lab, exp, d))
    def grow(color, limit=60):
        front = {n: db.Region() for n, _ in LAYERS}
        for nm, lab, exp, d in contact:
            if color in exp:
                for ln, r in d.items(): front[ln] += geo[ln].interacting(r)
        step = {}; reached = {n: db.Region() for n, _ in LAYERS}; k = 0
        used_pins = set()
        while k < limit and any(not r.is_empty() for r in front.values()):
            for n in front: front[n] = front[n] - reached[n]
            if all(r.is_empty() for r in front.values()): break
            for n in front:
                for p in front[n].each(): step.setdefault((n, p.to_s()), k)
                reached[n] += front[n]
            new = {n: db.Region() for n, _ in LAYERS}
            for a, b in CONN:
                if not front[a].is_empty(): new[b] += geo[b].interacting(front[a])
                if not front[b].is_empty(): new[a] += geo[a].interacting(front[b])
            for idx, (nm, lab, exp, d) in enumerate(contact):          # connector pins: unlabelled / unexpected
                if exp or idx in used_pins: continue
                if any(not front[ln].is_empty() and not front[ln].interacting(r).is_empty() for ln, r in d.items()):
                    used_pins.add(idx)
                    for ln, r in d.items(): new[ln] += geo[ln].interacting(r)
            front = new; k += 1
        return step, reached
    grown = {c: grow(c)[0] for c in sorted(colors)[:4]}
    out = []
    for i_, ca in enumerate(sorted(grown)):
        for cb in sorted(grown)[i_+1:]:
            out.append(pair(ca, cb, grown[ca], grown[cb], geo, contact))
    return out
def pair(ca, cb, sa, sb, geo, contact):
    cols = [ca, cb]
    bridge = []
    # (1) a pin expected on one side whose contact lies on geometry reached from the other side at distance 0
    for nm, lab, exp, d in contact:
        for me, other_step in ((cols[0], sb), (cols[1], sa)):
            if me not in exp: continue
            for ln, r in d.items():
                for p in geo[ln].interacting(r).each():
                    s = other_step.get((ln, p.to_s()))
                    if s is not None and s == 0:
                        e = dict(type='pin lands on the other net', inst=nm, labels=lab, expected=me, layer=ln,
                                 contact_um=ub((r & geo[ln].interacting(r)).bbox() if not (r & geo[ln]).is_empty() else r.bbox()))
                        if e not in bridge: bridge.append(e)
    # (2) shapes on the shortest path between the two sides
    both = [(sa[k]+sb[k], k) for k in sa if k in sb]
    if both:
        smin = min(s for s, k in both)
        chain = sorted((k for s, k in both if s == smin), key=lambda k: db.Polygon.from_s(k[1]).area())
        for ln, ps in chain[:8]:
            pg = db.Polygon.from_s(ps)
            bridge.append(dict(type='shape on the shortest path', layer=ln, steps=(sa[(ln, ps)], sb[(ln, ps)]),
                               area_um2=round(pg.area()*UM*UM, 3), bbox_um=ub(pg.bbox())))
    return dict(sides=cols, meet_steps=min((s for s, k in both), default=None), bridge=bridge[:16])

for net in nets:
    ps = net_pins(net)
    exp = collections.defaultdict(list)
    for pr, nm, lab, e in ps:
        for x in e: exp[x].append(f'{nm}.{"/".join(l for l in lab)}')
    for x in exp: seen_ref[x].append(net)
    internal = []
    for pr, nm, lab, e in ps:
        if e or not instname[pr.subcircuit().id()][1]: continue
        if len(exp) == 1 and internal_ok(next(iter(exp)), nm, lab): res.setdefault('internal_accepted', []).append(f'{nm}.{"|".join(lab)}'); continue
        sh = l2n.shapes_of_pin(pr, db.ICplxTrans())
        loc = [(LID[k], ub(v.bbox())) for k, v in sh.items() if k in LID and not v.is_empty()][:3]
        internal.append(dict(pin=f'{nm}.{("|".join(lab)) or "unlabelled"}', contact_um=loc))
    if len(exp) > 1:
        f = dict(kind='short', nets=sorted(exp), pins={k: (len(v), sorted(v)[:10]) for k, v in exp.items()}, where=ub(net_bbox(net)))
        if len(FIND) < 200:
            tl = time.time(); f['locate'] = locate_short(net, set(exp)); f['locate_s'] = round(time.time()-tl, 1)
        FIND.append(f)
    if internal and exp:
        FIND.append(dict(kind='internal', net=sorted(exp), pins=internal[:12]))
for rn, lst in seen_ref.items():
    if len(lst) > 1:
        pieces = []
        for net in lst:
            pins = [f'{nm}.{"/".join(lab)}' for pr, nm, lab, e in net_pins(net) if rn in e]
            pieces.append(dict(pins=len(pins), sample=sorted(pins)[:6], bbox_um=ub(net_bbox(net))))
        pieces.sort(key=lambda p: -p['pins'])
        FIND.append(dict(kind='open', net=rn, pieces=len(lst), detail=pieces[:12]))
# pins of bound instances not touched at all (no top net carries them) although the reference net has other pins
refpins = collections.defaultdict(list)
for name, pm in refx.items():
    for p, n in pm.items(): refpins[n].append((name, p))
bound_names = {v[0] for v in instname.values() if v[1]}
for n, lst in refpins.items():
    if n.startswith(('NC_', 'UNBOUND_')): continue
    have = [(a, p) for a, p in lst if a in bound_names and (a, p) in pin_on]
    miss = [(a, p) for a, p in lst if a in bound_names and (a, p) not in pin_on]
    if miss and (have or len(miss) > 1):
        FIND.append(dict(kind='missing', net=n, pins=[f'{a}.{p}' for a, p in miss][:20], connected=len(have)))
for nm in sorted(bound_names):            # implicit supply pins must be touched too (an unpowered macro is a finding)
    pins = ref[refmaster[nm]]['pins']
    miss = [sup for sup in SUPPLY if sup not in pins and (nm, sup) not in pin_on]
    if miss and refmaster[nm] in IMPLICIT_SUPPLY_MASTERS:
        FIND.append(dict(kind='missing', net='/'.join(miss), pins=[f'{nm}.{x}' for x in miss], connected=0))
# pad-ring supply cell counts against the reference
cnt_ref = collections.Counter(n for name, nets_, m in ref[top]['x'] if m.startswith('prov_supply') for n in nets_)
res['ring'] = dict(cells=dict(ring_cells), ref_supply_pads=dict(cnt_ref),
                   layout_supply_pads={'VDD': ring_cells.get('gf180mcu_fd_io__dvdd$1', 0)+ring_cells.get('gf180mcu_fd_io__dvdd', 0),
                                       'VSS': ring_cells.get('gf180mcu_fd_io__dvss$1', 0)+ring_cells.get('gf180mcu_fd_io__dvss', 0)})
for k in cnt_ref:
    if cnt_ref[k] != res['ring']['layout_supply_pads'].get(k):
        FIND.append(dict(kind='supply pad count', net=k, ref=cnt_ref[k], layout=res['ring']['layout_supply_pads'].get(k)))
missing_inst = sorted(n for n in refx if n not in bound_names and not refmaster[n].startswith('prov_supply'))
res.update(instances_bound=len(bound_names), ref_instances_not_bound=missing_inst, layout_cells_unbound=dict(unbound),
           pins_checked=sum(1 for v in pinexp.values() if v[2]), findings_by_kind=dict(collections.Counter(f['kind'] for f in FIND)),
           findings=FIND, total_s=round(time.time()-t0, 1))
res['pass'] = not FIND
json.dump(res, open(outdir+'/lvs_bb.json', 'w'), indent=1)
print(f"LVS-BB {top}: {'PASS' if res['pass'] else 'FAIL'} | {res['findings_by_kind']} | pins checked {res['pins_checked']} | bound {len(bound_names)} | {res['total_s']} s")
for f in FIND[:30]: print('  ', json.dumps(f)[:700])
sys.exit(0 if res['pass'] else 1)
