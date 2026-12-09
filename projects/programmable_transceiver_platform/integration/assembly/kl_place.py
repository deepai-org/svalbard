# Stage `place` (tool image, KLayout python):  tool.sh <chip> python3 /asm/kl_place.py
# Inputs  /run/ring.gds, pads.json, masters.json, lef/ (stage abstract), floorplan.json (stage floorplan), the chip conn.
# Outputs /run/placed.gds   ring + pads + every block (real GDS, or a placeholder cell named like the master) + the power grid
#         /run/lef/<placeholder>.lef, /run/lef/pt_pdn.lef   placeholder abstracts; the grid as one macro whose pins are the
#                                                         hook points of the block supply pins
#         /run/design.def, /run/nets.json, /run/place.json (manifest, hook table, unconnectable pins)
# Power grid (spec/power-delivery.md G1/G2/G8): core ring VDD (outer) + VSS (inner), 2 x 14 um on Metal4 + Metal5, following
# the free core boundary round the pad families; mesh of VDD/VSS pairs at 70 um pitch, 10.5 um each (15 % per net and
# layer), Metal4 horizontal, Metal5 vertical, cut where a block draws Metal4/5 (2 um spacing) and over no-route-over blocks;
# Via4 at every same-net crossing; supply pads tied to the ring with Metal2 stubs and Via2/Via3 stacks. Block VDD / VSS pins
# reach the grid through `hook` nets that the router draws (one 20 um piece of the nearest same-net strap per pin).
import json, os, sys, collections, math
import klayout.db as db
sys.path.insert(0, '/asm')
import common as C
import island_trunks as TRK

CHIP = os.environ['CHIP']; R = '/repo/'
um = lambda v: int(round(v*1000)); fu = lambda v: v/1000.0
inst, ports, masters = C.load(CHIP)
FP = json.load(open('/run/floorplan.json')); PADS = json.load(open('/run/pads.json')); MJ = json.load(open('/run/masters.json'))
ly = db.Layout(); ly.dbu = 0.001; ly.read('/run/ring.gds'); top = ly.cell('pt_chip_top')
LI = {n: ly.layer(*d) for n, d, l, v in C.METALS}; LL = {n: ly.layer(*l) for n, d, l, v in C.METALS}
VIA = {'Via2': ly.layer(38, 0), 'Via3': ly.layer(40, 0), 'Via4': ly.layer(41, 0)}
L_BND = ly.layer(0, 0)
man = dict(chip=CHIP, blocks={}, placeholders={}, notes=[], hooks=[], unconnectable=[], single_pin_nets=[])

# ------------------------------------------------------------------------------------------- centres for pin sides
centre = {}
for n, b in FP['blocks'].items(): r = b['rect']; centre[n] = ((r[0]+r[2])/2, (r[1]+r[3])/2)
for n, v in PADS['pads'].items(): r = v['footprint'][0]; centre[n] = ((r[0]+r[2])/2, (r[1]+r[3])/2)
site_xy = {s: ((v['bbox'][0]+v['bbox'][2])/2, (v['bbox'][1]+v['bbox'][3])/2) for s, v in PADS['io'].items()}
PSITES = C.provider_sites(inst, C.bond(CHIP)) if C.KH_CONN else []      # provider cell per bond site, every core pin on a net or a VDD / VSS tie
for r_ in PSITES: centre.setdefault(r_['inst'], site_xy[r_['site']])
prov = [] if C.KH_CONN else C.provider_pins(inst, C.bond(CHIP))
for i, p, s, iop in prov: centre.setdefault(i, site_xy[s])
nets = collections.defaultdict(list)
for n, i in inst.items():
    for p, (k, net) in i['pins'].items():
        if net != '-': nets[net].append((n, p))
SUP = {'VDD', 'VSS'}

# ------------------------------------------------------------------------------------------- placeholders
def edge_pins(n, w, h, pins):
    """pin side by direction to the other ends of its net; evenly spread per side, ordered along the side"""
    c0 = centre[n]; side = collections.defaultdict(list)
    for p in pins:
        net = inst[n]['pins'].get(p, ('', '-'))[1]
        others = [centre[o] for o, q in nets.get(net, []) if o != n and o in centre] if net not in {'-'} | SUP else []
        if others:
            tx = sum(o[0] for o in others)/len(others); ty = sum(o[1] for o in others)/len(others)
        else: tx, ty = c0[0], c0[1]-1
        dx, dy = (tx-c0[0])/max(w, 1), (ty-c0[1])/max(h, 1)
        s = ('E' if dx > 0 else 'W') if abs(dx) > abs(dy) else ('N' if dy > 0 else 'S')
        side[s].append((p, tx if s in 'NS' else ty))
    out = {}
    cap = {s: int(((w if s in 'NS' else h)-4)/1.68) for s in 'NSEW'}
    order = 'NESW'
    for s in order:                     # overflow to the next side
        while len(side[s]) > cap[s]:
            nxt = order[(order.index(s)+1) % 4]; side[nxt].append(side[s].pop())
    for s, lst in side.items():
        lst.sort(key=lambda t: t[1]); L = (w if s in 'NS' else h); k = len(lst)
        for j, (p, _) in enumerate(lst):
            t = round((2+(L-4)*(j+0.5)/k)/0.01)*0.01        # 10 nm grid (manufacturing grid 5 nm)
            wd = 2.0 if inst[n]['pins'].get(p, ('', ''))[1] in SUP or str(inst[n]['pins'].get(p, ('', ''))[1]).startswith(('RAIL_', 'VREG_', 'VDD_')) else 0.56
            if s == 'N': out[p] = ('Metal2', [t-wd/2, h-1.4, t+wd/2, h])
            if s == 'S': out[p] = ('Metal2', [t-wd/2, 0, t+wd/2, 1.4])
            if s == 'E': out[p] = ('Metal3', [w-1.4, t-wd/2, w, t+wd/2])
            if s == 'W': out[p] = ('Metal3', [0, t-wd/2, 1.4, t+wd/2])
    return out

def write_lef(key, w, h, pins, full_upto):
    Lr = [f'MACRO {key}', '  CLASS BLOCK ;', '  ORIGIN 0 0 ;', f'  FOREIGN {key} 0 0 ;', f'  SIZE {w:.3f} BY {h:.3f} ;', '  SYMMETRY X Y R90 ;']
    for p, (ln, r) in sorted(pins.items()):
        Lr += [f'  PIN {p}', '    DIRECTION INOUT ;', '    USE SIGNAL ;', '    PORT', f'      LAYER {ln} ; RECT {r[0]:.3f} {r[1]:.3f} {r[2]:.3f} {r[3]:.3f} ;', '    END', f'  END {p}']
    Lr.append('  OBS')
    for ln, *_ in C.METALS[:full_upto]:
        reg = db.Region(db.Box(0, 0, um(w), um(h))) - db.Region([db.Box(*[um(v) for v in r]).enlarged(um(0.6), um(0.6)) for p, (l2, r) in pins.items() if l2 == ln])
        Lr.append(f'    LAYER {ln} ;')
        for poly in reg.merged().each():
            for t in poly.decompose_trapezoids(1):
                b = t.bbox(); Lr.append(f'      RECT {fu(b.left):.3f} {fu(b.bottom):.3f} {fu(b.right):.3f} {fu(b.top):.3f} ;')
    Lr += ['  END', f'END {key}', '']
    open(f'/run/lef/{key}.lef', 'w').write('\n'.join(Lr))

ph_cells = {}
def placeholder(n, m, w, h):
    if m in ph_cells: return ph_cells[m]
    w, h = round(w, 2), round(h, 2)
    pins = [] if m == 'decap' else (C.master_pins(masters, m) or list(inst[n]['pins']))
    pp = edge_pins(n, w, h, pins) if pins else {}
    c = ly.create_cell(m); c.shapes(L_BND).insert(db.Box(0, 0, um(w), um(h)))
    c.shapes(L_BND).insert(db.Text('PLACEHOLDER '+m, db.Trans(db.Vector(um(1), um(1)))))
    for p, (ln, r) in pp.items():
        b = db.Box(*[um(v) for v in r]); c.shapes(LI[ln]).insert(b); c.shapes(LL[ln]).insert(db.Text(p, db.Trans(b.center())))
    full = 5 if m in C.NO_OVER else 4 if m == 'pt_digital_macro' else 2 if m == 'decap' else 3     # decap tile: MOS + local wiring on Metal1-2
    write_lef(m, w, h, pp, full)
    ph_cells[m] = (c, w, h, pp)
    MJ[m] = dict(w=w, h=h, origin=[0, 0], pins={p: [v] for p, v in pp.items()}, kind='placeholder', full_obs=full == 5)
    man['placeholders'][m] = dict(w=w, h=h, pins=len(pp), first_instance=n)
    return ph_cells[m]

# ------------------------------------------------------------------------------------------- blocks
imported = {}
def import_cell(m):
    if m in imported: return imported[m]
    src = db.Layout(); src.read(R+MJ[m]['gds']); c = src.cell(MJ[m]['cell'])
    t = ly.create_cell(m); t.copy_tree(c); imported[m] = t
    return t

comps = []          # (name, macro, x, y, orient)
# KLayout rotation/mirror -> DEF orientation
ORIENT = {'r0': 'N', 'r90': 'W', 'r180': 'S', 'r270': 'E', 'm0': 'FS', 'm90': 'FN', 'm45': 'FW', 'm135': 'FE'}   # checked in OpenDB: FW = (y, x)
ORIENT_INV = {v: k for k, v in ORIENT.items()}
booked = {}
import decap_blk as DB
DCELLS = {}; man['decap_cells'] = {}
# decap cells stacked edge to edge (packer halo 0): with an odd row count a cell's bottom rail is VSS and its top rail VDD, so
# the Metal1 rails of an abutting pair touch VDD to VSS (plan-rf25e LVS: decap_bank_04 / _05 / _06 joined VDD and VSS).
# A cell sitting on another decap cell's top edge takes the mirror (M0) whenever that makes its bottom rail the net of the top
# rail below; abutting side by side needs the same orientation and row origin (rails meet same net to same net)
_drect = {n_: b_['rect'] for n_, b_ in FP['blocks'].items() if b_['master'] == 'decap'}
DECAP_MX = {}
for n_ in sorted(_drect, key=lambda k_: _drect[k_][1]):
    r_ = _drect[n_]; ny_ = int((r_[3]-r_[1]) // DB.TILE + 1e-6); below_ = None
    for m_, q_ in _drect.items():
        if m_ != n_ and abs(q_[3]-r_[1]) < 0.5 and min(q_[2], r_[2]) - max(q_[0], r_[0]) > 1: below_ = m_
    if below_ is None: DECAP_MX[n_] = False; continue
    nyb_ = int((_drect[below_][3]-_drect[below_][1]) // DB.TILE + 1e-6)
    top_below_ = ('VDD' if nyb_ % 2 else 'VSS') if not DECAP_MX[below_] else 'VSS'
    DECAP_MX[n_] = (top_below_ == 'VDD') and ny_ % 2 == 1
man['decap_mirrored'] = sorted(k_ for k_, v_ in DECAP_MX.items() if v_)
# final-LVS gate (coordinator-B rule-3 review): decap cells may abut only where their touching rails are the same net.
# Edge nets per cell: bottom VSS / top (VDD if ny odd else VSS), swapped by the FS mirror; side by side the rows must share
# the origin and orientation (rails meet rail to rail)
def _dedge(n_):
    r_ = _drect[n_]; ny_ = int((r_[3]-r_[1]) // DB.TILE + 1e-6); top_ = 'VDD' if ny_ % 2 else 'VSS'
    return (top_, 'VSS') if DECAP_MX.get(n_) else ('VSS', top_)      # (bottom, top)
man['decap_abut_bad'] = []
for a_ in _drect:
    for b_ in _drect:
        if a_ >= b_: continue
        p_, q_ = _drect[a_], _drect[b_]
        xo_ = min(p_[2], q_[2]) - max(p_[0], q_[0]); yo_ = min(p_[3], q_[3]) - max(p_[1], q_[1])
        if xo_ > 0 and abs(p_[3]-q_[1]) < 0.5 and _dedge(a_)[1] != _dedge(b_)[0]: man['decap_abut_bad'].append([a_, b_, 'stack'])
        if xo_ > 0 and abs(q_[3]-p_[1]) < 0.5 and _dedge(b_)[1] != _dedge(a_)[0]: man['decap_abut_bad'].append([b_, a_, 'stack'])
        if yo_ > 0 and (abs(p_[2]-q_[0]) < 0.5 or abs(q_[2]-p_[0]) < 0.5) and (abs(p_[1]-q_[1]) > 0.01 or DECAP_MX.get(a_) != DECAP_MX.get(b_)):
            man['decap_abut_bad'].append([a_, b_, 'side'])
for n, b in FP['blocks'].items():
    m = b['master']; r = b['rect']; W, H = r[2]-r[0], r[3]-r[1]
    if n not in inst and m != 'decap':          # ledger booking without a conn instance (future block): kept free of wiring below Metal4
        booked[n] = r; continue
    cname = m
    if m == 'decap':        # real MOS decap array (decap_blk.py), drawn in the planned outline, placed R0 (rails horizontal)
        cname = f'pt_decap_{int(round(W))}x{int(round(H))}'
        if cname not in DCELLS:
            c_, pins_, info_ = DB.build(ly, cname, W, H); DB.write_lef(f'/run/lef/{cname}.lef', cname, W, H, pins_)
            DCELLS[cname] = (c_, pins_, info_)
            MJ[cname] = dict(w=W, h=H, origin=[0, 0], pins={p_: [[l_, r_] for l_, r_ in v_] for p_, v_ in pins_.items()}, kind='decap_array', full_obs=False)
            man['decap_cells'][cname] = info_
        c = DCELLS[cname][0]; bb = c.bbox(); kind = 'decap_array'; rot = False; b = dict(b, orient='FS' if DECAP_MX.get(n) else None)
    elif MJ.get(m, {}).get('gds') and MJ[m].get('w'):
        c = import_cell(m); bb = c.bbox(); kind = MJ[m]['kind']
        w, h = bb.width(), bb.height()
        if abs(fu(w)-W) < 0.2 and abs(fu(h)-H) < 0.2: rot = False
        elif abs(fu(h)-W) < 0.2 and abs(fu(w)-H) < 0.2: rot = True
        else: man['notes'].append(f'{n}: cell {fu(w)} x {fu(h)} vs rect {W:.1f} x {H:.1f}'); rot = b['rot']
    else:
        c, w0, h0, pp = placeholder(n, m, W, H)       # cell drawn in the first instance's orientation
        bb = c.bbox(); rot = not (abs(w0-W) < 0.05 and abs(h0-H) < 0.05); kind = 'placeholder'
    X, Y = um(r[0])//10*10, um(r[1])//10*10          # placement on the 10 nm grid
    o_ = b.get('orient')       # floorplan plan (PLAN_FP=1): any DEF orientation of a real cell; else R0 / R90 from the outline
    if o_ and kind != 'placeholder':
        t0 = db.Trans.from_s(ORIENT_INV[o_] + ' 0,0'); g0 = t0*bb
        tr = db.Trans(db.Vector(X-g0.left, Y-g0.bottom))*t0
        if abs(fu(g0.width())-W) > 0.2 or abs(fu(g0.height())-H) > 0.2: man['notes'].append(f'{n}: orient {o_} gives {fu(g0.width())} x {fu(g0.height())} vs rect {W:.1f} x {H:.1f}')
    else:
        o_ = 'W' if rot else 'N'
        tr = db.Trans(db.Trans.R90, db.Vector(X+bb.top, Y-bb.left)) if rot else db.Trans(db.Trans.R0, db.Vector(X-bb.left, Y-bb.bottom))
    top.insert(db.CellInstArray(c.cell_index(), tr))
    got = tr*bb
    man['blocks'][n] = dict(master=m, kind=kind, trans=str(tr), bbox=[fu(got.left), fu(got.bottom), fu(got.right), fu(got.top)], in_conn=b['in_conn'])
    if cname != m: man['blocks'][n]['cell'] = cname
    comps.append((n, cname, fu(got.left), fu(got.bottom), o_))
for n, v in PADS['pads'].items():
    t = db.Trans.from_s(v['trans']); m = v['master']; o = MJ[m]['origin']
    # DEF location = lower-left of the placed outline; orientation from the transformation
    orient = ORIENT[str(t).split()[0]]
    comps.append((n, m, v['bbox'][0], v['bbox'][1], orient))
iomap = {}
for s, v in PADS['io'].items():
    m = 'gf180mcu_fd_io__'+v['cell'].split('gf180mcu_fd_io__')[-1] if 'gf180mcu_fd_io__' in v['cell'] else v['cell']
    if m not in MJ or not MJ[m].get('w'): continue
    t = db.Trans.from_s(v['trans'])
    orient = ORIENT[str(t).split()[0]]
    nm = 'io_'+s.replace('[', '_').replace('].pad', '').replace('.pad', '')
    iomap[s] = nm; comps.append((nm, m, v['bbox'][0], v['bbox'][1], orient))

# ------------------------------------------------------------------------------------------- power grid
pdn = ly.create_cell('pt_pdn')
W_, G_ = C.RING_W, C.RING_GAP
inner = db.Region(db.Box(um(C.IO_INNER+2), um(C.IO_INNER+2), um(C.DIE[2]-C.IO_INNER-2), um(C.DIE[3]-C.IO_INNER-2)))
padreg = db.Region([db.Box(*[um(x) for x in r]).enlarged(um(2), um(2)) for v in PADS['pads'].values() for r in v['footprint']]).merged()
free = (inner - padreg).merged()
ring = {'VDD': (free - free.sized(-um(W_))).merged(), 'VSS': (free.sized(-um(W_+G_)) - free.sized(-um(2*W_+G_))).merged()}
reach = {'VDD': free.sized(-um(1)), 'VSS': free.sized(-um(W_+G_+1))}
# what the straps must avoid, per layer
noover = db.Region([db.Box(*[um(x) for x in b['bbox']]).enlarged(um(8), um(8)) for n, b in man['blocks'].items() if b['master'] in C.NO_OVER])
blkmetal = {}
for ln in ('Metal4', 'Metal5'):
    reg = db.Region()
    for i in top.each_inst():
        if i.cell.name in ('retained_provider_ring', 'pt_pdn') or i.cell.name.startswith(('gf180mcu_ws', 'sealring')): continue
        reg += db.Region(i.cell.begin_shapes_rec(LI[ln])).transformed(i.trans)
    blkmetal[ln] = reg.merged().sized(um(2.5)).merged()
digi = man['blocks'].get('digital', {}).get('bbox')
blk4 = blkmetal['Metal4'] + (db.Region(db.Box(*[um(x) for x in digi]).enlarged(um(2), um(2))) if digi else db.Region())
avoid = {'Metal4': (blk4 + noover + padreg.sized(um(3))).merged(), 'Metal5': (blkmetal['Metal5'] + noover + padreg.sized(um(3))).merged()}
# pad openings (Pad 37/0) of every placed cell, stock, custom and test / characterisation pads: nothing but the pad's own
# stack under an opening (CUP.1a, wedge bonding). Grid straps avoid them on Metal4 / Metal5 (so no Via4 either) and the
# router gets an all-layer blockage (precheck CUP audit, plan-rf13: 18 pt_char_rffet* openings over pt_pdn Metal4 / Via4)
_op = db.Region()
for i in top.each_inst():
    if i.cell.name in ('pt_pdn',): continue
    _op += db.Region(i.cell.begin_shapes_rec(ly.layer(37, 0))).transformed(i.trans)
PAD_OPEN = _op.merged().sized(um(1.0)).merged()
man['pad_openings'] = PAD_OPEN.count()
for ln in ('Metal4', 'Metal5'): avoid[ln] = (avoid[ln] + PAD_OPEN).merged()
def pin_shapes_die0(n, p):
    m = man['blocks'][n]['master']; t = db.Trans.from_s(man['blocks'][n]['trans']); info = MJ.get(m, {}); o = info.get('origin', [0, 0])
    return [(ln, t*db.Box(um(r[0]+o[0]), um(r[1]+o[1]), um(r[2]+o[0]), um(r[3]+o[1]))) for ln, r in info.get('pins', {}).get(p, [])]
# signal-pin windows: the grid's Metal4 keeps 3 um off every block signal pin on Metal1-3, and its Metal5 off every signal
# pin on Metal4, so the router can step up out of the pin (CHAR_RN_LNA / RAIL_rf_rx shorted into the Metal4 grid over
# atb_leaf NODE pins, 2026-11-24)
_pinwin = {'Metal4': db.Region(), 'Metal5': db.Region()}
for net_, users_ in (nets.items() if C.PIN_WINDOWS.get(CHIP) else []):
    if net_ in ('VDD', 'VSS'): continue
    for n_, p_ in users_:
        if n_ not in man['blocks'] or man['blocks'][n_]['master'] == 'decap': continue
        for ln_, b_ in pin_shapes_die0(n_, p_):
            if ln_ in ('Metal1', 'Metal2', 'Metal3'): _pinwin['Metal4'].insert(b_.enlarged(um(3), um(3)))
            elif ln_ == 'Metal4': _pinwin['Metal5'].insert(b_.enlarged(um(3), um(3)))
            elif ln_ == 'Metal5': _pinwin['Metal4'].insert(b_.enlarged(um(3), um(3)))      # HS_TERM_TRIM[2] into the Metal4 grid under a Metal5 pin
avoid['Metal4'] = (avoid['Metal4'] + _pinwin['Metal4']).merged(); avoid['Metal5'] = (avoid['Metal5'] + _pinwin['Metal5']).merged()
man['pin_windows_mm2'] = {k: round(v.merged().area()/1e12, 4) for k, v in _pinwin.items()}
import lo_island as LOI
LOI.reserve(globals())      # VDD_LO decap island (common.LO_ISLAND): grid gives way, VDD_LO rows join the bars
bars = []          # island supply bars (common.ISLAND_BARS)
for bd in ([] if getattr(C, 'ISLAND_BARS_OFF', False) else C.ISLAND_BARS.get(CHIP, [])):
    reg = db.Region([db.Box(*[um(v) for v in r]) for r in bd['rects']]).merged()
    if bd.get('lo_island'): reg = LOI.bar_region(globals(), None)
    m4 = db.Region()
    if bd.get('rel') and bd['rel'][0] in man['blocks']:
        bx_, by_ = man['blocks'][bd['rel'][0]]['bbox'][:2]
        bw_ = man['blocks'][bd['rel'][0]]['bbox']
        for ln_, r_ in bd['rel'][1]:
            if isinstance(r_, str) and r_.startswith('pin:'):     # the named pin's shapes + 5 um (any orientation)
                for _l, _b in pin_shapes_die0(bd['rel'][0], r_[4:]): reg += db.Region(_b.enlarged(um(5), um(5)))
                continue
            if r_ == 'bbox': r_ = (0.0, 0.0, bw_[2]-bw_[0], bw_[3]-bw_[1])      # the whole outline, any orientation
            b_ = db.Box(um(bx_+r_[0]), um(by_+r_[1]), um(bx_+r_[2]), um(by_+r_[3]))
            if ln_ == 'Metal5': reg += db.Region(b_)
            else: m4 += db.Region(b_)
        reg = reg.merged()
    # same-net Metal5 of the listed cells (the polygons over their pin, e.g. the isw VISL plate) is joined, not cut
    same = db.Region(); other = db.Region(); cells_ = db.Region(); tie_ = db.Region()
    for i_, p_ in bd['vias']:
        b_ = man['blocks'][i_]; c_ = ly.cell(b_['master']); t_ = db.Trans.from_s(b_['trans'])
        m5 = db.Region(c_.begin_shapes_rec(LI['Metal5'])).merged().transformed(t_)
        pins_ = db.Region([b for ln, b in pin_shapes_die0(i_, p_)])
        # same net = Metal5 joined to the pin's Metal4 by the cell's own Via4 (an xy overlap alone also catches the other
        # plate where the VDD and VISL fingers interleave over the pin strips: that joined VDD to VISL, 2026-11-23)
        v4 = db.Region(c_.begin_shapes_rec(ly.layer(41, 0))).transformed(t_) & pins_
        m5j = m5.interacting(v4)
        same += m5j; other += m5 - m5j
        cells_ += db.Region(db.Box(*[um(v) for v in b_['bbox']]))
    # cut: every other block's Metal5 (2.5 um), and the listed cells' other-net Metal5 (2.5 um); their same-net Metal5 is joined
    if bd.get('tie_merge') and bd['tie_merge'][0] in man['blocks']:      # same-net Metal5 ties of a block (e.g. the east island column)
        st_ = C.STAGED.get(CHIP, {}).get(bd['tie_merge'][0], {}); rp_ = R+st_.get('report', '')
        if os.path.isfile(rp_):
            ties_ = json.load(open(rp_)).get('ties', {}).get('VDD', {}); bx_, by_ = man['blocks'][bd['tie_merge'][0]]['bbox'][:2]
            for tn_ in bd['tie_merge'][1]:
                if tn_ in ties_: t_ = ties_[tn_]; tb_ = db.Region(db.Box(um(bx_+t_[0]), um(by_+t_[2]), um(bx_+t_[1]), um(by_+t_[3]))); same += tb_; tie_ += tb_
    cut = ((blkmetal['Metal5'] - cells_.sized(um(2.5))) + other.sized(um(2.5))) - same.sized(um(2.5)) + (other.sized(um(2.5)))
    reg = (reg - cut - padreg.sized(um(3)) - (ring['VDD'] + ring['VSS']).sized(um(2.5))).merged() + (same & reg.sized(um(50)))   # never on the core ring
    if bd.get('tie_merge') and not tie_.is_empty():
        # bridge (fp-wired 2026-11-27): the cut above leaves the bar 2.5 um off the block's Metal5, so the merged tie strip
        # (wiredtx east_island) did not touch the bar: LVS by name had RAIL_wired_tx in 2 pieces (wiredtx VDD alone). Grow the
        # tie and the bar towards each other in x only (tie y range kept: nothing above / below the block) and add the overlap
        # only the block ties (not the listed cells' VISL plates: growing those reached the isw VDD plate, fpw-9 RAIL_wired_tx
        # joined VDD), and never within 2.5 um of other-net Metal5
        br_ = (tie_.sized(um(3.0), 0) & reg.sized(um(3.0), 0)) - other.sized(um(2.5)) - (blkmetal['Metal5'] - tie_.sized(um(3.0), 0)).sized(um(2.5))
        # as 4 um tabs every 20 um (fpw-16 preroute: a full-height bridge merged the bar with wiredtx's 29.65 um east column into
        # Metal5 wider than 30 um, MSLOT5.1, and its ends left 0.2 um notches, MT.2a); tab edges on the bar's own y edges
        bb_ = br_.bbox(); tabs_ = db.Region()
        y_ = bb_.bottom + um(2.0)
        while y_ + um(4.0) <= bb_.top - um(2.0):
            tabs_.insert(db.Box(bb_.left, y_, bb_.right, y_ + um(4.0))); y_ += um(20.0)
        # between the tabs the bar keeps 2.5 um off the block's Metal5 and the tie strip is not drawn (fpw-17 preroute: a 0.2 um
        # tie-to-bar gap between tabs = MT.2a x 29)
        tb_ = (br_ & tabs_).snapped(10, 10)
        blk5_ = blkmetal['Metal5'] & db.Region(bb_.enlarged(um(5.0), um(5.0)))
        reg = ((reg - tie_ - (blk5_.sized(um(2.5)) - tb_.sized(um(0.6), 0))) + tb_).merged()
    for i_, p_ in bd['vias']:       # the bar keeps 3 um off the listed cells' other pins (PG / EN joined RAIL_wired_cap, 2026-11-24)
        for pn_ in MJ.get(man['blocks'][i_]['master'], {}).get('pins', {}):
            if pn_ != p_ and pn_ not in ('VDD', 'VSS'):
                for ln_, b_ in pin_shapes_die0(i_, pn_): reg -= db.Region(b_.enlarged(um(3), um(3)))
    reg = (reg - noover).merged()      # never over the no-route-over (RF) blocks
    reg = reg.sized(-um(0.25)).sized(um(0.25)).merged()      # MT.1 (0.44 um): no slivers left by the cuts (plan-rf25j preroute: VDD_LO bar 0.38 um strips)
    reg = db.Region([p for p in reg.each() if p.area() > um(20)*um(20)])
    # MSLOT5 (Metal5 wider than 30 um): slot marks (81/3) drawn with the bar below (_slots), after its Via4
    bars.append(dict(bd, region=reg, m4=m4, merged=not same.is_empty()))
    avoid['Metal4'] = (avoid['Metal4'] + m4.sized(um(2.5))).merged()
    avoid['Metal5'] = (avoid['Metal5'] + reg.sized(um(2.5))).merged()
if os.environ.get('TRUNKS', '0') == '1': TRK.build(globals())      # island supply trunks (island_trunks.py, TRUNK_DEFAULT nets; TRUNK_NETS=a,b overrides); off by default: both v0 chips were built without them
if os.environ.get('PLATES', '1') == '1': TRK.reserve(globals())      # plate landing corridors kept free of grid straps (island_trunks.py)
PITCH, SW = 70.0, float(os.environ.get('STRAP_W', '10.5'))   # G1 15 % nominal; wider per region from strap_widths.json
core = C.CORE
straps = {('VDD', 'Metal4'): db.Region(), ('VSS', 'Metal4'): db.Region(), ('VDD', 'Metal5'): db.Region(), ('VSS', 'Metal5'): db.Region()}
# strap directions (coordinator 2026-11-26, GRID_SWAP=1 default): Metal4 vertical and Metal5 horizontal, along the tech-LEF
# preferred directions, so signal Metal4 / Metal5 run between the straps; GRID_SWAP=0 is the old G1 (Metal4 horizontal)
GRID_SWAP = os.environ.get('GRID_SWAP', '1') == '1'
HL, VL = ('Metal5', 'Metal4') if GRID_SWAP else ('Metal4', 'Metal5')
# horizontal strap phase: with the swap the VDD rows sit on the macro's Metal5 VDD pin rows (DG9-29/30: 5 um pins, 70 um
# per net), so each macro VDD pin strap continues straight into a grid VDD strap
Y0 = core[1]+10
if GRID_SWAP and digi:
    _pv = sorted(b.center().y for ln_, b in pin_shapes_die0('digital', 'VDD') if ln_ == 'Metal5')
    if _pv: Y0 = fu(_pv[0]) - 5.25 - math.floor((fu(_pv[0]) - 5.25 - core[1]) / PITCH) * PITCH
man['grid'] = dict(swap=GRID_SWAP, horizontal=HL, vertical=VL, y0=round(Y0, 3))
# strap width per core region (3 x 3: rows S/M/N, columns W/C/E, as in pdn_regions_pct): strap_widths.json
# {"<chip>": {"default": um, "SE": um, ...}}, set from the power owner's IR/EM answer (PDS-8); the strap axis stays on
# the 70 um pitch, so pieces of different width meet on the region border. The default is STRAP_W (10.5 um).
SWJ = json.load(open('/asm/strap_widths.json')).get(CHIP, {}) if os.path.exists('/asm/strap_widths.json') else {}
SW = float(SWJ.get('default', SW))
def cells3():
    for i, cx in enumerate('WCE'):
        for j, ry in enumerate('SMN'):
            x0 = round(core[0]+(core[2]-core[0])*i/3); x1 = round(core[0]+(core[2]-core[0])*(i+1)/3)      # 1 um grid
            y0 = round(core[1]+(core[3]-core[1])*j/3); y1 = round(core[1]+(core[3]-core[1])*(j+1)/3)
            # outer cells reach the die edge so the straps still meet the core ring
            yield ry+cx, (0 if i == 0 else x0, 0 if j == 0 else y0, C.DIE[2] if i == 2 else x1, C.DIE[3] if j == 2 else y1)
for key, (x0, y0, x1, y1) in cells3():
    w = float(SWJ.get(key, SW)); cell = db.Region(db.Box(um(x0), um(y0), um(x1), um(y1)))
    y = Y0
    while y+PITCH <= core[3]+PITCH/2:
        for net, off in (('VDD', 0.0), ('VSS', PITCH/2)):
            c = y+off+5.25
            if c+w/2 <= core[3]: straps[(net, HL)] += db.Region(db.Box(0, um(c-w/2), um(C.DIE[2]), um(c+w/2))) & cell
        y += PITCH
    x = core[0]+10
    while x+PITCH <= core[2]+PITCH/2:
        for net, off in (('VDD', 0.0), ('VSS', PITCH/2)):
            c = x+off+5.25
            if c+w/2 <= core[2]: straps[(net, VL)] += db.Region(db.Box(um(c-w/2), 0, um(c+w/2), um(C.DIE[3]))) & cell
        x += PITCH
man['strap_widths'] = dict(SWJ, default=SW)
# pieces of one strap from two width regions meet on the region border with a step: the narrow piece is centred on the axis
# and stops at the cell edge 0.07 um short of the wide piece's edge (fpw-32 precheck MT.2a x 2 / MT.2b at y 1857.93 / 1858):
# close sub-0.3 um gaps within each net and layer
# STRAP_CLOSE: default on for pt_wired (v0 built with it), off for pt_rf (v0 built without it)
if os.environ.get('STRAP_CLOSE', '1' if CHIP == 'wired' else '0') == '1':
    for k_ in straps: straps[k_] = straps[k_].merged().sized(um(0.15)).sized(-um(0.15)).merged()
# staged blocks with a strap-width rule over them (ptrim r12: a 16-22 um strap would reach its VDD_WIRE_SW strap)
for n_, v_ in C.STAGED.get(CHIP, {}).items():
    if v_.get('strap_w') and n_ in man['blocks']:
        bb_ = db.Box(*[um(x) for x in man['blocks'][n_]['bbox']]).enlarged(um(3), um(3)); box_ = db.Region(bb_)
        for key_ in list(straps):
            if key_[1] != VL: continue
            keep_ = straps[key_] - box_; thin_ = db.Region()
            for p_ in (straps[key_] & box_).each():
                b_ = p_.bbox(); cx_ = b_.center().x; hw_ = um(v_['strap_w'])//2
                thin_.insert(db.Box(cx_-hw_, b_.bottom, cx_+hw_, b_.top))
            straps[key_] = (keep_ + thin_).merged()
raw_straps = {k: v.dup() for k, v in straps.items()}
for (net, ln), reg in straps.items():
    reg = (reg & reach[net]) - avoid[ln] - (ring['VSS' if net == 'VDD' else 'VDD'] if net == 'VSS' else db.Region())
    keep = db.Region([p for p in reg.merged().each() if p.area() >= um(10.5)*um(20)])
    straps[(net, ln)] = keep
for e_ in (C.GRID_STITCH.get(CHIP, []) if os.environ.get('PLAN_FP', '1') != '1' else C.GRID_STITCH_PLAN.get(CHIP, [])):      # common.GRID_STITCH (packer floorplan) / GRID_STITCH_PLAN (plan)
    net_, ln_, r_ = e_[:3]; over_ = len(e_) > 3 and e_[3] == 'over_noover'
    if GRID_SWAP: ln_ = {'Metal4': 'Metal5', 'Metal5': 'Metal4'}[ln_]      # stitch bars follow the horizontal layer
    # 'over_noover': a ground stitch that may run inside a no-route-over halo (the 8 um round NO_OVER blocks); never over
    # the block outline itself, block metal, pad openings or pin windows (pll_tx VSS: the 10 um gap above pt_pll_ring_core)
    av_ = (avoid[ln_] - noover + (blkmetal[ln_] + PAD_OPEN + _pinwin[ln_]) + db.Region([db.Box(*[um(x) for x in b['bbox']]) for b in man['blocks'].values() if b['master'] in C.NO_OVER])).merged() if over_ else avoid[ln_]
    st_ = (db.Region(db.Box(*[um(v) for v in r_])) - av_ - db.Region([q for o_, l2_ in straps if o_ != net_ and l2_ == ln_ for q in straps[(o_, l2_)].sized(um(2.5)).each()])).merged()      # never onto another net's strap (fpw-20)
    man.setdefault('grid_stitch', []).append(dict(net=net_, layer=ln_, rect=list(r_), kept_um2=round(st_.area()/1e6)))
    _sb_ = db.Region(db.Box(*[um(v) for v in r_]))
    man['grid_stitch'][-1]['why'] = dict(blk=round((_sb_ & blkmetal[ln_]).area()/1e6), noover=round((_sb_ & noover).area()/1e6), pad_open=round((_sb_ & PAD_OPEN).area()/1e6), pinwin=round((_sb_ & _pinwin[ln_]).area()/1e6), avoid=round((_sb_ & avoid[ln_]).area()/1e6),
        blk_owners=sorted({n for n, b in man['blocks'].items() if not (db.Region(db.Box(*[um(x) for x in b['bbox']])).sized(um(3)) & _sb_).is_empty()}))
    straps[(net_, ln_)] = (straps[(net_, ln_)] + db.Region([q for q in st_.each() if q.area() >= um(4)*um(20)])).merged()
# digital macro supply (PDS-25 finding 1): the grid never reached the macro's PDN. Digital's macros carry horizontal Metal5
# VDD / VSS straps as LEF pins (5 um, 70 um pitch per net, Via4 inside the macro; coordinator 2026-11-25): the top level draws
# Metal5 exactly over each such pin and carries it MSTRAP_EXT um out through both macro edges, where Via4 onto the same-net
# Metal4 strap joins the grid (the vertical Metal5 straps give way in that zone). No top-level Via4 over the macro.
# Older macros (vertical Metal4 stripes only): horizontal Metal5 straps on the Metal4 strap tracks with Via4 onto the stripes.
# man['macro_supply'] is the check (place prints MACRO SUPPLY OPEN; run.sh lvs repeats it): LVS by name cannot see it.
MSTRAP_EXT = 30.0
MSTRAP_W = 10.0      # top-level width of a macro supply strap outside the outline (PDS-25)
macro_vias = []
if digi and GRID_SWAP:
    # swapped grid: no top-level grid over the macro (it draws its own Metal4 / Metal5); each macro Metal5 pin strap is drawn
    # at pin width through the outline edge and out to MSTRAP_REACH um, where it meets the vertical Metal4 straps of the same
    # net (Via4 at every crossing). The horizontal Metal5 grid rows are cut in that zone; the VDD rows line up with the VDD pin
    # rows (Y0), so VDD runs on at full width beyond the zone, VSS ends at its last crossing.
    mb_ = db.Box(*[um(v) for v in digi])
    # reach per side: to the farther of the nearest VDD / VSS vertical Metal4 strap that spans the macro rows, plus the via
    # landing; the horizontal grid rows give way only in that zone
    def _reach(side_):
        r_ = 0
        for net in ('VDD', 'VSS'):
            d_ = [ (mb_.left - q.bbox().right) if side_ < 0 else (q.bbox().left - mb_.right) for q in straps[(net, 'Metal4')].each()
                   if q.bbox().bottom <= mb_.bottom and q.bbox().top >= mb_.top - um(20) and ((q.bbox().right < mb_.left) if side_ < 0 else (q.bbox().left > mb_.right))]
            d_ = [d for d in d_ if d >= 0]
            r_ = max(r_, (min(d_) + um(SW) + um(1)) if d_ else um(100))
        return min(r_, um(100))
    REACH_ = {-1: _reach(-1), 1: _reach(1)}
    man['macro_strap_reach_um'] = {str(k): fu(v) for k, v in REACH_.items()}
    MSTRAP_REACH = 100.0
    for side_ in (-1, 1):
        z_ = db.Box(mb_.left-REACH_[side_], mb_.bottom-um(6), mb_.left, mb_.top) if side_ < 0 else db.Box(mb_.right, mb_.bottom-um(6), mb_.right+REACH_[side_], mb_.top)
        for net in ('VDD', 'VSS'): straps[(net, 'Metal5')] = (straps[(net, 'Metal5')] - db.Region(z_).sized(um(0), um(0))).merged()
    for net in ('VDD', 'VSS'): straps[(net, 'Metal5')] = (straps[(net, 'Metal5')] - db.Region(mb_).sized(um(2.5))).merged()
    for net in ('VDD', 'VSS'):
        p5_ = [b for ln_, b in pin_shapes_die0('digital', net) if ln_ == 'Metal5']
        ends_ = []; ext_ = db.Region()
        for b in p5_:
            ne_ = 0
            for side_ in (-1, 1):
                rch_ = REACH_[side_] - (0 if net == 'VDD' else um(6))      # VSS stops 6 um short of the full-width VDD row
                e_ = db.Box(mb_.left-rch_, b.bottom, b.left, b.top) if side_ < 0 else db.Box(b.right, b.bottom, mb_.right+rch_, b.top)
                inside_ = db.Box(mb_.left, b.bottom, b.left, b.top) if side_ < 0 else db.Box(b.right, b.bottom, mb_.right, b.top)
                oth_ = 'VSS' if net == 'VDD' else 'VDD'
                out_ = (db.Region(e_) - db.Region(mb_)) - (avoid['Metal5'] - db.Region(mb_.enlarged(um(3), um(0)))) - ring.get(oth_, db.Region()).sized(um(2))
                # keep the part joined to the outline edge
                out_ = out_.interacting(db.Region(db.Box(mb_.left-um(1), b.bottom, mb_.left, b.top) if side_ < 0 else db.Box(mb_.right, b.bottom, mb_.right+um(1), b.top)))
                hit_ = out_ & straps[(net, 'Metal4')]
                if hit_.is_empty(): man.setdefault('macro_supply_open', []).append([net, side_, fu(b.bottom), 'no same-net Metal4 strap within reach']); continue
                if inside_.width() > 0: ext_ += db.Region(inside_)
                ext_ += out_; ne_ += 1
            ends_.append(ne_)
        straps[(net, 'Metal5')] = (straps[(net, 'Metal5')] + ext_).merged()
        man.setdefault('macro_supply', {})[net] = dict(kind='metal5 pins, swapped grid', stripes=len(p5_), joined=sum(1 for e in ends_ if e == 2),
                                                      one_end=sum(1 for e in ends_ if e == 1), via4=-1)
elif digi:
    mb_ = db.Box(*[um(v) for v in digi]); zone_ = db.Region(mb_.enlarged(um(MSTRAP_EXT), um(3)))
    _m5pins = any(ln_ == 'Metal5' for n_ in ('VDD', 'VSS') for ln_, b in pin_shapes_die0('digital', n_))
    for net in ('VDD', 'VSS'):
        straps[(net, 'Metal5')] = (straps[(net, 'Metal5')] - (db.Region(mb_) if _m5pins else zone_).sized(um(2.5))).merged()
    for net in ('VDD', 'VSS'):
        p5_ = [b for ln_, b in pin_shapes_die0('digital', net) if ln_ == 'Metal5']
        p4_ = db.Region([b for ln_, b in pin_shapes_die0('digital', net) if ln_ == 'Metal4'])
        if p5_:
            # each pin strap runs out on Metal5 to the nearest same-net vertical Metal5 grid strap on either side that spans
            # its height; the other net's vertical straps in between are cut round it (they stay joined by their Via4 onto the
            # Metal4 straps); a block / window in the way leaves that end open (counted)
            ends_ = []; hz_ = db.Region(p5_)
            other_ = 'VSS' if net == 'VDD' else 'VDD'
            o5_ = [b for ln_, b in pin_shapes_die0('digital', other_) if ln_ == 'Metal5']
            for b in p5_:
                ne_ = 0
                for side_ in (-1, 1):
                    best_ = None
                    for q in straps[(net, 'Metal5')].each():
                        qb_ = q.bbox()
                        if qb_.bottom > b.bottom or qb_.top < b.top: continue
                        if side_ < 0 and qb_.right < mb_.left - um(3): d_ = mb_.left - qb_.right
                        elif side_ > 0 and qb_.left > mb_.right + um(3): d_ = qb_.left - mb_.right
                        else: continue
                        if d_ < um(100) and (best_ is None or d_ < best_[0]): best_ = (d_, qb_)
                    if best_ is None: man.setdefault('macro_supply_open', []).append([net, side_, fu(b.bottom), 'no same-net vertical strap within 100 um']); continue
                    qb_ = best_[1]
                    # outside the outline the strap is MSTRAP_W wide, widened away from the nearest other-net pin strap (the
                    # macro's VDD / VSS straps sit 1.7 um apart); inside, the 5 um pin is bridged to the outline at its own width
                    up_ = min((ob.bottom - b.top for ob in o5_ if ob.bottom >= b.top), default=um(1e4)) > min((b.bottom - ob.top for ob in o5_ if ob.top <= b.bottom), default=um(1e4))
                    lo_, hi_ = (b.bottom, max(b.top, b.bottom + um(MSTRAP_W))) if up_ else (min(b.bottom, b.top - um(MSTRAP_W)), b.top)
                    e_ = db.Box(qb_.left, lo_, mb_.left, hi_) if side_ < 0 else db.Box(mb_.right, lo_, qb_.right, hi_)
                    br_ = db.Box(mb_.left, b.bottom, b.left, b.top) if side_ < 0 else db.Box(b.right, b.bottom, mb_.right, b.top)
                    if br_.width() > 0: hz_ += db.Region(br_)
                    if not (db.Region(e_) & (avoid['Metal5'] - db.Region(mb_.enlarged(um(3), um(0))))).is_empty():
                        man.setdefault('macro_supply_open', []).append([net, side_, fu(b.bottom), 'blocked', fu(qb_.left)]); continue
                    hz_ += db.Region(e_); ne_ += 1
                    straps[(other_, 'Metal5')] = (straps[(other_, 'Metal5')] - db.Region(e_).sized(um(1.5))).merged()      # 1.5 um: the macro's own VDD / VSS straps are 1.7 apart
                ends_.append(ne_)
            hz_ = hz_.merged()
            straps[(net, 'Metal5')] = (straps[(net, 'Metal5')] + hz_).merged()
            man.setdefault('macro_supply', {})[net] = dict(kind='metal5 pins', stripes=len(p5_), joined=sum(1 for e in ends_ if e == 2),
                                                          one_end=sum(1 for e in ends_ if e == 1), via4=-1)
        else:
            tr_ = db.Region()
            for poly in raw_straps[(net, 'Metal4')].each():
                b_ = poly.bbox()
                if b_.top < mb_.bottom or b_.bottom > mb_.top: continue
                tr_.insert(db.Box(mb_.left-um(MSTRAP_EXT), b_.bottom, mb_.right+um(MSTRAP_EXT), b_.top))
            tr_ = (tr_.merged() & db.Region(db.Box(mb_.left-um(MSTRAP_EXT), mb_.bottom+um(1), mb_.right+um(MSTRAP_EXT), mb_.top-um(1))))
            tr_ = (tr_ - avoid['Metal5']).merged()        # macro / block Metal5 (2.5 um), no-route-over, pin windows, pads, bars
            hz_ = db.Region([q for q in tr_.each() if q.area() >= um(10)*um(10)])
            straps[(net, 'Metal5')] = (straps[(net, 'Metal5')] + hz_).merged()
            macro_vias.append((net, (p4_ & hz_).merged()))
            man.setdefault('macro_supply', {})[net] = dict(kind='metal4 stripes', stripes=p4_.count(), joined=p4_.interacting((p4_ & hz_).merged().sized(-um(0.4))).count(),
                                                          crossings=(p4_ & hz_).merged().count(), strap_pieces=hz_.count())
# island strap regions (coordinator 2026-11-24: island rails sized for their current, not 1 um routes): inside the box round
# an island's switch and its loads (+40 um), the grid VDD straps become that island's rail (RAIL_<island>, same width,
# Via4 at its own crossings); the loads' rail pins and the switch VISL hook to them like VDD pins hook to the grid. Smaller
# islands claim first; a 3 um gap separates a rail strap from the VDD straps round it. RAIL_wired_tx keeps its bar.
ISL = sorted({n for n in nets if n.startswith('RAIL_')} - {bd['net'] for bd in bars}) if os.environ.get('ISLAND_STRAPS') == '1' else []   # experimental, off: rails fragment (see README)
isl_box = {}
for net in ISL:
    mem = [man['blocks'][n]['bbox'] for n, p in nets[net] if n in man['blocks'] and man['blocks'][n]['master'] != 'decap']
    if len(mem) < 2: continue
    # region = each member's outline + 25 um, joined by 70 um-wide L corridors along a Manhattan minimum spanning tree of the
    # member centres (a 70 um corridor always holds one VDD axis of the 70 um grid pitch per layer, so the rail is continuous)
    cen = [((b[0]+b[2])/2, (b[1]+b[3])/2) for b in mem]
    rg = db.Region([db.Box(um(b[0]-25), um(b[1]-25), um(b[2]+25), um(b[3]+25)) for b in mem])
    done = {0}; rest = set(range(1, len(cen)))
    while rest:
        i_, j_ = min(((i, j) for i in done for j in rest), key=lambda e: abs(cen[e[0]][0]-cen[e[1]][0])+abs(cen[e[0]][1]-cen[e[1]][1]))
        (x1, y1), (x2, y2) = cen[i_], cen[j_]
        rg.insert(db.Box(um(min(x1, x2)-35), um(y1-35), um(max(x1, x2)+35), um(y1+35)))
        rg.insert(db.Box(um(x2-35), um(min(y1, y2)-35), um(x2+35), um(max(y1, y2)+35)))
        done.add(j_); rest.discard(j_)
    isl_box[net] = rg.merged()
claimed = db.Region(); man['island_straps'] = {}
for net in sorted(isl_box, key=lambda n: isl_box[n].area()):
    reg_ = (isl_box[net] - claimed.sized(um(3))) - (ring['VDD'] + ring['VSS']).sized(um(3))
    claimed += reg_
    for ln in ('Metal4', 'Metal5'):
        piece = (straps[('VDD', ln)] & reg_).merged()
        straps[('VDD', ln)] = (straps[('VDD', ln)] - reg_.sized(um(3))).merged()
        straps[(net, ln)] = db.Region([p_ for p_ in piece.each() if p_.area() >= um(10.5)*um(20)])
    bb_ = isl_box[net].bbox(); pieces_ = (straps[(net, 'Metal4')] + straps[(net, 'Metal5')]).merged().count()
    man['island_straps'][net] = dict(box=[fu(bb_.left), fu(bb_.bottom), fu(bb_.right), fu(bb_.top)], area_mm2=round(reg_.area()/1e12, 3), pieces=pieces_,
                                     m4_mm2=round(straps[(net, 'Metal4')].area()/1e12, 4), m5_mm2=round(straps[(net, 'Metal5')].area()/1e12, 4))
GRID_NETS = ['VDD', 'VSS']+[n for n in man['island_straps'] if not (straps[(n, 'Metal4')].is_empty() and straps[(n, 'Metal5')].is_empty())]
# staged blocks with declared grid ties (owner report: ties.VSS chan*): the VSS Metal5 strap in each Metal5-free channel is
# carried onto its tab (the 2.5 um cut is closed there); grid VDD never ties to a block (its VDD is an island rail)
man['tab_ties'] = []
for n, v in C.STAGED.get(CHIP, {}).items():
    if n not in man['blocks'] or not os.path.exists(R+v['report']): continue
    rep = json.load(open(R+v['report'])); x0, y0 = man['blocks'][n]['bbox'][:2]
    for tn, t in rep.get('ties', {}).get('VSS', {}).items():
        if not tn.startswith(('chan', 'grid_tie')): continue      # channel tabs and top-edge landings (WT47)
        tab = db.Region(db.Box(um(x0+t[0]), um(y0+t[2]-3.0), um(x0+t[1]), um(y0+t[3]+3.0)))
        if GRID_SWAP:
            # swapped grid: the tie is a Metal5 run up the block's Metal5-free channel from the tab to the first horizontal
            # VSS Metal5 strap above or below the block; the VDD rows it crosses give way 2 um round it
            bx_ = man['blocks'][n]['bbox']
            run_ = db.Region(db.Box(um(x0+t[0]), um(bx_[1]-PITCH), um(x0+t[1]), um(bx_[3]+PITCH))) - (blkmetal['Metal5'] - tab).sized(um(0))
            run_ = (run_ - straps[('VDD', 'Metal5')].sized(um(2))).interacting(tab)      # never across a VDD row (plan-wired1 touch)
            hit = run_ if not (run_ & straps[('VSS', 'Metal5')]).is_empty() else db.Region()
            if not hit.is_empty():
                straps[('VSS', 'Metal5')] = (straps[('VSS', 'Metal5')] + hit).merged()
        else: hit = raw_straps[('VSS', 'Metal5')] & tab
        if not hit.is_empty() and not GRID_SWAP:
            straps[('VSS', 'Metal5')] = (straps[('VSS', 'Metal5')] + hit).merged()
        man['tab_ties'].append(dict(inst=n, tab=tn, tied=not hit.is_empty(), at=[round(x0+t[0], 2), round(y0+t[2], 2)]))
# the VSS ring gives way where a VDD strap crosses it on the same layer (the other layer stays continuous)
# supply pads: Metal2 strips at the inner edge of every dvdd / dvss cell, extended into their ring; Metal3 + Via2/Via3 there
stubs = {'VDD': db.Region(), 'VSS': db.Region()}
rcache = {}
for s, v in PADS['io'].items():
    cn = v['cell']
    if not cn.startswith(('gf180mcu_fd_io__dvdd', 'gf180mcu_fd_io__dvss')): continue
    net = 'VDD' if 'dvdd' in cn else 'VSS'
    c = next(ly.cell(i) for i in ly.cell('retained_provider_ring').each_child_cell() if ly.cell(i).name.split('$')[0] == cn.split('$')[0])
    t = db.Trans.from_s(v['trans'])
    edge = db.Region(c.begin_shapes_rec_touching(LI['Metal2'], db.Box(0, 349000, 75000, 350000))).merged() & db.Region(db.Box(-1000, 340000, 76000, 350000))
    for poly in edge.transformed(t).each():
        b = poly.bbox()
        bx, by, BX, BY = b.left, b.bottom, b.right, b.top
        d = um(C.IO_INNER+2*W_+G_+2)
        if bx < um(500): BX = d
        elif BX > um(C.DIE[2]-500): bx = um(C.DIE[2])-d
        elif by < um(500): BY = d
        else: by = um(C.DIE[3])-d
        stubs[net].insert(db.Box(bx, by, BX, BY))
metal = {}
for net in GRID_NETS:
    for ln in ('Metal4', 'Metal5'):
        rg = ring.get(net, db.Region())
        if net == 'VSS': rg = rg - straps[('VDD', ln)].sized(um(2))
        rg = rg - (blkmetal[ln] if ln == 'Metal5' else blk4)
        m_ = (rg + straps[(net, ln)]).merged()
        metal[(net, ln)] = m_.sized(-um(0.6)).sized(um(0.6)).merged()     # no piece narrower than 1.2 um (M4.1 / MT.1)
# dead grid metal (coordinator 2026-11-27): strap pieces of VDD / VSS that reach the core ring through no chain of same-net
# Metal4 / Metal5 overlaps (Via4 sits on every such overlap) are removed, so floating metal cannot hide real opens later
man['grid_dead_mm2'] = {}
for net in ('VDD', 'VSS'):
    m4_, m5_ = metal[(net, 'Metal4')].merged(), metal[(net, 'Metal5')].merged()
    # seed = ring metal under a supply-pad stub (pad-fed), not the geometric ring band: ring Metal4 fragments between
    # crossing other-net straps touch the band but join nothing (fpw-8: 5 dead VSS hook slots on such fragments)
    l4_ = m4_.interacting(stubs[net]); l5_ = m5_.overlapping(l4_)
    while True:
        n4_ = m4_.overlapping(l5_) + l4_; n5_ = m5_.overlapping(l4_) + l5_
        n4_ = m4_.overlapping(n4_); n5_ = m5_.overlapping(n5_)
        if n4_.count() == l4_.count() and n5_.count() == l5_.count(): break
        l4_, l5_ = n4_, n5_
    man['grid_dead_mm2'][net] = dict(Metal4=round((m4_ - l4_).area()/1e12, 4), Metal5=round((m5_ - l5_).area()/1e12, 4),
                                     pieces=(m4_.count() - l4_.count()) + (m5_.count() - l5_.count()))
    metal[(net, 'Metal4')], metal[(net, 'Metal5')] = l4_, l5_
print('grid dead metal removed', man['grid_dead_mm2'])
# self-check: grid metal of different nets must not touch on a layer (a VDD / VSS join in the drawn grid)
man['grid_touch'] = []
for ln in ('Metal4', 'Metal5'):
    for a_, b_ in [(x, y) for i_, x in enumerate(GRID_NETS) for y in GRID_NETS[i_+1:]]:
        t_ = metal[(a_, ln)].interacting(metal[(b_, ln)])
        for p_ in (metal[(a_, ln)] & metal[(b_, ln)].sized(um(0.01))).each():
            b0 = p_.bbox(); man['grid_touch'].append([ln, a_, b_, fu(b0.left), fu(b0.bottom), fu(b0.right), fu(b0.top)])
if man['grid_touch']: print('GRID VDD/VSS TOUCH', len(man['grid_touch']), man['grid_touch'][:8])
GCELL = 8400        # FastRoute gcell (dbu) of the route stage
def via_fill(cell, lay, region, inset=0.5, single=False):
    vc = ly.cell('via_'+str(lay)) or ly.create_cell('via_'+str(lay))
    if vc.shapes(lay).is_empty(): vc.shapes(lay).insert(db.Box(0, 0, 260, 260))
    n = 0
    for poly in region.merged().sized(-um(inset)).each():
        for t in poly.decompose_trapezoids(1):
            # cuts on one global 620 nm lattice, so arrays of neighbouring rectangles keep the array spacing (V4.2a)
            b = t.bbox(); ox = -(-b.left//620)*620; oy = -(-b.bottom//620)*620
            nx = (b.right-260-ox)//620+1; ny = (b.top-260-oy)//620+1
            if nx < 1 or ny < 1:
                if single and b.width() >= 260 and b.height() >= 260:       # narrow landing: one centred row of cuts at 620 nm pitch
                    horiz = b.width() >= b.height(); L_ = b.width() if horiz else b.height(); k_ = max(1, (L_-260)//620+1)
                    s0 = ((b.left if horiz else b.bottom) + (L_-260-(k_-1)*620)//2)//5*5
                    c0 = ((b.bottom+b.top-260)//2 if horiz else (b.left+b.right-260)//2)//5*5
                    v_ = db.Vector(620, 0) if horiz else db.Vector(0, 620)
                    org_ = db.Vector(s0, c0) if horiz else db.Vector(c0, s0)
                    cell.insert(db.CellInstArray(vc.cell_index(), db.Trans(org_), v_, db.Vector(0, 620) if horiz else db.Vector(620, 0), k_, 1)); n += k_
                continue
            cell.insert(db.CellInstArray(vc.cell_index(), db.Trans(db.Vector(ox, oy)), db.Vector(620, 0), db.Vector(0, 620), nx, ny)); n += nx*ny
    return n
# Via4 from the grid VSS Metal5 straps onto a staged block's declared VSS Metal4 pin (ptrim r12 VSS strap, full height)
for n_, v_ in C.STAGED.get(CHIP, {}).items():
    if v_.get('via_pin') and n_ in man['blocks']:
        b_ = man['blocks'][n_]; t_ = db.Trans.from_s(b_['trans']); info_ = MJ.get(b_['master'], {}); o_ = info_.get('origin', [0, 0])
        pr_ = db.Region([t_*db.Box(um(r[0]+o_[0]), um(r[1]+o_[1]), um(r[2]+o_[0]), um(r[3]+o_[1])) for ln, r in info_.get('pins', {}).get(v_['via_pin'], []) if ln == 'Metal4'])
        land_ = pr_ & straps[('VSS', 'Metal5')]
        man.setdefault('staged_vias', {})[n_] = via_fill(pdn, VIA['Via4'], land_, inset=0.3) if not land_.is_empty() else 0
nvia = 0
for net in GRID_NETS:
    for ln in ('Metal4', 'Metal5'): pdn.shapes(LI[ln]).insert(metal[(net, ln)])
    nvia += via_fill(pdn, VIA['Via4'], metal[(net, 'Metal4')] & metal[(net, 'Metal5')])
for net_, land_ in macro_vias:       # Via4 from the horizontal Metal5 straps onto the macro's own Metal4 stripes
    man['macro_supply'][net_]['via4'] = via_fill(pdn, VIA['Via4'], land_ & metal[(net_, 'Metal5')], inset=0.2)
    nvia += man['macro_supply'][net_]['via4']
for net in ('VDD', 'VSS'):
    land = (stubs[net] & metal[(net, 'Metal4')]).merged()
    land = land.sized(-um(0.5)).sized(um(0.5)).merged()      # no Metal3 sliver where a strap cut ends on the stub (M3.1, swapped grid)
    pdn.shapes(LI['Metal2']).insert(stubs[net]); pdn.shapes(LI['Metal3']).insert(land)
    nvia += via_fill(pdn, VIA['Via2'], land) + via_fill(pdn, VIA['Via3'], land)
    man[f'pad_stubs_{net}'] = stubs[net].count()
top.insert(db.CellInstArray(pdn.cell_index(), db.Trans()))
man['pdn'] = {f'{n}_{l}_mm2': round(metal[(n, l)].area()/1e12, 3) for n, l in metal}
coreA = (core[2]-core[0])*(core[3]-core[1])
# coverage per region (3 x 3 over the core, columns W/C/E, rows S/M/N) for the power owner's model (asm9_drawn.py)
reg = {}
for i, cx in enumerate('WCE'):
    for j, ry in enumerate('SMN'):
        x0 = core[0]+(core[2]-core[0])*i/3; x1 = core[0]+(core[2]-core[0])*(i+1)/3
        y0 = core[1]+(core[3]-core[1])*j/3; y1 = core[1]+(core[3]-core[1])*(j+1)/3
        bx = db.Region(db.Box(um(x0), um(y0), um(x1), um(y1))); A_ = (x1-x0)*(y1-y0)
        reg[ry+cx] = {f'{n}_{l}': round(100*(metal[(n, l)] & bx).area()/1e6/A_, 1) for n, l in metal}
man['pdn_regions_pct'] = reg
man['pdn'].update({f'{n}_{l}_coverage_pct': round(100*(metal[(n, l)] & db.Region(db.Box(*[um(v) for v in core]))).area()/1e6/coreA, 1) for n, l in metal}, vias=nvia)

# ------------------------------------------------------------------------------------------- hooks (block supply pins -> grid)
def pin_shapes_die(n, p):
    """die-coordinate pin rectangles of instance n, pin p (from its abstract)"""
    if n in man['blocks']: m = man['blocks'][n]['master']; t = db.Trans.from_s(man['blocks'][n]['trans'])
    elif n in PADS['pads']: m = PADS['pads'][n]['master']; t = db.Trans.from_s(PADS['pads'][n]['trans'])
    else: return []
    info = MJ.get(m, {}); o = info.get('origin', [0, 0])
    out = []
    for ln, r in info.get('pins', {}).get(p, []):
        b = db.Box(um(r[0]+o[0]), um(r[1]+o[1]), um(r[2]+o[0]), um(r[3]+o[1]))
        out.append((ln, t*b))
    return out
strap_pieces = {}
for net in GRID_NETS:
    lst = []
    for ln in ('Metal4', 'Metal5'):
        for poly in straps[(net, ln)].each():
            for tz in poly.decompose_trapezoids(1): lst.append((ln, tz.bbox()))
    strap_pieces[net] = lst
# every strap piece is cut into 20 um slots with 2 um between them; each hook takes the nearest free slot of its net
# grid pieces cut off from the core ring (blocks round them cut every strap: the pt_lo_lf VSS hook landed on a floating
# 929-via VSS island, 2026-11-24) carry no hook slots: keep only metal joined to the ring through same-net Metal4/Metal5
# overlaps (Via4 sits at every same-net crossing)
live = {}
for net in [n_ for n_ in GRID_NETS if n_ in ring]:
    m4_ = metal.get((net, 'Metal4'), db.Region()).merged(); m5_ = metal.get((net, 'Metal5'), db.Region()).merged()
    seed = m4_.interacting(stubs[net])      # pad-fed ring metal (see the dead-metal pruning)
    # Metal4 and Metal5 count as joined only where their overlap is large enough for the Via4 lattice to place a cut
    # (a thin overlap gets none: two pt_rf VSS hooks landed on such an island, 2026-11-24)
    cx_ = (m4_ & m5_).merged().sized(-um(0.75)).sized(um(0.75))
    keep4 = m4_.interacting(seed); keep5 = m5_.interacting(seed)
    while True:
        n4 = m4_.interacting(cx_.interacting(keep5 + seed)) + m4_.interacting(seed); n5 = m5_.interacting(cx_.interacting(keep4 + seed)) + m5_.interacting(seed)
        n4 = n4.merged(); n5 = n5.merged()
        if n4.count() == keep4.count() and n5.count() == keep5.count(): break
        keep4, keep5 = n4, n5
    live[net] = {'Metal4': keep4, 'Metal5': keep5}
    man.setdefault('grid_floating', {})[net] = dict(m4=m4_.count()-keep4.count(), m5=m5_.count()-keep5.count(), m4_total=m4_.count(), m5_total=m5_.count(), m4_float_mm2=round((m4_-keep4).area()/1e12, 4), m5_float_mm2=round((m5_-keep5).area()/1e12, 4))
    man.setdefault('grid_floating_big', {})[net] = [[ln_, [fu(q.bbox().left), fu(q.bbox().bottom), fu(q.bbox().right), fu(q.bbox().top)], round(q.area()/1e6)] for ln_, r_ in (('Metal4', m4_-keep4), ('Metal5', m5_-keep5)) for q in r_.merged().each() if q.area() >= um(50)*um(50)]
_blkreg = db.Region([db.Box(*[um(v) for v in b_['bbox']]) for n_, b_ in man['blocks'].items() if b_['master'] != 'decap']).merged()
SLOT_CLEAN = os.environ.get('SLOT_CLEAN', '1' if CHIP == 'wired' else '0') == '1'
_barreg = db.Region([p_ for bd_ in bars for p_ in bd_['region'].each()]).merged() if SLOT_CLEAN else db.Region()
_rsvreg = db.Region([db.Box(*[um(v) for v in r_]) for n_, r_ in FP['reserves'].items() if n_ != 'd2h_strip' and not n_.startswith(('chan_', 'corridor', 'pocket'))]).merged() if SLOT_CLEAN else db.Region()      # blocking reserves (as place_lint)
_oth4 = {n_: db.Region([p_ for o_ in GRID_NETS if o_ != n_ for p_ in metal.get((o_, 'Metal4'), db.Region()).each()]).merged() for n_ in GRID_NETS} if SLOT_CLEAN else {}
slots = {}
for net in GRID_NETS:
    lst = []
    # slots are cut from the drawn, ring-joined metal (the uncut strap pieces gave pdn pins where blocks / pin windows had
    # removed the metal: iso_clamp_x4 VSS hooks landed on nothing, 2026-11-24)
    pieces_ = [(ln_, tz.bbox()) for ln_ in ('Metal4', 'Metal5') for poly in live[net][ln_].each() for tz in poly.decompose_trapezoids(1)] if net in live else strap_pieces[net]
    for ln, b in pieces_:
        # slivers of the decomposition are no hook slots; on pt_wired also strap pieces narrower than 8 um across (v1w-5: VDD__HK66 /
        # HK69 hooks on 5.6 um Metal5 pieces at y 4297 ran out of the piece into the pdn obstruction: route gate)
        if min(b.width(), b.height()) < um(8 if CHIP == 'wired' else 5): continue
        horiz = b.width() >= b.height(); L = b.width() if horiz else b.height(); n_ = max(1, int(L // um(22)))
        for j in range(n_):
            a0 = (b.left if horiz else b.bottom)+j*um(22)
            cb = db.Box(a0, b.bottom, min(a0+um(20), b.right), b.top) if horiz else db.Box(b.left, a0, b.right, min(a0+um(20), b.top))
            if not _blkreg.interacting(db.Region(cb)).is_empty(): continue     # no slot over a block: the hook dropped into adc_q's own Metal4 (SEN_A), 2026-11-24
            if any(cb.contains(db.Point(um(ax), um(ay))) for ax, ay in (C.HOOK_SLOT_AVOID.get(CHIP, []) if os.environ.get('HOOK_AVOID', '1') == '1' else [])): continue   # common.HOOK_SLOT_AVOID
            if SLOT_CLEAN:
                # SLOT_CLEAN (default on for pt_wired, fp-wired 2026-11-27): no slot within 3 um of an island bar (the hook's
                # Via4 lands in the bar: fpw-3 VDD__HK56 / HK62 under the RAIL_wired_tx bar), and no Metal5 slot whose
                # Metal4 below is mostly another grid net (no via access from below: fpw-3 VSS__HK278 over a VDD strap)
                if not (_barreg & db.Region(cb).sized(um(3))).is_empty(): continue
                if not (_rsvreg & db.Region(cb)).is_empty(): continue      # fpw-12: TMDS_N hook slot over wtx_tcoil_rsv (Metal1-3 blockage) -> Metal3 shorts
                if ln == 'Metal5' and (db.Region(cb) & _oth4[net]).area() > 0.3*cb.area(): continue
            lst.append([ln, cb, False])
    slots[net] = lst
PLATED = TRK.build(globals(), 'plates') if os.environ.get('PLATES', '1') == '1' else set()     # heavy supply pins: drawn plates to the grid (island_trunks.py, PDS-25 / ASM-17)
# grid MIM decap (coordinator 2026-11-29, power-delivery.md 5.1 'Grid MIM'; MIM option B, 2 fF/um2): units in the Metal4 gaps
# between the grid straps over block outlines free of the block's own Metal4 / Metal5 / FuseTop. Each unit: a Metal4 island
# (bottom plate, VSS) >= 1.2 um from all other Metal4 (MIMTM.1), joined to the VSS Metal5 rows it crosses by Via4 (bottom plate
# only through the upper via, MIMTM.10); FuseTop 1.06 um inside the island (MIMTM.3), cut 0.4 um clear of those cuts (MIMTM.5),
# joined to the VDD Metal5 rows by Via4 at 0.76 um pitch (MIMTM.9, 0.4 um FuseTop enclosure MIMTM.4); CAP_MK 117/5 = FuseTop
# (MIMTM.7); <= 10 000 um2 per top and per bottom plate (MIMTM.8b / 11). One Metal4 gap in MIM_KEEP stays open for routing over
# the block. Not over: no-route-over RF / LO blocks, spirals, MIM_EXCL (LO loop / reference), the macro, pad openings, hook slots,
# bars, plates and trunks (all pt_pdn metal), booked reserves. MIM_GRID=1 turns it on (default off until mim_check and DRC pass).
MIM_EXCL = {'pt_lo_lf', 'pt_lo_pfdcp', 'pt_lo_vtdet', 'pt_refbuf'}
_hc = {}
def _hascomp(cn_):
    if cn_ not in _hc:
        c_ = ly.cell(cn_); lc_ = ly.find_layer(22, 0)
        _hc[cn_] = c_ is None or (lc_ is not None and not db.Region(c_.begin_shapes_rec(lc_)).is_empty())
    return _hc[cn_]
MIM_BOT = db.Region()      # grid MIM bottom plates: Metal4 router obstruction + 1.2 um (MIMTM.1)
MIM_UNITS = []           # drawn units (shape refs), verified on the final geometry before the GDS is written
man['grid_mim'] = dict(units=0, fusetop_um2=0.0, nF=0.0)
if os.environ.get('MIM_GRID', '0') == '1' and GRID_SWAP:
    _L4, _L5, _FT, _CM, _V4 = LI['Metal4'], LI['Metal5'], ly.layer(75, 0), ly.layer(117, 5), VIA['Via4']
    _own = db.Region()
    for i_ in top.each_inst():
        if i_.cell.name in ('pt_pdn',): continue
        for li_ in (_L4, _L5, _FT): _own += db.Region(i_.cell.begin_shapes_rec(li_)).transformed(i_.trans)
    _own.merge()
    _ok = db.Region()
    for n_, b_ in man['blocks'].items():
        ms_ = b_['master']
        if ms_ in C.NO_OVER or ms_ in MIM_EXCL or ms_ == 'pt_digital_macro' or ms_.startswith(('pad_', 'prov', 'gf180')): continue
        # G.MIMTM / MP.10 (DRM 16 appendix, review vet2-f A-3, coordinator 2026-11-29): no MIM over active analog circuitry;
        # grid MIM only over decap arrays and metal-only blocks (no COMP in the cell)
        if b_['kind'] != 'decap_array' and _hascomp(b_.get('cell', ms_)): continue
        _ok += db.Region(db.Box(*[um(v) for v in b_['bbox']])).sized(-um(5))
    _barsr = db.Region()
    for bd_ in bars: _barsr += bd_['region']
    _keep = (_own.sized(um(2)) + PAD_OPEN.sized(um(3)) + padreg.sized(um(5)) + noover
             + db.Region([db.Box(*[um(v) for v in r_]) for n_, r_ in list(booked.items())+list(FP['reserves'].items()) if not n_.startswith(('chan_', 'corridor', 'pocket'))])
             + db.Region([sl_[1] for lst_ in slots.values() for sl_ in lst_]).sized(um(6))
             + _barsr.sized(um(3)) + (_LO['R'].sized(um(3)) if '_LO' in globals() else db.Region())).merged()      # not in the VDD_LO island (own MIM)
    _ok = (_ok - _keep).merged()
    _m4all = db.Region(pdn.begin_shapes_rec(_L4)).merged()
    _isl = (_ok - _m4all.sized(um(1.2)) - blk4.sized(um(1.2))).merged().sized(-um(4)).sized(um(4))      # >= 8 um wide islands
    # rows a unit may tie to: Metal5 of that net that still exists in pt_pdn and is live (flooded from the pad-fed stubs
    # through Via4), so no plate ends up on a pruned or floating row piece (plan-rf21: 16 top / 15 bottom plates off-net)
    import pdn_live as _PL
    _m5p = db.Region(pdn.begin_shapes_rec(_L5)).merged()
    _v4p = _PL.via4_region(ly, pdn, VIA['Via4'], ly.cell('via_'+str(VIA['Via4'])))
    _live5 = {n__: _PL.live(_m4all, _m5p, _v4p, stubs[n__])[1] for n__ in ('VDD', 'VSS')}
    _vss5 = metal.get(('VSS', 'Metal5'), db.Region()) & _live5['VSS']; _vdd5 = metal.get(('VDD', 'Metal5'), db.Region()) & _live5['VDD']
    _gaps = sorted([p_ for p_ in _isl.each()], key=lambda p_: (p_.bbox().left, p_.bbox().bottom))
    _MK = int(os.environ.get('MIM_KEEP', '3'))
    _units = []
    for k_, p_ in enumerate(_gaps):
        if _MK and k_ % _MK == _MK - 1: continue                          # every MIM_KEEP-th gap stays free for over-block routing
        bb_ = p_.bbox()
        # split the island along its length so each bottom plate carries <= 9 000 um2 of FuseTop (MIMTM.11 / 8b)
        w_ = min(bb_.width(), bb_.height()); horiz = bb_.width() > bb_.height()
        seg = max(um(40), int(9.0e9 / max(w_ - um(2.12), um(1))))         # dbu^2: 9 000 um2 / FuseTop width
        L0, L1 = (bb_.left, bb_.right) if horiz else (bb_.bottom, bb_.top)
        a_ = L0
        while a_ < L1:
            b2_ = min(L1, a_ + seg)
            cut_ = db.Box(a_, bb_.bottom, b2_ - um(1.4), bb_.top) if horiz else db.Box(bb_.left, a_, bb_.right, b2_ - um(1.4))
            if b2_ >= L1: cut_ = db.Box(a_, bb_.bottom, b2_, bb_.top) if horiz else db.Box(bb_.left, a_, bb_.right, b2_)
            for q_ in (db.Region(p_) & db.Region(cut_)).merged().each(): _units.append(db.Region(q_))      # one unit per connected piece
            a_ = b2_
    _ftall = db.Region(); _bot = db.Region(); nft_ = 0; _rec = []
    for isl_ in _units:
        if isl_.is_empty() or isl_.area() < um(10) * um(10): continue
        vc_ = (isl_.sized(-um(0.4)) & _vss5.sized(-um(0.3)))                # Via4 field island -> VSS row (MIMTM.2 0.4 um enclosure)
        if vc_.is_empty(): continue                                          # no VSS row over it: the bottom plate could not be tied
        _neg_ = os.environ.get('MIM_NEG') == 'wrongtie' and not _rec      # must-fail control: this unit's top plate tied to VSS
        ft_ = (isl_.sized(-um(1.06)) - (db.Region() if _neg_ else vc_.sized(um(0.4 + 0.13)))).merged()   # MIMTM.3 / MIMTM.5
        ft_ = ft_.sized(-um(2.6)).sized(um(2.6))                             # >= 5.2 um wide pieces (MIMTM.8a 25 um2 minimum area)
        ft_ = db.Region([q_ for q_ in ft_.each() if q_.area() >= um(5) * um(5)])
        tc_ = (ft_.sized(-um(0.4)) & (_vss5 if _neg_ else _vdd5).sized(-um(0.3)))      # Via4 field FuseTop -> VDD row
        ft_ = db.Region([q_ for q_ in ft_.each() if not (db.Region(q_) & tc_).is_empty()])      # every top plate tied to VDD
        if ft_.is_empty(): continue
        tc_ = tc_ & ft_.sized(-um(0.4))
        def _cuts(reg_):
            # one global 0.76 um lattice for every MIM cut field (V4.2a: per-trapezoid centred grids put cuts of neighbouring
            # trapezoids closer than 0.26 um, preroute on plan-rf21: 451 V4.2a at MIM fields); a cut is kept when it lies
            # inside one trapezoid of the field, duplicates at shared trapezoid edges are dropped
            P_ = um(0.76); C_ = um(0.26); seen_ = set(); out_ = []
            for q_ in reg_.merged().each():
                for t_ in q_.decompose_trapezoids(1):
                    b_ = t_.bbox()
                    if b_.width() < C_ or b_.height() < C_: continue
                    x_ = -(-b_.left // P_) * P_
                    while x_ + C_ <= b_.right:
                        y_ = -(-b_.bottom // P_) * P_
                        while y_ + C_ <= b_.top:
                            if (x_, y_) not in seen_: seen_.add((x_, y_)); out_.append(db.Box(x_, y_, x_ + C_, y_ + C_))
                            y_ += P_
                        x_ += P_
            return out_
        cv_ = _cuts(vc_)
        # every top plate needs its own cut to the VDD row; every island at least one cut to the VSS row (plan-rf21: two
        # islands whose VSS field held no cut on the 0.76 um grid floated)
        ft_ = db.Region([q_ for q_ in ft_.each() if _cuts(tc_ & db.Region(q_))])
        if not cv_ or ft_.is_empty(): continue
        ct_ = _cuts(tc_ & ft_)
        _rec.append((isl_, ft_, cv_, ct_, _neg_))
    # verify every unit against the final FuseTop of the whole chip (other units and the blocks' own MIMs): its VSS cuts must
    # not sit on any FuseTop (else a plain cut would land on a top plate), every top plate keeps a VDD cut. A unit that fails
    # is dropped whole (plan-rf21: one island over bbfilter_i ended with no plain VSS cut)
    _ftw = (db.Region([q_ for r_ in _rec for q_ in r_[1].each()]) + db.Region(top.begin_shapes_rec(_FT))).merged()
    _drop = 0
    for isl_, ft_, cv_, ct_, neg_ in _rec:
        cvok_ = [b_ for b_ in cv_ if (_ftw & db.Region(b_.enlarged(um(0.4), um(0.4)))).is_empty()]
        if neg_: cvok_ = list(cv_)          # the must-fail control bypasses the generator's own checks (mim_check must catch it)
        if os.environ.get('MIM_DEBUG'):
            _dx, _dy = [float(v) for v in os.environ['MIM_DEBUG'].split(',')]
            if isl_.interacting(db.Region(db.Box(um(_dx)-1, um(_dy)-1, um(_dx)+1, um(_dy)+1))).count():
                print('MIM_DEBUG island', isl_.bbox(), 'cv', len(cv_), 'cvok', len(cvok_), 'ct', len(ct_), 'ft', ft_.bbox(), 'first cv', cv_[:2])
        if not cvok_ or not ct_: _drop += 1; continue
        sh_ = [(_L4, pdn.shapes(_L4).insert(q_)) for q_ in isl_.each()]; _bot += isl_
        for q_ in ft_.each(): sh_ += [(_FT, pdn.shapes(_FT).insert(q_)), (_CM, pdn.shapes(_CM).insert(q_))]; nft_ += 1
        _ftall += ft_
        sh_ += [(_V4, pdn.shapes(_V4).insert(b_)) for b_ in cvok_ + ct_]
        MIM_UNITS.append(dict(isl=isl_, ft=ft_, shapes=sh_, neg=neg_))
    MIM_BOT = _bot.merged()
    # probe points for mim_check.py: a pad-fed ring point per net, and a VDD Metal4 x VSS Metal5 crossing without a cut
    # (where NEG_V4SHORT plants a plain Via4 to prove the checks still see a short outside FuseTop)
    _gp = {}
    for net_ in ('VDD', 'VSS'):
        st_ = stubs.get(net_, db.Region()) & metal.get((net_, 'Metal4'), db.Region())
        if not st_.is_empty(): c_ = next(st_.each()).bbox().center(); _gp[net_] = ['Metal4', fu(c_.x), fu(c_.y)]
    _x_ = (metal.get(('VDD', 'Metal4'), db.Region()) & metal.get(('VSS', 'Metal5'), db.Region())).sized(-um(1))
    _x_ -= db.Region(pdn.begin_shapes_rec(_V4)).sized(um(1)); _x_ -= _ftall.sized(um(2))
    if not _x_.is_empty(): c_ = next(_x_.each()).bbox().center(); _gp['cross_vdd4_vss5'] = [fu(c_.x), fu(c_.y)]
    man['grid_probe'] = _gp
    man['grid_mim'] = dict(units=nft_, dropped=_drop, islands=_bot.count(), fusetop_um2=round(_ftall.area() / 1e6, 1), nF=round(_ftall.area() / 1e6 * 2.0e-6, 3),
                           excluded_masters=sorted(MIM_EXCL), keep_every=_MK)
    print('grid MIM', man['grid_mim'])
# slot liveness on the final pdn geometry (2026-11-27, fpw-8: 5 VSS slots and the PD tie slot on row pieces cut off after
# slot selection): Metal4 / Metal5 pieces of pt_pdn joined through its Via4 cuts to the ring of the same net; a slot on no
# live piece of its net is never used for a hook or a direct tie
def _snap(tag_):
    if os.environ.get('PDN_SNAP') != '1': return
    r_ = db.Region(pdn.begin_shapes_rec(LI['Metal4'])); rm_ = r_.merged()
    print(f'PDN_SNAP {tag_:28s} M4 shapes {r_.count():7d} merged polys {rm_.count():6d} area {rm_.area()/1e6:12.1f} um2')
_snap('after MIM')
_m4f = db.Region(pdn.begin_shapes_rec(LI['Metal4'])).merged(); _m5f = db.Region(pdn.begin_shapes_rec(LI['Metal5'])).merged()
_v4c = ly.cell('via_'+str(VIA['Via4']))
import pdn_live as PL
_v4f = PL.via4_region(ly, pdn, VIA['Via4'], _v4c)      # array outlines + plain cuts (pdn_live)
man['dead_slots'] = []; _live_all = {}; _live_net = {}
for net in [n_ for n_ in ('VDD', 'VSS') if n_ in slots and n_ in ring]:
    k4_, k5_ = PL.live(_m4f, _m5f, _v4f, stubs[net])
    lv_ = {'Metal4': k4_, 'Metal5': k5_}; _live_net[net] = lv_; _live_all.setdefault('Metal4', db.Region()).insert(k4_); _live_all.setdefault('Metal5', db.Region()).insert(k5_)
    for sl in slots[net]:
        if not sl[2] and (lv_[sl[0]] & db.Region(sl[1])).area() < sl[1].area() * 0.9:
            sl[2] = True; man['dead_slots'].append([net, sl[0], fu(sl[1].left), fu(sl[1].bottom), fu(sl[1].right), fu(sl[1].top)])
if man['dead_slots']: print('dead hook slots skipped', len(man['dead_slots']))
# loud check (place_lint dead_piece_pins): a block VDD / VSS pin on grid metal joined to no ring
_dead = {ln_: (_m4f if ln_ == 'Metal4' else _m5f) - _live_all.get(ln_, db.Region()) for ln_ in ('Metal4', 'Metal5')}
man['dead_piece_pins'] = []
for net_ in ('VDD', 'VSS'):
    for n_, p_ in nets.get(net_, []):
        if n_ not in man['blocks']: continue
        for ln_, b_ in pin_shapes_die0(n_, p_):
            if ln_ in _dead and not (_dead[ln_] & db.Region(b_)).is_empty():
                man['dead_piece_pins'].append([n_, p_, net_, ln_, fu(b_.left), fu(b_.bottom)]); break
if man['dead_piece_pins']: print('BLOCK SUPPLY PINS ON DEAD GRID METAL', len(man['dead_piece_pins']), man['dead_piece_pins'][:6])
_snap('after liveness')
hook_pins = {}; man['digital_ties_not_hooked'] = 0
# blocks' own Via4 (+0.52 um = V4.2a 0.26 spacing + one cut): direct-landing cuts keep clear of them (preroute plan-rf21/22:
# 96 V4.2a at isw_conv, our landing cuts on the 0.62 um lattice beside the block's own Via4 on its lattice)
_blkv4 = db.Region()
for _i in top.each_inst():
    if _i.cell.name in ('pt_pdn', 'pt_top_wiring', 'pt_direct_land', 'pt_island_bar', 'pt_antdiode', 'pt_antdiode_s'): continue
    _blkv4 += db.Region(_i.cell.begin_shapes_rec(VIA['Via4'])).transformed(_i.trans)
_blkv4k = _blkv4.merged().sized(um(0.52))
# hook slots on / next to another net's plate or bar (tool/supply-hookup ad57dc59, v0 take): every hook path down crosses it
# (plan-rf25e DRT: VSS__HK276 / HK221, VDD__HK84 shorts into pdn) - those slots are taken out of the hook pool
_plr = {}
for _k, _v in man.get('grid_plates', {}).items():
    for _ln, _bl in (_v.get('boxes') or {}).items():
        _r = _plr.setdefault((_v['net'], _ln), db.Region())
        for b_ in _bl: _r.insert(db.Box(um(b_[0]), um(b_[1]), um(b_[2]), um(b_[3])))
for _bd in bars:
    _plr[(_bd['net'], 'Metal5')] = _plr.get((_bd['net'], 'Metal5'), db.Region()) + _bd['region']; _plr[(_bd['net'], 'Metal4')] = _plr.get((_bd['net'], 'Metal4'), db.Region()) + _bd['m4']
for _rn, _rr in ring.items():      # the core ring of the other net too (plan-rf25i: VSS__HK221 slot against the VDD ring at y 4726)
    for _ln in ('Metal4', 'Metal5'): _plr[(_rn, _ln)] = _plr.get((_rn, _ln), db.Region()) + _rr
_grid_other = {(n_, l_): metal[(n_, l_)] for (n_, l_) in metal}
for _rn, _rr in ring.items():
    for _ln in ('Metal4', 'Metal5'): _grid_other[(_rn, _ln)] = _grid_other.get((_rn, _ln), db.Region()) + _rr
man['hook_slots_trimmed'] = TRK.slot_trim(slots, _grid_other, GRID_NETS, db, um, db.Region(pdn.begin_shapes_rec(VIA['Via4'])).merged())      # hook-slot trap fix (island_trunks.slot_trim)
man['hook_slots_off_plates'] = TRK.slot_filter(slots, _plr, GRID_NETS, db, um)
dland = ly.create_cell('pt_direct_land'); top.insert(db.CellInstArray(dland.cell_index(), db.Trans()))   # direct pin landings (own cell: checks can drop it)
k = 0
for net in GRID_NETS:
    for n, p in nets.get(net, []):
        if net != 'VDD' and net != 'VSS' and man['blocks'].get(n, {}).get('master') == 'decap': continue
        if n in man['blocks'] and man['blocks'][n]['master'] == 'decap': continue
        if n == 'digital' and not C.KH_CONN: man['digital_ties_not_hooked'] += 1; continue      # pre-KH: tie-offs left to the macro
        if n == 'digital': man['digital_ties_not_hooked'] += 1      # KH_CONN: macro inputs the conn ties to VDD / VSS: hooked at the top level (coordinator ruling 2026-11-26; the macro pins stay as hardened)
        if (n, p, net) in PLATED: continue      # plated (island_trunks._plates)
        if n in PADS['pads'] and n not in C.PAD_HOOK.get(CHIP, ()) and (n, p) not in C.PAD_HOOK.get(CHIP, ()): continue      # pad-family supply pins land on the provider ring rails (DVDD / VSS bands), not on the grid; common.PAD_HOOK: pads whose supply pins do not reach the rails are hooked
        sh = pin_shapes_die(n, p)
        if not sh:
            if n in man['blocks'] or n in PADS['pads']: man['unconnectable'].append(dict(inst=n, pin=p, net=net, why='no pin shape (label) in the abstract'))
            continue
        # pin under (or on) its own strap: land it directly (Via4 from a Metal5 strap onto a Metal4 pin, or plain overlap)
        # instead of a hook net. Such a hook has both ends in one gcell: FastRoute gives it no guide and TritonRoute
        # leaves it unwired (43 rf / 59 wired open hooks, 2026-11-24).
        direct = 0; touched = False
        for pl, pb in sh:
            for sl_ in ('Metal4', 'Metal5'):       # the drawn grid metal (cut round blocks), not the uncut strap pieces
                ov = db.Region(pb) & (live[net][sl_] if net in live else metal.get((net, sl_), db.Region()))
                for on_ in GRID_NETS:
                    if on_ != net: ov -= metal.get((on_, sl_), db.Region()).sized(um(1))
                if ov.is_empty(): continue
                # only landings with room for >= 4 cuts (one-cut landings at a strap edge left isolated vias: atb_leaf_s
                # VSS open, 2026-11-24); same-layer overlaps are hooked like any other pin (an abstract pin rectangle can be
                # larger than its metal)
                if pl == 'Metal4' and sl_ == 'Metal5':
                    ovc = ov - _blkv4k
                    if ovc.sized(-um(0.4)).area() >= um(1.24)*um(1.24): direct += via_fill(dland, VIA["Via4"], ovc, inset=0.4)
                    elif min(pb.width(), pb.height()) >= um(0.46): direct += via_fill(dland, VIA["Via4"], ovc, inset=0.1, single=True)   # thin pin strip under the strap (atb cells): a row of cuts
        if direct >= 4:
            man.setdefault('direct_landings', []).append(dict(net=net, inst=n, pin=p, via4=direct)); continue
        c = sh[0][1].center(); best = None
        for sl in slots[net]:
            if sl[2]: continue
            b = sl[1]; d = max(b.left-c.x, c.x-b.right, 0)+max(b.bottom-c.y, c.y-b.top, 0)
            # a slot sharing a global-route gcell (8.4 um grid) with the pin gives a local net that FastRoute leaves
            # without a guide and TritonRoute leaves unwired: such slots rank behind every other one
            pb_ = sh[0][1]; gx = lambda v: v // GCELL
            same = not (gx(b.right) < gx(pb_.left) or gx(pb_.right) < gx(b.left) or gx(b.top) < gx(pb_.bottom) or gx(pb_.top) < gx(b.bottom))
            key = (same, d)
            if best is None or key < best[0]: best = (key, sl)
        if best is not None: best = (best[0][1], best[1])
        if best is None: man['unconnectable'].append(dict(inst=n, pin=p, net=net, why='no free strap slot')); continue
        d, sl = best; sl[2] = True; ln, cb = sl[0], sl[1]
        hn = f'HK{k}'; k += 1; hook_pins[hn] = (ln, cb, net)
        man['hooks'].append(dict(net=f'{net}__{hn}', inst=n, pin=p, layer=ln, piece=[fu(cb.left), fu(cb.bottom), fu(cb.right), fu(cb.top)], dist_um=round(fu(d), 1)))
# provider pad ties (KH-1, pt_provider_io.sv via chips/provider_io): the core pins a pad cell ties to VDD (IE / PU / PD / CS /
# PDRV of the model) or VSS (A / OE / SL / ...) join one hook net per cell and polarity, to the nearest free grid slot
_snap('after hooks/direct lands')
# decap hookup (decap_blk.py): Via3 from each decap cell's Metal3 rail bars onto the live grid Metal4 of the same net
# (flood-live, pdn_live), clear of other-net Metal4 and of MIM bottom plates (MIMTM.10: a bottom plate is reached only
# from above). Every decap cell needs >= 4 cuts per net, else DECAP UNHOOKED (place_lint gate)
man['decap_hookup'] = {}; _dbad = []
_pdn_m4 = db.Region(pdn.begin_shapes_rec(LI['Metal4'])).merged()
for n_, b_ in man['blocks'].items():
    if b_['kind'] != 'decap_array': continue
    if '_LO' in globals() and n_ in C.LO_ISLAND.get(CHIP, {}).get('decaps', [C.LO_ISLAND.get(CHIP, {}).get('decap')]): continue      # hooked onto the VDD_LO island straps below
    t_ = db.Trans.from_s(b_['trans']); got_ = {}
    for net_, rs_ in DCELLS[b_['cell']][1].items():
        # per rail: a cell's same-net rails are joined only through its devices, which LVS does not count (v1-rf15: decap_tile_32 /
        # _33 / decap_bank_25 VSS hooked on the bottom rail only, the top rail floated, LVS VSS in 3 pieces); every rail needs
        # its own cuts, the per-net total alone let an unhooked rail pass
        got_[net_] = 0; got_[net_ + '_rails'] = []
        for rail_ in db.Region([t_*db.Box(*[um(v) for v in r_]) for l_, r_ in rs_]).merged().each():
            bars_ = db.Region(rail_)
            land_ = bars_ & _live_net.get(net_, {}).get('Metal4', db.Region())
            for on_ in GRID_NETS:
                if on_ != net_: land_ -= metal.get((on_, 'Metal4'), db.Region()).sized(um(1))
            land_ -= MIM_BOT.sized(um(0.5))
            nr_ = via_fill(dland, VIA['Via3'], land_, inset=0.2, single=True) if not land_.is_empty() else 0      # single: a centred row on the 0.9 um edge bars (plan-rf25m LVS: edge rails had no cut, 2 of 3 rows per cell floated)
            if nr_ < 2:
                # no same-net grid Metal4 over the rail (straps cut round a neighbour, plan-rf25 decap_tile_13 / _15 VDD): a Metal4
                # landing pad under the live same-net Metal5 row, Via3 down to the bar and Via4 up to the row, clear of all other Metal4
                l5_ = (bars_ & _live_net.get(net_, {}).get('Metal5', db.Region())) - _pdn_m4.sized(um(1.5)) - MIM_BOT.sized(um(1.5))
                for on_ in GRID_NETS:
                    if on_ != net_: l5_ -= metal.get((on_, 'Metal5'), db.Region()).sized(um(1))
                l5_ = l5_.merged().sized(-um(0.1)).sized(um(0.1))
                if not l5_.is_empty():
                    dland.shapes(LI['Metal4']).insert(l5_)
                    n3_ = via_fill(dland, VIA['Via3'], l5_, inset=0.3); n4_ = via_fill(dland, VIA['Via4'], l5_ - _blkv4k, inset=0.3)
                    nr_ += min(n3_, n4_)
            got_[net_] += nr_; got_[net_ + '_rails'].append(nr_)
    man['decap_hookup'][n_] = got_
    if min(v_ for k_, v_ in got_.items() if k_ in ('VDD', 'VSS')) < 4 or any(min(got_.get(q_ + '_rails') or [0]) < 2 for q_ in ('VDD', 'VSS') if q_ in got_): _dbad.append([n_, got_])
man['decap_unhooked'] = _dbad
man['decap_pF'] = round(sum(DCELLS[b_['cell']][2]['mos_pF'] for b_ in man['blocks'].values() if b_['kind'] == 'decap_array'), 1)
print(f"DECAP {sum(1 for b_ in man['blocks'].values() if b_['kind'] == 'decap_array')} cells, MOS {man['decap_pF']} pF; unhooked {len(_dbad)}", _dbad[:6])
def io_pin_shapes(site, p):
    v = PADS['io'][site]; info = MJ.get(macro_of_io.get(site, ''), {}); o = info.get('origin', [0, 0]); t = RING_T*db.Trans.from_s(v['trans'])
    return [(ln, t*db.Box(um(r[0]+o[0]), um(r[1]+o[1]), um(r[2]+o[0]), um(r[3]+o[1]))) for ln, r in info.get('pins', {}).get(p, [])]
RING_T = next((i.trans for i in top.each_inst() if i.cell.name == 'retained_provider_ring'), db.Trans())
_cm = {c_[0]: c_[1] for c_ in comps}; macro_of_io = {s_: _cm[nm_] for s_, nm_ in iomap.items()}
man['io_ties'] = []
_TIE = {}      # drawn pad-tie metal per net (Metal2 / Metal3)
for r_ in PSITES:
    if r_['site'] not in iomap: continue
    for net in ('VDD', 'VSS'):
        tp_ = [p_ for p_, n_ in r_['pins'].items() if n_ == net and p_ in C.PIO.CORE[r_['cell']]]
        if not tp_: continue
        sh_ = [(p_, io_pin_shapes(r_['site'], p_)) for p_ in tp_]
        miss_ = [p_ for p_, x_ in sh_ if not x_]
        for p_ in miss_: man['unconnectable'].append(dict(inst=iomap[r_['site']], pin=p_, net=net, why='provider tie pin not in the abstract'))
        sh_ = [(p_, x_) for p_, x_ in sh_ if x_]
        if not sh_: continue
        c = db.Region([x_[0][1] for p_, x_ in sh_]).bbox().center()
        io_ = iomap[r_['site']]
        direct_ = (io_, sh_[0][0]) in C.PAD_DIRECT_TIE.get(CHIP, ()) and len(sh_) == 1
        def _tie_geo(cb_):
            # drawn tie (common.PAD_DIRECT_TIE): the pin strip carried out of the cell on Metal2 to the strap slot, Via2 /
            # Via3 (/ Via4) stack onto it; the router never has to reach a pin 20 um inside the pad cell (DRT, 2026-11-27)
            pb_ = max((b_ for l_, b_ in sh_[0][1] if l_ == 'Metal2'), key=lambda b_: max(b_.width(), b_.height()))
            horiz_ = pb_.width() >= pb_.height(); tc_ = cb_.center(); hw_ = um(0.3)
            if horiz_:
                end_ = pb_.left if abs(pb_.left - tc_.x) < abs(pb_.right - tc_.x) else pb_.right; y_ = pb_.center().y
                m2_ = db.Box(min(end_, tc_.x) - um(1.5), y_ - hw_, max(end_, tc_.x) + um(1.5), y_ + hw_)
                # Metal2 jog along the slot to its centre when the pin row is outside it (fpw-9: stacks landed beside the slot)
                jog_ = db.Box(tc_.x - hw_, min(y_, tc_.y) - hw_, tc_.x + hw_, max(y_, tc_.y) + hw_)
            else:
                end_ = pb_.bottom if abs(pb_.bottom - tc_.y) < abs(pb_.top - tc_.y) else pb_.top; x_ = pb_.center().x
                m2_ = db.Box(x_ - hw_, min(end_, tc_.y) - um(1.5), x_ + hw_, max(end_, tc_.y) + um(1.5))
                jog_ = db.Box(min(x_, tc_.x) - hw_, tc_.y - hw_, max(x_, tc_.x) + hw_, tc_.y + hw_)
            land_ = db.Box(tc_.x - um(1.5), tc_.y - um(1.5), tc_.x + um(1.5), tc_.y + um(1.5)) & cb_      # inside the slot, so the Via3 lands on the slot metal
            return m2_, jog_, land_
        # a drawn tie keeps its Metal2 / Metal3 clear of the other net's drawn ties (v1w-5: io_bidir_16 PD (VDD) and PU (VSS)
        # ties took slots in one column after the hook-slot trim and their Metal2 runs overlapped: VDD = VSS at place)
        _oth_tie = _TIE.get('VSS' if net == 'VDD' else 'VDD', db.Region()).sized(um(0.5))
        best = None
        for sl in slots[net]:
            if sl[2]: continue
            b = sl[1]; d = max(b.left-c.x, c.x-b.right, 0)+max(b.bottom-c.y, c.y-b.top, 0)
            if best is not None and d >= best[0]: continue
            if direct_ and not (db.Region(list(_tie_geo(b))) & _oth_tie).is_empty(): continue
            best = (d, sl)
        if best is None: man['unconnectable'] += [dict(inst=iomap[r_['site']], pin=p_, net=net, why='no free strap slot') for p_, x_ in sh_]; continue
        d, sl = best; sl[2] = True; ln, cb = sl[0], sl[1]
        if direct_:
            m2_, jog_, land_ = _tie_geo(cb)
            dland.shapes(LI['Metal2']).insert(jog_)
            _TIE[net] = _TIE.get(net, db.Region()) + db.Region([m2_, jog_, land_])
            dland.shapes(LI['Metal2']).insert(m2_); dland.shapes(LI['Metal2']).insert(land_); dland.shapes(LI['Metal3']).insert(land_)
            nv_ = via_fill(dland, VIA['Via2'], db.Region(land_), inset=0.3) + via_fill(dland, VIA['Via3'], db.Region(land_), inset=0.3)
            if ln == 'Metal5': dland.shapes(LI['Metal4']).insert(land_); nv_ += via_fill(dland, VIA['Via4'], db.Region(land_) - _blkv4k, inset=0.3)
            man.setdefault('io_direct_ties', []).append(dict(inst=io_, pin=sh_[0][0], net=net, slot=[fu(cb.left), fu(cb.bottom), fu(cb.right), fu(cb.top)], vias=nv_))
            man['io_ties'].append(dict(site=r_['site'], cell=r_['cell'], net=net, pins=[sh_[0][0]], direct=True)); continue
        hn = f'HK{k}'; k += 1; hook_pins[hn] = (ln, cb, net)
        man['hooks'].append(dict(net=f'{net}__{hn}', inst=io_, pin=sh_[0][0], more=[[io_, p_] for p_, x_ in sh_[1:]], layer=ln,
                                 piece=[fu(cb.left), fu(cb.bottom), fu(cb.right), fu(cb.top)], dist_um=round(fu(d), 1)))
        man['io_ties'].append(dict(site=r_['site'], cell=r_['cell'], net=net, pins=[p_ for p_, x_ in sh_]))
_snap('after io ties')
barcell = ly.create_cell('pt_island_bar') if bars else None
def _slots(cell_, reg_):
    # Metal5 slotting (DRM 14.7.3.6 / MSLOT5.1-.9, review vet2-f A-7): slot marks Metal5_Slot 81/3, 2 x 20 um along the bar's
    # long axis (current direction), 12 um apart along it (pitch 32) and across (pitch 14), alternate columns offset by 16
    # (staggered), >= 10 um inside the metal (MSLOT.5), >= 0.2 um off Via4 (MSLOT.8), >= 5 um off pads / MIM bottom plates
    # under FuseTop (MSLOT.9); only where the metal is wider than 28 um (sized -14 / +14), so no 30 um solid square is left
    wide_ = reg_.sized(-um(14)).sized(um(14))
    if wide_.is_empty(): return 0
    bb_ = reg_.bbox(); vert_ = bb_.height() >= bb_.width()
    _sv4 = top.begin_shapes_rec(VIA['Via4']); _sv4.region = reg_.bbox()      # every Via4 under the bar (MSLOT5.8: blocks' and grid cuts too)
    v4_ = (db.Region(cell_.begin_shapes_rec(VIA['Via4'])) + db.Region(_sv4)).merged().sized(um(0.2))
    ft_ = db.Region(top.begin_shapes_rec(ly.layer(75, 0))); dont_ = ((db.Region(top.begin_shapes_rec(LI['Metal4'])) & ft_).sized(um(5)) + db.Region(top.begin_shapes_rec(ly.layer(37, 0)))).sized(um(5))
    inner_ = reg_.sized(-um(10)); sl_ = ly.layer(81, 3); n_ = 0
    LA, LX = (um(32), um(14))
    A0, A1 = (bb_.bottom, bb_.top) if vert_ else (bb_.left, bb_.right)
    X0, X1 = (bb_.left, bb_.right) if vert_ else (bb_.bottom, bb_.top)
    # columns / rows spread evenly between the 10 um edge margins (plan-rf25e MSLOT5.1: a 36 um unslotted strip at the far edge
    # of the even-pitch lattice): column pitch <= 14 um (>= 12: slot space 10 + width 2), row pitch 30-32 um (slot space >= 10)
    spread = lambda a0, a1, pmax, pmin: [a0] if a1 <= a0 else [a0 + (a1 - a0) * i // n for i in range(n + 1)] if False else \
        (lambda n: [a0 + (a1 - a0) * i // n for i in range(n + 1)])(max(1, min(-(-(a1 - a0) // pmax), (a1 - a0) // pmin)))
    cols = spread(X0 + um(10), X1 - um(12), um(14), um(12))
    rows = spread(A0 + um(10), A1 - um(30), um(32), um(30))
    for k_, x_ in enumerate(cols):
        x_ = x_ // 5 * 5
        rr_ = rows if k_ % 2 == 0 else [r + (rows[1] - rows[0]) // 2 for r in rows[:-1]] if len(rows) > 1 else rows
        for a_ in rr_:
            a_ = a_ // 5 * 5
            b_ = db.Box(x_, a_, x_ + um(2), a_ + um(20)) if vert_ else db.Box(a_, x_, a_ + um(20), x_ + um(2))
            r_ = db.Region(b_)
            if (r_ - inner_).is_empty() and not (r_ & wide_).is_empty() and (r_ & v4_).is_empty() and (r_ & dont_).is_empty():
                cell_.shapes(sl_).insert(b_); n_ += 1
    return n_
man['island_bars'] = []
# BAR_VIA_KEEP (default on for pt_wired, fp-wired 2026-11-28): bar Via4 never within 0.36 um of an existing Via4 (blocks, grid):
# fpw-14 drc_main V4.1 604 / V4.2a 713 where bar cuts overlapped pt_wiredtx8's own Via4 under its Metal5 ties
_v4keep = db.Region(top.begin_shapes_rec(VIA['Via4'])).sized(um(0.36)) if bars and os.environ.get('BAR_VIA_KEEP', '1' if CHIP == 'wired' else '0') == '1' else db.Region()
for bd in bars:
    barcell.shapes(LI['Metal5']).insert(bd['region']); barcell.shapes(LI['Metal4']).insert(bd['m4'])
    nv = via_fill(barcell, VIA['Via4'], (bd['m4'] & bd['region']) - _v4keep, inset=0.5) if not bd['m4'].is_empty() else 0
    if bd.get('tie_vias') and bd['tie_vias'][0] in man['blocks']:
        st_ = C.STAGED.get(CHIP, {}).get(bd['tie_vias'][0], {}); rp_ = R+st_.get('report', '')
        if os.path.isfile(rp_):
            ties_ = json.load(open(rp_)).get('ties', {}).get('VDD', {}); bx_, by_ = man['blocks'][bd['tie_vias'][0]]['bbox'][:2]
            for tn_ in bd['tie_vias'][1]:
                if tn_ in ties_:
                    t_ = ties_[tn_]; land_ = bd['m4'] & db.Region(db.Box(um(bx_+t_[0]), um(by_+t_[2]), um(bx_+t_[1]), um(by_+t_[3])))
                    nv += via_fill(barcell, VIA['Via4'], land_ - _v4keep, inset=0.4)
    for i_, p_ in bd['vias']:
        for ln, b in pin_shapes_die(i_, p_):
            land = db.Region(b) & bd['region']
            if ln == 'Metal4' and not bd.get('merged'): nv += via_fill(barcell, VIA['Via4'], land - _v4keep, inset=0.3)
    if bd.get('lo_island') and C.LO_ISLAND[CHIP].get('expose'):
        # the router reaches the island only at its exposed corner (plan-rf25: pin access on the whole 0.4 mm2 row set ended
        # in 'bad numeric conversion: positive overflow'); the rest of the rows is an obstruction like the grid
        _ex = C.LO_ISLAND[CHIP]['expose']; _ex = _ex if isinstance(_ex[0], (list, tuple)) else [_ex]
        bd['pin_region'] = (bd['region'] & db.Region([db.Box(*[um(v) for v in e_]) for e_ in _ex])).merged()
        # one LEF pin per exposed window: windows on island pieces that no drawn metal joins (decap_vddlo_b sits beyond lo_mmd's
        # no-over halo) must be joined by the router, which treats the shapes of one pin as already connected (v1-rf15 LVS:
        # VDD_LO in 2 pieces, qvco / lo_vtdet / decap_vddlo_b apart from lo_vreg VOUT)
        bd['pin_parts'] = [(bd['region'] & db.Region(db.Box(*[um(v) for v in e_]))).merged() for e_ in _ex]
        # evidence per named VDD_LO piece for the preroute supplies check: a routed pin window inside it, or Via4 onto VOUT
        _cfg_ = C.LO_ISLAND[CHIP]; _pcs = [('island', man['lo_island']['bbox'])] + [(n_, list(e_)) for n_, e_ in zip(_cfg_.get('decaps', [])[1:], _cfg_.get('extra', []))]
        man['lo_island']['pieces'] = []
        for n_, bx_ in _pcs:
            r_ = db.Region(db.Box(*[um(v) for v in bx_]))
            if n_ == 'island' and _cfg_.get('extra'): r_ -= db.Region([db.Box(*[um(v) for v in e_]) for e_ in _cfg_['extra']])
            man['lo_island']['pieces'].append(dict(name=n_, bbox=bx_, pin_window=not (bd['pin_region'] & r_).is_empty()))
    nsl_ = 0 if bd.get('lo_island') else _slots(barcell, bd['region'])      # island rows are 27 um wide (no slots)
    man['island_bars'].append(dict(slots=nsl_, net=bd['net'], merged_with_cell_metal5=bd['merged'], area_mm2=round(bd['region'].area()/1e12, 4), via4=nv,
                                   bbox=[fu(v) for v in (bd['region'].bbox().left, bd['region'].bbox().bottom, bd['region'].bbox().right, bd['region'].bbox().top)]))
# drawn straps (common.DRAWN_STRAPS, fp-wired 2026-11-28): a short wide Metal5 strap joins two pins of one net, with a Via4
# array onto a Metal4 end; drawn into the bar cell (so it is in the pdn obstruction), and the first end leaves the routed net
# (pt_wired WRX-24: usb_gndsw.TERM_VCM to pad_usb.TERM_VCM <= 0.2 ohm)
man['drawn_straps'] = []
STRAP_DROP = set()
for st_ in C.DRAWN_STRAPS.get(CHIP, []):
    (ia_, pa_), (ib_, pb_) = st_['a'], st_['b']
    A_ = pin_shapes_die(ia_, pa_); B_ = pin_shapes_die(ib_, pb_)
    if not A_ or not B_ or barcell is None: man['drawn_straps'].append(dict(st_, error='pin missing')); continue
    ra_ = db.Region([b for l, b in A_]).bbox(); rb_ = db.Region([b for l, b in B_]).bbox()
    y0_, y1_ = max(ra_.bottom, rb_.bottom), min(ra_.top, rb_.top)
    if y1_ - y0_ < um(2.0): man['drawn_straps'].append(dict(st_, error='pins do not overlap in y')); continue
    sb_ = db.Box(min(ra_.left, rb_.left), y0_, max(ra_.right, rb_.right), y1_)
    # the strap may not touch any block metal but its two pins (v1w-9: the Metal5 strap ran on into pad_usb over its own
    # Metal5 and joined TERM_VCM to VSS / RAIL_wired_tx / VDD): Metal5 only outside other metal (2.5 um, as blkmetal), and
    # where a pin is Metal4 a Metal4 bridge from the Metal5 end onto it, itself kept off other Metal4
    own_ = {ln_: db.Region([b for l, b in A_ + B_ if l == ln_]).sized(um(2.5)) for ln_ in ('Metal4', 'Metal5')}
    # every placed cell's metal (blkmetal leaves out the provider ring, where pad metal sits), but not the grid / bars
    def _allm(ln_):
        r_ = db.Region()
        for i_ in top.each_inst():
            if i_.cell.name in ('pt_pdn', 'pt_island_bar', 'pt_direct_land', 'pt_antdiode', 'pt_antdiode_s'): continue
            bb_ = i_.bbox()
            if not bb_.overlaps(sb_.enlarged(um(5), um(5))): continue
            r_ += (db.Region(i_.cell.begin_shapes_rec(LI[ln_])).transformed(i_.trans) & db.Region(sb_.enlarged(um(5), um(5))))
        return r_.merged().sized(um(0.5))
    oth_ = {ln_: (_allm(ln_) - own_[ln_]).merged() for ln_ in ('Metal4', 'Metal5')}
    s5_ = (db.Region(sb_) - oth_['Metal5']).merged()
    s5_ = db.Region([q for q in s5_.each() if not (db.Region(q).sized(um(0.1)) & db.Region([b for l, b in A_])).is_empty()])      # the piece on the first pin (a)
    barcell.shapes(LI['Metal5']).insert(s5_)
    nv_ = 0; bad_ = []
    _hit4 = {pin_: any(l_ == 'Metal4' and not (db.Region(b_) & s5_).is_empty() for l_, b_ in P_) for pin_, P_ in (('a', A_), ('b', B_))}
    for pin_, l_, b_ in [('b', l, b) for l, b in B_] + [('a', l, b) for l, b in A_]:
        if l_ != 'Metal4': continue
        if (db.Region(b_) & s5_).is_empty():      # the Metal5 stops short of this pin: Metal4 bridge across the gap
            if _hit4[pin_]: continue                # another Metal4 rect of the same pin already lands under the strap
            br_ = db.Region(db.Box(min(s5_.bbox().right, b_.left) - um(4), y0_, max(s5_.bbox().right, b_.left) + um(1), y1_)) if b_.left >= s5_.bbox().right else db.Region(db.Box(min(b_.right, s5_.bbox().left) - um(1), y0_, max(b_.right, s5_.bbox().left) + um(4), y1_))
            if not (br_ & oth_['Metal4']).is_empty(): bad_.append(f'Metal4 bridge to {l_} pin touches other Metal4')
            barcell.shapes(LI['Metal4']).insert(br_); land_ = br_ & s5_
        else:
            land_ = db.Region(b_) & s5_; barcell.shapes(LI['Metal4']).insert(land_)
        nv_ += via_fill(barcell, VIA['Via4'], land_, inset=0.3)
    L_ = fu(s5_.bbox().width()); w_ = fu(s5_.bbox().height()); R_ = 0.070*L_/max(w_, 1e-3) + 0.104*5.0/max(w_, 1e-3) + 4.5/max(nv_, 1)      # Metal5 0.070 ohm/sq + a ~5 um Metal4 bridge 0.104 ohm/sq + the Via4 array (4.5 ohm per cut, in parallel)
    if nv_ == 0: bad_.append('no Via4 between the strap and a Metal4 pin')
    STRAP_DROP.add((ia_, pa_))
    man['drawn_straps'].append(dict(net=st_['net'], box=[fu(v) for v in (s5_.bbox().left, s5_.bbox().bottom, s5_.bbox().right, s5_.bbox().top)], via4=nv_, r_ohm=round(R_, 4), r_max=st_.get('r_max'), **({'error': '; '.join(bad_)} if bad_ else {})))
print('drawn straps', man['drawn_straps'])
LO_STRAPS = LOI.draw(globals(), barcell) if barcell else None
if LO_STRAPS:
    # the island's decap block: Via3 from its rail bars onto the island straps of the same net (VDD pin = the island net)
    _cfg = C.LO_ISLAND[CHIP]
    for n_ in _cfg.get('decaps', [_cfg['decap']]):
     if n_ in man['blocks'] and man['blocks'][n_]['kind'] == 'decap_array':
        b_ = man['blocks'][n_]; t_ = db.Trans.from_s(b_['trans']); got_ = {}
        for p_, rs_ in DCELLS[b_['cell']][1].items():
            tgt_ = LO_STRAPS[_cfg['net'] if p_ == 'VDD' else 'VSS']
            land_ = db.Region([t_*db.Box(*[um(v) for v in r_]) for l_, r_ in rs_]) & tgt_
            got_[p_] = via_fill(barcell, VIA['Via3'], land_, inset=0.2, single=True) if not land_.is_empty() else 0
        man['decap_hookup'][n_] = got_
        if min(got_.values()) < 4: man['decap_unhooked'].append([n_, got_])
     else: man['decap_unhooked'].append([n_, 'island decap block not placed'])
    MIM_BOT = (MIM_BOT + _LO['bot']).merged()
# routed wide straps (v2 PDN-18 / INT-39, common.ROUTED_STRAPS): a minimum-resistance wide Metal4 / Metal5 path from pin a
# to pin b (or onto the net's own island bar, b='bar') around every other shape drawn so far (strap_route.py), with Via4
# arrays at layer changes and onto a pin on the other layer. Drawn into the bar cell and exposed as a pin of its net like
# an island bar: both pins leave the routed net, the net's other pins route to the strap. route_rc_gate.py reads r_ohm.
import strap_route as SRT
man['routed_straps'] = []
# v3 PDN-13 (K2 P0, coordinator 2026-12-04): every supply pin of >= GRIDSTRAP_MA (chips/<chip>/pin_currents.json avg_ma)
# without an EM-clean plate (plate failed 'no path' / clipped, or never tried) gets a drawn wide Metal4 / Metal5 strap from
# the pin onto its own grid net nearby (b='grid'); its router hook stays as well (HOOKMC). place_lint fails a pin left without
# either (plate_fail).
_HCFG = C.HOOK_CFG.get(CHIP, dict(hookmc_ma=2.0, gridstrap_ma=5.0, heavy=True)); GRIDSTRAP_MA = _HCFG['gridstrap_ma']
_pcj0 = f'/repo/projects/programmable_transceiver_platform/integration/chips/{CHIP}/pin_currents.json'
_GS = []; man['heavy_pins'] = {}
if os.path.exists(_pcj0):
    _hp = {}
    for r_ in json.load(open(_pcj0))['rows']:
        if r_['kind'] == 'supply' and r_['net'] in ('VDD', 'VSS') and not r_['inst'].startswith('pad_') and r_['inst'] not in ('digital', 'host') and r_['inst'] in man['blocks']:
            k_ = (r_['inst'], r_['pin'], r_['net']); _hp[k_] = max(r_['avg_ma'], _hp.get(k_, 0.0))
    for (i_, n_), ma_ in (TRK.HEAVY.get(CHIP, {}) if _HCFG['heavy'] else {}).items():      # K2 (k2_hookir) rates pins at island_trunks.HEAVY: the larger of the two
        if i_ in man['blocks']: k_ = (i_, n_, n_); _hp[k_] = max(ma_, _hp.get(k_, 0.0))
    for (i_, p_, n_), ma_ in sorted(_hp.items()):
        if ma_ < GRIDSTRAP_MA: continue
        pl_ = man.get('grid_plates', {}).get(f'{i_}.{n_}', {})
        ok_ = bool(pl_) and 'error' not in pl_ and pl_.get('em_ok') is not False
        man['heavy_pins'][f'{i_}.{p_}'] = dict(net=n_, mA=ma_, plate_ok=ok_)
        if not ok_: _GS.append(dict(net=n_, a=(i_, p_), b='grid', mA=ma_))
_STRAPS = list(C.ROUTED_STRAPS.get(CHIP, [])) + _GS
if _STRAPS and barcell is not None:
    _ex = (db.Region(top.begin_shapes_rec(VIA['Via4'])) + db.Region(barcell.begin_shapes_rec(VIA['Via4'])) + db.Region(top.begin_shapes_rec(ly.layer(75, 0)))
           + db.Region(top.begin_shapes_rec(ly.layer(37, 0)))).merged()
    _ox = {ln_: (db.Region(top.begin_shapes_rec(LI[ln_])) + db.Region(barcell.begin_shapes_rec(LI[ln_])) + _ex).merged() for ln_ in ('Metal4', 'Metal5')}
    # every other block pin keeps its way up: a Metal1-3 pin + 3 um is a Metal4 obstruction (as the grid's pin windows)
    _spw = {}; _own = {}
    for n2_, us2_ in nets.items():
        for i2_, p2_ in us2_:
            for l2_, b2_ in pin_shapes_die(i2_, p2_):
                if l2_ in ('Metal1', 'Metal2', 'Metal3'): _spw.setdefault(n2_, db.Region()).insert(b2_.enlarged(um(3), um(3)))
    for st_ in _STRAPS:
        net_ = st_['net']; ia_, pa_ = st_['a']
        rec_ = dict(net=net_, a=list(st_['a']), b=list(st_['b']) if st_['b'] not in ('bar', 'grid') else st_['b'])
        if st_['b'] == 'grid': rec_['mA'] = st_['mA']
        A_ = pin_shapes_die(ia_, pa_)
        near_ = False
        if st_['b'] == 'grid':
            _A0 = db.Region([b_ for l_, b_ in A_]).bbox().enlarged(um(150), um(150))
            B_ = [(ln_, tz_.bbox()) for ln_ in ('Metal4', 'Metal5') for p_ in (live[net_][ln_] & db.Region(_A0)).merged().each() for tz_ in p_.decompose_trapezoids(1)] if net_ in live else []
        elif st_['b'] == 'bar':
            _br = db.Region([p_ for bd_ in bars if bd_['net'] == net_ for p_ in bd_['region'].each()]).merged()
            B_ = [('Metal5', tz_.bbox()) for p_ in _br.each() for tz_ in p_.decompose_trapezoids(1)]
        else: B_ = pin_shapes_die(*st_['b'])
        Breal_ = list(B_)      # real shapes (the obstacles give way to these only)
        if B_ and st_['b'] != 'bar' and not any(l_ in ('Metal4', 'Metal5') for l_, b_ in B_):
            # pin b below Metal4 (a pad's Metal3 pin): the strap ends over / beside it (6 um) and pin b stays on the routed net,
            # which joins it to the strap (a pin of the net on Metal4 and Metal5) with the net's multi-cut NDR
            near_ = True; rec_['near'] = True
            B_ = [(l2_, b_.enlarged(um(6), um(6))) for l_, b_ in B_ for l2_ in ('Metal4', 'Metal5')]
        if not A_ or not B_: man['routed_straps'].append(dict(rec_, skipped='pin missing')); continue
        # the net's straps drawn so far are a target too (several loads onto one switch output)
        _ownb = [(ln_, tz_.bbox()) for ln_, r2_ in _own.get(net_, {}).items() for p_ in r2_.each() for tz_ in p_.decompose_trapezoids(1)]
        B_ = B_ + _ownb
        obs_ = {ln_: (_ox[ln_] - db.Region([b_ for l_, b_ in A_ + Breal_ + _ownb if l_ == ln_])).merged() for ln_ in ('Metal4', 'Metal5')}
        obs_['Metal4'] = (obs_['Metal4'] + db.Region([p_ for n2_, r2_ in _spw.items() if n2_ != net_ for p_ in r2_.each()])).merged()
        r_ = SRT.route(db, um, obs_, A_, B_, st_.get('widths', (20, 14, 10, 6, 4, 2)), die=(0, 0, C.DIE[2], C.DIE[3]), m4_mult=st_.get('m4_mult', 1.0), end_wide=st_['b'] == 'grid')
        if True:      # every strap (v3.1: wired VREG_TX / RAIL_wired_rx slicer, rf RAIL_lod lo_obs_q / RAIL_conv adc_i landed with 1 cut)
            # a narrow pin (2 um Metal5 next to the other rail's pin): the 1 um raster cannot centre the end square on it, or the
            # end lands on the other layer with one cut; retry on a 0.5 um raster with 0.5 um narrow gap (> Metal4/5 spacing)
            def _cuts(rr_):
                if 'error' in rr_: return 0
                t_ = ly.create_cell('pt_strap_probe0'); k_ = min([via_fill(t_, VIA['Via4'], l_, inset=0.3, single=True) for l_ in rr_['land']] + [via_fill(t_, VIA['Via4'], db.Region(v_), inset=0.3) for v_ in rr_['vias']] + [99])
                ly.delete_cell(t_.cell_index()); return k_
            if _cuts(r_) < 2:
                r2_ = SRT.route(db, um, obs_, A_, B_, st_.get('widths', (20, 14, 10, 6, 4, 3, 2)), g=0.5, gap_n=0.5, die=(0, 0, C.DIE[2], C.DIE[3]), m4_mult=st_.get('m4_mult', 1.0), end_wide=True)      # end_wide as the pre-v4 grid retry: v4a1 wired VREG_CDR (pin-ended) lost its strap with end_wide=False
                if _cuts(r2_) >= 2: r_ = r2_
        if 'error' not in r_ and st_['b'] not in ('bar', 'grid') and not near_:      # ended on an earlier strap of the net, not on pin b
            _bp = pin_shapes_die(*st_['b']); rec_['on_pin_b'] = any(b_.overlaps(r_['end_box'][1]) for l_, b_ in _bp)
        if 'error' in r_: man['routed_straps'].append(dict(rec_, skipped=r_['error'])); print('ROUTED STRAP skipped', net_, r_['error']); continue
        # Via4 counts first, in a scratch cell: a strap with a < 2-cut layer change or pin landing is not drawn at all (the net
        # stays routed, and route_rc_gate.py judges it); only clean straps go into the bar cell
        _tmp = ly.create_cell('pt_strap_probe'); R_ = r_['r_wire']; nv_ = 0; bad_ = []; _lc = []
        for v_ in r_['vias']:
            k_ = via_fill(_tmp, VIA['Via4'], db.Region(v_), inset=0.3); nv_ += k_; R_ += 4.5/max(k_, 1); _lc.append(k_)
            if k_ < 2: bad_.append('layer change with < 2 Via4 cuts')
        for l_ in r_['land']:
            k_ = via_fill(_tmp, VIA['Via4'], l_, inset=0.3, single=True); nv_ += k_; R_ += 4.5/max(k_, 1); _lc.append(k_)
            if k_ < 2: bad_.append('pin landing with < 2 Via4 cuts')
        ly.delete_cell(_tmp.cell_index())
        if bad_:
            man['routed_straps'].append(dict(rec_, skipped='; '.join(sorted(set(bad_))), r_ohm=round(R_, 3))); print('ROUTED STRAP skipped', net_, st_['a'], bad_); continue
        # v4 (rf-only): close <=0.50 um same-net M5 notches where a 1 um-gridded routed strap meets a
        # sub-micron-aligned pin (e.g. lo_ext.VDD y=1733.05 vs strap shoulder y=1733.00 -> MT.2a < 0.46 um).
        _pm5 = db.Region([b_ for l_, b_ in A_ + Breal_ if l_ == 'Metal5'])
        if CHIP == 'rf' and not r_['m5'].is_empty() and not _pm5.is_empty():
            _gap = ((r_['m5'] + _pm5).merged().sized(um(0.25)).sized(-um(0.25)) - (r_['m5'] + _pm5) - obs_['Metal5'].sized(um(0.50))).merged()
            if not _gap.is_empty(): r_['m5'] = (r_['m5'] + _gap).merged()
        barcell.shapes(LI['Metal4']).insert(r_['m4']); barcell.shapes(LI['Metal5']).insert(r_['m5'])
        for v_ in r_['vias']: via_fill(barcell, VIA['Via4'], db.Region(v_), inset=0.3)
        for l_ in r_['land']: via_fill(barcell, VIA['Via4'], l_, inset=0.3, single=True)
        for ln_, m_ in (('Metal4', r_['m4']), ('Metal5', r_['m5'])):
            _ox[ln_] = (_ox[ln_] + m_).merged(); _o2 = _own.setdefault(net_, {}); _o2[ln_] = (_o2.get(ln_, db.Region()) + m_).merged()
        _ex = (_ex + db.Region(barcell.begin_shapes_rec(VIA['Via4']))).merged()
        for ln_ in _ox: _ox[ln_] = (_ox[ln_] + _ex).merged()
        man['routed_straps'].append(dict(rec_, r_ohm=round(R_, 3), r_wire=r_['r_wire'], len_um=r_['len_um'], w_min=r_['w_min'], via4=nv_, ends=r_['ends'],
                                         ))
        if st_['b'] == 'grid':
            man['routed_straps'][-1].update(kind='grid', land_cuts=_lc)
        elif not r_['m5'].is_empty():
            _v = [tuple(st_['a'])] + ([tuple(st_['b'])] if st_['b'] != 'bar' and not near_ else [])
            # v4 (rf-only): routed b='bar' straps touching an existing non-split exposed bar of the same net
            # (e.g. RAIL_rf_tx BAR0 + lo_txbuf/rfdriver straps) merge into that single pt_pdn PIN so OpenROAD
            # does not see overlapping same-net PIN BAR* shapes on pt_pdn (DRT-0206 checkConnectivity break).
            _mg = next((b_ for b_ in bars if CHIP == 'rf' and st_['b'] == 'bar' and b_.get('expose') and b_['net'] == net_ and not b_.get('pin_parts')
                        and (not (b_['region'] & r_['m5'].sized(um(0.05))).is_empty() or not (b_.get('m4', db.Region()) & r_['m4'].sized(um(0.05))).is_empty())), None)
            if _mg is not None:
                _mg['region'] = (_mg['region'] + r_['m5']).merged()
                _mg['m4'] = (_mg.get('m4', db.Region()) + r_['m4']).merged()
                _mg['vias'] = list(_mg['vias']) + _v
                _mg['strap'] = True
            else:
                bars.append(dict(net=net_, region=r_['m5'], m4=r_['m4'], expose=True, vias=_v, strap=True))
        else: STRAP_DROP.add(tuple(st_['a']))
    print('routed straps', [(d_['net'], d_['a'], d_.get('r_ohm'), d_.get('w_min'), d_.get('skipped')) for d_ in man['routed_straps']])
    # hooks were given their grid slots before the straps existed: a slot beside another net's strap on its own layer, or
    # under / over one on the adjacent layer, is the plan-rf25e trap again (v3 t4: VSS__HK231 / HK249 shorted into
    # RAIL_lo / RAIL_rf_tx straps). Such hooks move to the nearest free slot clear of every strap (TRK.slot_filter rule).
    _splr = {(n_, ln_): r2_ for n_, d_ in _own.items() for ln_, r2_ in d_.items()}
    TRK.slot_filter(slots, _splr, GRID_NETS, db, um)      # free slots near a strap: taken out of the pool
    man['hooks_moved_off_straps'] = []
    _adj = {'Metal4': 'Metal5', 'Metal5': 'Metal4'}
    for h_ in man['hooks']:
        net0_, hn_ = h_['net'].split('__'); ln_, cb_, _n = hook_pins[hn_]
        bad_ = False
        for (pn_, pln_), pr_ in _splr.items():
            if pn_ == net0_: continue
            if (pln_ == ln_ and not (pr_ & TRK.landing_clear(db.Region(cb_), pln_, db, um)).is_empty()) or (pln_ == _adj.get(ln_) and not (pr_ & db.Region(cb_)).is_empty()):
                bad_ = True; break
        if not bad_: continue
        sh_ = pin_shapes_die(h_['inst'], h_['pin']) or (io_pin_shapes(next(s_ for s_, i_ in iomap.items() if i_ == h_['inst']), h_['pin']) if h_['inst'] in iomap.values() else [])
        c_ = sh_[0][1].center() if sh_ else cb_.center(); best_ = None
        for sl_ in slots[net0_]:
            if sl_[2]: continue
            b_ = sl_[1]; d_ = max(b_.left-c_.x, c_.x-b_.right, 0)+max(b_.bottom-c_.y, c_.y-b_.top, 0)
            if best_ is None or d_ < best_[0]: best_ = (d_, sl_)
        if best_ is None: man['unconnectable'].append(dict(inst=h_['inst'], pin=h_['pin'], net=net0_, why='hook slot under a strap, no free slot')); continue
        d_, sl_ = best_; sl_[2] = True; hook_pins[hn_] = (sl_[0], sl_[1], net0_)
        man['hooks_moved_off_straps'].append(dict(net=h_['net'], inst=h_['inst'], pin=h_['pin'], old=h_['piece'], dist_um=round(fu(d_), 1)))
        if h_['pin'] == net0_: h_['mc_force'] = True      # a supply pin lost its old slot's direct landing: HOOKMC (2 x 2 cuts) on the new one (v3.1 prescale_conv.VSS); tie hooks carry no current
        h_.update(layer=sl_[0], piece=[fu(sl_[1].left), fu(sl_[1].bottom), fu(sl_[1].right), fu(sl_[1].top)], dist_um=round(fu(d_), 1))
    print('hooks moved off straps', len(man['hooks_moved_off_straps']), [(m_['net'], m_['inst'], m_['pin']) for m_ in man['hooks_moved_off_straps']][:12])
if barcell: top.insert(db.CellInstArray(barcell.cell_index(), db.Trans()))
# grid LEF: hook pieces are pins, everything else of the grid is an obstruction
_snap('after island bars')
Lp = ['MACRO pt_pdn', '  CLASS BLOCK ;', '  ORIGIN 0 0 ;', '  FOREIGN pt_pdn 0 0 ;', f'  SIZE {C.DIE[2]:.3f} BY {C.DIE[3]:.3f} ;', '  SYMMETRY X Y ;']
# HOOK_DUAL (default on for pt_wired, fp-wired 2026-11-27): a Metal5 hook slot over same-net Metal4 (ring, crossings) is a
# pin on Metal4 too (1 um inside the slot, opened in the Metal4 obstruction); the Metal4 under it is drawn and joined by
# the grid's Via4 array, so the router lands on Metal4 instead of putting a Via4 off the slot (fpw-2: 20 Metal5 shorts)
HOOK_DUAL = os.environ.get('HOOK_DUAL', '1') == '1'      # on for both chips (plan-rf6: 40+ ring hook shorts without it)
dual4 = {}
for hn, (ln, cb, net) in hook_pins.items():
    if HOOK_DUAL and ln == 'Metal5' and (net, 'Metal4') in metal:
        r4_ = (db.Region(cb).sized(-um(1.0)) & metal[(net, 'Metal4')]).merged()
        r4_ = db.Region([p_ for p_ in r4_.each() if min(p_.bbox().width(), p_.bbox().height()) >= um(2.0)])
        if not r4_.is_empty(): dual4[hn] = r4_
# hook pin shapes keep 0.6 um off the grid's own Via4 cuts: the router waives the pdn Via4 obstruction inside a pin it
# connects to and dropped its access cut into the grid's array (plan-rf13 V4.1 x4 at 2962, 4714, a ring hook slot). The
# carved-out slot metal stays an obstruction; a pin with no usable piece left (min side 1 um) keeps its full shape
_v4o = (_v4f + (PL.via4_region(ly, barcell, VIA['Via4'], _v4c) if barcell else db.Region())).merged()
_v4k = _v4o.sized(um(0.6)); pin_sh = {}; man['hook_pins_carved'] = 0
def _carve(reg_):
    r_ = (reg_ - _v4k).merged().sized(-um(0.5)).sized(um(0.5)) & reg_      # opening: no piece narrower than 1 um (plan-rf16
    return r_ if not r_.is_empty() else reg_                               # HK339: 0.2 / 0.3 um slivers, no access point)
_hn_inst = {h_['net'].split('__')[1]: (h_['inst'], h_['net'].split('__')[0]) for h_ in man['hooks']}
_inset_pins = set(_HCFG.get('pin_inset_pins', ())) | set(_HCFG.get('mc_narrow_pins', ()))
for hn, (ln, cb, net) in hook_pins.items():
    _reg0 = db.Region(cb)
    if _hn_inst.get(hn) in _inset_pins and min(cb.width(), cb.height()) >= um(3.0):
        _reg0 = _reg0.sized(-um(0.5))
    sh_ = {ln: _carve(_reg0)}
    if hn in dual4: sh_['Metal4'] = _carve(dual4[hn])
    if any((sh_[l_] ^ (db.Region(cb) if l_ == ln else dual4[hn])).area() > 0 for l_ in sh_): man['hook_pins_carved'] += 1
    pin_sh[hn] = sh_
    Lp += [f'  PIN {hn}', '    DIRECTION INOUT ;', '    USE SIGNAL ;', '    PORT']
    for l_, r_ in sh_.items():
        for p_ in r_.each():
            for tz in p_.decompose_trapezoids(1):
                b = tz.bbox(); Lp.append(f'      LAYER {l_} ; RECT {fu(b.left):.3f} {fu(b.bottom):.3f} {fu(b.right):.3f} {fu(b.top):.3f} ;')
    Lp += ['    END', f'  END {hn}']
_pins_on = lambda l_: db.Region([q_ for sh_ in pin_sh.values() if l_ in sh_ for q_ in sh_[l_].each()])
# exposed bars (ISLAND_BARS expose=True): the bar's Metal5 is a pin of its rail net; the switch VISL pins under it leave the
# routed net (the bar joins them by Via4), so the router never digs into the switch for VISL (RAIL_rf_tx-VDD, 2026-11-24)
bar_pins = {}
BAR_NOHALO = os.environ.get('BAR_NOHALO', '1') == '1'      # both chips (plan-rf25k: RAIL_rf_rx wire in its own bar's halo, DRT short with pdn)
for k_, bd in enumerate(bars):
    if not bd.get('expose'): continue
    pn_ = f'BAR{k_}'; bar_pins[pn_] = bd
    parts_ = [r_ for r_ in bd.get('pin_parts', [bd.get('pin_region', bd['region'])]) if not r_.is_empty()]
    bd['pin_names'] = [pn_] + [f'BARW{k_}_{i_}' for i_ in range(1, len(parts_))]
    for nm_, r_ in zip(bd['pin_names'], parts_):
        Lp += [f'  PIN {nm_}', '    DIRECTION INOUT ;', '    USE SIGNAL ;', '    PORT']
        for poly in r_.merged().each():
            for tz in poly.decompose_trapezoids(1):
                b = tz.bbox(); Lp.append(f'      LAYER Metal5 ; RECT {fu(b.left):.3f} {fu(b.bottom):.3f} {fu(b.right):.3f} {fu(b.top):.3f} ;')
        if bd.get('strap') and nm_ == pn_:      # routed straps: their Metal4 is a pin too (a Metal3 pad pin joins from below)
            for poly in bd['m4'].merged().each():
                for tz in poly.decompose_trapezoids(1):
                    b = tz.bbox(); Lp.append(f'      LAYER Metal4 ; RECT {fu(b.left):.3f} {fu(b.bottom):.3f} {fu(b.right):.3f} {fu(b.top):.3f} ;')
        Lp += ['    END', f'  END {nm_}']
Lp.append('  OBS')
for ln in ('Metal2', 'Metal3', 'Metal4', 'Metal5'):
    reg = (db.Region(pdn.begin_shapes_rec(LI[ln])) + (db.Region(barcell.begin_shapes_rec(LI[ln])) if barcell else db.Region())).merged() - _pins_on(ln)
    if ln == 'Metal5':
        for bd in bar_pins.values(): reg -= bd.get('pin_region', bd['region'])
    # wide-metal spacing (M4.2b / MT.2b: space to metal wider than 10 um) is not in the router's tech LEF: wide grid / ring /
    # bar shapes are obstructions 0.5 um larger, so router wiring keeps the wide-metal spacing (165 of the 180 pt_rf precheck
    # DRC errors were router wiring at the straps, 2026-11-24)
    if ln in ('Metal4', 'Metal5'):
        # the wide test runs on the full metal (hook slots included), so a slot pin keeps a 0.5 um halo too: hook wires along
        # their own strap stayed 0.28 um off it (plan-rf4: 22 x M4.2b with the vertical Metal4 straps, 2026-11-27)
        full_ = reg if os.environ.get('SLOT_HALO', '1') == '0' else (db.Region(pdn.begin_shapes_rec(LI[ln])) + (db.Region(barcell.begin_shapes_rec(LI[ln])) if barcell else db.Region())).merged()
        wide_ = full_.sized(-um(5.0)).sized(um(5.0))
        reg = (reg + wide_.sized(um(0.5))).merged() - _pins_on(ln)
        if ln == 'Metal4' and not MIM_BOT.is_empty(): reg = (reg + MIM_BOT.sized(um(1.2))).merged() - _pins_on(ln)
        if ln == 'Metal4':
            for bd in bar_pins.values():
                if bd.get('strap'): reg -= bd['m4'].sized(um(0.6) if BAR_NOHALO else 0)
        if ln == 'Metal5':
            # exposed bars are pins of their rail net: no wide-metal halo round them (the rail's own wires reached the bar across
            # it: fpw-14 2 x RAIL_wired_cap / pdn Metal5 shorts at BAR1); other nets still see the bar pin itself (deck checks MT.2b)
            for bd in bar_pins.values(): reg -= bd.get('pin_region', bd['region']).sized(um(0.6) if BAR_NOHALO else 0)
    Lp.append(f'    LAYER {ln} ;')
    for poly in reg.merged().each():
        for tz in poly.decompose_trapezoids(1):
            b = tz.bbox(); Lp.append(f'      RECT {fu(b.left):.3f} {fu(b.bottom):.3f} {fu(b.right):.3f} {fu(b.top):.3f} ;')
# the grid's own Via4 cuts (array outlines + plain cuts, grid and island bars) are a Via4 obstruction: the router keeps the
# tech-LEF cut spacing from them. A HOOK_DUAL Metal4 pin lies inside a strap crossing, and router Via4 cuts dropped onto
# the grid's array (pt_rf plan-rf8 / rf8b: V4.1 x4 + V4.2a x2 at 973.4, 2452.8, router cut 0.01 um over a grid cut)
Lp.append('    LAYER Via4 ;')
for poly in _v4o.each():
    for tz in poly.decompose_trapezoids(1):
        b = tz.bbox(); Lp.append(f'      RECT {fu(b.left):.3f} {fu(b.bottom):.3f} {fu(b.right):.3f} {fu(b.top):.3f} ;')
man['grid_via4_obs'] = _v4o.count()
Lp += ['  END', 'END pt_pdn', '']
open('/run/lef/pt_pdn.lef', 'w').write('\n'.join(Lp))
_snap('after pdn LEF')
comps.append(('pdn', 'pt_pdn', 0.0, 0.0, 'N'))

# ------------------------------------------------------------------------------------------- nets
macro_of = {c[0]: c[1] for c in comps}
def has_pin(i, p): return p in MJ.get(macro_of.get(i, ''), {}).get('pins', {})
def cls(net):
    if net in ('LO_IP', 'LO_IN', 'LO_QP', 'LO_QN'): return 'lo'      # coordinator: shielded differential pair to the mixers
    if net.startswith(('RAIL_', 'VREG_', 'VDD_')): return 'supply'
    u = net.upper()
    if u.startswith(('RF_', 'LNA_', 'LO_', 'BB_', 'MIX', 'RFI', 'RFO', 'TXRF', 'RX_LO', 'TX_LO', 'LOI', 'LOQ')) or 'LO_' in u: return 'rf'
    if u.startswith(('HSRX', 'URX', 'SL_', 'WTX', 'WIRE_TX', 'USB', 'HS_', 'D2H', 'H2D', 'WMON')) or u in ('AUX_CLK_P', 'AUX_CLK_N', 'REF_IN', 'REF_IN_N'): return 'hs'
    if 'CK' in u or 'CLK' in u or u.startswith(('TXPH', 'CDRPH', 'PH', 'FC_SRC')): return 'clock'
    return 'signal'
io_ends = collections.defaultdict(list)      # net -> provider cell pins on it (chips/provider_io)
for r_ in PSITES:
    for iop, pn_ in r_['pins'].items(): io_ends[pn_].append((r_['site'], iop))
NETS = {}
for net, users in nets.items():
    if net in SUP or net in GRID_NETS: continue      # grid and island-strap nets reach their pins through hooks
    ends = []
    for n, p in users:
        if inst[n]['master'].startswith(C.PROVIDER): continue
        if has_pin(n, p): ends.append((n, p))
        else: man['unconnectable'].append(dict(inst=n, pin=p, net=net, why='pin not in the abstract (no label on the block edge or in the cell)' if n in macro_of else 'instance not placed'))
    for s_, iop in io_ends.get(net, []):
        if s_ in iomap and has_pin(iomap[s_], iop): ends.append((iomap[s_], iop))
    for i, p, s, iop in prov:
        if inst[i]['pins'].get(p, ('', ''))[1] == net and s in iomap and has_pin(iomap[s], iop): ends.append((iomap[s], iop))
    for pn_, bd in bar_pins.items():
        if bd['net'] == net: ends = [e for e in ends if e not in [tuple(v) for v in bd['vias']]] + [('pdn', q_) for q_ in bd.get('pin_names', [pn_])]
        # a block whose same-net Metal5 tie the bar is merged with (tie_merge, e.g. wiredtx east_island) is joined by drawn
        # metal: its pins on this net leave the routed net too (fpw-3: the router bridged wiredtx VDD to the bar across the
        # bar's 0.5 um wide-metal halo, 8 RAIL_wired_tx / pdn shorts). LVS by name still checks the join.
        if bd['net'] == net and bd.get('merged') and bd.get('tie_merge'): ends = [e for e in ends if e[0] != bd['tie_merge'][0]]
    ends = [e for e in ends if tuple(e) not in STRAP_DROP]       # drawn strap ends (DRAWN_STRAPS) are joined by drawn metal
    ends = sorted(set(ends))
    if len(ends) >= 2: NETS[net] = dict(ends=ends, cls=cls(net))
    elif users and all(e_[0] == 'pdn' for e_ in ends) and any(s_['net'] == net and 'skipped' not in s_ and 'error' not in s_ for s_ in man.get('routed_straps', [])):
        man.setdefault('strap_only_nets', []).append(net)      # every end joined by drawn strap metal (LVS by name checks the join)
    elif users: man['single_pin_nets'].append(net)
# hooks of supply pins above PLATE_MIN_MA without an EM-clean plate (coordinator 2026-11-28, third path): router hook with the
# multi-cut non-default rule HOOKMC (route.tcl: wider wire, 2 x 2 cut vias); checked per pin by hookup.py on the routed DEF
# v3 PDN-13: TRK.heavy() is the v0 shim (empty), so the pin currents come from chips/<chip>/pin_currents.json (avg_ma, as
# hook_em.py) and island_trunks.HEAVY (K2), the larger: every hook carrying >= HOOKMC_MA (2 mA: one cut drops > 10 mV) gets HOOKMC
_HMA = dict(TRK.HEAVY.get(CHIP, {})) if _HCFG['heavy'] else {}; _MC = []; HOOKMC_MA = _HCFG['hookmc_ma']      # 2 mA: one 4.5 ohm cut would drop > 10 mV (K2)
_pcj = f'/repo/projects/programmable_transceiver_platform/integration/chips/{CHIP}/pin_currents.json'
if os.path.exists(_pcj):
    for r_ in json.load(open(_pcj))['rows']:
        if r_['kind'] == 'supply' and r_['net'] in ('VDD', 'VSS') and not r_['inst'].startswith('pad_') and r_['inst'] not in ('digital', 'host'):
            _HMA[(r_['inst'], r_['net'])] = max(r_['avg_ma'], _HMA.get((r_['inst'], r_['net']), 0.0))
_nh = collections.Counter((h['inst'], h['net'].split('__')[0]) for h in man['hooks'])
_MCN = []
for h in man['hooks']:
    k_ = (h['inst'], h['net'].split('__')[0])
    if k_ in _HCFG.get('no_mc_pins', ()): pass
    elif k_ in _HCFG.get('mc_narrow_pins', ()): _MCN.append(h['net']); h['mc'] = True; h['mc_narrow'] = True
    elif _HMA.get(k_, 0.0) / max(_nh[k_], 1) >= HOOKMC_MA or h.get('mc_force') or k_ in _HCFG.get('mc_pins', ()): _MC.append(h['net']); h['mc'] = True
    NETS[h['net']] = dict(ends=[(h['inst'], h['pin'])]+[tuple(e) for e in h.get('more', [])]+[('pdn', h['net'].split('__')[1])], cls='hook')
open('/run/hookmc.txt', 'w').write('\n'.join(_MC)+'\n')
open('/run/hookmc_n.txt', 'w').write('\n'.join(_MCN)+'\n')
open('/run/sigw.txt', 'w').write('\n'.join(n_ for n_ in C.SIGW_NETS.get(CHIP, ()) if n_ in NETS)+'\n')      # route.tcl: SIGW (INT-39 widening) on these nets
open('/run/sigw_lna.txt', 'w').write('\n'.join(n_ for n_ in getattr(C, 'SIGW_LNA_NETS', {}).get(CHIP, ()) if n_ in NETS)+'\n')      # route.tcl: SIGW_LNA (extra-wide LNA DC+RF nets)
open('/run/spc2.txt', 'w').write('\n'.join(n_ for n_ in C.SPC2_NETS.get(CHIP, ()) if n_ in NETS)+'\n')      # route.tcl: SPC2 on these nets
open('/run/spc3.txt', 'w').write('\n'.join(n_ for n_ in getattr(C, 'SPC3_NETS', {}).get(CHIP, ()) if n_ in NETS)+'\n')
open('/run/spc4.txt', 'w').write('\n'.join(n_ for n_ in getattr(C, 'SPC4_NETS', {}).get(CHIP, ()) if n_ in NETS)+'\n')

# ------------------------------------------------------------------------------------------- top-level antenna diodes
# common.ANT_DIODE nets: a 2 x 2 um n+ / p-substrate diode (COMP 22/0 + Nplus 32/0, 3 x 3 contacts, Metal1, Via1, Metal2 pin) next to
# every block receiver of the net, wired by the router (deck ANT.16 tail that router jumpers do not close, 2026-11-25)
import fnmatch as _fn
_adp = C.ANT_DIODE.get(CHIP, ())
AD_NETS = {n_ for n_ in NETS if any(_fn.fnmatchcase(n_, p_) for p_ in _adp)}
for n_, v_ in NETS.items():     # long nets (common.ANT_DIODE_LEN): pin bounding box half perimeter over the threshold
    if v_.get('cls') in ('hook', 'supply', 'lo') or n_ in ('VDD', 'VSS') or any(_fn.fnmatchcase(n_, p_) for p_ in C.ANT_LEN_EXCLUDE): continue
    pts_ = [sh_[0][1].center() for i_, p_ in v_['ends'] if i_ in man['blocks'] for sh_ in [pin_shapes_die0(i_, p_)] if sh_]
    if len(pts_) > 1 and fu(max(p.x for p in pts_)-min(p.x for p in pts_)+max(p.y for p in pts_)-min(p.y for p in pts_)) > C.ANT_DIODE_LEN: AD_NETS.add(n_)
man['antenna_diode_nets'] = sorted(AD_NETS)
man['antenna_diodes'] = []
if AD_NETS:
    dc = ly.create_cell('pt_antdiode')
    L_ = lambda a, d=0: ly.layer(a, d)
    # INT-42 (v2): the PDK diode_nd2ps_03v3 form, so read-back LVS extracts it and its anode is a contacted tap: n+ COMP in
    # Nplus + DIODE_MK (115/5), the n+ and its p+ substrate tap inside one LVPWELL (204/0, 0.88 um over COMP as the PDK PCell
    # draws it, all inside the cell outline), the tap contacted to Metal1 (substrate = VSS). The LVPWELL edge is the outline,
    # so the placement keep-outs (blocks + 3 um) hold for the well too.
    # 6 x 6 um n+ (36 um2, 2026-11-27): with the swapped grid long nets carry more Metal4; the deck counts 2 x diode area
    # (ANT.16 MF 2), so a 2 x 2 diode covered only about 1.7 mm of Metal4 at the 400 ratio
    def _diode(c_, n0, n1, y0, y1, t0, t1, w, h, ncut, m1, v1, m2, tcuts, tm1):
        c_.shapes(L_(204)).insert(db.Box(0, 0, um(w), um(h)))                                    # LVPWELL = outline
        c_.shapes(L_(22)).insert(db.Box(um(n0), um(y0), um(n1), um(y1)))                         # n+ COMP
        c_.shapes(L_(32)).insert(db.Box(um(n0-0.25), um(y0-0.25), um(n1+0.25), um(y1+0.25)))    # Nplus, 0.25 enclosure
        c_.shapes(L_(115, 5)).insert(db.Box(um(n0-0.25), um(y0-0.25), um(n1+0.25), um(y1+0.25)))  # DIODE_MK
        c_.shapes(L_(22)).insert(db.Box(um(t0), um(y0), um(t1), um(y1)))                         # p+ tap COMP (anode)
        c_.shapes(L_(31)).insert(db.Box(um(t0-0.25), um(y0-0.25), um(t1+0.25), um(y1+0.25)))    # Pplus
        for x_, y_ in ncut: c_.shapes(L_(33)).insert(db.Box(um(x_), um(y_), um(x_+0.22), um(y_+0.22)))
        for x_, y_ in tcuts: c_.shapes(L_(33)).insert(db.Box(um(x_), um(y_), um(x_+0.22), um(y_+0.22)))
        c_.shapes(LI['Metal1']).insert(db.Box(*[um(v) for v in m1]))
        c_.shapes(LI['Metal1']).insert(db.Box(*[um(v) for v in tm1]))                          # tap Metal1 (substrate tie)
        c_.shapes(L_(35)).insert(db.Box(*[um(v) for v in v1]))
        c_.shapes(LI['Metal2']).insert(db.Box(*[um(v) for v in m2]))
    # pt_antdiode 9.42 x 7.80: n+ 0.88..6.88 x 0.90..6.90, tap 7.66..8.54 (0.53 um implant gap as v1), LVPWELL 0.88 over both
    _diode(dc, 0.88, 6.88, 0.90, 6.90, 7.66, 8.54, 9.42, 7.80,
           [(0.88+0.36+0.5*i_, 0.90+0.36+0.5*j_) for i_ in range(11) for j_ in range(11)],
           (1.08, 1.10, 6.68, 6.70), (3.75, 3.77, 4.01, 4.03), (3.48, 3.50, 4.28, 4.30),
           [(7.99, 1.26+0.5*j_) for j_ in range(11)], (7.88, 1.10, 8.32, 6.70))
    open('/run/lef/pt_antdiode.lef', 'w').write('\n'.join(['MACRO pt_antdiode', '  CLASS BLOCK ;', '  ORIGIN 0 0 ;', '  FOREIGN pt_antdiode 0 0 ;',
        '  SIZE 9.420 BY 7.800 ;', '  SYMMETRY X Y ;', '  PIN A', '    DIRECTION INOUT ;', '    USE SIGNAL ;', '    ANTENNADIFFAREA 36.0 ;', '    PORT',
        '      LAYER Metal2 ; RECT 3.480 3.500 4.280 4.300 ;', '    END', '  END A', '  OBS', '    LAYER Metal1 ;', '      RECT 0.000 0.000 9.420 7.800 ;',
        '  END', 'END pt_antdiode', '']))
    ds = ly.create_cell('pt_antdiode_s')      # minimum-size n+ diode: 0.9 x 0.9 COMP, one contact, contacted p+ tap, LVPWELL
    # pt_antdiode_s 4.38 x 2.66: n+ 0.88..1.78, tap 2.62..3.50 x 0.88..1.78
    _diode(ds, 0.88, 1.78, 0.88, 1.78, 2.62, 3.50, 4.38, 2.66,
           [(1.22, 1.22)], (0.93, 0.93, 1.73, 1.73), (1.20, 1.20, 1.46, 1.46), (0.93, 0.93, 1.73, 1.73),
           [(2.95, 1.22)], (2.84, 0.93, 3.28, 1.73))
    open('/run/lef/pt_antdiode_s.lef', 'w').write('\n'.join(['MACRO pt_antdiode_s', '  CLASS BLOCK ;', '  ORIGIN 0 0 ;', '  FOREIGN pt_antdiode_s 0 0 ;',
        '  SIZE 4.380 BY 2.660 ;', '  SYMMETRY X Y ;', '  PIN A', '    DIRECTION INOUT ;', '    USE SIGNAL ;', '    ANTENNADIFFAREA 0.81 ;', '    PORT',
        '      LAYER Metal2 ; RECT 0.930 0.930 1.730 1.730 ;', '    END', '  END A', '  OBS', '    LAYER Metal1 ;', '      RECT 0.000 0.000 4.380 2.660 ;',
        '  END', 'END pt_antdiode_s', '']))
    occ = db.Region([db.Box(*[um(v) for v in b_['bbox']]) for b_ in man['blocks'].values()]).merged().sized(um(3))
    occ += db.Region(db.Box(0, 0, um(C.DIE[2]), um(C.DIE[3]))) - db.Region(db.Box(*[um(v) for v in C.CORE]))
    # custom pad families reach into the core (pt_rf west pads to x 975): no diode in their footprint (plan-rf7: 25 diodes
    # inside pad_bb_q / pad_rf_tx, Metal2 shorts of the diode routes with the pad cells)
    occ += db.Region([db.Box(*[um(v) for v in r_]) for v_ in PADS['pads'].values() for r_ in v_['footprint']]).sized(um(3))
    occ += PAD_OPEN.sized(um(3))      # no diode under any pad opening (test pads in blocks included)
    occ += db.Region([db.Box(*[um(v) for v in r_]) for r_ in C.ROUTE_BLOCKS_M2.get(CHIP, [])]).sized(um(2))      # Metal2-only router blockages
    # booked ledger items and floorplan reserves become Metal1-3 blockages in the DEF: no diode there (fpw-3 antd in a booking, Metal2 short)
    occ += db.Region([db.Box(*[um(v) for v in r_]) for n_, r_ in list(booked.items())+list(FP['reserves'].items())
                      if n_ != 'd2h_strip' and not n_.startswith(('chan_', 'corridor', 'pocket'))]).sized(um(2))
    # ANT_AVOID_GRID (default on for pt_wired, fp-wired 2026-11-27): no diode under grid Metal4 / Metal5; the router then
    # climbed from the diode's Metal2 pin through the strap (fpw-2: RAIL_wired_tx diode antd_113 under a VDD strap, VDD short)
    if os.environ.get('ANT_AVOID_GRID', '1') == '1':
        for k_ in [k_ for k_ in metal if k_[1] in ('Metal4', 'Metal5')]: occ += metal[k_].sized(um(0.5))      # 0.5 um: 22 um straps leave 13 um gaps (pt_wired MC/ME/SE)
        if barcell is not None:      # v3: drawn straps (routed / grid straps) are grid metal too
            for ln_ in ('Metal4', 'Metal5'): occ += db.Region(barcell.begin_shapes_rec(LI[ln_])).sized(um(0.5))
    ANT_SMALL_ = dict(C.ANT_SMALL, **C.ANT_SMALL_CHIP.get(CHIP, {}))
    for net_ in sorted((AD_NETS | set(ANT_SMALL_)) & set(NETS)):
        sm_ = net_ in ANT_SMALL_
        ends_ = [e for e in NETS[net_]['ends'] if e[0] not in ('digital', 'pdn') and e[0] in man['blocks']]
        # fallback: where no receiver has room, the diode goes by the macro pin (plan-rf6: adc_q / bbfilter_q corners full)
        ends_ += [e for e in NETS[net_]['ends'] if e[0] == 'digital']
        if sm_: ends_ = [e for e in ends_ if e[0] != ANT_SMALL_[net_]]      # gate ends only, every receiver (macro pin included)
        # common.ANT_GATE_BIG: gate ends only (like ANT_SMALL) but the full 6 x 6 um diode (long lines into the macro: the
        # min-size diode at the pin left ANT.16_ii_ANT.3 on a 1.6 mm WRX_DW line, v1w-7)
        bg_ = sm_ and net_ in C.ANT_GATE_BIG.get(CHIP, set())
        hw_, hh_ = (2.19, 1.33) if sm_ and not bg_ else (4.71, 3.9)      # half outline of pt_antdiode_s / pt_antdiode (INT-42 sizes)
        for i_, p_ in ends_:
            if not sm_ and i_ == 'digital' and any(x_['placed'] for x_ in man['antenna_diodes'] if x_['net'] == net_): continue
            # island rails: one diode per rail protects every gate on it; a diode at each load added rail branches into the
            # switch / iso cells (plan-rf5: 8 rail DRT at isw_rf_tx VDD and iso_conv_clk)
            if net_.startswith('RAIL_') and any(x_['placed'] for x_ in man['antenna_diodes'] if x_['net'] == net_): break
            sh_ = pin_shapes_die0(i_, p_)
            if not sh_: continue
            c_ = sh_[0][1].center(); spot = None
            # nearest free spot within 150 um: the free area round the pin eroded by the diode half-size + 2 um margin; its
            # vertices are legal diode centres (8-direction probing found too few spots between the grid straps)
            for rw_ in (40, 150, 400):
                win_ = db.Region(db.Box(c_.x-um(rw_), c_.y-um(rw_), c_.x+um(rw_), c_.y+um(rw_)))
                cand_ = (win_ - (occ & win_.sized(um(10)))).merged().sized(-um(hw_+1.0), -um(hh_+1.0))
                best_ = None
                for poly_ in cand_.each():
                    for pt_ in poly_.each_point_hull():
                        d_ = abs(pt_.x-c_.x)+abs(pt_.y-c_.y)
                        if best_ is None or d_ < best_[0]: best_ = (d_, pt_)
                if best_:
                    q_ = best_[1]; q_ = db.Point(q_.x//10*10, q_.y//10*10)
                    b_ = db.Box(q_.x-um(hw_), q_.y-um(hh_), q_.x+um(hw_), q_.y+um(hh_))
                    if (occ & db.Region(b_.enlarged(um(1), um(1)))).is_empty(): spot = b_; break
            if spot is None: man['antenna_diodes'].append(dict(net=net_, pin=f'{i_}.{p_}', placed=False)); continue
            nm_ = f'antd_{len(man["antenna_diodes"])}'
            top.insert(db.CellInstArray((ds if sm_ and not bg_ else dc).cell_index(), db.Trans(db.Vector(spot.left, spot.bottom))))
            comps.append((nm_, 'pt_antdiode_s' if sm_ and not bg_ else 'pt_antdiode', fu(spot.left), fu(spot.bottom), 'N'))
            NETS[net_]['ends'].append((nm_, 'A')); occ += db.Region(spot.enlarged(um(1.5), um(1.5)))
            man['antenna_diodes'].append(dict(net=net_, pin=f'{i_}.{p_}', placed=True, at=[fu(spot.left), fu(spot.bottom)], size=[fu(spot.width()), fu(spot.height())]))

# ------------------------------------------------------------------------------------------- DEF
_snap('after antenna diodes')
D = ['VERSION 5.8 ;', 'DIVIDERCHAR "/" ;', 'BUSBITCHARS "[]" ;', 'DESIGN pt_chip_top ;', 'UNITS DISTANCE MICRONS 1000 ;',
     f'DIEAREA ( 0 0 ) ( {um(C.DIE[2])} {um(C.DIE[3])} ) ;', f'COMPONENTS {len(comps)} ;']
for n, m, x, y, o in comps: D.append(f'- {n} {m} + FIXED ( {um(x)} {um(y)} ) {o} ;')
D += ['END COMPONENTS', f'NETS {len(NETS)} ;']
for net, v in NETS.items():
    D.append(f'- {net} '+' '.join(f'( {i} {p} )' for i, p in v['ends'])+' + USE SIGNAL ;')
D += ['END NETS']
# routing channels and corridors of the floorplan stay open; booked items are Metal1-3 blockages; nothing is routed in the
# provider-ring band outside the IO cells' inner edge (5 um short of it, so the IO pins stay reachable) or over the seal ring
blk = [(n, r, ('Metal1', 'Metal2', 'Metal3')) for n, r in list(booked.items())+list(FP['reserves'].items())
       if n != 'd2h_strip' and not n.startswith(('chan_', 'corridor', 'pocket'))]
e = C.IO_INNER-5; W_, H_ = C.DIE[2], C.DIE[3]; ML = tuple(n for n, *_ in C.METALS)
# the 5 um access strip inside the IO inner edge is open only in front of pad cells (custom pads and provider signal cells,
# whose pins are there); between pads it carries the provider ring's rails (atb1_sw[5/12/59] ran into 3LM/5LM_METAL_RAIL
# and their via cells at y 4747.6-4749, joining VDD and VSS, 2026-11-24)
_padx = db.Region([db.Box(um(v['bbox'][0]), um(v['bbox'][1]), um(v['bbox'][2]), um(v['bbox'][3])) for v in list(PADS['pads'].values())+[w for w in PADS['io'].values() if not w['cell'].endswith(('dvss', 'dvdd'))]]).merged()      # supply cells: no pins, rails only
_strip = db.Region(db.Box(0, 0, um(W_), um(H_))) - db.Region(db.Box(um(C.IO_INNER+0.3), um(C.IO_INNER+0.3), um(W_-C.IO_INNER-0.3), um(H_-C.IO_INNER-0.3)))
_strip -= db.Region(db.Box(0, 0, um(W_), um(H_))) - db.Region(db.Box(um(e), um(e), um(W_-e), um(H_-e)))      # the outer band is blocked below
for _poly in (_strip - _padx.sized(um(0.5))).merged().each():
    for _t in _poly.decompose_trapezoids(1):
        _b = _t.bbox(); blk.append(('ring_strip', (fu(_b.left), fu(_b.bottom), fu(_b.right), fu(_b.top)), ML))
# MIMTM.1: routed Metal4 keeps 1.2 um from a MIM bottom plate; plates near a block edge reach outside its abstract, so the
# FuseTop (75/0) of every placed block, grown 2.3 um, is a top-level Metal4 blockage (10 MIMTM.1 in pt_rf router wiring)
_ft = ly.find_layer(75, 0)
if _ft is not None:
    _mim = db.Region(top.begin_shapes_rec(_ft)).merged().sized(um(2.3)).merged()
    for _poly in _mim.each():
        for _t in _poly.decompose_trapezoids(1):
            _b = _t.bbox(); blk.append(('mim_keepout', (fu(_b.left), fu(_b.bottom), fu(_b.right), fu(_b.top)), ('Metal4',)))
# island switches: Metal2-3 blocked 1 um round the outline (the router ran RAIL_rf_tx along the switch edge into its own
# Metal3 = VISL joined to VDD through the switch, 2026-11-24)
for n_, b_ in man['blocks'].items():
    if b_['master'].startswith('isw'):
        bb_ = b_['bbox']; blk.append(('isw_halo', (bb_[0]-1.0, bb_[1]-1.0, bb_[2]+1.0, bb_[3]+1.0), ('Metal2', 'Metal3')))
for r in ((0, 0, W_, e), (0, H_-e, W_, H_), (0, 0, e, H_), (W_-e, 0, W_, H_)): blk.append(('ring_band', r, ML))
# the provider ring's filler / rail / corner cells carry supply rails up to their inner edge, inside the 5 um access margin
# above: those cells (no pins) are blocked on every metal out to their full extent + 0.3 um (WSMP_CK ran 0.11 um into
# the fill10 / METAL_RAIL rails on pt_wired and joined VDD to VSS, 2026-11-24)
_pr = ly.cell('retained_provider_ring')
_prt = next((i.cplx_trans for i in top.each_inst() if i.cell.name == 'retained_provider_ring'), None)
if _pr is not None and _prt is not None:
    _rg = db.Region()
    for _i in _pr.each_inst():
        if any(k in _i.cell.name for k in ('fill', 'RAIL', '__cor', 'CDNS')): _rg.insert(_i.bbox().transformed(_prt).enlarged(um(0.3), um(0.3)))
    for _poly in _rg.merged().each():
        for _t in _poly.decompose_trapezoids(1):
            _b = _t.bbox(); blk.append(('ring_fill', (fu(_b.left), fu(_b.bottom), fu(_b.right), fu(_b.top)), ML))
blk += [(f'route_block_{i_}', list(r_), ML) for i_, r_ in enumerate(C.ROUTE_BLOCKS.get(CHIP, []))]      # common.ROUTE_BLOCKS
blk += [(f'route_block_m2_{i_}', list(r_), ['Metal2']) for i_, r_ in enumerate(C.ROUTE_BLOCKS_M2.get(CHIP, []))]      # common.ROUTE_BLOCKS_M2
blk += [(f'route_block_m4_{i_}', list(r_), ['Metal4']) for i_, r_ in enumerate(C.ROUTE_BLOCKS_M4.get(CHIP, []))]      # common.ROUTE_BLOCKS_M4
for _p in PAD_OPEN.each():      # pad openings: no router metal or via under them on any layer (CUP.1a)
    for _t in _p.decompose_trapezoids(1):
        _b = _t.bbox(); blk.append(('pad_open', (fu(_b.left), fu(_b.bottom), fu(_b.right), fu(_b.top)), ML))
blk += TRK.blockages()      # 0.6 um Metal5 ring round each island trunk (TRUNKS=1 only; empty otherwise)
D.append(f'BLOCKAGES {sum(len(l) for n, r, l in blk)} ;')
for n, r, lays in blk:
    for ln in lays: D.append(f'- LAYER {ln} RECT ( {um(r[0])} {um(r[1])} ) ( {um(r[2])} {um(r[3])} ) ;')
D.append('END BLOCKAGES')
D += ['END DESIGN', '']
man['booked'] = booked
open('/run/design.def', 'w').write('\n'.join(D))
json.dump({k: dict(cls=v['cls'], ends=v['ends']) for k, v in NETS.items()}, open('/run/nets.json', 'w'), indent=0)
for c in [c for c in ly.top_cells() if c.name != 'pt_chip_top']: ly.prune_cell(c.cell_index(), -1)
_snap('before post-verify')
# grid MIM post-write verify (coordinator 2026-11-29): mim_check's own extraction on the final geometry (Metal4 / Metal5, Via4
# on a FuseTop joins Metal5 to the plate, other Via4 joins Metal4 to Metal5); any unit whose top plate is not on VDD or whose
# island is not on VSS is erased (plan-rf21: one island over bbfilter_i was split by later Metal4 edits and lost its VSS cuts)
if MIM_UNITS and man.get('grid_probe', {}).get('VDD') and man['grid_probe'].get('VSS'):
    _l2 = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, top, []))
    _m4 = _l2.make_polygon_layer(LI['Metal4'], 'm4'); _m5 = _l2.make_polygon_layer(LI['Metal5'], 'm5')
    _v4 = _l2.make_polygon_layer(VIA['Via4'], 'v4'); _ft = _l2.make_polygon_layer(ly.layer(75, 0), 'ft')
    _vm = _v4 & _ft; _vs = _v4 - _ft; _l2.register(_vm, 'vm'); _l2.register(_vs, 'vs')
    for x_ in (_m4, _m5, _ft, _vm, _vs): _l2.connect(x_)
    _l2.connect(_m4, _vs); _l2.connect(_vs, _m5); _l2.connect(_m5, _vm); _l2.connect(_vm, _ft)
    _l2.extract_netlist()
    def _nid(lay_, x_, y_):
        n_ = _l2.probe_net(lay_, db.DPoint(x_, y_)); return n_.cluster_id if n_ else None
    _gpv = man['grid_probe']; _NV = _nid(_m4, _gpv['VDD'][1], _gpv['VDD'][2]); _NS = _nid(_m4, _gpv['VSS'][1], _gpv['VSS'][2])
    _inn = lambda poly: poly.decompose_trapezoids(1)[0].bbox().center()
    _FTg = db.Region(top.begin_shapes_rec(ly.layer(75, 0))).merged()
    _gone = 0
    for u_ in MIM_UNITS:
        if u_.get('neg'): continue          # must-fail control: left for mim_check to catch
        ok_ = _NV is not None and _NS is not None and _NV != _NS
        for q_ in u_['ft'].each():
            c_ = _inn(q_); ok_ = ok_ and _nid(_ft, fu(c_.x), fu(c_.y)) == _NV
        q4_ = (u_['isl'] - _FTg.sized(um(0.2))).merged()
        for q_ in (q4_.each() if not q4_.is_empty() else []):
            c_ = _inn(q_); ok_ = ok_ and _nid(_m4, fu(c_.x), fu(c_.y)) == _NS
        if q4_.is_empty(): ok_ = False
        if not ok_:
            for l_, sh_ in u_['shapes']: pdn.shapes(l_).erase(sh_)
            _gone += 1
    man['grid_mim']['postverify_dropped'] = _gone
    _ftf = db.Region(pdn.begin_shapes_rec(ly.layer(75, 0))).merged().area() / 1e6
    man['grid_mim']['fusetop_um2_final'] = round(_ftf, 1); man['grid_mim']['nF_final'] = round(_ftf * 2.0e-6, 3)
    print('grid MIM post-verify: dropped', _gone, 'units; final', man['grid_mim']['nF_final'], 'nF')
_snap('before write')
ly.write('/run/placed.gds')
json.dump(man, open('/run/place.json', 'w'), indent=0)
cnt = collections.Counter(v['cls'] for v in NETS.values())
print(f"{CHIP}: {len(man['blocks'])} blocks ({len(man['placeholders'])} placeholder masters), {len(comps)} components, nets {dict(cnt)}, "
      f"hooks {len(man['hooks'])}, direct landings {len(man.get('direct_landings', []))}, unconnectable pins {len(man['unconnectable'])}, single-pin nets {len(man['single_pin_nets'])}")
_ms = man.get('macro_supply', {})
# fail: a strap with no end on the grid (or no strap at all); one-end straps (the other end against a pad family) are reported
_mv = 'OK' if _ms and all(v['stripes'] > 0 and v['joined'] + v.get('one_end', 0) == v['stripes'] and v.get('via4', 0) != 0 for v in _ms.values()) else 'MACRO SUPPLY OPEN'
print("pdn", man["pdn"], "| macro supply", _mv, {k: (v["joined"], v.get("one_end", 0), v["stripes"]) for k, v in _ms.items()})
for n in man['notes'][:20]: print(' note:', n)
