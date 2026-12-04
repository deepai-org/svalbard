# KLayout batch extractor & full-binding top LVS verifier for Chip-Killer Check K1 (VER-KL2).
# Runs inside the KLayout Docker container (invoked by run_k1.py).
#
# Parameters (-rd k=v):
#   gds          path to pt_chip_top.gds (inside container)
#   ref          path to reference SPICE netlist (inside container)
#   manifest     path to chip/manifest.json (inside container)
#   ports        path to JSON list of chip bond ports (inside container)
#   chip         rf | wired
#   out          output directory (inside container)
#   top          top cell name (default pt_chip_top)
#   threads      L2N threads (default 2)
#   seed_defect  optional negative control: none | disconnect_c_pin | unbind_provider_pad | non_bond_single_pin
#   dump_conn    if "1", also write extracted_conn.json (used by K9 or downstream audits)

import collections
import fnmatch
import json
import os
import sys
import time
import klayout.db as db

t0 = time.time()
G = dict(globals())

GDS = G['gds']
REF = G['ref']
MAN = G['manifest']
PORTS_PATH = G['ports']
CHIP = G['chip']
OUT = G['out']
TOP = G.get('top', 'pt_chip_top')
THREADS = int(G.get('threads', '2'))
SEED = G.get('seed_defect', 'none')
DUMP_CONN = G.get('dump_conn', '0') == '1'

os.makedirs(OUT, exist_ok=True)

FLAT_WRAPPERS = [
    'pt_pdn', 'pt_direct_land', 'pt_antdiode', 'pt_antdiode_s',
    'pt_top_wiring', 'pt_island_bar', 'VIA_*', 'via_*',
]
RING_CELL = 'retained_provider_ring'
PASSIVE_RING_CELLS = [
    'gf180mcu_fd_io__fill*',
    'gf180mcu_fd_io__cor*',
    '5LM_METAL_RAIL*',
]
PASSIVE_SHUTTLE_CELLS = [
    'sealring',
    'gf180mcu_ws_ip__*',
]
RAILMAP = {'DVDD': 'VDD', 'DVSS': 'VSS', 'VDD': 'VDD', 'VSS': 'VSS'}
DC_JOINED = {
    'pt_lna_deg': [('A', 'B')],
    'pt_lna_ind': [('A', 'B')],
    'pt_lc_qvco5': [('IN', 'IP'), ('QN', 'QP')],
}
# Explicitly tracked errata (real-but-survivable, NEVER silently dropped):
# PAD-15: pad_wire_tx p+ substrate taps on VSS without VSS text label (pt_wired)
KNOWN_INTERNAL_ERRATA = {
    ('VSS', 'pad_wire_tx', frozenset({'DNV0.SUB', 'DNV1.SUB'})): 'PAD-15',
    ('VSS', 'pad_wire_tx', frozenset({'DPV0.SUB', 'DPV1.SUB'})): 'PAD-15',
}
# PAD-19: pad_tlp VDD/VSS intentionally isolated test structure on pt_wired
KNOWN_FLOAT_ERRATA = {
    ('pad_tlp', 'VDD'): 'PAD-19',
    ('pad_tlp', 'VSS'): 'PAD-19',
} if CHIP == 'wired' else {}
# Standalone wafer-probe characterization cells with all NC pins (no top-level routing by design)
KNOWN_STANDALONE_NC_INSTS = {'char_rffet', 'char_rffet_open', 'char_rffet_short'}
IMPLICIT_SUPPLY_MASTERS = {'pt_digital_macro'}
SUPPLY_PINS = ('VDD', 'VSS')
UM = 1e-3


def read_spice(path):
    lines = []
    with open(path) as f:
        for ln in f:
            ln = ln.rstrip('\n')
            if ln.startswith('+') and lines:
                lines[-1] += ' ' + ln[1:]
            else:
                lines.append(ln)
    sub, cur = {}, None
    for ln in lines:
        s = ln.split('$')[0].strip()
        if not s or s[0] == '*':
            continue
        t = s.split()
        if t[0].lower() == '.subckt':
            cur = dict(pins=[p for p in t[2:] if '=' not in p], x=[])
            sub[t[1]] = cur
        elif t[0].lower() == '.ends':
            cur = None
        elif t[0][0] in 'xX' and cur is not None:
            pos = [p for p in t[1:] if '=' not in p]
            cur['x'].append((t[0][1:], pos[:-1], pos[-1]))
    return sub


def labels(net):
    return [x for x in (net.name or '').split(',') if x] if net is not None else []


def ub(b):
    if b.empty():
        return None
    return [round(b.left * UM, 2), round(b.bottom * UM, 2),
            round(b.right * UM, 2), round(b.top * UM, 2)]


def tkey(cn, tr, dbu):
    return (cn, int(round(tr.disp.x / dbu)), int(round(tr.disp.y / dbu)),
            int(round(tr.angle)) % 360, bool(tr.is_mirror()))


def mkey(cell, trans_s):
    t = db.Trans.from_s(trans_s)
    return (cell, int(t.disp.x), int(t.disp.y), (int(t.angle) * 90) % 360, bool(t.is_mirror()))


# ------------------------------------------------------------------ Load inputs
ref = read_spice(REF)
assert TOP in ref, f'{TOP} missing from {REF}'
man = json.load(open(MAN))
ports = set(json.load(open(PORTS_PATH)))

refx = {}
refmaster = {}
for name, nets, master in ref[TOP]['x']:
    pins = list(ref[master]['pins'])
    assert len(pins) == len(nets), f'pin count mismatch on {name} ({master})'
    pm = dict(zip(pins, nets))
    if master in IMPLICIT_SUPPLY_MASTERS:
        for sup in SUPPLY_PINS:
            pm.setdefault(sup, sup)
    refx[name] = pm
    refmaster[name] = master

# Load layout & flatten wiring wrappers + 1 level of provider ring
ly = db.Layout()
ly.read(GDS)
topc = ly.cell(TOP)
assert topc is not None, f'top cell {TOP} not in {GDS}'

for inst in list(topc.each_inst()):
    n = inst.cell.name
    if n == RING_CELL:
        inst.flatten(1)
    elif any(fnmatch.fnmatch(n, p) for p in FLAT_WRAPPERS):
        inst.flatten()
for inst in list(topc.each_inst()):
    if any(fnmatch.fnmatch(inst.cell.name, p) for p in FLAT_WRAPPERS):
        inst.flatten()

# Build full-transform manifest index
man_by_tkey = {}
man_by_name = {}
man_collisions = []
for i in man['instances']:
    man_by_name[i['name']] = i
    if i.get('cell'):
        k = mkey(i['cell'], i['trans'])
        if k in man_by_tkey:
            man_collisions.append([man_by_tkey[k]['name'], i['name'], list(k)])
        man_by_tkey[k] = i

# ------------------------------------------------------------------ Seeded defects (in-memory, zero temp GDS)
seed_info = {'mode': SEED, 'applied': False}
if SEED == 'disconnect_c_pin':
    # Pick a connected c_* pin on digital (c_aosc_en is present on both chips)
    target_pin = 'c_aosc_en'
    assert target_pin in refx['digital'] and not refx['digital'][target_pin].startswith('NC_'), \
        f'{target_pin} not connected on digital'
    dig_man = man_by_name['digital']
    dig_tr = db.Trans.from_s(dig_man['trans'])
    dig_cell = ly.cell(dig_man['cell'])
    cut_reg = db.Region()
    for ml in (34, 36, 42, 46, 81):
        pt_boxes = []
        for dt in (10, 0):
            li = ly.find_layer(ml, dt)
            if li is None:
                continue
            for sh in dig_cell.shapes(li).each():
                if sh.is_text() and sh.text_string == target_pin:
                    pt = sh.text.trans.disp
                    pt_boxes.append(db.Box(pt.x - 10, pt.y - 10, pt.x + 10, pt.y + 10))
        if not pt_boxes:
            continue
        li_m = ly.find_layer(ml, 0)
        if li_m is not None:
            mreg = db.Region(dig_cell.begin_shapes_rec(li_m))
            pin_sh = mreg.interacting(db.Region(pt_boxes))
            if not pin_sh.is_empty():
                cut_reg += pin_sh.transformed(dig_tr).sized(2000)
        for b in pt_boxes:
            cut_reg += db.Region(b.transformed(dig_tr).enlarged(2000, 2000))
    cut_reg.merge()
    assert not cut_reg.is_empty(), f'could not find label/metal for {target_pin} in pt_digital_macro'
    removed = 0
    for ml in (34, 36, 42, 46, 81, 35, 38, 40, 41):
        li = ly.find_layer(ml, 0)
        if li is None:
            continue
        reg = db.Region(topc.shapes(li))
        inter = reg.interacting(cut_reg)
        if not inter.is_empty():
            new_reg = reg - cut_reg
            topc.shapes(li).clear()
            topc.shapes(li).insert(new_reg)
            removed += inter.count()
    assert removed > 0, f'disconnect_c_pin cut 0 top-level shapes at {target_pin}'
    seed_info.update(applied=True, target_inst='digital', target_pin=target_pin,
                     cut_area_um2=round(cut_reg.area() * UM * UM, 2), shapes_cut=removed)
elif SEED == 'unbind_provider_pad':
    # Delete pad_por_bypass provider cell instance (io_bidir_16) in memory from topc
    target_inst = 'io_bidir_16'
    assert target_inst in man_by_name, f'{target_inst} not in manifest'
    tk = mkey(man_by_name[target_inst]['cell'], man_by_name[target_inst]['trans'])
    deleted = 0
    for inst in list(topc.each_inst()):
        k = (inst.cell.name, int(inst.trans.disp.x), int(inst.trans.disp.y),
             (int(inst.trans.angle) * 90) % 360, bool(inst.trans.is_mirror()))
        if k == tk:
            inst.delete()
            deleted += 1
    assert deleted == 1, f'expected 1 deletion for {target_inst}, got {deleted}'
    seed_info.update(applied=True, target_inst=target_inst, deleted_layout_insts=deleted)
elif SEED == 'non_bond_single_pin':
    # Mutate reference netlist in-memory: disconnect load end of a non-port signal net
    # (move digital.c_aosc_en to a fresh non-port single-pin net SEED_SINGLE_PIN_NET)
    target_pin = 'c_aosc_en'
    old_net = refx['digital'][target_pin]
    refx['digital'][target_pin] = 'SEED_SINGLE_PIN_NET'
    seed_info.update(applied=True, target_inst='digital', target_pin=target_pin,
                     old_net=old_net, injected_single_pin_net='SEED_SINGLE_PIN_NET')
elif SEED != 'none':
    raise ValueError(f'Unknown seed_defect: {SEED}')

# ------------------------------------------------------------------ Physical instance binding check (ALL topc.each_inst)
phys_bound = {}             # inst name -> dict(cell, trans)
phys_passive_ring = collections.Counter()
phys_passive_shuttle = collections.Counter()
phys_unbound = []           # layout instances not in manifest and not passive

for inst in topc.each_inst():
    cn = inst.cell.name
    tr = inst.trans
    k = (cn, int(tr.disp.x), int(tr.disp.y), (int(tr.angle) * 90) % 360, bool(tr.is_mirror()))
    mi = man_by_tkey.get(k)
    if mi is not None:
        nm = mi['name']
        if nm in phys_bound:
            phys_unbound.append(dict(cell=cn, trans=str(tr), reason=f'duplicate physical match for {nm}'))
        else:
            phys_bound[nm] = dict(cell=cn, trans=str(tr), kind=mi.get('kind'))
    elif any(fnmatch.fnmatch(cn, p) for p in PASSIVE_RING_CELLS):
        phys_passive_ring[cn] += 1
    elif any(fnmatch.fnmatch(cn, p) for p in PASSIVE_SHUTTLE_CELLS):
        phys_passive_shuttle[cn] += 1
    else:
        phys_unbound.append(dict(cell=cn, trans=str(tr), reason='not in manifest and not passive'))

ref_inst_set = set(refx.keys())
man_inst_set = set(man_by_name.keys())
phys_bound_set = set(phys_bound.keys())
ref_not_phys_bound = sorted(ref_inst_set - phys_bound_set)
phys_not_in_ref = sorted(phys_bound_set - ref_inst_set)

# ------------------------------------------------------------------ Hierarchical metal/via extraction (L2N)
l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, topc, []))
l2n.threads = THREADS

def poly(l, d, n):
    return l2n.make_polygon_layer(ly.layer(l, d), n)

M = [poly(34, 0, 'm1'), poly(36, 0, 'm2'), poly(42, 0, 'm3'), poly(46, 0, 'm4'), poly(81, 0, 'm5')]
V = [poly(35, 0, 'v1'), poly(38, 0, 'v2'), poly(40, 0, 'v3')]
v4 = poly(41, 0, 'v4')
ft = poly(75, 0, 'fusetop')
v4mim = v4 & ft
v4std = v4 - ft
l2n.register(v4mim, 'v4mim')
l2n.register(v4std, 'v4std')
for x in M + V + [ft, v4mim, v4std]:
    l2n.connect(x)
for k in range(3):
    l2n.connect(M[k], V[k])
    l2n.connect(V[k], M[k + 1])
l2n.connect(M[3], v4std)
l2n.connect(v4std, M[4])
l2n.connect(M[4], v4mim)
l2n.connect(v4mim, ft)
for k, (l, n) in enumerate(((34, 'm1'), (36, 'm2'), (42, 'm3'), (46, 'm4'), (81, 'm5'))):
    for d in (10, 0):
        l2n.connect(M[k], l2n.make_text_layer(ly.layer(l, d), f'{n}_t{d}'))

l2n.extract_netlist()
nl = l2n.netlist()
ctop = nl.circuit_by_name(TOP)
t_ext = time.time() - t0

LAYERS = [
    ('m1', M[0]), ('v1', V[0]), ('m2', M[1]), ('v2', V[1]), ('m3', M[2]),
    ('v3', V[2]), ('m4', M[3]), ('v4', v4std), ('m5', M[4]), ('v4mim', v4mim), ('mimtop', ft),
]
LID = {l2n.layer_of(r): n for n, r in LAYERS}

# ------------------------------------------------------------------ Subcircuit binding & pin expectations
FIND_P0 = []
FIND_ERRATA = []

pinexp = {}          # (sc.id(), pin.id()) -> (inst_name, [labels], expected_ref_nets_set, nc_pins_list)
sc_meta = {}         # sc.id() -> (name, is_bound_ref, is_passive_ring)
l2n_bound_names = set()
l2n_unbound_cells = collections.Counter()
joined_by_design = []
joined_bad = []

for sc in ctop.each_subcircuit():
    c = sc.circuit_ref()
    cn = c.name
    tr = sc.trans
    k = tkey(cn, tr, ly.dbu)
    mi = man_by_tkey.get(k)
    is_passive_ring = any(fnmatch.fnmatch(cn, p) for p in PASSIVE_RING_CELLS)
    is_passive_shuttle = any(fnmatch.fnmatch(cn, p) for p in PASSIVE_SHUTTLE_CELLS)
    if mi is not None and mi['name'] in refx:
        nm = mi['name']
        emap = refx[nm]
        sc_meta[sc.id()] = (nm, True, False)
        l2n_bound_names.add(nm)
    elif is_passive_ring:
        nm = f'{cn}@{round(tr.disp.x * UM, 1)},{round(tr.disp.y * UM, 1)}'
        emap = RAILMAP
        sc_meta[sc.id()] = (nm, False, True)
    elif is_passive_shuttle:
        nm = f'{cn}@{round(tr.disp.x * UM, 1)},{round(tr.disp.y * UM, 1)}'
        emap = {}
        sc_meta[sc.id()] = (nm, False, False)
    else:
        nm = f'<{cn}>@{round(tr.disp.x * UM, 1)},{round(tr.disp.y * UM, 1)}'
        emap = None
        sc_meta[sc.id()] = (nm, False, False)
        l2n_unbound_cells[cn] += 1

    for p in c.each_pin():
        lab = labels(c.net_for_pin(p.id()))
        if emap is None:
            pinexp[(sc.id(), p.id())] = (nm, lab, set(), [])
            continue
        exp = set()
        nc_labs = []
        for x in lab:
            if x in emap:
                rn = emap[x]
                if rn.startswith('NC_'):
                    nc_labs.append((x, rn))
                else:
                    exp.add(rn)
        pinexp[(sc.id(), p.id())] = (nm, lab, exp, nc_labs)
        if sc_meta[sc.id()][1] and len(exp) > 1:
            pins_in = sorted(x for x in lab if x in emap and not emap[x].startswith('NC_'))
            ok = any({a, b} <= set(pins_in) for a, b in DC_JOINED.get(refmaster.get(nm), [])) and len(pins_in) == 2
            rec = dict(inst=nm, master=refmaster.get(nm), pins=pins_in, nets=sorted(exp))
            if ok:
                joined_by_design.append(rec)
            else:
                joined_bad.append(rec)

for j in joined_bad:
    FIND_P0.append(dict(kind='joined_inside_block', **j))

# Merge DC-joined reference nets (inductors/tanks)
UF = {}
def fnd(x):
    while UF.get(x, x) != x:
        x = UF[x]
    return x

for j in joined_by_design:
    a = sorted(j['nets'])
    for b in a[1:]:
        if fnd(b) != fnd(a[0]):
            UF[fnd(b)] = fnd(a[0])

if UF:
    for k_, (nm, lab, exp, nc_labs) in list(pinexp.items()):
        pinexp[k_] = (nm, lab, {fnd(x) for x in exp}, nc_labs)
    dc_joined_groups = sorted({
        '+'.join(sorted(n for n in UF.keys() | set(UF.values()) if fnd(n) == r))
        for r in {fnd(x) for x in UF}
    })
else:
    dc_joined_groups = []

# ------------------------------------------------------------------ Map layout nets
def net_pins(net):
    out = []
    for pr in net.each_subcircuit_pin():
        scid = pr.subcircuit().id()
        pid = pr.pin().id()
        nm, lab, exp, nc_labs = pinexp[(scid, pid)]
        out.append((pr, scid, nm, lab, exp, nc_labs))
    return out

def net_bbox(net):
    b = db.Box()
    for _, r in LAYERS:
        b += l2n.shapes_of_net(net, r, False).bbox()
    return b

seen_ref = collections.defaultdict(list)     # merged ref net -> [layout net]
pin_on = {}                                  # (inst, pin_label) -> layout net
nc_pin_touched = []
layout_nets = list(ctop.each_net())

extracted_conn_nets = {}                     # optional dump for K9
extracted_pin_to_net = {}                    # optional dump for K9

for idx, net in enumerate(layout_nets):
    ps = net_pins(net)
    exp_map = collections.defaultdict(list)
    bound_members = []
    internal_bad = []
    nc_members = []

    for pr, scid, nm, lab, exp, nc_labs in ps:
        is_bound = sc_meta[scid][1]
        for x in exp:
            exp_map[x].append(f'{nm}.{"/".join(lab)}')
        if is_bound:
            for x in lab:
                pin_on[(nm, x)] = net
                bound_members.append((nm, x))
            if nc_labs:
                nc_members.append((nm, nc_labs))
            if not exp and not nc_labs:
                # Top-level metal touched unlabelled or non-pin metal of a bound block
                if len(exp_map) == 0:
                    pass  # re-evaluated below once exp_map is complete
                internal_bad.append((pr, nm, lab))

    for x in exp_map:
        seen_ref[x].append(net)

    # Check shorts (multiple expected ref nets on one layout net)
    if len(exp_map) > 1:
        FIND_P0.append(dict(
            kind='short',
            nets=sorted(exp_map),
            pins={k: [len(v), sorted(v)[:10]] for k, v in exp_map.items()},
            bbox_um=ub(net_bbox(net)),
        ))

    # Check internal landings on bound blocks
    if internal_bad:
        exp_names = sorted(exp_map)
        for pr, nm, lab in internal_bad:
            err_id = KNOWN_INTERNAL_ERRATA.get((exp_names[0], nm, frozenset(lab))) if len(exp_names) == 1 else None
            sh = l2n.shapes_of_pin(pr, db.ICplxTrans())
            loc = [(LID[k_], ub(v.bbox())) for k_, v in sh.items() if k_ in LID and not v.is_empty()][:3]
            rec = dict(
                net=exp_names,
                pin=f'{nm}.{"|".join(lab) if lab else "unlabelled"}',
                contact_um=loc,
            )
            if err_id:
                FIND_ERRATA.append(dict(kind='internal_accepted', erratum=err_id,
                                        reason='pad_txpad p+ substrate tap on VSS missing VSS label', **rec))
            else:
                FIND_P0.append(dict(kind='internal', **rec))

    # Check NC pins shorted to any other pin/net
    if nc_members:
        # If layout net has >1 subcircuit pin (anything else touching an NC pin) or any expected net
        if len(ps) > 1 or exp_map:
            FIND_P0.append(dict(
                kind='nc_pin_short',
                nc_pins=[f'{nm}.{x}({rn})' for nm, nl_ in nc_members for x, rn in nl_],
                touched_ref_nets=sorted(exp_map),
                total_pins_on_net=len(ps),
                bbox_um=ub(net_bbox(net)),
            ))

    # Check stray layout nets (bound pins touched, but zero expected ref nets and zero NC pins)
    if bound_members and not exp_map and not nc_members and not internal_bad:
        FIND_P0.append(dict(
            kind='stray_layout_net',
            pins=sorted(f'{a}.{b}' for a, b in bound_members)[:12],
            bbox_um=ub(net_bbox(net)),
        ))

    if DUMP_CONN and (bound_members or exp_map):
        nid = f'L{idx}'
        extracted_conn_nets[nid] = dict(
            expected_ref_nets=sorted(exp_map),
            pins=sorted(set(f'{a}.{b}' for a, b in bound_members)),
        )
        for a, b in set(bound_members):
            extracted_pin_to_net[f'{a}.{b}'] = dict(layout_net=nid, expected_ref_nets=sorted(exp_map))

# ------------------------------------------------------------------ Check split nets (opens with pieces > 1)
for rn, lst in sorted(seen_ref.items()):
    if len(lst) > 1:
        pieces = []
        for net in lst:
            pins = [f'{nm}.{"/".join(lab)}' for _, _, nm, lab, e, _ in net_pins(net) if rn in e]
            pieces.append(dict(pins=len(pins), sample=sorted(pins)[:8], bbox_um=ub(net_bbox(net))))
        pieces.sort(key=lambda p: -p['pins'])
        FIND_P0.append(dict(kind='open_split', net=rn, pieces=len(lst), detail=pieces[:12]))

# ------------------------------------------------------------------ Build merged reference nets & check missing pins + single-pin nets
refpins = collections.defaultdict(list)
nc_ref_count = 0
unbound_ref_pins = []
for name, pm in refx.items():
    for p, n in pm.items():
        if n.startswith('NC_'):
            nc_ref_count += 1
            continue
        if n.startswith('UNBOUND_'):
            unbound_ref_pins.append(f'{name}.{p}')
            continue
        refpins[fnd(n)].append((name, p))

if unbound_ref_pins:
    FIND_P0.append(dict(kind='unbound_ref_pins', count=len(unbound_ref_pins), pins=sorted(unbound_ref_pins)[:20]))

single_pin_port_nets = []
single_pin_non_port_nets = []
multi_pin_nets_checked = 0
pins_verified_connected = 0

for rn, lst in sorted(refpins.items()):
    if len(lst) == 1:
        inst_nm, pin_nm = lst[0]
        if rn in ports:
            single_pin_port_nets.append(dict(net=rn, pin=f'{inst_nm}.{pin_nm}'))
        else:
            single_pin_non_port_nets.append(dict(net=rn, pin=f'{inst_nm}.{pin_nm}'))
            FIND_P0.append(dict(kind='non_bond_single_pin_net', net=rn, pin=f'{inst_nm}.{pin_nm}'))
        continue

    multi_pin_nets_checked += 1
    have = [(a, p) for a, p in lst if (a, p) in pin_on]
    miss = [(a, p) for a, p in lst if (a, p) not in pin_on]
    pins_verified_connected += len(have)

    real_miss = []
    for a, p in miss:
        err_id = KNOWN_FLOAT_ERRATA.get((a, p))
        if err_id:
            # Verify it is truly isolated (not on any layout net)
            FIND_ERRATA.append(dict(
                kind='intentional_float_pin',
                erratum=err_id,
                net=rn,
                pin=f'{a}.{p}',
                isolated=True,
                reason='pad_tlp VDD/VSS floating test structure (isolated from rails and grid)',
            ))
        else:
            real_miss.append((a, p))

    if real_miss:
        FIND_P0.append(dict(
            kind='open_missing_pin',
            net=rn,
            missing_pins=[f'{a}.{p}' for a, p in sorted(real_miss)],
            connected_count=len(have),
            expected_count=len(lst),
        ))

# ------------------------------------------------------------------ Check physical vs L2N instance binding completeness
if man_collisions:
    FIND_P0.append(dict(kind='manifest_transform_collision', collisions=man_collisions))
if ref_not_phys_bound:
    FIND_P0.append(dict(kind='unbound_ref_instances', count=len(ref_not_phys_bound), instances=ref_not_phys_bound))
if phys_not_in_ref:
    FIND_P0.append(dict(kind='extra_phys_instances_not_in_ref', count=len(phys_not_in_ref), instances=phys_not_in_ref))
if phys_unbound:
    FIND_P0.append(dict(kind='unbound_layout_instances', count=len(phys_unbound), instances=phys_unbound[:20]))
if l2n_unbound_cells:
    FIND_P0.append(dict(kind='unbound_l2n_subcircuits', cells=dict(l2n_unbound_cells)))

# Check instances physically present in GDS whose L2N subcircuit had 0 touched pins
phys_zero_pin_l2n = sorted(phys_bound_set - l2n_bound_names)
for nm in phys_zero_pin_l2n:
    # Allowed only if all pins are NC_ (char_rffet*) OR bond-port + KNOWN_FLOAT_ERRATA (pad_tlp)
    pm = refx.get(nm, {})
    non_nc_non_port_non_err = [
        (p, n) for p, n in pm.items()
        if not n.startswith('NC_') and n not in ports and (nm, p) not in KNOWN_FLOAT_ERRATA
    ]
    if non_nc_non_port_non_err:
        FIND_P0.append(dict(
            kind='untouched_instance_with_connected_pins',
            inst=nm,
            pins=[f'{p}->{n}' for p, n in non_nc_non_port_non_err],
        ))

# ------------------------------------------------------------------ Specific coverage audits (provider pads, digital c_*/s_*/supply)
prov_insts = sorted(i['name'] for i in man['instances'] if i.get('kind') == 'provider')
prov_pins_checked = 0
prov_pins_missing = []
for nm in prov_insts:
    if nm not in refx:
        continue
    for p, n in refx[nm].items():
        if n.startswith('NC_') or (n in ports and len(refpins.get(fnd(n), [])) == 1):
            continue
        prov_pins_checked += 1
        if (nm, p) not in pin_on:
            prov_pins_missing.append(f'{nm}.{p}({n})')

dig_pm = refx.get('digital', {})
dig_c_total = sum(1 for p in dig_pm if p.startswith('c_'))
dig_c_connected = sum(1 for p, n in dig_pm.items() if p.startswith('c_') and not n.startswith('NC_'))
dig_c_verified = sum(1 for p, n in dig_pm.items() if p.startswith('c_') and not n.startswith('NC_') and ('digital', p) in pin_on)
dig_c_nc = sum(1 for p, n in dig_pm.items() if p.startswith('c_') and n.startswith('NC_'))
dig_s_total = sum(1 for p in dig_pm if p.startswith('s_'))
dig_s_verified = sum(1 for p, n in dig_pm.items() if p.startswith('s_') and not n.startswith('NC_') and ('digital', p) in pin_on)
dig_vdd_ok = ('digital', 'VDD') in pin_on and pin_on[('digital', 'VDD')] in seen_ref.get('VDD', [])
dig_vss_ok = ('digital', 'VSS') in pin_on and pin_on[('digital', 'VSS')] in seen_ref.get('VSS', [])
if not dig_vdd_ok:
    FIND_P0.append(dict(kind='digital_supply_missing', pin='digital.VDD'))
if not dig_vss_ok:
    FIND_P0.append(dict(kind='digital_supply_missing', pin='digital.VSS'))

# ------------------------------------------------------------------ Write outputs
res = dict(
    chip=CHIP,
    gds=GDS,
    top=TOP,
    seed_defect=seed_info,
    pass_=len(FIND_P0) == 0,
    extract_s=round(t_ext, 1),
    total_s=round(time.time() - t0, 1),
    counts=dict(
        ref_instances=len(ref_inst_set),
        manifest_instances=len(man_inst_set),
        phys_bound_instances=len(phys_bound_set),
        l2n_active_bound_instances=len(l2n_bound_names),
        phys_zero_pin_l2n_instances=phys_zero_pin_l2n,
        provider_pad_instances=len(prov_insts),
        provider_pad_pins_verified=prov_pins_checked - len(prov_pins_missing),
        provider_pad_pins_expected=prov_pins_checked,
        passive_ring_cells=dict(phys_passive_ring),
        passive_shuttle_cells=dict(phys_passive_shuttle),
        ref_nets_merged_non_nc=len(refpins),
        multi_pin_nets_checked=multi_pin_nets_checked,
        single_pin_port_nets=len(single_pin_port_nets),
        single_pin_non_port_nets=len(single_pin_non_port_nets),
        nc_pins_total=nc_ref_count,
        layout_nets_extracted=len(layout_nets),
        pins_verified_connected=pins_verified_connected,
        digital_c_total=dig_c_total,
        digital_c_connected=dig_c_connected,
        digital_c_verified=dig_c_verified,
        digital_c_nc_isolated=dig_c_nc,
        digital_s_total=dig_s_total,
        digital_s_verified=dig_s_verified,
        digital_vdd_verified=dig_vdd_ok,
        digital_vss_verified=dig_vss_ok,
        p0_findings=len(FIND_P0),
        errata_findings=len(FIND_ERRATA),
    ),
    dc_joined_ref_nets=dc_joined_groups,
    single_pin_port_nets=single_pin_port_nets,
    findings_by_kind=dict(collections.Counter(f['kind'] for f in FIND_P0)),
    p0_findings=FIND_P0,
    errata_findings=FIND_ERRATA,
)

with open(os.path.join(OUT, 'k1_extract.json'), 'w') as f:
    json.dump(res, f, indent=2)

if DUMP_CONN:
    with open(os.path.join(OUT, 'extracted_conn.json'), 'w') as f:
        json.dump(dict(
            chip=CHIP,
            gds=GDS,
            ref_pins=refx,
            ref_masters=refmaster,
            nets=extracted_conn_nets,
            pin_to_net=extracted_pin_to_net,
        ), f, indent=1)

print(f"K1-EXTRACT {CHIP} (seed={SEED}): {'PASS' if res['pass_'] else 'FAIL'} | "
      f"bound={len(phys_bound_set)}/{len(ref_inst_set)} (prov={len(prov_insts)}) | "
      f"nets={multi_pin_nets_checked} multi + {len(single_pin_port_nets)} port + {len(single_pin_non_port_nets)} non-port | "
      f"pins={pins_verified_connected} | c_*={dig_c_verified}/{dig_c_connected} s_*={dig_s_verified}/{dig_s_total} | "
      f"P0={len(FIND_P0)} errata={len(FIND_ERRATA)} | {res['total_s']}s")
for f_ in FIND_P0[:10]:
    print('  P0:', json.dumps(f_)[:300])
for e_ in FIND_ERRATA[:10]:
    print('  ERRATUM:', json.dumps(e_)[:300])
sys.exit(0 if res['pass_'] else 1)
