"""Compact macros for the FD baseband filter (fork S).

Each integrator (OTA + both capacitor banks + every resistor on its summing nodes), the fine-DCOC DAC
and the control/switch group are laid out as compact flat cells with the MIM capacitors over the
active area (engine: a frozen copy of fork F/J's lna_layout.py compact router: M1-M3 routing, M4/M5
MIM only).  The cells are then HANDMADE macros for rfrx_flow.build_block, so every integrator's
virtual ground stays inside its own cell (fork B: flat auto-placement moved them by +-50 %).
"""
import sys, math, json, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rfrx_flow as F
import antenna_diodes as ad
from rfrx_flow import Device, Painter, _snap, prim_key, POWER

GAP = 1.0
TP = 0.7            # M2 track pitch
TW = 0.3            # M2 track width
VX = 0.95           # min centre distance between two foreign M3 verticals
PWR_W = 2.4
CAP_SEP = 0.90      # cap footprint to cap footprint (fp already adds +-0.3 um around M4 -> 1.50 um M4 gap vs 0.6 um rule)
PIN_DY = 0.55       # cap pin y above channel top
ORDER = 'net'
WIDE = {}           # CLAIM-B5 / RFR-17: per-subcell wide supply & OTA current tracks (set in compact_macro)
CAPS_OFF_ACTIVE = True   # CLAIM-B5 Option 1: place MIM caps in dedicated top cap band (0% COMP/RES under FuseTop)
VP = 0.66           # via-array pitch (V2.2b clean)


def heavy(d):
    """MOS carrying OTA/PGA-switch current: different S/D nets, >= 20 um total width, touching a non-supply WIDE net."""
    return (d.kind == 'mos' and d.nodes[0] != d.nodes[2] and d.w * d.nf >= 20.
            and bool({d.nodes[0], d.nodes[2]} & (set(WIDE) - set(POWER))))


def heavy_geom(work, d, g, max_taps=6):
    """Per-strip M1/V1/M2/V2/M3 escapes for a heavy multi-finger MOS (strided to keep cells compact)."""
    r = F._rects(work / (prim_key(d) + '.mag'))
    diff = next(k for k in ('ndiffc', 'pdiffc', 'mvndiffc', 'mvpdiffc') if k in r)
    strips = sorted(r[diff], key=lambda a: a[0])
    ylo, yhi = min(a[1] for a in strips), max(a[3] for a in strips)
    if yhi - ylo < 2.0:
        return g
    yd, ys = yhi - .24, ylo + .24
    xs = [(a[0] + a[2]) / 2 for a in strips]
    gx, bx = g['esc'][1], g['esc'][3]
    extra, taps = list(g['extra']), []
    stride = 1 if (not max_taps or len(xs) <= max_taps) else max(1, len(xs) // max_taps)
    for i, x in enumerate(xs):
        if (i // 2) % stride != 0 and i < len(xs) - 2:
            continue
        if abs(x - gx) < 1.0 or abs(x - bx) < 1.0:
            continue
        y = ys if i % 2 == 0 else yd
        y2 = y + .66 if i % 2 == 0 else y - .66
        lo, hi = min(y, y2), max(y, y2)
        extra += [('rect', 'metal1', x - .19, lo - .19, x + .19, hi + .19),
                  ('rect', 'via1', x - .13, y2 - .13, x + .13, y2 + .13),
                  ('rect', 'metal2', x - .2, lo - .2, x + .2, hi + .2),
                  ('rect', 'via2', x - .14, y - .14, x + .14, y + .14), ('rect', 'via2', x - .14, y2 - .14, x + .14, y2 + .14),
                  ('rect', 'metal3', x - .2, lo - .2, x + .2, hi + .2)]
        taps.append((x, hi, 2 if i % 2 == 0 else 0))
    return dict(g, extra=extra, taps=taps)


def wwidth(n):
    k = WIDE.get(n, 1)
    return TW if k == 1 else k * TP - .4


def via_array(p, x, y, wx, wy, low, high):
    """Via cuts on a VP grid inside a wx x wy overlap centred on (x, y) (at least one)."""
    nx, ny = max(1, int((wx - .4) / VP) + 1), max(1, int((wy - .4) / VP) + 1)
    for i in range(nx):
        for j in range(ny):
            p.via(_snap(x + (i - (nx - 1) / 2) * VP), _snap(y + (j - (ny - 1) / 2) * VP), low, high)


def flatten(subs, top):
    out = []

    def rec(name, nmap, pre):
        for d in subs[name].devices:
            nodes = tuple(nmap.get(n, pre + n) for n in d.nodes)
            if d.kind == 'macro':
                sub = subs[d.model]
                m = {p: nodes[i] for i, p in enumerate(sub.ports)}
                for pw in POWER:
                    m.setdefault(pw, pw)
                rec(d.model, m, pre + d.name + '_')
            else:
                nd = Device(pre + d.name, d.model, nodes, d.w, d.l, d.nf)
                prev = out[-1] if out else None
                if (prev is not None and nd.kind == 'mos' and prev.model == nd.model and prev.w == nd.w
                        and prev.l == nd.l and prev.nodes == nd.nodes):
                    prev.nf += nd.nf
                else:
                    out.append(nd)
    ports = subs[top].ports
    rec(top, {p: p for p in ports} | {p: p for p in POWER}, '')
    return out, ports


def cap_geom(g):
    """cap pins: top (x_top, y_tab) via M5 tab (flow), bottom: own M4 tab down to y_tab."""
    m4, mim = g['m4'], g['mim']
    x_top, y_tab = g['pins'][0]
    x_b = m4[2] - .5
    assert x_b - .3 > mim[2] + .05 and x_b - x_top > 2.0
    # fork B: a 1.6 um x 0.15 um M4 skirt under the plate's right edge.  The PCell's bottom-plate via4 column starts
    # 0.45 um above the plate edge; after Magic's squares-grid quantisation one placement (bbfilter_i, pt_bbf_tta
    # bw3 cap) came out 0.005 um short of the 0.4 um MIMTM.2 surround (KLayout clean).  The skirt removes the margin.
    extra = list(g['extra']) + [('rect', 'metal4', x_b - .3, y_tab - .2, x_b + .3, m4[1] + .05),
                                ('rect', 'metal4', m4[2] - 1.6, m4[1] - .15, m4[2], m4[1] + .05)]
    return dict(pins=[(x_top, y_tab), (x_b, y_tab)], extra=extra,
                fp=(m4[0] - .3, y_tab - .5, m4[2] + .3, m4[3]), y_tab=y_tab)


def lefted(ivs, gap=1.2, wide=()):
    tracks, tidx = [], {}
    for lo_, hi_, n in sorted(ivs):
        k = WIDE[n] if n in wide else 1; ti = 0
        while not all(j >= len(tracks) or tracks[j] + gap < lo_ for j in range(ti, ti + k)):
            ti += 1
        for j in range(ti, ti + k):
            if j >= len(tracks): tracks.append(hi_)
            else: tracks[j] = hi_
        tidx[n] = ti
    return tidx, len(tracks)


class Lay:
    def __init__(self, devs, geoms, ports, rw):
        self.devs, self.geoms, self.ports, self.rw = devs, geoms, ports, rw
        hclass = lambda it: round(math.log((it[1]['fp'][3] - it[1]['fp'][1]) + 1.) / math.log(1.6))
        act = [(d, geoms.get((prim_key(d), d.name), geoms[prim_key(d)])) for d in devs if d.kind != 'cap']
        self.caps = [(d, cap_geom(geoms[prim_key(d)])) for d in devs if d.kind == 'cap']
        if ORDER == 'height':
            act_o = [t[1] for t in sorted(enumerate(act), key=lambda t: (hclass(t[1]), t[0]))]
        elif ORDER == 'net':
            act_o = list(act)
        else:
            act_o = ORDER(act)
        rows, cur, cw = [], [], 0.
        for d, g in act_o:
            w = g['fp'][2] - g['fp'][0] + GAP
            if cur and cw + w > rw:
                rows.append(cur); cur, cw = [], 0.
            cur.append((d, g)); cw += w
        rows.append(cur)
        self.rows = []
        for items in rows:
            cx, pos, esc = 0., [], []
            for d, g in items:
                ox = cx - g['fp'][0]
                pos.append(ox)
                for ex, n in zip(g['esc'], d.nodes):
                    esc.append((ox + ex, n))
                for tx_, _, ti in g.get('taps', ()):
                    esc.append((ox + tx_, d.nodes[ti]))
                cx += g['fp'][2] - g['fp'][0] + GAP
            wide = {n for d, _ in items if d.kind == 'mos' and d.nodes[0] != d.nodes[2] and d.w * d.nf >= 30.
                    and {d.nodes[0], d.nodes[2]} & (set(WIDE) - set(POWER)) for n in (d.nodes[0], d.nodes[2]) if n in WIDE}
            self.rows.append(dict(items=items, pos=pos, esc=esc, used=cx, wide=wide,
                                  row_h=max(g['fp'][3] - g['fp'][1] for _, g in items)))
        self.width = max(r['used'] for r in self.rows)
        self.cap_pins = {}      # channel -> [(x, net)]
        self.cap_place = []     # (d, g, channel, ox)

    # ---------------------------------------------------------------- vertical geometry
    def channel_terms(self, ri):
        t = list(self.rows[ri]['esc']) + list(self.cap_pins.get(ri, []))
        return t

    def solve(self, trunk=None):
        trunk = trunk or {}
        y = 3.5
        for ri, r in enumerate(self.rows):
            ext = {}
            for x, n in self.channel_terms(ri):
                lo, hi = ext.get(n, (math.inf, -math.inf))
                ext[n] = (min(lo, x), max(hi, x))
            for n, (tx, tw_, lo, hi) in trunk.items():
                if lo <= ri <= hi and n in ext:
                    pad = tw_ / 2 if n in WIDE else 0.
                    ext[n] = (min(ext[n][0], tx - pad), max(ext[n][1], tx + pad))
            tidx, ntr = lefted([(a, b, n) for n, (a, b) in ext.items()], wide=r['wide'])
            r['band0'] = y
            r['track'] = {n: y + .6 + (tidx[n] + ((WIDE[n] if n in r['wide'] else 1) - 1) / 2) * TP for n in tidx}
            r['tw'] = {n: (wwidth(n) if n in r['wide'] else TW) for n in tidx}
            r['ext'] = ext
            r['band_top'] = y + .6 + ntr * TP + .2
            r['pin_y'] = r['band_top'] + PIN_DY
            r['y_dev'] = r['band_top'] + 1.6
            y = r['y_dev'] + r['row_h'] + .6
        self.height = y + 1.

    # ---------------------------------------------------------------- caps
    def place_caps(self):
        if CAPS_OFF_ACTIVE:
            return self.place_caps_band()
        self.solve()
        placed = []   # rects
        vert = {}     # channel -> list of x used by cap drops
        for d, g in sorted(self.caps, key=lambda it: -(it[1]['fp'][3] - it[1]['fp'][1]) * (it[1]['fp'][2] - it[1]['fp'][0])):
            fp = g['fp']
            done = None
            for ri in range(len(self.rows)):
                r = self.rows[ri]
                oy = r['pin_y'] - g['y_tab']
                if oy + fp[3] > self.height - 1. and ri < len(self.rows) - 1:
                    continue      # (last row: caps may stack above the top row; the cell grows)
                escx = [x for x, _ in r['esc']] + vert.get(ri, [])
                x = -fp[0] + .5
                while x + fp[2] <= self.width:
                    rect = (x + fp[0], oy + fp[1], x + fp[2], oy + fp[3])
                    if any(not (rect[2] + CAP_SEP <= q[0] or q[2] + CAP_SEP <= rect[0] or
                                rect[3] + CAP_SEP <= q[1] or q[3] + CAP_SEP <= rect[1]) for q in placed):
                        x += .5; continue
                    px = [x + p[0] for p in g['pins']]
                    if any(abs(a - b) < VX for a in px for b in escx):
                        x += .25; continue
                    done = (ri, x, rect, px); break
                if done:
                    break
            if done is None:
                raise RuntimeError(f'cap {d.name} does not fit')
            ri, x, rect, px = done
            placed.append(rect)
            vert.setdefault(ri, []).extend(px)
            self.cap_pins.setdefault(ri, []).extend(zip(px, d.nodes))
            self.cap_place.append((d, g, ri, x))

    def place_caps_band(self):
        """CLAIM-B5 Option 1: pack all MIM caps in dedicated virtual rows strictly above the active rows
        so zero COMP, Poly2, or RES_MK devices lie under FuseTop (75/0)."""
        self.solve()
        if not self.caps:
            return
        max_w = max(self.width, self.rw)
        ordered = sorted(self.caps, key=lambda it: (
            -(it[1]['fp'][3] - it[1]['fp'][1]),
            -(it[1]['fp'][2] - it[1]['fp'][0]),
        ))
        crows, cur, cx = [], [], 0.5
        for d, g in ordered:
            fp = g['fp']
            cw = fp[2] - fp[0]
            if cur and cx + cw > max_w - 0.5:
                crows.append(cur); cur, cx = [], 0.5
            x = cx - fp[0]
            cur.append((d, g, x))
            cx += cw + CAP_SEP
        if cur:
            crows.append(cur)
        for crow in crows:
            ri = len(self.rows)
            used = max(x + g['fp'][2] for _, g, x in crow) + 0.5
            cap_h = max(g['fp'][3] - g['y_tab'] for _, g, _ in crow)
            wide = {n for d, _, _ in crow for n in d.nodes if n in WIDE}
            self.rows.append(dict(items=[], pos=[], esc=[], used=used, wide=wide, row_h=cap_h + CAP_SEP))
            for d, g, x in crow:
                px = [x + p[0] for p in g['pins']]
                self.cap_pins.setdefault(ri, []).extend(zip(px, d.nodes))
                self.cap_place.append((d, g, ri, x))
        self.width = max(self.width, max(r['used'] for r in self.rows))
        self.solve()

    # ---------------------------------------------------------------- trunks
    def trunks(self):
        chans = {}
        for ri in range(len(self.rows)):
            for _, n in self.channel_terms(ri):
                chans.setdefault(n, set()).add(ri)
        nets = [n for n in chans if n in self.ports or len(chans[n]) > 1]
        span = {n: (-1 if n in self.ports else min(chans[n]), max(chans[n])) for n in nets}
        blocks = {ri: [x for x, _ in self.channel_terms(ri)] for ri in range(len(self.rows))}
        trunk = {}
        for n in sorted(nets, key=lambda n: (n not in POWER, -(span[n][1] - span[n][0]))):
            lo, hi = span[n]
            w = wwidth(n) if n in WIDE else (PWR_W if n in POWER else .4)
            own = sorted({round(x, 2) for ri in chans[n] for x, m in self.channel_terms(ri) if m == n})
            med = own[len(own) // 2]
            cands = sorted(own, key=lambda x: abs(x - med)) + \
                sorted((med + k * .25 for k in range(-1200, 1201)), key=lambda x: abs(x - med))
            for x in cands:
                if x < 1.0:
                    continue
                ok = True
                for ri in range(max(lo, 0), hi + 1):
                    for bx, bn in self.channel_terms(ri):
                        if bn != n and abs(bx - x) < VX + (w - .4) / 2:
                            ok = False; break
                    if not ok:
                        break
                    # own escapes at the same x in a row the trunk passes through (not its end channel)
                if ok:
                    for m, (tx, tw, a, b) in trunk.items():
                        if not (b < lo or hi < a) and abs(tx - x) < (w + tw) / 2 + .5:
                            ok = False; break
                if ok:
                    trunk[n] = (x, w, lo, hi); break
            else:
                raise RuntimeError('no trunk for ' + n)
        self.trunk = trunk
        self.solve(trunk)
        xs = [t[0] for t in trunk.values()]
        self.x0 = 1.0 - min(0., min(xs) - 1.)
        self.W = max(self.width, max(xs) + 1.) + self.x0 + 1.

    def verify_caps(self):
        rects = []
        for d, g, ri, x in self.cap_place:
            oy = self.rows[ri]['pin_y'] - g['y_tab']
            fp = g['fp']
            rects.append((x + fp[0], oy + fp[1], x + fp[2], oy + fp[3]))
        for i, a in enumerate(rects):
            for b in rects[i + 1:]:
                if not (a[2] + 0.85 <= b[0] or b[2] + 0.85 <= a[0] or a[3] + 0.85 <= b[1] or b[3] + 0.85 <= a[1]):
                    raise RuntimeError('cap overlap after solve')
        top = max((r[3] for r in rects), default=0.)
        self.height = max(self.height, top + 1.)

    # ---------------------------------------------------------------- paint
    def paint(self, name):
        p = Painter()
        keepouts, taps, terminals, placed = [], [], [], []
        xo = self.x0
        vias_m3 = []
        for ri, r in enumerate(self.rows):
            reach = {}
            for (d, g), ox0 in zip(r['items'], r['pos']):
                ox = _snap(xo + ox0)
                oy = _snap(r['y_dev'] - g['fp'][1])
                k = prim_key(d)
                p.cmds += [f'getcell {k} child 0 0 parent {ox:.3f} {oy:.3f}', f'identify {d.name}']
                placed.append(d.name)
                fp = g['fp']
                keepouts.append((ox + fp[0], oy + fp[1], ox + fp[2], oy + fp[3]))
                if not d.model.startswith('pfet'):
                    taps.append(keepouts[-1])
                for e in g['extra']:
                    _, layer, x1, y1, x2, y2 = e
                    p.rect(layer, ox + x1, oy + y1, ox + x2, oy + y2)
                for t, ((px, py), ex, net, lev) in enumerate(zip(g['pins'], g['esc'], d.nodes, g['level'])):
                    X, Y, E = ox + px, oy + py, ox + ex
                    ty = r['track'][net]
                    p.net = net
                    if g['kind'] == 'mos':
                        terminals.append((X, Y, net, 'g' if t == 1 else 'sd' if t in (0, 2) else 'x',
                                          d.w * d.l * d.nf if t == 1 else 0.))
                    if lev == 2:
                        p.via(E, Y, 2, 3)
                    elif abs(E - X) < 1e-6:
                        p.via(X, Y, 1, 3)
                    else:
                        p.via(X, Y, 1, 2); p.wire('metal2', X, Y, E, Y); p.via(E, Y, 2, 3)
                    p.wire('metal3', E, Y, E, ty)
                    p.via(E, ty, 2, 3)
                    lo_, hi_ = reach.get(net, (math.inf, -math.inf))
                    reach[net] = (min(lo_, E), max(hi_, E))
                for tx_, ty_, ti in g.get('taps', ()):
                    net = d.nodes[ti]; X, Y = ox + tx_, oy + ty_; ty = r['track'][net]
                    p.net = net
                    p.wire('metal3', X, Y, X, ty)
                    via_array(p, X, ty, .4, r['tw'][net], 2, 3)
                    lo_, hi_ = reach.get(net, (math.inf, -math.inf))
                    reach[net] = (min(lo_, X), max(hi_, X))
            r['reach'] = reach
        for d, g, ri, x in self.cap_place:
            r = self.rows[ri]
            ox = _snap(xo + x)
            oy = _snap(r['pin_y'] - g['y_tab'])
            k = prim_key(d)
            p.cmds += [f'getcell {k} child 0 0 parent {ox:.3f} {oy:.3f}', f'identify {d.name}']
            placed.append(d.name)
            for e in g['extra']:
                _, layer, x1, y1, x2, y2 = e
                p.net = None
                p.rect(layer, ox + x1, oy + y1, ox + x2, oy + y2)
            for t, ((px, py), net) in enumerate(zip(g['pins'], d.nodes)):
                X, Y = ox + px, oy + py
                p.net = net
                p.via(X, Y, 3, 5 if t == 0 else 4)
                ty = r['track'][net]
                p.wire('metal3', X, Y, X, ty)
                if net in r['wide']:
                    via_array(p, X, ty, .4, r['tw'][net], 2, 3)
                else:
                    p.via(X, ty, 2, 3)
                lo_, hi_ = r['reach'].get(net, (math.inf, -math.inf))
                r['reach'][net] = (min(lo_, X), max(hi_, X))
        for ri, r in enumerate(self.rows):
            for net, (xa, xe) in r['reach'].items():
                ty = r['track'][net]
                p.net = net
                if net in self.trunk and self.trunk[net][2] <= ri <= self.trunk[net][3]:
                    tx = xo + self.trunk[net][0]
                    xa, xe = min(xa, tx), max(xe, tx)
                    if net in WIDE:
                        via_array(p, tx, ty, self.trunk[net][1], r['tw'][net], 2, 3)
                        xa, xe = min(xa, tx - self.trunk[net][1] / 2 + .2), max(xe, tx + self.trunk[net][1] / 2 - .2)
                    else:
                        p.via(tx, ty, 2, 3)
                if xe > xa or net in WIDE:
                    hw = max(r['tw'][net], .4) / 2 if net in WIDE else TW / 2
                    p.rect('metal2', xa - .2, ty - hw, xe + .2, ty + hw)
        port_y = 1.0
        for n, (tx, tw, lo, hi) in self.trunk.items():
            ylo = port_y if lo < 0 else self.rows[lo]['track'][n]
            yhi = self.rows[hi]['track'][n]
            p.net = n
            if n in WIDE:
                ea = self.rows[lo]['tw'][n] / 2 if lo >= 0 else .2
                eb = self.rows[hi]['tw'][n] / 2
                p.rect('metal3', xo + tx - tw / 2, ylo - max(ea, .2), xo + tx + tw / 2, max(yhi, ylo + 1.) + max(eb, .2))
            else:
                p.wire('metal3', xo + tx, ylo, xo + tx, max(yhi, ylo + 1.), width=tw)
        p.net = None
        req = ad.requests_from_shapes(p.shapes, terminals)
        dcmds, diodes = ad.plan(req, [s[:5] for s in p.shapes], keepouts, taps=taps)
        p.cmds += dcmds
        for i, n in enumerate(self.ports, 1):
            xx = xo + self.trunk[n][0]
            p.cmds += [f'box values {xx - .2:.3f} {port_y - .2:.3f} {xx + .2:.3f} {port_y + .2:.3f}',
                       f'label {n} FreeSans 0.25 0 0 0 c metal3', f'port make {i}']
        # internal net names (readable extraction / probing): one M2 label per net on its first track
        done = set(self.ports) | set(POWER)
        for ri, r in enumerate(self.rows):
            for net, (xa, xe) in r['reach'].items():
                if net in done:
                    continue
                done.add(net)
                ty = r['track'][net]
                xx = (xa + xe) / 2 if xe > xa else xa
                if net in self.trunk and self.trunk[net][2] <= ri <= self.trunk[net][3]:
                    xx = xo + self.trunk[net][0]
                p.cmds += [f'box values {xx - .1:.3f} {ty - .1:.3f} {xx + .1:.3f} {ty + .1:.3f}',
                           f'label {net} FreeSans 0.2 0 0 0 c metal2']
        p.cmds += same_net_fixups(p.shapes)
        flat = [f'select cell {nm}\nflatten -doinplace' for nm in placed]
        script = ['crashbackups stop', 'drc off', f'load {name}', 'units microns', 'snap internal'] + p.cmds + \
            flat + ['select top cell', 'save', 'quit -noprompt']
        self.terminals = terminals
        return script, diodes


SPACE = {'metal1': .23, 'metal2': .28, 'metal3': .28, 'metal4': .28, 'metal5': .28}
VSPACE = {'via1': .26, 'via2': .26, 'via3': .26, 'via4': .26}


def same_net_fixups(shapes):
    """Fork J: Magic DRC is not net-aware.  Two same-net shapes on one layer closer than the
    spacing rule (but not touching) are flagged; bridge such metal gaps, and erase the second of two
    same-net vias closer than the via spacing (their metal pads overlap, so connectivity stays)."""
    cmds = []
    by = {}
    for s in shapes:
        if s[5] is not None:
            by.setdefault((s[0], s[5]), []).append(s)
    dropped = set()
    for (layer, net), ss in by.items():
        ss = sorted(set(ss), key=lambda s: (s[1], s[2]))
        if layer in VSPACE:
            layer_dropped = []
            for i, a in enumerate(ss):
                if a in dropped:
                    continue
                for b in ss[i + 1:]:
                    if b[1] - a[3] > VSPACE[layer]:
                        break
                    if b in dropped or b[1:5] == a[1:5]:
                        continue
                    gx = max(b[1] - a[3], a[1] - b[3]); gy = max(b[2] - a[4], a[2] - b[4])
                    if max(gx, gy) < VSPACE[layer]:
                        dropped.add(b)
                        layer_dropped.append(b)
                        cmds += [f'box values {b[1]:.3f} {b[2]:.3f} {b[3]:.3f} {b[4]:.3f}', f'erase {layer}']
                        lo_m = int(layer[3:]); cx, cy = (b[1] + b[3]) / 2, (b[2] + b[4]) / 2
                        ux1, uy1 = min(cx, (a[1] + a[3]) / 2) - .2, min(cy, (a[2] + a[4]) / 2) - .2
                        ux2, uy2 = max(cx, (a[1] + a[3]) / 2) + .2, max(cy, (a[2] + a[4]) / 2) + .2
                        cmds += [f'box values {ux1:.3f} {uy1:.3f} {ux2:.3f} {uy2:.3f}',
                                 f'paint metal{lo_m}', f'paint metal{lo_m + 1}']
            if layer_dropped:
                for k in ss:
                    if k in dropped:
                        continue
                    if any(k[1] < d[3] and d[1] < k[3] and k[2] < d[4] and d[2] < k[4] for d in layer_dropped):
                        cmds += [f'box values {k[1]:.3f} {k[2]:.3f} {k[3]:.3f} {k[4]:.3f}', f'paint {layer}']
            continue
        if layer not in SPACE:
            continue
        sp = SPACE[layer]
        for i, a in enumerate(ss):
            for b in ss[i + 1:]:
                if b[1] - a[3] > sp:
                    break
                gx = max(b[1] - a[3], a[1] - b[3]); gy = max(b[2] - a[4], a[2] - b[4])
                if gx > 1e-6 and gx < sp and gy < 0:          # side-by-side, overlapping in y
                    x1, x2 = min(a[3], b[3]), max(a[1], b[1])
                    if x1 > x2: x1, x2 = x2, x1
                    y1, y2 = max(a[2], b[2]), min(a[4], b[4])
                    cmds += [f'box values {x1:.3f} {y1:.3f} {x2:.3f} {y2:.3f}', f'paint {layer}']
                elif gy > 1e-6 and gy < sp and gx < 0:        # stacked, overlapping in x
                    y1, y2 = min(a[4], b[4]), max(a[2], b[2])
                    if y1 > y2: y1, y2 = y2, y1
                    x1, x2 = max(a[1], b[1]), min(a[3], b[3])
                    cmds += [f'box values {x1:.3f} {y1:.3f} {x2:.3f} {y2:.3f}', f'paint {layer}']
    return cmds




def build(devs, geoms, ports, rw):
    L = Lay(devs, geoms, ports, rw)
    L.place_caps()
    L.trunks()
    L.verify_caps()
    return L


COMPACT = ('pt_bbf_s1', 'pt_bbf_tta', 'pt_bbf_ttq', 'pt_bbf_ttb', 'pt_bbf_dcdac', 'pt_bbf_ctl')
# CLAIM-B5: tuned widths so the 6 top-level macros pack into 3 balanced rows fitting rf_place.json (~660x720 um)
ROW_WIDTH = {
    'pt_bbf_s1': 360.0,
    'pt_bbf_ctl': 175.0,
    'pt_bbf_tta': 275.0,
    'pt_bbf_ttq': 275.0,
    'pt_bbf_ttb': 265.0,
}
ASPECT = 2.0


def _bbf_wide_nets(sub_name, devs):
    """CLAIM-B5 / RFR-17: physics-sized M2/M3 widths (~1 mA/OTA + low-R PGA input/coarse-gain switches)."""
    if sub_name == 'pt_bbf_dcdac':
        return {'VDD': 3, 'VSS': 3}
    if sub_name == 'pt_bbf_ctl':
        return {'VDD': 3, 'VSS': 3, 'rx_in_p': 3, 'rx_in_n': 3, 'inj_p': 3, 'inj_n': 3}
    w = {'VDD': 4, 'VSS': 4}
    all_nets = {n for d in devs for n in d.nodes}
    if sub_name == 'pt_bbf_s1':
        sig = {'in_p': 3, 'in_n': 3, 'outp': 2, 'outn': 2, 'mp': 2, 'mn': 2, 'g5p': 2, 'g5n': 2}
    elif sub_name in ('pt_bbf_tta', 'pt_bbf_ttq'):
        sig = {'v1_p': 2, 'v1_n': 2, 'gxp': 2, 'gxn': 2, 'mp': 2, 'mn': 2}
    elif sub_name == 'pt_bbf_ttb':
        sig = {'v2_p': 2, 'v2_n': 2}
    else:
        sig = {}
    for n in all_nets:
        if n in POWER:
            continue
        if n in ('ts', 'os', 'tail') or n.endswith(('_ts', '_os', '_tail')):
            w[n] = 2
        elif n in sig:
            w[n] = sig[n]
    return w


def compact_macro(sub, work, geoms):
    """HANDMADE entry: compact flat layout of `sub` (all its sub-hierarchy flattened)."""
    global WIDE
    src = sorted(work.glob('*.spice'))
    subs = None
    for f in src:
        try:
            s = F.parse_spice(f)
        except Exception:
            continue
        if sub.name in s:
            subs = s; break
    devs, ports = flatten(subs, sub.name)
    WIDE = _bbf_wide_nets(sub.name, devs)
    geoms = dict(geoms)
    geoms.update(F.build_primitives(work, devs))
    for d in devs:
        if heavy(d) and d.nf > 1:
            geoms[(prim_key(d), d.name)] = heavy_geom(work, d, geoms[prim_key(d)])
    if sub.name in ROW_WIDTH:
        rws = [ROW_WIDTH[sub.name]]
    else:
        widest = max(geoms[prim_key(d)]['fp'][2] - geoms[prim_key(d)]['fp'][0] for d in devs) + GAP
        rws = [widest * 1.04 ** k for k in range(60)]
    best = loose = None
    for rw in rws:
        try:
            L = build(devs, geoms, ports, rw)
        except RuntimeError:
            continue
        a = L.W * L.height
        if loose is None or a < loose[0]:
            loose = (a, rw, L)
        if len(rws) > 1 and max(L.W / L.height, L.height / L.W) > ASPECT:
            continue
        if best is None or a < best[0]:
            best = (a, rw, L)
    best = best or loose
    if best is None:
        raise RuntimeError(f'{sub.name}: no compact placement')
    a, rw, L = best
    script, diodes = L.paint(sub.name)
    (work / f'{sub.name}.tcl').write_text('\n'.join(script) + '\n')
    if (work / f'{sub.name}.mag').exists():
        (work / f'{sub.name}.mag').unlink()
    F.magic(work, f'{sub.name}.tcl')
    port_y = 1.0
    pins = [(L.x0 + L.trunk[n][0], port_y) for n in sub.ports]
    terminals = L.terminals
    dnets = {q['net'] for q in diodes if q.get('placed')}
    port_info = [(n in dnets or any(k_ == 'sd' and n_ == n for _, _, n_, k_, _ in terminals),
                  sum(a_ for _, _, n_, k_, a_ in terminals if n_ == n and k_ == 'g')) for n in sub.ports]
    width, height = L.W, L.height
    return dict(pins=pins, esc=[pp[0] for pp in pins], level=[3] * len(pins), bbox=(0., 0., width, height),
                fp=(-.5, 0., width + .5, height), extra=[], kind='macro', port_info=port_info, antenna_diodes=diodes,
                size_um=[round(width, 2), round(height, 2)], placed=[d.name for d in devs], nets=len(sub.nets),
                rows=len(L.rows), bank_um=0., ncols=0, long_nets=[], row_report=[],
                compact=dict(rw=round(rw, 1), ncaps=len(L.cap_place), ntrunks=len(L.trunk)))


def register(handmade=None):
    target = F.HANDMADE if handmade is None else handmade
    for n in COMPACT:
        target[n] = compact_macro
