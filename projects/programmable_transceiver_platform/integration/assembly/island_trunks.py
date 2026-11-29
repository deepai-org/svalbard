# Island supply trunks (stage place; kl_place.py calls build(globals()) after the island bars and adds blockages() to the DEF).
# Coordinator ruling 2026-11-24 / PDS-19 / PDS-20 (README "Island rail plan"): every switched-island load above about 1 mA gets
# a drawn trunk from its switch (VISL plate / pins, or the island bar) sized at about 1 mA/um of its own current, wider where
# the IR allowance needs it; loads <= 1 mA stay router leaves (1 um) to the trunk, whose Metal5 is a pin of the rail net.
#   * One path per load (star from the source): Dijkstra on a 4 um raster over Metal5 (preferred) and Metal4 (cost x1.6,
#     Via4 change 24 um, turn 40 um); the centre line inside the free space eroded by half the width, the drawn metal clipped
#     to the free space. Free = core minus each layer's block metal + 2.5 um, the no-route-over set + 8 um, pads, core ring,
#     signal-pin windows (the rail's own pins excepted), the digital macro, MIM keep-out (Metal4), other nets' bars / trunks
#     + 3 um. Grid straps give way (avoid += trunk + 2.5 um).
#   * Landing: a corridor (pin length wide) from the pin to 16 um outside the block edge, free of that block's other-net
#     metal (+2.5 um); Metal5 onto a Metal5 pin, Metal4 onto a Metal4 pin (same-layer overlap), or Metal5 over a Metal4 pin
#     with Via4 where the block has no Metal5 / Via4 there. A switch is reached on its VISL Metal5 plate or VISL Metal4 pins.
#   * Metal5 of the trunk joins the island's bar (or becomes a new exposed bar: a pin of the rail net); Metal4 of the trunk
#     and its Via4 at layer changes go into pt_pdn (an obstruction for the router). MSLOT: 3 x 3 um holes on 24 um pitch where
#     Metal5 is wider than 28 um. MT.2b: 0.6 um Metal5 blockage ring round the trunk (router wiring keeps the wide spacing).
#   * IR / EM: resistive mesh of the drawn trunk (2 um cells, Metal5 0.070 / Metal4 0.104 ohm/sq = tech-LEF maximum, Via4 0.5
#     ohm per 2 x 2 um of overlap), each switch a node behind its on-resistance, the design current of each load spread over
#     its landing. Per load the drop from the reference switch node; per switch its current; peak mA/um per layer (body,
#     and the landing necks within 20 um of a pin separately). Result: place.json 'island_trunks'.
import math, json
import numpy as np
import scipy.sparse as sp, scipy.sparse.linalg as spl
from scipy.sparse import csgraph

RS = {'Metal5': 0.070, 'Metal4': 0.104}      # ohm/sq maximum (tech LEF; scratch/integration/m1-pdn/model.py)
R_VIA_CELL = 0.5                              # ohm per 2 x 2 um of Via4 array (about 9 cuts)
J_TARGET = 2.09*10.0                          # mA/um: the MANDATE 2 EM limit (32 C short life, = J_LIM); trunk widths come from the IR allowance
G = 4.0; TURN = 40.0; VIA_COST = 24.0; LCOST = {'Metal5': 1.0, 'Metal4': 1.6}
W_MAX = 120.0
# trunks on by default (kl_place TRUNKS=1): pt_rf rf_tx / rf_rx (RAIL_rf_tx 91.6 mA routed as a 0.5 um router net shorted into the
# core ring band and VDD on plan-rf11-13, 2026-11-28); pt_wired rails are carried by bars for now
TRUNK_DEFAULT = {'rf': ['RAIL_rf_tx'], 'wired': []}      # interim (pt_rf owner 2026-11-28): rf_rx stays router-only until the block pin change
# TRUNK_SPINE=1: branches start from trunk metal already drawn (shared spine); default: each load from the bar (better on plan-rf17)
PATH_FACTOR = 2.5          # a trunk path longer than 2.5 x its Manhattan span + 200 um is rejected (the load stays a router leaf)
LAYERS = ('Metal5', 'Metal4')
# Switch on-resistance (ohm) for current sharing: isw_wired 0.124 for two (PDS-20), isw_rf 13.1 mV / 43.6 mA, isw_debug from
# isw_wired || isw_debug = 0.151 (power-delivery 2), isw_conv 11.2 mV / 18.7 mA (e7 conv split).
R_SW = {'isw_wired': 0.248, 'isw_rf': 0.30, 'isw_debug': 0.386, 'isw_conv': 0.60}
# Per island: switches (first = drop reference), loads above ~1 mA with worst mA (README rail plan / PDS-19; rf_tx lo_txbuf r3
# 59.3 mA extracted, PDS-20), the design total (PDS-19 / PDS-20, loads scaled to it) and the strap allowance (mV): the e7
# split's 15 mV strap plus the island's worst tap margin to 117 mV ('pess-81.8' column of
# scratch/integration/m1-pdn/out/<chip>/e7_static_base.txt); debug (not in e7) gets the G5 15 mV.
ISLANDS = {
 'rf': {
  'RAIL_rf_tx':  dict(sw=['isw_rf_tx', 'isw_rf_tx_b'], loads={'lo_txbuf': 71.2, 'rfdriver': 29.1, 'txmix_i': 2.0, 'txmix_q': 2.0, 'txsum': 2.0}, design=91.6, allow=67.9),   # lo_txbuf / rfdriver VDD: pin_currents.json 4d8a8c09
  'RAIL_lod':    dict(sw=['isw_lod'], loads={'lo_mmd': 34.8, 'lo_ext': 13.7, 'lo_mmd_qdum': 10.0, 'lo_obs': 8.0, 'lo_obs_q': 8.0, 'qvco': 4.0}, design=79.0, allow=36.0),
  'RAIL_rf_rx':  dict(sw=['isw_rf_rx'], loads={'lna': 21.4, 'bbfilter_i': 5.3, 'bbfilter_q': 5.3, 'rxmix_i': 3.1, 'rxmix_q': 3.1}, design=43.6, allow=75.5),
  'RAIL_debug':  dict(sw=['isw_debug'], loads={'vco_replica': 11.8, 'clk_obs': 5.1, 'rx_aux_clk': 5.1}, design=40.0, allow=15.0),
  'RAIL_pll':    dict(sw=['isw_pll'], loads={'pll_vreg2': 20.9, 'prescale': 2.4, 'prescale_hf': 2.4, 'prescale_conv': 2.4, 'cdr': 2.0}, design=30.7, allow=79.7),
  'RAIL_lo':     dict(sw=['isw_lo'], loads={'lo_vreg': 27.5}, design=28.1, allow=53.4),
  'RAIL_conv':   dict(sw=['isw_conv'], loads={'adc_i': 6.3, 'adc_q': 6.3, 'dac_i': 2.3, 'dac_q': 2.3, 'refbuf': 1.6}, design=18.7, allow=76.4)},
 'wired': {
  'RAIL_wired_tx':  dict(sw=['isw_wired_tx_a', 'isw_wired_tx_b'], loads={'wiredtx': 60.0, 'pad_wire_tx': 21.0, 'usb_txdrv': 20.0}, design=131.3, allow=33.0),
  'RAIL_wired_cap': dict(sw=['isw_wired_cap'], loads={'wrx_cap': 46.6, 'ptrim': 21.0, 'wordclk_rx': 2.4}, design=72.9, allow=22.8),
  'RAIL_debug':     dict(sw=['isw_debug'], loads={'vco_replica': 11.8, 'clk_obs': 5.1, 'rx_aux_clk': 5.1, 'rx_wtx_ext': 5.1}, design=40.0, allow=15.0),
  'RAIL_wired_rx':  dict(sw=['isw_wired_rx'], loads={'slicer': 9.8, 'ctle': 5.3, 'detect': 2.4, 'rxselect': 2.0, 'termination': 1.6}, design=30.9, allow=49.5),
  'RAIL_pll':       dict(sw=['isw_pll'], loads={'pll_vreg2': 20.9, 'prescale': 2.4, 'prescale_hf': 2.4, 'cdr': 2.0, 'clockmux': 1.6}, design=29.4, allow=60.4)}}
LP = dict(own='rule', opin='rule', all_sides=True)      # landing parameters; _plates retries a failed pin with LEGACY_LP
# Landing clearance to the block's other-net metal (coordinator 2026-11-28): the GF180 spacing rule + 0.1 um margin, wide-metal
# spacing (length and width > 10 um) where the other metal is wide. Metal5 = MT.2a 0.46 / MT.2b 0.6, Metal4 = M4.2a 0.28 / M4.2b 0.3.
SPACE = {'Metal5': (0.46, 0.60), 'Metal4': (0.28, 0.30), 'Metal3': (0.28, 0.30)}; SPACE_MARGIN = 0.1
MINW = {'Metal5': 0.44, 'Metal4': 0.28, 'Metal3': 0.28}      # GF180 min width (MT.1 / M4.1)


def slot_filter(slots, plr, nets, db, um):
    """hook slots ({net: [[layer, Box, taken], ...]}) of one net that lie within landing_clear of another net's drawn
    plate / bar / trunk on their own layer, or over / under one on the adjacent layer, are marked taken (a hook there must
    cross that metal: HK47 / HK48, 2026-11-28). plr: {(net, layer): Region}. Returns the number taken out."""
    n = 0
    for net in nets:
        for sl in slots.get(net, []):
            if sl[2]: continue
            b = db.Region(sl[1]); adj = {'Metal4': 'Metal5', 'Metal5': 'Metal4'}.get(sl[0])
            for (pn, pln), pr in plr.items():
                if pn == net: continue
                if (pln == sl[0] and not (pr & landing_clear(b, pln, db, um)).is_empty()) or (pln == adj and not (pr & b).is_empty()):
                    sl[2] = True; n += 1; break
    return n


def landing_clear(other, ln, db, um, own=None):
    """region to keep a landing out of: other-net metal grown by the spacing rule + margin (wide rule on its wide parts);
    own = a number (um) for the old fixed clearance (LEGACY_LP)"""
    if isinstance(own, (int, float)): return other.sized(um(own))
    sn, sw = SPACE[ln]; wide = (other.sized(-um(5.0)).sized(um(5.0)) & other).merged()
    return (other.sized(um(sn+SPACE_MARGIN)) + wide.sized(um(sw+SPACE_MARGIN))).merged()
LEGACY_LP = dict(own=2.5, opin=3.0, all_sides=False)   # before 2026-11-28: clk_obs / rx_aux_clk plated only with these
PLATE_W_MAX = 160.0      # um, IR widening cap for plates (trunks keep W_MAX)
DIRECT_MAX = 60.0         # um, longest straight drawn landing stub (narrow retry)
TRUNK_M4 = {}             # rail net -> drawn trunk Metal4 (pt_pdn)
_NARROW = [False]        # narrow-landing retry (touching raster cells + unopened corridor metal), after a failed normal try
_NOIR = [False]          # hookup.py IR widening off (retry after a widened plate lost its landing; nothing drawn then)
_RES = [None]            # reserved plate landing area (reserve -> _plates)
_BLK = []                # DEF blockage rectangles (name, (x0, y0, x1, y1), layers)


def blockages():
    return list(_BLK)


def build(g, mode='trunks'):
    db = g['db']; um = g['um']; fu = g['fu']; C = g['C']; ly = g['ly']; man = g['man']; MJ = g['MJ']; LI = g['LI']
    CHIP = g['CHIP']; PADS = g['PADS']; nets = g['nets']; bars = g['bars']; avoid = g['avoid']; pdn = g['pdn']; top = g['top']
    spec = ISLANDS.get(CHIP, {})
    if mode == 'trunks':      # only the islands whose rail the router cannot carry (TRUNK_DEFAULT; TRUNK_NETS=a,b overrides)
        on_ = [x for x in (g['os'].environ.get('TRUNK_NETS') or ','.join(TRUNK_DEFAULT.get(CHIP, []))).split(',') if x]
        spec = {k: v for k, v in spec.items() if k in on_}
    rep = man.setdefault('island_trunks' if mode == 'trunks' else 'grid_plates', {})
    if mode == 'trunks' and not spec: return
    core = db.Box(*[um(v) for v in C.CORE])
    L_V4 = ly.layer(41, 0)

    def placed(n):
        if n in man['blocks']: b = man['blocks'][n]; return b['master'], db.Trans.from_s(b['trans']), db.Box(*[um(v) for v in b['bbox']])
        if n in PADS['pads']: v = PADS['pads'][n]; return v['master'], db.Trans.from_s(v['trans']), db.Box(*[um(x) for x in v['bbox']])
        return None
    mcache = {}
    def cell_m(n, ln):
        k = (n, ln)
        if k not in mcache:
            pl = placed(n); c = ly.cell(pl[0]) if pl else None
            lay = L_V4 if ln == 'Via4' else ly.layer(40, 0) if ln == 'Via3' else LI[ln]
            mcache[k] = db.Region(c.begin_shapes_rec(lay)).merged().transformed(pl[1]) if c else db.Region()
        return mcache[k]
    def pins(n, p):
        pl = placed(n)
        if not pl: return []
        m, t, bb = pl; info = MJ.get(m, {}); o = info.get('origin', [0, 0])
        return [(ln, t*db.Box(um(r[0]+o[0]), um(r[1]+o[1]), um(r[2]+o[0]), um(r[3]+o[1]))) for ln, r in info.get('pins', {}).get(p, [])]
    def pin_of(n, net):
        ps = [p for (i, p) in nets.get(net, []) if i == n]
        if (n, net) in PIN_SEL and PIN_SEL[(n, net)] in ps: return PIN_SEL[(n, net)]
        if net in ('VDD', 'VSS'): ps = [p for p in ps if p.upper().startswith(net)] or []     # supply pins, not tie-offs (EN, SE tied low)
        return ps[0] if ps else None
    blk_boxes = {n: db.Box(*[um(v) for v in b['bbox']]) for n, b in man['blocks'].items()}
    ringr = (g['ring']['VDD'] + g['ring']['VSS']).merged()
    outside = db.Region(db.Box(-um(10), -um(10), um(C.DIE[2]+10), um(C.DIE[3]+10))) - db.Region(core)
    digi = man['blocks'].get('digital', {}).get('bbox')
    digr = db.Region(db.Box(*[um(v) for v in digi]).enlarged(um(3), um(3))) if digi else db.Region()
    ft = ly.find_layer(75, 0)
    mim = db.Region(top.begin_shapes_rec(ft)).merged().sized(um(2.3)) if ft is not None else db.Region()
    base_obs = {'Metal5': (avoid['Metal5'] + ringr.sized(um(3)) + outside + digr).merged(),
                'Metal4': (avoid['Metal4'] + ringr.sized(um(3)) + outside + digr + mim).merged()}
    nx = int(math.ceil((core.right-core.left)/um(G))); ny = int(math.ceil((core.top-core.bottom)/um(G)))
    X0, Y0 = core.left, core.bottom; GU = um(G)

    def raster(reg):
        """cells whose centre lies in reg"""
        a = np.zeros((nx, ny), dtype=bool)
        for poly in reg.each():
            for tz in poly.decompose_trapezoids(1):
                b = tz.bbox()
                i0 = max(0, int(math.ceil((b.left-X0)/GU-0.5))); i1 = min(nx, int(math.floor((b.right-X0)/GU-0.5))+1)
                j0 = max(0, int(math.ceil((b.bottom-Y0)/GU-0.5))); j1 = min(ny, int(math.floor((b.top-Y0)/GU-0.5))+1)
                if i1 > i0 and j1 > j0: a[i0:i1, j0:j1] = True
        return a

    def route(free, src, dst):
        """free / src / dst: {layer: bool raster}. Dijkstra on (layer, axis, cell) states; returns [(layer, i, j), ...] or None"""
        cells = {}; idx = {}; N = {}; off = {}; tot = 0
        for ln in LAYERS:
            f = free[ln] | src[ln] | dst[ln]; c = np.argwhere(f); cells[ln] = c; N[ln] = len(c)
            ix = -np.ones((nx, ny), dtype=np.int64); ix[c[:, 0], c[:, 1]] = np.arange(len(c)); idx[ln] = ix
            off[ln] = tot; tot += 2*len(c)
        rows, cols, w = [], [], []
        for ln in LAYERS:
            ix = idx[ln]; n_ = N[ln]; o = off[ln]
            for ax, (di, dj) in enumerate(((1, 0), (0, 1))):
                a = ix[:nx-di, :ny-dj]; b = ix[di:, dj:]; ok = (a >= 0) & (b >= 0); u = a[ok]; v = b[ok]; s = o+ax*n_
                rows += [u+s, v+s]; cols += [v+s, u+s]; w += [np.full(len(u), G*LCOST[ln])]*2
            r_ = np.arange(n_)
            rows += [r_+o, r_+o+n_]; cols += [r_+o+n_, r_+o]; w += [np.full(n_, TURN)]*2
        a5, a4 = idx['Metal5'], idx['Metal4']; both = (a5 >= 0) & (a4 >= 0); u = a5[both]; v = a4[both]
        for ax in (0, 1):
            s5 = off['Metal5']+ax*N['Metal5']; s4 = off['Metal4']+ax*N['Metal4']
            rows += [u+s5, v+s4]; cols += [v+s4, u+s5]; w += [np.full(len(u), VIA_COST)]*2
        A = sp.csr_matrix((np.concatenate(w), (np.concatenate(rows), np.concatenate(cols))), shape=(tot, tot))
        def nodes(m):
            out = []
            for ln in LAYERS:
                k = idx[ln][m[ln]]; k = k[k >= 0]
                out += [k+off[ln], k+off[ln]+N[ln]]
            return np.concatenate(out) if out else np.zeros(0, dtype=np.int64)
        s_ = nodes(src); d_ = nodes(dst)
        if len(s_) == 0 or len(d_) == 0: return None
        dist, pred, _ = csgraph.dijkstra(A, directed=True, indices=s_, min_only=True, return_predecessors=True)
        k = int(np.argmin(dist[d_]))
        if not np.isfinite(dist[d_[k]]): return None
        node = d_[k]; path = []
        while node >= 0:
            ln = 'Metal5' if node < off['Metal4'] else 'Metal4'; r_ = (node-off[ln]) % N[ln]
            c = cells[ln][r_]; t = (ln, int(c[0]), int(c[1]))
            if not path or path[-1] != t: path.append(t)
            node = pred[node]
        return path[::-1]

    def path_rects(path, W):
        """straight runs of the path per layer as rectangles W wide (centre line through the cell centres)"""
        out = {ln: db.Region() for ln in LAYERS}; h = um(W/2)//10*10
        cen = lambda c: (X0+int((c[1]+0.5)*GU), Y0+int((c[2]+0.5)*GU))
        def key(a, b): return (a[0], 'h' if a[2] == b[2] and a[0] == b[0] else 'v' if a[0] == b[0] else 'x')
        runs = []; st = 0
        for k in range(1, len(path)):
            if k == len(path)-1 or key(path[k-1], path[k]) != key(path[k], path[k+1]): runs.append((path[st], path[k])); st = k
        if not runs: runs = [(path[0], path[0])]
        for a, b in runs:
            (xa, ya), (xb, yb) = cen(a), cen(b)
            box = db.Box(min(xa, xb)-h, min(ya, yb)-h, max(xa, xb)+h, max(ya, yb)+h)
            out[a[0]].insert(box)
            if b[0] != a[0]: out[b[0]].insert(db.Box(xb-h, yb-h, xb+h, yb+h))
        return {ln: r.merged() for ln, r in out.items()}

    def other_obstacles(n, box, ln):
        """obstacles on layer ln near box, without instance n's own metal / halo"""
        win = db.Region(box.enlarged(um(60), um(60)))
        pads_ = db.Region([db.Box(*[um(x) for x in r]).enlarged(um(5), um(5)) for k, v in PADS['pads'].items() if k != n for r in v['footprint']])
        own_ = db.Region([b.enlarged(um(3.5), um(3.5)) for (i_, p_) in nets.get(cur_net[0], []) for l_, b in pins(i_, p_)])
        ring_o = (ringr - g['ring'][cur_net[0]]) if cur_net[0] in g['ring'] else ringr      # a plate of a ring net may land on its own ring (hookup.py: rfdriver VSS)
        o = (ring_o.sized(um(3)) + pads_ + ((g['_pinwin'][ln] & win) - own_) + taken[ln].sized(um(3)) + digr + outside) & win
        if ln == 'Metal4': o += mim & win
        for k, b in blk_boxes.items():
            if k == n or k == 'digital' or not b.enlarged(um(65), um(65)).overlaps(box): continue
            o += cell_m(k, ln).sized(um(2.5)) & win
            if man['blocks'][k]['master'] in C.NO_OVER: o += db.Region(b.enlarged(um(8), um(8))) & win
        for bd in bars:
            if bd['net'] != cur_net[0]: o += (bd['region'] if ln == 'Metal5' else bd['m4']).sized(um(3)) & win
        return o.merged()

    def landing(n, net):
        """per layer: same-net metal of the pin, carve (legal area near the pin), target; Metal4 pin boxes for Via4 landings"""
        p = pin_of(n, net); sh = pins(n, p) if p else []
        if not sh: return None
        m, t, bb = placed(n)
        p4 = db.Region([b for ln, b in sh if ln == 'Metal4']); p5 = db.Region([b for ln, b in sh if ln == 'Metal5'])
        m5 = cell_m(n, 'Metal5'); m4 = cell_m(n, 'Metal4'); v4 = cell_m(n, 'Via4')
        same = {'Metal5': (m5.interacting(p5) + m5.interacting(v4 & p4)).merged(), 'Metal4': m4.interacting(p4).merged() if not p4.is_empty() else db.Region()}
        cor = db.Region()
        for ln, b in sh:
            dl, dr, dbt, dtp = b.left-bb.left, bb.right-b.right, b.bottom-bb.bottom, bb.top-b.top
            e = min(dl, dr, dbt, dtp); o = um(26)      # past reserve()'s 20 + 2.5 um corridor, so the carve meets the grid it gave way (hookup.py: rfdriver VSS stopped one raster cell short)
            # every side (the carve removes the blocked ones); a no-route-over (RF) block only on its nearest edge
            sides = [e] if (m in C.NO_OVER or not LP['all_sides']) else [dl, dr, dbt, dtp]
            for e_ in sides:
                if e_ == dl: cor.insert(db.Box(bb.left-o, b.bottom, b.right, b.top))
                if e_ == dr: cor.insert(db.Box(b.left, b.bottom, bb.right+o, b.top))
                if e_ == dbt: cor.insert(db.Box(b.left, bb.bottom-o, b.right, b.top))
                if e_ == dtp: cor.insert(db.Box(b.left, b.bottom, b.right, bb.top+o))
                if m in C.NO_OVER or not LP['all_sides']: break
        info_ = MJ.get(m, {}); o_ = info_.get('origin', [0, 0])
        _op = LP['opin'] if isinstance(LP['opin'], (int, float)) else SPACE['Metal5'][0]+SPACE_MARGIN      # rule clearance round the cell's other pins
        opins = db.Region([t*db.Box(um(r[0]+o_[0]), um(r[1]+o_[1]), um(r[2]+o_[0]), um(r[3]+o_[1])).enlarged(um(_op), um(_op))
                           for q, lst in info_.get('pins', {}).items() if q != p for ln_, r in lst]) - db.Region([b for ln_, b in sh]).sized(um(0.5))
        L = dict(pin=p, same=same, carve={}, tgt={}, bbox=bb, vialand=db.Region(), via3land=db.Region(), pinreg={'Metal5': p5, 'Metal4': p4}, stub={})
        for ln, b in sh:
            if ln == 'Metal3' and min(b.width(), b.height()) >= um(1.8) and (cell_m(n, 'Metal4') & db.Region(b)).is_empty() and (cell_m(n, 'Via3') & db.Region(b)).is_empty():
                L['via3land'].insert(b)
        for ln in LAYERS:
            other = (cell_m(n, ln) - same[ln]).merged()
            cv = ((cor + same[ln].sized(um(3))) - landing_clear(other, ln, db, um, LP['own']) - other_obstacles(n, bb, ln) - opins).merged()      # 0.7 um to the cell's own other metal (MT.2b 0.6): RF supply stubs sit 1 um apart
            cv += same[ln] & cv.sized(um(5))
            L['carve'][ln] = cv.merged()
            # drawn landing stub (coordinator 2026-11-28: plates are drawn shapes, not router wires): the pin-wide straight run
            # from the pin out through the cell edge, at the pin's real position, legal by the spacing rule (the carve)
            L['stub'][ln] = ((cor & cv) + (p5 if ln == 'Metal5' else p4)).merged() if not (p5 if ln == 'Metal5' else p4).is_empty() else db.Region()
            pl = p5 if ln == 'Metal5' else (p4 + L['via3land'])
            if ln == 'Metal5':       # Metal5 over a Metal4 pin (Via4 landing) where the block has no Metal5 / Via4 there
                for b in p4.each():
                    bb_ = b.bbox()
                    if min(bb_.width(), bb_.height()) >= um(0.6) and (v4 & db.Region(bb_)).is_empty() and (m5 & db.Region(bb_)).is_empty():      # thin strips get a single row of cuts
                        L['vialand'].insert(bb_)
                pl = pl + L['vialand']
            L['tgt'][ln] = ((pl.sized(um(2)) & (L['carve'][ln] + same[ln])) - opins).merged()
            L['pinreg'][ln] = pl
        return L

    def via_cells(region, cell, lay=None):
        """Via4 cuts on the global 620 nm lattice (as kl_place.via_fill), 0.5 um inside region"""
        n = 0; L_ = L_V4 if lay is None else lay
        for poly in region.merged().each():
            for tz in poly.decompose_trapezoids(1):
                full = tz.bbox(); b = full.enlarged(-um(0.5), -um(0.5)); n0 = n
                if b.width() >= 260 and b.height() >= 260:
                    ox = -(-b.left//620)*620; oy = -(-b.bottom//620)*620
                    for x in range(ox, b.right-260+1, 620):
                        for y in range(oy, b.top-260+1, 620): cell.shapes(L_).insert(db.Box(x, y, x+260, y+260)); n += 1
                if n == n0 and min(full.width(), full.height()) >= 600:      # no lattice cut fits (thin strip or unlucky phase): one centred row
                    horiz = full.width() >= full.height(); Lh = (full.width() if horiz else full.height()) - 1000
                    k = max(0, Lh//620 + 1) if Lh >= 260 else 0
                    s0 = (full.left if horiz else full.bottom) + 500; c0 = ((full.bottom+full.top)//2 if horiz else (full.left+full.right)//2) - 130
                    for j in range(k):
                        a = (s0 + j*620)//5*5; c = c0//5*5
                        cell.shapes(L_).insert(db.Box(a, c, a+260, c+260) if horiz else db.Box(c, a, c+260, a+260)); n += 1
        return n

    taken = {ln: db.Region() for ln in LAYERS}
    cur_net = ['']
    if mode == 'plates':
        return _plates(g, locals())
    for net in sorted(spec, key=lambda k: -spec[k]['design']):
        S = spec[net]; cur_net[0] = net
        sws = [s for s in S['sw'] if s in man['blocks']]
        if not sws: rep[net] = dict(error='no switch placed'); continue
        own_bar = next((bd for bd in bars if bd['net'] == net), None)
        allowed = {ln: (db.Region(core) - (base_obs[ln] + taken[ln].sized(um(3)))).merged() for ln in LAYERS}
        src_land = {s: L for s in sws for L in [landing(s, net)] if L}
        loads = {n: dict(L, mA=mA) for n, mA in S['loads'].items() if placed(n) for L in [landing(n, net)] if L}
        scale = max(1.0, S['design']/max(1e-9, sum(S['loads'].values())))      # never below the loads' own figures
        # TRUNK_HALO (um, default 8 = the no-route-over halo): beside its OWN island's no-route-over loads the trunk may come
        # this close (never over them); other blocks' metal and the load's own other-net metal keep their clearances
        halo_ = float(g['os'].environ.get('TRUNK_HALO', '8'))
        if halo_ < 8.0:
            for n_, L_ in loads.items():
                if man['blocks'].get(n_, {}).get('master') not in C.NO_OVER: continue
                bb_ = L_['bbox']; ring_ = db.Region(bb_.enlarged(um(8), um(8))) - db.Region(bb_.enlarged(um(halo_), um(halo_)))
                # router access to the load's other pins stays free: a window 3 um round each, run 8 um out of the block (t18-h2.5:
                # trunk at 2.5 um squeezed TXLO_* / BBI_TX_P access on lo_txbuf / txmix_i north edges, 10 spacing + shorts)
                m_ = man['blocks'][n_]['master']; t_ = db.Trans.from_s(man['blocks'][n_]['trans']); o_ = MJ[m_].get('origin', [0, 0])
                acc_ = db.Region()
                for q_, lst_ in MJ[m_].get('pins', {}).items():
                    if q_ == L_['pin']: continue
                    for l_, r_ in lst_:
                        pb_ = t_*db.Box(um(r_[0]+o_[0]), um(r_[1]+o_[1]), um(r_[2]+o_[0]), um(r_[3]+o_[1]))
                        aw_ = float(g['os'].environ.get('TRUNK_ACC', '1.5')); ao_ = 5.0
                        acc_.insert(pb_.enlarged(um(aw_), um(aw_)))
                        d_ = {'W': pb_.left-bb_.left, 'E': bb_.right-pb_.right, 'S': pb_.bottom-bb_.bottom, 'N': bb_.top-pb_.top}; e_ = min(d_, key=d_.get)
                        ext_ = {'W': db.Box(bb_.left-um(ao_), pb_.bottom-um(aw_), pb_.right, pb_.top+um(aw_)), 'E': db.Box(pb_.left, pb_.bottom-um(aw_), bb_.right+um(ao_), pb_.top+um(aw_)),
                                'S': db.Box(pb_.left-um(aw_), bb_.bottom-um(ao_), pb_.right+um(aw_), pb_.top), 'N': db.Box(pb_.left-um(aw_), pb_.bottom, pb_.right+um(aw_), bb_.top+um(ao_))}[e_]
                        acc_.insert(ext_)
                for ln in LAYERS:
                    oth_ = cell_m(n_, ln) - L_['same'][ln]
                    allowed[ln] = (allowed[ln] + (ring_ - other_obstacles(n_, bb_, ln) - oth_.sized(um(2.5)) - taken[ln].sized(um(3)) - acc_)).merged()
        A_land = {}
        for ln in LAYERS:
            la = db.Region()
            for L in list(src_land.values())+list(loads.values()): la += L['carve'][ln]
            if own_bar is not None and ln == 'Metal5':
                la += (own_bar['region'].sized(um(3)) - other_obstacles(None, own_bar['region'].bbox(), ln)) + own_bar['region']
            A_land[ln] = (allowed[ln] + la).merged()
        if g['os'].environ.get('TRUNK_DEBUG') == net:
            dl = db.Layout(); dl.dbu = 0.001; dc = dl.create_cell('dbg')
            for k_, r_ in ((1, allowed['Metal5']), (2, allowed['Metal4']), (4, sum((L['tgt']['Metal5'] + L['tgt']['Metal4'] for L in loads.values()), db.Region())),
                           (3, sum((L['same']['Metal5'] + L['same']['Metal4'] for L in src_land.values()), db.Region()))):
                dc.shapes(dl.layer(k_, 0)).insert(r_)
            dl.write('/run/trunk_debug.gds')
        s0 = src_land.get(sws[0])
        src0 = {'Metal5': ((own_bar['region'] if own_bar else db.Region()) + (s0['same']['Metal5'] if s0 else db.Region())).merged(),
                'Metal4': s0['same']['Metal4'] if s0 else db.Region()}
        src_zone = {ln: (src0[ln] + (s0['carve'][ln] if s0 else db.Region())).merged() for ln in LAYERS}
        sbox = (src0['Metal5'] + src0['Metal4']).bbox()
        width = {}
        for n, L in loads.items():
            c0 = sbox.center(); c1 = (L['tgt']['Metal5'] + L['tgt']['Metal4']).bbox().center()
            Lm = 1.2*fu(abs(c0.x-c1.x)+abs(c0.y-c1.y)); I = L['mA']*scale
            width[n] = min(W_MAX, max(3.0, I/J_TARGET, RS['Metal5']*Lm*I/(0.6*S['allow'])))
        for s in sws[1:]:            # a further switch of the island: path sized for its share
            if s in src_land: width[s] = min(W_MAX, max(3.0, S['design']/len(sws)/J_TARGET))
        ecache = {}
        def eroded(ln, W):
            k = (ln, round(W, 1))
            if k not in ecache: ecache[k] = allowed[ln].sized(-um(W/2))
            return ecache[k]
        res = None
        for it in range(3):
            tr = {ln: db.Region() for ln in LAYERS}; pathlen = {}; unrouted = []; vias = db.Region()
            for n in sorted(width, key=lambda k: -width[k]):
                L = loads.get(n) or src_land.get(n)
                tgt = {ln: raster(L['tgt'][ln] if n in loads else L['same'][ln]) for ln in LAYERS}
                # shared spine (2026-11-28): a branch may start from trunk metal already drawn (largest load first = the spine)
                srcm = {ln: raster((src0[ln] + (tr[ln] if g['os'].environ.get('TRUNK_SPINE') == '1' else db.Region())).merged()) & ~tgt[ln] for ln in LAYERS}
                P = None
                for W in (width[n], max(3.0, width[n]/2), max(3.0, width[n]/4)):
                    near = {ln: ((L['carve'][ln] + L['tgt'][ln] + src_zone[ln]).sized(um(W/2+8)) & A_land[ln]) for ln in LAYERS}
                    free = {ln: raster((eroded(ln, W) + near[ln]).merged()) for ln in LAYERS}
                    P = route(free, srcm, tgt)
                    if P is not None: break
                if P is not None:      # path-length rule (coordinator): no meandering trunks
                    c0 = sbox.center(); c1 = (L['tgt']['Metal5'] + L['tgt']['Metal4'] + L['same']['Metal5']).bbox().center()
                    span = fu(abs(c0.x-c1.x)+abs(c0.y-c1.y))
                    if G*len(P) > PATH_FACTOR*span + 200: unrouted.append(f'{n} (path {G*len(P):.0f} um > {PATH_FACTOR} x {span:.0f} + 200)'); continue
                if P is None: unrouted.append(n); continue
                width[n] = W
                rr = path_rects(P, W)
                for ln in LAYERS: tr[ln] += rr[ln] & A_land[ln]
                pathlen[n] = dict(um=round(G*len(P)), m4_um=round(G*sum(1 for q in P if q[0] == 'Metal4')))
            for ln in LAYERS:
                cv_ = sum((L_['carve'][ln] for L_ in loads.values()), db.Region())
                t_ = (tr[ln].merged().sized(-um(0.6)).sized(um(0.6)) + ((tr[ln] & cv_).sized(-um(0.22)).sized(um(0.22)) if g['os'].environ.get('TRUNK_NECK') == '1' else db.Region())).merged()      # no sliver under 1.2 um, except pin-wide necks (>= 0.44 um, Metal5 min) inside a landing corridor
                tr[ln] = t_
            # keep what is joined to the source (through either layer)
            seed5 = src0['Metal5']; seed4 = src0['Metal4']; k5 = tr['Metal5'].interacting(seed5); k4 = tr['Metal4'].interacting(seed4)
            for _ in range(20):
                ov = (tr['Metal4'] & tr['Metal5']).sized(-um(0.75))
                n5 = (k5 + tr['Metal5'].interacting(ov.interacting(k4))).merged(); n4 = (k4 + tr['Metal4'].interacting(ov.interacting(k5 + seed5))).merged()
                if n5.area() == k5.area() and n4.area() == k4.area(): break
                k5, k4 = n5, n4
            tr = {'Metal5': k5.merged(), 'Metal4': k4.merged()}
            landed = db.Region()
            for n_ in list(loads)+list(src_land): landed += cell_m(n_, 'Via4')
            vias = ((tr['Metal4'] & tr['Metal5']) - landed.sized(um(1.0))).merged()
            res = solve(np, sp, spl, db, um, tr, vias, sws, src_land, own_bar, loads, scale, man)
            bad = [n for n, d in res['loads'].items() if math.isfinite(d['drop_mV']) and d['drop_mV'] > S['allow'] and n in width and width[n] < W_MAX]
            if not bad: break
            for n in bad: width[n] = min(W_MAX, width[n]*1.3*res['loads'][n]['drop_mV']/S['allow'])
        t5, t4 = tr['Metal5'], tr['Metal4']
        po_ = g.get('PAD_OPEN')      # pad openings stay free of trunk metal (fp-plan-code db6f5817)
        if po_ is not None: t5 = (t5 - po_).merged(); t4 = (t4 - po_).merged(); vias = vias - po_
        if t5.is_empty() and t4.is_empty(): rep[net] = dict(res or {}, error='no trunk drawn', unrouted=unrouted); continue
        # MSLOT holes where the Metal5 is wider than 28 um
        bb_ = t5.bbox(); holes = db.Region()
        for xh in range(bb_.left+um(12), bb_.right, um(24)):
            for yh in range(bb_.bottom+um(12), bb_.top, um(24)): holes.insert(db.Box(xh-um(1.5), yh-um(1.5), xh+um(1.5), yh+um(1.5)))
        t5 = (t5 - (holes & t5.sized(-um(14)).sized(um(14)).sized(-um(3)))).merged()
        vl = db.Region()
        for L in loads.values(): vl += L['vialand'] & t5
        joined = [(n, L['pin']) for n, L in loads.items() if not ((t5 & L['tgt']['Metal5']) + (t4 & L['tgt']['Metal4'])).is_empty()]
        joined += [(n, L['pin']) for n, L in src_land.items() if (n != sws[0] or own_bar is None) and not ((t5 & L['same']['Metal5']) + (t4 & L['same']['Metal4'])).is_empty()]
        if own_bar is not None:
            own_bar['region'] = (own_bar['region'] + t5).merged()
            own_bar['m4'] = (own_bar['m4'] + vl).merged()
            own_bar['vias'] = list(own_bar['vias']) + [j for j in joined if j not in [tuple(v) for v in own_bar['vias']]]
        elif not t5.is_empty():
            bars.append(dict(net=net, rects=[], expose=True, vias=joined, region=t5, m4=vl.merged(), merged=True))
        else:
            rep[net] = dict(res or {}, error='Metal4-only trunk: no bar pin (not drawn)', unrouted=unrouted); continue
        pdn.shapes(LI['Metal4']).insert(t4); nv = via_cells(vias, pdn)
        TRUNK_M4[net] = (TRUNK_M4.get(net, db.Region()) + t4).merged()      # kl_place: hook slots keep off other-net trunk Metal4
        avoid['Metal5'] = (avoid['Metal5'] + t5.sized(um(2.5))).merged()
        avoid['Metal4'] = (avoid['Metal4'] + (t4 + vl).sized(um(2.5))).merged()
        taken['Metal5'] += t5; taken['Metal4'] += t4 + vl
        for poly in (t5.sized(um(0.6)) - t5).merged().each():
            for tz in poly.decompose_trapezoids(1):
                b = tz.bbox(); _BLK.append(('trunk_halo', (fu(b.left), fu(b.bottom), fu(b.right), fu(b.top)), ('Metal5',)))
        res.update(widths_um={k: round(v, 1) for k, v in width.items()}, path=pathlen, unrouted=unrouted, joined=[f'{a}.{b}' for a, b in joined],
                   not_joined=[n for n in list(loads)+sws if n not in [a for a, b in joined] and not (n == sws[0] and own_bar is not None)],
                   m5_mm2=round(t5.area()/1e12, 4), m4_mm2=round(t4.area()/1e12, 4), via4_transitions=nv, design_mA=S['design'], allow_mV=S['allow'])
        rep[net] = res


def solve(np, sp, spl, db, um, tr, vias, sws, src_land, own_bar, loads, scale, man):
    """two-layer resistive mesh of the trunk (2 um cells); switches as nodes behind R_SW; loads at design current"""
    g = 1.0; GU = um(g)      # 1 um cells: narrow landings (1-3 um pins) are seen
    cond = {'Metal5': (tr['Metal5'] + (own_bar['region'] if own_bar else db.Region())).merged(), 'Metal4': tr['Metal4'].dup()}
    for s, L in src_land.items():
        for ln in LAYERS: cond[ln] += L['same'][ln]
    for n, L in loads.items():
        cond['Metal4'] += L['same']['Metal4'] & tr['Metal4'].sized(um(4))
    bb = (cond['Metal5'] + cond['Metal4']).bbox()
    nx = max(1, int(math.ceil(bb.width()/GU))); ny = max(1, int(math.ceil(bb.height()/GU)))
    def ras(reg):
        a = np.zeros((nx, ny), dtype=bool)
        for poly in (reg & db.Region(bb)).each():
            for tz in poly.decompose_trapezoids(1):
                b = tz.bbox()
                i0 = max(0, int(math.ceil((b.left-bb.left)/GU-0.5))); i1 = min(nx, int(math.floor((b.right-bb.left)/GU-0.5))+1)
                j0 = max(0, int(math.ceil((b.bottom-bb.bottom)/GU-0.5))); j1 = min(ny, int(math.floor((b.top-bb.bottom)/GU-0.5))+1)
                if i1 > i0 and j1 > j0: a[i0:i1, j0:j1] = True
        return a
    m = {ln: ras(cond[ln]) for ln in LAYERS}; idx = {}; cells = {}; off = {}; tot = 0
    for ln in LAYERS:
        c = np.argwhere(m[ln]); ix = -np.ones((nx, ny), dtype=np.int64); ix[c[:, 0], c[:, 1]] = np.arange(len(c)) + tot
        idx[ln] = ix; cells[ln] = c; off[ln] = tot; tot += len(c)
    NS = len(sws); NT = tot+NS
    rows, cols, vals = [], [], []
    def link(u, v, gv):
        rows.extend([u, v, u, v]); cols.extend([v, u, u, v]); vals.extend([-gv, -gv, gv, gv])
    for ln in LAYERS:
        ix = idx[ln]; gc = 1.0/RS[ln]
        for di, dj in ((1, 0), (0, 1)):
            a = ix[:nx-di, :ny-dj]; b = ix[di:, dj:]; ok = (a >= 0) & (b >= 0); u = a[ok]; v = b[ok]
            link(u, v, gc*np.ones(len(u)))
    # Via4: the trunk's own transitions, and the landed cells' own Via4 (switch plates onto their VISL pins, Metal4 pins)
    vr = vias.dup()
    for s, L in src_land.items(): vr += L['same']['Metal5'] & L['same']['Metal4']
    vm = ras(vr) & m['Metal5'] & m['Metal4']; u = idx['Metal5'][vm]; v = idx['Metal4'][vm]
    link(u, v, np.full(len(u), 1.0/R_VIA_CELL))
    sw_cells = {}
    for k, s in enumerate(sws):
        node = tot+k; c = []
        if s in src_land:
            for ln in LAYERS: x = idx[ln][ras(src_land[s]['same'][ln]) & m[ln]]; c.append(x[x >= 0])
        if k == 0 and own_bar is not None: x = idx['Metal5'][ras(own_bar['region'].interacting(src_land[s]['same']['Metal5']) if s in src_land else own_bar['region']) & m['Metal5']]; c.append(x[x >= 0])
        c = np.unique(np.concatenate(c)) if c else np.zeros(0, dtype=np.int64); sw_cells[s] = c
        if len(c): link(c, np.full(len(c), node), np.full(len(c), 1e4/len(c)))
        rows.append(np.array([node])); cols.append(np.array([node])); vals.append(np.array([1.0/R_SW.get(man['blocks'][s]['master'], 0.3)]))
    Y = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(NT, NT))
    inj = np.zeros(NT); land = {}
    for n, L in loads.items():
        c = np.concatenate([idx[ln][ras(L['tgt'][ln] & tr[ln]) & m[ln]] for ln in LAYERS]); c = c[c >= 0]
        if len(c) == 0: continue
        land[n] = c; inj[c] -= L['mA']*scale*1e-3/len(c)
    lab = csgraph.connected_components(Y, directed=False)[1]
    live = {lab[tot+k] for k in range(NS) if len(sw_cells[sws[k]])}
    keep = np.isin(lab, list(live)); kk = np.where(keep)[0]
    V = np.full(NT, np.nan)
    if len(kk): V[kk] = spl.spsolve(Y[kk][:, kk].tocsc(), inj[kk])
    out = dict(loads={}, switches={})
    vref = V[tot]
    for k, s in enumerate(sws):
        r_ = R_SW.get(man['blocks'][s]['master'], 0.3)
        out['switches'][s] = dict(mA=round(float(-V[tot+k]/r_*1e3), 1) if np.isfinite(V[tot+k]) else 0.0, joined=bool(len(sw_cells[s])) and bool(np.isfinite(V[tot+k])))
    for n, L in loads.items():
        if n not in land or not np.isfinite(V[land[n]]).any(): out['loads'][n] = dict(mA=round(L['mA']*scale, 1), drop_mV=float('inf'), note='not connected'); continue
        out['loads'][n] = dict(mA=round(L['mA']*scale, 1), drop_mV=round(float((vref-np.nanmin(V[land[n]]))*1e3), 2))
    neck = np.zeros((nx, ny), dtype=bool)
    for n, L in loads.items(): neck |= ras((L['tgt']['Metal5'] + L['tgt']['Metal4']).sized(um(20)))
    for s, L in src_land.items(): neck |= ras((L['same']['Metal5'] + L['same']['Metal4']).sized(um(20)))
    for ln in LAYERS:
        Vg = np.full((nx, ny), np.nan); c = cells[ln]; Vg[c[:, 0], c[:, 1]] = V[idx[ln][c[:, 0], c[:, 1]]]
        jx = np.zeros((nx, ny)); jy = np.zeros((nx, ny))
        jx[:-1] = np.nan_to_num(np.abs(np.diff(Vg, axis=0))/g/RS[ln]*1e3); jy[:, :-1] = np.nan_to_num(np.abs(np.diff(Vg, axis=1))/g/RS[ln]*1e3)
        J = np.hypot(jx, jy); body = J[m[ln] & ~neck]; nk = J[m[ln] & neck]
        out[f'J_{ln}'] = dict(body_max=round(float(body.max()), 2) if body.size else 0, body_p99=round(float(np.percentile(body, 99)), 2) if body.size else 0,
                              neck_max=round(float(nk.max()), 2) if nk.size else 0)
    out.update(cells=int(tot), floating_cells=int(tot-keep[:tot].sum()))
    return out


# ---------------------------------------------------------------------------------------- grid plates (PDS-25 finding 2)
# Heavy supply pins get a drawn plate from the pad-fed grid (kl_place 'live' metal of the same net) instead of a 0.56 um router
# hook: same router as the trunks, width 1 um per 2 mA (>= 3 um), Via4 arrays where the plate changes layer or lands on the
# other grid layer; drawn into pt_pdn. kl_place skips the router hook of every plated pin (place.json 'grid_plates').
# Currents (mA): switch VDD = island design current (PDS-19 / PDS-20, two isw_wired share), load VDD/VSS = worst (README rail
# plan, hook_em.py tables); every block supply pin above 2 mA.
HEAVY = {
 'rf': {('isw_lod', 'VDD'): 74.1, ('isw_rf_rx', 'VDD'): 43.6, ('isw_debug', 'VDD'): 40.0, ('isw_pll', 'VDD'): 30.7, ('isw_rf_tx', 'VDD'): 45.8,
        ('isw_rf_tx_b', 'VDD'): 45.8, ('isw_lo', 'VDD'): 28.1, ('isw_conv', 'VDD'): 18.7,
        ('lo_txbuf', 'VSS'): 59.3, ('lo_mmd', 'VSS'): 34.8, ('lo_vreg', 'VSS'): 27.5, ('rfdriver', 'VSS'): 24.3, ('lna', 'VSS'): 21.4,
        ('pll_vreg2', 'VSS'): 20.9, ('lo_ext', 'VSS'): 13.7, ('vco_replica', 'VSS'): 11.8, ('lo_mmd_qdum', 'VSS'): 10.0, ('lo_obs', 'VSS'): 8.0,
        ('lo_obs_q', 'VSS'): 8.0, ('adc_i', 'VSS'): 6.3, ('adc_q', 'VSS'): 6.3, ('bbfilter_i', 'VSS'): 5.3, ('bbfilter_q', 'VSS'): 5.3,
        ('clk_obs', 'VSS'): 5.1, ('rx_aux_clk', 'VSS'): 5.1, ('rx_ref_in', 'VDD'): 4.6, ('rx_ref_in', 'VSS'): 4.6, ('rxmix_i', 'VSS'): 3.1,
        ('rxmix_q', 'VSS'): 3.1, ('prescale', 'VSS'): 2.4, ('prescale_hf', 'VSS'): 2.4, ('prescale_conv', 'VSS'): 2.4, ('dac_i', 'VSS'): 2.3, ('dac_q', 'VSS'): 2.3},
 'wired': {('isw_wired_cap', 'VDD'): 72.9, ('isw_wired_tx_a', 'VDD'): 65.7, ('isw_wired_tx_b', 'VDD'): 65.7, ('isw_wired_rx', 'VDD'): 30.9,
           ('isw_pll', 'VDD'): 29.4, ('isw_debug', 'VDD'): 40.0, ('wrx_cap', 'VSS'): 46.6, ('wiredtx', 'VSS'): 60.0, ('ptrim', 'VSS'): 21.0,
           ('usb_txdrv', 'VSS'): 20.0, ('pll_vreg2', 'VSS'): 20.9, ('vco_replica', 'VSS'): 11.8, ('slicer', 'VSS'): 9.8, ('ctle', 'VSS'): 5.3,
           ('clk_obs', 'VSS'): 5.1, ('rx_aux_clk', 'VSS'): 5.1, ('rx_wtx_ext', 'VSS'): 5.1, ('rx_ref_in', 'VDD'): 4.6, ('rx_ref_in', 'VSS'): 4.6,
           ('detect', 'VSS'): 2.4, ('prescale', 'VSS'): 2.4, ('prescale_hf', 'VSS'): 2.4, ('wordclk_rx', 'VSS'): 2.4,
           ('usb_gndsw', 'VSS'): 17.8}}      # WRX-24 USB HS ground switch (both legs, 17.8 mA; VSS route <= 0.1 ohm)
PIN_TABLE = '/repo/projects/programmable_transceiver_platform/integration/chips/{chip}/pin_currents.json'
PIN_SEL = {}                # (inst, net) -> the supply pin the table names (heaviest of the net on that block)


def heavy(chip, PADS=None):
    """(inst, net) -> mA for every block supply pin above PLATE_MIN_MA: the power owner's per-pin table (chips/<chip>/
    pin_currents.json: worst DC at 85 C; isw_* VSS at their turn-off peak) when present, else the HEAVY table above.
    Pad supply pins (provider ring) and the digital macro (its own straps) are not plated."""
    import os as _os
    f = PIN_TABLE.format(chip=chip)
    if not _os.path.exists(f): return dict(HEAVY.get(chip, {}))
    out = {}
    for r in json.load(open(f))['rows']:
        if r['kind'] != 'supply' or r['net'] not in ('VDD', 'VSS') or r['inst'] in ('digital', 'host') or (PADS and r['inst'] in PADS['pads']): continue
        ma = r['avg_ma']      # EM is set by average current: the isw VSS 5.5 mA is a <= 5 us turn-off pulse (power owner 2026-11-28)
        k = (r['inst'], r['net'])
        if ma > out.get(k, 0): out[k] = ma; PIN_SEL[k] = r['pin']
    return out


PLATE_DROP_MV = 10.0
K32 = 10.0                  # MANDATE 2 (no lifetime requirement): EM at 32 C, short life = 85 C DRM x 10 (capped; hook_em.py header)
J_LIM = 2.09*K32; V_LIM = 0.56*K32   # Metal4 mA/um, Via mA/cut
PLATE_MIN_MA = 0.5       # every supply pin above 0.5 mA at 85 C on a plate or a drawn landing (coordinator ruling 2026-11-28)


def _plates(g, h):
    db = h['db']; um = h['um']; fu = h['fu']; man = h['man']; pdn = h['pdn']; LI = h['LI']; avoid = h['avoid']
    rep = h['rep']; cur_net = h['cur_net']; landing = h['landing']; raster = h['raster']; route = h['route']; path_rects = h['path_rects']
    placed = h['placed']; core = h['core']; G_ = G; metal = g['metal']; live = g['live']
    # source = what pdn_live's flood calls pad-fed (the dead-metal removal and place lint use the same flood; kl_place's
    # older 'live' let plates land on pieces the flood then dropped: v-rf isw_lo / obs_pre4_wire / lo_pfdcp / lo_obs_q, 2026-11-28)
    try:
        import pdn_live as PL
        ly_ = g['ly']; pdn_ = g['pdn']; V_ = g['VIA']['Via4']
        m4f = db.Region(pdn_.begin_shapes_rec(LI['Metal4'])).merged(); m5f = db.Region(pdn_.begin_shapes_rec(LI['Metal5'])).merged()
        v4f = PL.via4_region(ly_, pdn_, V_, ly_.cell('via_'+str(V_)))
        live = dict(live)
        for net_ in ('VDD', 'VSS'):
            if net_ in g['stubs']:
                k4_, k5_ = PL.live(m4f, m5f, v4f, g['stubs'][net_]); live[net_] = {'Metal4': k4_, 'Metal5': k5_}
    except ImportError:
        pass
    via_cells = h['via_cells']
    done = set(); widened = [False]
    def one(n, net, mA):
        if placed(n) is None or net not in live: return
        if mA < PLATE_MIN_MA: rep[f'{n}.{net}'] = dict(mA=mA, error=f'below {PLATE_MIN_MA} mA: router hook'); return
        cur_net[0] = net
        L = landing(n, net)
        if L is None: rep[f'{n}.{net}'] = dict(mA=mA, error='no pin'); return
        other = 'VSS' if net == 'VDD' else 'VDD'
        obs = {ln: (avoid[ln] + metal[(other, ln)].sized(um(2.5)) + g['ring'][other].sized(um(3)) + h['outside'] + h['digr'] + (h['mim'] if ln == 'Metal4' else db.Region())).merged() for ln in LAYERS}
        win = L['bbox'].enlarged(um(1000), um(1000))
        allowed = {ln: (db.Region(win) & db.Region(core)) - obs[ln] for ln in LAYERS}
        if _RES[0] is not None:       # reserved landing corridors are in avoid (the grid gave way): free for the plate
            for ln in LAYERS: allowed[ln] = (allowed[ln] + ((_RES[0] & db.Region(win)) - h['other_obstacles'](n, L['bbox'], ln) - metal[(other, ln)].sized(um(2.5)))).merged()
        src = {ln: live[net][ln] & db.Region(win) for ln in LAYERS}
        og = {ln: metal[(other, ln)].sized(um(2.5)) for ln in LAYERS}
        for ln in LAYERS: L['carve'][ln] = L['carve'][ln] - og[ln]; L['tgt'][ln] = L['tgt'][ln] - og[ln]
        A = {ln: (allowed[ln] + L['carve'][ln] + src[ln]).merged() for ln in LAYERS}
        if f'{n}.{net}' in g['os'].environ.get('PLATE_DEBUG', '').split(','):
            dl = db.Layout(); dl.dbu = 0.001; dc = dl.create_cell('dbg')
            for k_, r_ in ((1, allowed['Metal5']), (2, allowed['Metal4']), (3, L['carve']['Metal5'] + L['carve']['Metal4']), (4, L['tgt']['Metal5'] + L['tgt']['Metal4']), (5, src['Metal5'])):
                dc.shapes(dl.layer(k_, 0)).insert(r_)
            dl.write(f'/run/plate_debug_{n}.{net}.gds')
        W0 = max(3.0, mA/2.0); W0 = W0/(1-3/24) if W0 > 28.0 else W0; P = None      # a plate over 28 um carries the 3/24 hole loss (MSLOT.1)
        # narrow landings (0.44-2 um pins, pin-wide corridors) contain no 4 um raster centre: use every cell touching the
        # target / corridor (hookup.py 2026-11-28; rfdriver, txmix, cdr, ... 'no path'), and draw the corridor metal inside
        # those cells below so the plate reaches the pin
        touch_ = {ln: (L['carve'][ln] + L['tgt'][ln]).merged() for ln in LAYERS}
        tgt = {ln: raster(L['tgt'][ln].sized(um(G_/2)) if _NARROW[0] else L['tgt'][ln]) for ln in LAYERS}
        corr = {ln: raster(touch_[ln].sized(um(G_/2))) if _NARROW[0] else np.zeros_like(tgt[ln]) for ln in LAYERS}
        srcm = {ln: raster(src[ln]) & ~tgt[ln] for ln in LAYERS}
        # direct landing (coordinator 2026-11-28: plates are drawn shapes, land at the pin's real position, sized to the pin, DRC
        # spacing only): the pin-wide stub run straight on, off the routing grid, until it meets pad-fed metal of the net on the
        # same layer within DIRECT_MAX um, through legal area only. Tried first in the narrow retry.
        direct = None; ddiag = []
        if _NARROW[0]:
            for ln in LAYERS:
                for pc in L['stub'][ln].each():
                    b = pc.bbox()
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        far = um(DIRECT_MAX)
                        ray = db.Box(b.left, b.bottom, b.right+far, b.top) if dx > 0 else db.Box(b.left-far, b.bottom, b.right, b.top) if dx < 0 else \
                              db.Box(b.left, b.bottom, b.right, b.top+far) if dy > 0 else db.Box(b.left, b.bottom-far, b.right, b.top)
                        hit = live[net][ln] & db.Region(ray) - db.Region(b)
                        if hit.is_empty(): ddiag.append((ln, dx, dy, 'no grid')); continue
                        hb = hit.bbox()
                        d_ = (hb.left-b.right if dx > 0 else b.left-hb.right if dx < 0 else hb.bottom-b.top if dy > 0 else b.bottom-hb.top)
                        if d_ < 0: d_ = 0
                        ov = um(1.0)
                        seg = db.Box(b.right, b.bottom, b.right+d_+ov, b.top) if dx > 0 else db.Box(b.left-d_-ov, b.bottom, b.left, b.top) if dx < 0 else \
                              db.Box(b.left, b.top, b.right, b.top+d_+ov) if dy > 0 else db.Box(b.left, b.bottom-d_-ov, b.right, b.bottom)
                        # legality by the DRC spacing rule only: other-net grid / ring metal, every nearby block's metal that is
                        # not this pin's own net metal, other blocks' signal-pin windows (router access), pads, the macro
                        sb_ = db.Box(seg.left-um(20), seg.bottom-um(20), seg.right+um(20), seg.top+um(20)); sr_ = db.Region(sb_)
                        bmd = db.Region()
                        for k2, b2 in h['blk_boxes'].items():
                            if b2.enlarged(um(21), um(21)).overlaps(sb_): bmd += h['cell_m'](k2, ln) & sr_
                        fz = (landing_clear(((bmd.merged() - L['same'][ln] - L['pinreg'][ln]) + (metal[(other, ln)] & sr_) + (g['ring'][other] & sr_)).merged(), ln, db, um)
                              + ((g['_pinwin'][ln] & sr_) - (L['pinreg']['Metal4'] + L['pinreg']['Metal5'] + L['via3land']).sized(um(3.5))) + (h['digr'] & sr_) + (h['outside'] & sr_))
                        bad_ = db.Region(seg) - A[ln] - L['stub'][ln]      # legal area of the plate router (A); fz below only names the blocker
                        if not bad_.is_empty():
                            parts_ = {'block': landing_clear((bmd.merged() - L['same'][ln] - L['pinreg'][ln]).merged(), ln, db, um), 'grid': landing_clear(metal[(other, ln)] & sr_, ln, db, um),
                                      'pinwin': g['_pinwin'][ln] & sr_, 'digr': h['digr'] & sr_, 'outside': h['outside'] & sr_}
                            ddiag.append((ln, dx, dy, f'blocked {round(d_/1000, 1)} um', str(bad_.bbox()), [k_ for k_, r_ in parts_.items() if not (r_ & db.Region(seg)).is_empty()])); continue
                        if direct is None or d_ < direct[2]: direct = (ln, (db.Region(seg) + db.Region(pc)).merged(), d_, min(b.width(), b.height())/1000)
        # last rung: the drawn hook (coordinator ruling 2026-11-28 option 2), as narrow as EM allows (mA / 2 um, >= 1 um)
        for W in (W0, max(3.0, W0/2), 3.0, max(1.0, mA/2.0)):
            near = {ln: ((L['carve'][ln] + L['tgt'][ln]).sized(um(W/2+8)) & A[ln]) for ln in LAYERS}
            free = {ln: raster((allowed[ln].sized(-um(W/2)) + near[ln] + src[ln]).merged()) | corr[ln] for ln in LAYERS}
            P = route(free, srcm, tgt)
            if f'{n}.{net}' in g['os'].environ.get('PLATE_DEBUG', '').split(','):
                np.savez(f"/run/plate_debug_{n}.{net}_{'n' if _NARROW[0] else 'w'}{W:.1f}.npz", **{f'{k_}_{ln}': v_[ln] for k_, v_ in (('free', free), ('tgt', tgt), ('src', srcm), ('corr', corr)) for ln in LAYERS})
            if P is not None: break
        if P is None and direct: P = []; W = direct[3]      # the drawn straight stub only where the narrow route found nothing
        elif P is not None: direct = None
        if P is None:
            ar = lambda r_: round(r_.area()/1e6, 1)
            rep[f'{n}.{net}'] = dict(mA=mA, error='no path', diag=dict(tgt_um2={ln: ar(L['tgt'][ln]) for ln in LAYERS}, carve_um2={ln: ar(L['carve'][ln]) for ln in LAYERS},
                                     src_um2={ln: ar(src[ln]) for ln in LAYERS}, allowed_um2={ln: ar(allowed[ln]) for ln in LAYERS}, W_last=round(W, 2), direct=ddiag, stubs={ln: L['stub'][ln].count() for ln in LAYERS})); return
        # IR sizing (hookup.py, 2026-11-28): W above is set by EM only; a long path (pt_wired pll_tx 512 um Metal4 at 6.1 um,
        # 114 mV) needs width for its drop. Wire drop of the found path at W (hole loss counted); if over 0.9 x PLATE_DROP_MV,
        # widen in proportion (cap W_MAX) and re-route; keep the widest width that still routes.
        def _wdrop(P_, W_):
            We_ = W_/(1+(3/24)**2/(1-3/24)) if W_ > 28.0 else W_      # holes: 3/24 of the width over 3/24 of the length
            return mA*G_*sum(RS[q[0]] for q in P_)/We_
        for _ in range(3):
            d_ = _wdrop(P, W)
            if direct or d_ <= 0.7*PLATE_DROP_MV or W >= PLATE_W_MAX or _NOIR[0]: break
            tW = min(PLATE_W_MAX, W*d_/(0.6*PLATE_DROP_MV)); got = None
            for W2 in sorted({min(PLATE_W_MAX, W + (tW-W)*f_) for f_ in (1.0, 0.75, 0.5, 0.3, 0.2, 0.12, 0.06)}, reverse=True):
                near = {ln: ((L['carve'][ln] + L['tgt'][ln]).sized(um(W2/2+8)) & A[ln]) for ln in LAYERS}
                free = {ln: raster((allowed[ln].sized(-um(W2/2)) + near[ln] + src[ln]).merged()) | corr[ln] for ln in LAYERS}
                P2 = route(free, srcm, tgt)
                if P2 is not None and _wdrop(P2, W2) < d_: got = (P2, W2); break
            if got is None: break
            P, W = got; widened[0] = True
        rr = path_rects(P, W) if P else {ln_: (direct[1] if ln_ == direct[0] else db.Region()) for ln_ in LAYERS}
        for q in P:      # narrow landings: join the raster path to the drawn stub at the pin's own position (off the routing grid)
            if not corr[q[0]][q[1], q[2]]: continue
            ln = q[0]; x_, y_ = core.left+q[1]*um(G_), core.bottom+q[2]*um(G_)
            near_ = L['stub'][ln] & db.Region(db.Box(x_-um(G_), y_-um(G_), x_+um(2*G_), y_+um(2*G_)))
            if near_.is_empty(): continue
            cx_, cy_ = x_+um(G_/2), y_+um(G_/2); hw_ = um(max(W, 1.0)/2)
            for pc in near_.each():      # bridge: the hull of the path square and the stub piece, clipped to the legal area
                hb = pc.bbox() + db.Box(cx_-hw_, cy_-hw_, cx_+hw_, cy_+hw_)
                rr[ln] += (db.Region(hb) & A[ln]) + db.Region(pc)
        sv = max(W, 2.0+math.sqrt(2.0*mA/2.6)); hv = um(sv/2)//10*10; cen = lambda q: (core.left+int((q[1]+0.5)*um(G_)), core.bottom+int((q[2]+0.5)*um(G_)))
        for a_, b_ in zip(P, P[1:]+[None]):
            if b_ is not None and a_[0] != b_[0] or b_ is None or a_ is P[0]:
                x_, y_ = cen(a_)
                for ln in LAYERS: rr[ln].insert(db.Box(x_-hv, y_-hv, x_+hv, y_+hv))
        pl = {ln: (rr[ln].merged() & A[ln]).merged().sized(-um(0.6)).sized(um(0.6)) for ln in LAYERS}
        for ln in LAYERS:       # no corner-to-corner touch with the grid (MT.1 / MT.2a at the lo_mmd VSS plate, 2026-11-26): overlap instead
            nb_ = (metal[(net, ln)] + L['pinreg'][ln] + L['same'][ln]).merged()      # all drawn grid metal of the net, floating pieces too
            fill_ = ((pl[ln].sized(um(0.4)) & nb_.sized(um(0.4))) & A[ln]).sized(-um(0.25)).sized(um(0.25))
            pl[ln] = (pl[ln] + fill_).merged().sized(-um(0.3)).sized(um(0.3)).merged()
            # point contacts of plate + neighbouring same-net metal (MT.1 / MT.2a at lo_mmd VSS, 2026-11-26): a 1 um square on each
            u_ = (pl[ln] + (nb_ & db.Region(pl[ln].bbox().enlarged(um(2), um(2))))).merged()
            for ep in u_.width_check(um(0.46 if ln == 'Metal5' else 0.32)).each():
                c_ = ep.bbox().center(); pl[ln] += db.Region(db.Box(c_.x-um(0.5), c_.y-um(0.5), c_.x+um(0.5), c_.y+um(0.5))) & A[ln]
            # self-touching corners inside the plate (via pad meets path corner, lo_mmd VSS 2026-11-26): closing by 0.25 um, unclipped
            # (the legal area keeps >= 2.5 um from other metal, so the closing never comes nearer than 2.25 um)
            pl[ln] = pl[ln].merged().sized(um(0.25)).sized(-um(0.25)).merged()
        if _NARROW[0]:      # the openings above erase pin-wide corridor metal (< 1.2 um): put back the corridor pieces the path drew
            for ln in LAYERS: pl[ln] = (pl[ln] + (rr[ln] & (touch_[ln] + L['pinreg'][ln] + L['stub'][ln] + (direct[1] if direct and direct[0] == ln else db.Region())) & (A[ln] + L['stub'][ln]))).merged()
        # keep only the plate pieces joined to the pad-fed grid (same layer overlap, or Via4 between plate layers / onto the grid)
        k5 = pl['Metal5'].interacting(live[net]['Metal5']) + pl['Metal5'].interacting((pl['Metal5'] & live[net]['Metal4']).sized(-um(0.5)))
        k4 = pl['Metal4'].interacting(live[net]['Metal4']) + pl['Metal4'].interacting((pl['Metal4'] & live[net]['Metal5']).sized(-um(0.5)))
        for _ in range(10):
            ov = (pl['Metal4'] & pl['Metal5']).sized(-um(0.5))
            n5 = (k5 + pl['Metal5'].interacting(ov.interacting(k4))).merged(); n4 = (k4 + pl['Metal4'].interacting(ov.interacting(k5))).merged()
            if n5.area() == k5.area() and n4.area() == k4.area(): break
            k5, k4 = n5, n4
        pl = {'Metal5': k5.merged(), 'Metal4': k4.merged()}
        touch = sum(((pl[ln] & L['pinreg'][ln]).sized(-um(0.1 if _NARROW[0] else 0.3))).area() for ln in LAYERS)      # narrow pins (0.44 um) overlap less than 0.6 um wide
        if touch < um(1)*um(1) and _NARROW[0] and f'{n}.{net}' in g['os'].environ.get('PLATE_DEBUG', '').split(','):
            dl = db.Layout(); dl.dbu = 0.001; dc = dl.create_cell('clip')
            for k_, ln in ((1, 'Metal5'), (2, 'Metal4')):
                for d_, r_ in ((0, pl[ln]), (1, rr[ln]), (2, L['pinreg'][ln]), (3, touch_[ln]), (4, A[ln] & db.Region(L['bbox'].enlarged(um(60), um(60)))), (5, live[net][ln] & db.Region(L['bbox'].enlarged(um(60), um(60))))):
                    dc.shapes(dl.layer(k_, d_)).insert(r_)
            dl.write(f'/run/clip_{n}.{net}.gds')
        if touch < um(1)*um(1):
            rep[f'{n}.{net}'] = dict(mA=mA, error='landing clipped', diag=dict(W=round(W, 2), touch_um2=round(touch/1e6, 2), plate_um2={ln: round(pl[ln].area()/1e6, 1) for ln in LAYERS})); return
        own_v = g['ly'].cell(placed(n)[0]); vown = h['cell_m'](n, 'Via4')
        vr = ((pl['Metal4'] & (pl['Metal5'] + live[net]['Metal5'])) + (pl['Metal5'] & live[net]['Metal4']) + (pl['Metal5'] & L['vialand'])) - vown.sized(um(1.0))
        # final guard (pl-wired 2026-11-28: VSS plates of pll_tx / vco_replica / aosc / core_bias touched their own VDD pins; RAIL_debug
        # and VREG_TX shorted to VSS): nothing of the plate within 0.7 um of any block metal that is not this pin's own net metal
        winr = db.Region(L['bbox'].enlarged(um(200), um(200)))
        for ln in LAYERS:
            bm = db.Region()
            for k2, b2 in h['blk_boxes'].items():
                if k2 != 'digital' and b2.enlarged(um(201), um(201)).overlaps(L['bbox']): bm += h['cell_m'](k2, ln) & winr      # the macro is excluded from plates anyway
            # clearance = GF180 spacing + 0.1 um (coordinator 2026-11-28, landing_clear); the opening removes only sub-minimum-width
            # slivers (Metal5 0.44, Metal4 0.28 um), so a pin-wide landing on a 0.44 um pin survives
            forbid = landing_clear(((bm.merged() - L['same'][ln] - L['pinreg'][ln]) + (metal[(other, ln)] & winr)).merged(), ln, db, um)      # + the other net's grid and plates drawn so far (pt_wired aosc VDD/VSS plates merged, 2026-11-28)
            hw = um(MINW[ln]/2) - 5
            if not (pl[ln] & forbid).is_empty(): pl[ln] = (pl[ln] - forbid).merged().sized(-hw).sized(hw).merged()
        # joined = through same-layer overlap, or through overlaps that will actually carry Via4 cuts (pdn_live counts cuts,
        # not overlaps: v-rf dac_q / lo_pfdcp VSS plates on dead metal, 2026-11-28)
        vr = (vr & (pl['Metal4'] + pl['Metal5']).sized(-um(0.3))).merged()
        cut_ok = vr.sized(-um(0.95)).sized(um(0.95))      # regions where via_cells really places cuts (0.5 um inset + 620 nm lattice: >= 1.9 um)
        k5 = pl['Metal5'].interacting(live[net]['Metal5']) + pl['Metal5'].interacting(cut_ok & live[net]['Metal4'])
        k4 = pl['Metal4'].interacting(live[net]['Metal4']) + pl['Metal4'].interacting(cut_ok & live[net]['Metal5'])
        for _ in range(10):
            ov = cut_ok & pl['Metal4'] & pl['Metal5']
            n5 = (k5 + pl['Metal5'].interacting(ov.interacting(k4))).merged(); n4 = (k4 + pl['Metal4'].interacting(ov.interacting(k5))).merged()
            if n5.area() == k5.area() and n4.area() == k4.area(): break
            k5, k4 = n5, n4
        pl = {'Metal5': k5.merged(), 'Metal4': k4.merged()}
        if sum(((pl[ln_] & L['pinreg'][ln_]).sized(-um(0.1 if _NARROW[0] else 0.3))).area() for ln_ in LAYERS) < um(1)*um(1):
            rep[f'{n}.{net}'] = dict(mA=mA, error='landing clipped (other-net guard)'); return
        vr = vr & (pl['Metal4'] + pl['Metal5']).sized(-um(0.3))
                # MSLOT.1 (metal wider than 30 um must be slotted, shuttle precheck deck): the bars' / trunks' pattern, 3 x 3 um holes on a
        # 24 um pitch wherever the plate (with the same-net grid it merges into) is wider than 28 um; the hole loss (3/24 of the
        # width in a cross-section through a row) is counted in W_eff (audit 2026-11-28 item 9: lo_txbuf VSS 37.6 x 240 um)
        slots = {ln: db.Region() for ln in LAYERS}
        for ln in LAYERS:
            u_ = (pl[ln] + (metal[(net, ln)] & pl[ln].sized(um(30)))).merged()      # all drawn grid metal of the net (floating pieces too)
            wide_ = u_.sized(-um(14)).sized(um(14)) & pl[ln]
            if wide_.is_empty(): continue
            bb_ = wide_.bbox(); hs = db.Region()
            for xh in range(bb_.left - bb_.left % um(24) + um(12), bb_.right, um(24)):
                for yh in range(bb_.bottom - bb_.bottom % um(24) + um(12), bb_.top, um(24)): hs.insert(db.Box(xh-um(1.5), yh-um(1.5), xh+um(1.5), yh+um(1.5)))
            slots[ln] = hs & wide_.sized(-um(3))
            pl[ln] = (pl[ln] - slots[ln]).merged()
        sl_all = (slots['Metal4'] + slots['Metal5']).sized(um(0.25))
        vr = vr - sl_all
        # neck check (current crowding): eroded by half the width the current needs, the plate must still join the grid to the pin
        wr = mA/J_LIM
        # eroded by half the width the current needs, the plate (both layers, joined through its own Via4 region and onto the
        # grid of either layer) must still join the pad-fed grid to the pin end: otherwise a cross-section is narrower than wr
        er = {ln: (pl[ln].sized(-um(wr/2)) if wr > 0.3 else pl[ln]).merged() for ln in LAYERS}
        end_ = {ln: (L['pinreg'][ln] + L['same'][ln]).sized(um(max(3.0, wr))) for ln in LAYERS}
        grid_ = {ln: (live[net]['Metal4'] + live[net]['Metal5']).sized(um(max(1.0, wr))) for ln in LAYERS}
        k_ = {ln: er[ln].interacting(grid_[ln]) for ln in LAYERS}
        for _ in range(6):
            x_ = (k_['Metal4'] & er['Metal5']) + (k_['Metal5'] & er['Metal4'])
            n5 = (k_['Metal5'] + er['Metal5'].interacting(x_)).merged(); n4 = (k_['Metal4'] + er['Metal4'].interacting(x_)).merged()
            if n5.area() == k_['Metal5'].area() and n4.area() == k_['Metal4'].area(): break
            k_ = {'Metal5': n5, 'Metal4': n4}
        neck_ok = any(not (k_[ln] & end_[ln]).is_empty() for ln in LAYERS) or all(er[ln].is_empty() for ln in LAYERS)
        # a neck inside the landing corridor (pin-wide, from the block edge) is the block pin's own limit (block list), not the plate's
        neck_pin = (not neck_ok) and any(not (k_[ln] & (end_[ln] + L['carve'][ln].sized(um(1)))).is_empty() for ln in LAYERS)
        po_ = g.get('PAD_OPEN')      # pad openings: nothing of a plate over them, any layer (fp-plan-code db6f5817; CUP audit)
        if po_ is not None:
            for ln in LAYERS: pl[ln] = (pl[ln] - po_).merged()
            vr = vr - po_
        for ln in LAYERS: pdn.shapes(LI[ln]).insert(pl[ln])
        nv = via_cells(vr, pdn)
        v3 = L['via3land'] & pl['Metal4']
        nv3 = via_cells(v3 - h['cell_m'](n, 'Via3').sized(um(1.0)), pdn, g['ly'].layer(40, 0)) if not v3.is_empty() else 0
        if not (pl['Metal5'] & L['vialand']).is_empty(): pdn.shapes(LI['Metal4']).insert(L['vialand'] & pl['Metal5'])
        for ln in LAYERS:
            avoid[ln] = (avoid[ln] + pl[ln].sized(um(2.5))).merged()
            live[net][ln] = (live[net][ln] + pl[ln]).merged(); metal[(net, ln)] = (metal[(net, ln)] + pl[ln]).merged()
        L5 = G_*sum(1 for q in P if q[0] == 'Metal5') + (direct[2]/1000 if direct and direct[0] == 'Metal5' else 0); L4 = G_*sum(1 for q in P if q[0] == 'Metal4') + (direct[2]/1000 if direct and direct[0] == 'Metal4' else 0); nvc = max(1, int((vr.area()/1e6)*2.6))
        nch = sum(1 for a_, b_ in zip(P, P[1:]) if a_[0] != b_[0]) + (1 if not (pl['Metal5'] & L['vialand']).is_empty() else 0)
        # Via4 only matters where the current changes layer (a Metal4-to-Metal4 plate carries none: isw_wired_tx 2026-11-28)
        drop = mA*(RS['Metal5']*L5/W + RS['Metal4']*L4/W) + (mA*4.5/max(1, nv/max(1, nch)) if nch else 0.0) + (mA*4.5/nv3 if nv3 else 0.0)
        W_eff = W*(1-3/24) if not (slots['Metal4'] + slots['Metal5']).is_empty() else W
        em_ok = (nch == 0 or nv >= mA/V_LIM*nch) and (nv3 == 0 or nv3 >= mA/V_LIM) and mA/W_eff <= J_LIM and (neck_ok or neck_pin)
        if em_ok: done.add((n, L['pin'], net))      # an EM-short plate keeps its router hook in parallel
        boxes_ = {ln: [[round(b_.left/1000, 3), round(b_.bottom/1000, 3), round(b_.right/1000, 3), round(b_.top/1000, 3)] for p_ in pl[ln].each() for b_ in (t_.bbox() for t_ in p_.decompose_trapezoids(1))] for ln in LAYERS}
        rep[f'{n}.{net}'] = dict(mA=mA, net=net, boxes=boxes_, pin=L['pin'], width_um=round(W, 1), len_m5_um=L5, len_m4_um=L4, via4=nv, via3=nv3, mA_per_um=round(mA/W, 2),
                                 mA_per_cut=round(mA/max(1, nv), 3), drop_mV=round(drop, 2), layer_changes=nch, slots=(slots['Metal4'] + slots['Metal5']).count(), width_eff_um=round(W_eff, 1), neck_ok=neck_ok, neck_at_pin=neck_pin, em_ok=em_ok, hook_kept=not em_ok, ok=drop <= PLATE_DROP_MV and em_ok)
    for (n, net), mA in sorted(heavy(h['CHIP'], g['PADS']).items(), key=lambda kv: -kv[1]):
        one(n, net, mA)
        r_ = rep.get(f'{n}.{net}', {})
        nrep = None
        if 'error' in r_ and not r_['error'].startswith('below'):      # narrow-landing retry (nothing drawn by the failed try)
            first_n = r_['error']; _NARROW[0] = True
            try: one(n, net, mA)
            finally: _NARROW[0] = False
            r_ = rep.get(f'{n}.{net}', {})
            if 'error' not in r_: r_['landing'] = f'narrow-landing retry (first try: {first_n})'
            nrep = dict(r_)
        if widened[0] and 'error' in r_:      # a widened plate lost its landing (one() returns before drawing): retry at the EM width
            _NOIR[0] = True
            try: one(n, net, mA)
            finally: _NOIR[0] = False
            r_ = rep.get(f'{n}.{net}', {})
        widened[0] = False
        if 'error' in r_ and not r_['error'].startswith('below'):      # never a hook where the earlier landing rules gave a plate
            first = r_['error']; saved = dict(LP); LP.update(LEGACY_LP)
            try: one(n, net, mA)
            finally: LP.clear(); LP.update(saved)
            r2 = rep.get(f'{n}.{net}', {})
            if 'error' not in r2: r2['landing'] = f'legacy rules (first try: {first})'
            elif nrep and 'error' in nrep: r2['narrow_try'] = nrep
    return done


def face_inward(n, m, tr, MJ, C, db, um, bb):
    """Island switches whose VISL output faces the nearest core edge (the VDD side inward, so the island rail is boxed in
    against the core ring: pt_rf isw_lod / isw_lo / isw_debug, 2026-11-25) are mirrored about their own centre, perpendicular
    to that edge: VDD then faces the ring (G4) and VISL the island. Returns the (possibly mirrored) transformation."""
    if not m.startswith('isw') or 'VISL' not in MJ.get(m, {}).get('pins', {}): return tr
    info = MJ[m]; o = info.get('origin', [0, 0])
    vs = [tr*db.Box(um(r[0]+o[0]), um(r[1]+o[1]), um(r[2]+o[0]), um(r[3]+o[1])) for ln, r in info['pins']['VISL']]
    vx = sum(b.center().x for b in vs)/len(vs); vy = sum(b.center().y for b in vs)/len(vs)
    cx, cy = bb.center().x, bb.center().y; core = [um(v) for v in C.CORE]
    de = {'W': bb.left-core[0], 'E': core[2]-bb.right, 'S': bb.bottom-core[1], 'N': core[3]-bb.top}; e = min(de, key=de.get)
    if de[e] > um(150): return tr
    off = {'W': cx-vx, 'E': vx-cx, 'S': cy-vy, 'N': vy-cy}[e]
    if off < um(10): return tr
    if e in 'WE': return db.Trans(db.Trans.M90, db.Vector(bb.left+bb.right, 0))*tr
    return db.Trans(db.Trans.M0, db.Vector(0, bb.bottom+bb.top))*tr


def reserve(g):
    """Before the grid is cut (kl_place, ahead of the straps): the landing corridor of every plated supply pin (nearest block
    edge, pin length wide, 20 um out) + 2.5 um joins `avoid` on Metal4 and Metal5, so neither grid net's strap runs across it
    (pt_rf lo_mmd VSS: the VDD Metal5 row lay along the pin and no plate could reach it, 2026-11-28). Only the first pin of the
    net per block is reserved (the one _plates lands on: landing() also takes the first). place.json 'plate_reserve'."""
    db = g['db']; um = g['um']; man = g['man']; MJ = g['MJ']; C = g['C']; avoid = g['avoid']; nets = g['nets']
    res = db.Region(); out = []
    for (n, net), mA in heavy(g['CHIP'], g['PADS']).items():
        if mA < PLATE_MIN_MA or n not in man['blocks'] or man['blocks'][n]['master'] not in C.NO_OVER: continue      # RF blocks only: elsewhere the grid stays (small cells lost their source)
        b_ = man['blocks'][n]; t = db.Trans.from_s(b_['trans']); bb = db.Box(*[um(v) for v in b_['bbox']])
        info = MJ.get(b_['master'], {}); o = info.get('origin', [0, 0])
        ps = [PIN_SEL[(n, net)]] if (n, net) in PIN_SEL else [p for (i, p) in nets.get(net, []) if i == n and p.upper().startswith(net)]
        for p in ps[:1]:
            for ln, r in info.get('pins', {}).get(p, []):
                b = t*db.Box(um(r[0]+o[0]), um(r[1]+o[1]), um(r[2]+o[0]), um(r[3]+o[1]))
                d = {'W': b.left-bb.left, 'E': bb.right-b.right, 'S': b.bottom-bb.bottom, 'N': bb.top-b.top}; e = min(d, key=d.get)
                if d[e] > um(30): continue          # pin not at an edge: nothing to reserve outside the block
                ext = um(20)
                cor = {'W': db.Box(bb.left-ext, b.bottom, b.right, b.top), 'E': db.Box(b.left, b.bottom, bb.right+ext, b.top),
                       'S': db.Box(b.left, bb.bottom-ext, b.right, b.top), 'N': db.Box(b.left, b.bottom, b.right, bb.top+ext)}[e]
                cor = db.Region(cor) - (db.Region(bb) - db.Region(b.enlarged(um(1), um(1))))      # outside the block, plus the pin itself
                res += cor; out.append(dict(pin=f'{n}.{p}', net=net, edge=e))
    res = res.merged().sized(um(2.5))
    for ln in ('Metal4', 'Metal5'): avoid[ln] = (avoid[ln] + res).merged()
    man['plate_reserve'] = dict(pins=out, mm2=round(res.area()/1e12, 4))
    _RES[0] = res
