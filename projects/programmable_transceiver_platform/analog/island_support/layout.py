"""Magic layout generator for the island switch and ATB switch cells.

All geometry is computed here (microns) and emitted as a Magic Tcl script.
Device drawing, contact/via sizes and the M3-column / M4-track routing style
follow the DRC-clean precedent in ip/blocks/analog/wireline_serdes/clock_pulse/
layout.tcl. Routing conflicts (same-layer, different-net) are checked in
Python before emission; Magic DRC and Netgen LVS remain the authority.
"""
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import design  # noqa: E402

COL_PITCH = 1.0       # minimum centre spacing of different-net M3 columns
TRACK_PITCH = 1.3
# ATB cells (ASM-14): every M4 track 0.8 um wide (power 1.2 um) at >= 2 um pitch, port tracks run to both side edges
# of the cell with the pin at the left edge, VSS the bottom track and VDD the top track; NODE gets an M4 edge stub.
EDGE_PINS = False
EDGE_TRACK_PITCH = 2.0
# ASM-16: antenna diode on the gate-only input SEL of every ATB cell, sized by antenna_diodes.need_area for >= 3 mm of
# Metal4 (perimeter 6000 um) on the smallest SEL gate (0.82 um2): 11.6 um2 -> 3.5 x 3.5 um n+/psub, own p+ tap, placed
# in a strip left of the cell; the SEL track runs over it to the new left edge.
SEL_DIODE_SIDE = 3.5


def parse_devices(netlist):
    devs = []
    for line in netlist.splitlines():
        if not line.startswith('X'):
            continue
        tok = line.split()
        if len(tok) < 6 or 'fet' not in tok[5]:
            continue
        p = dict(re.findall(r'\b([wlm])=([\d.]+)', line))
        devs.append({'name': tok[0], 'd': tok[1], 'g': tok[2], 's': tok[3], 'b': tok[4], 'kind': tok[5],
                     'w': float(p['w']), 'l': float(p['l']), 'm': int(p.get('m', 1))})
    return devs


def ports_of(netlist):
    for line in netlist.splitlines():
        if line.startswith('.subckt'):
            t = line.split()
            return t[1], t[2:]
    raise ValueError


class Layout:
    def __init__(self, name):
        self.name = name
        self.rects = []
        self.labels = []
        self.cols = []        # (x, y1, y2, net)
        self.track_y = {}
        self.net_x = {}

    def r(self, layer, x1, y1, x2, y2):
        self.rects.append((layer, min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)))

    def via(self, layer, x, y):
        self.r(layer, x - .18, y - .18, x + .18, y + .18)

    def stack(self, x, y, top):
        self.r('metal1', x - .38, y - .38, x + .38, y + .38)
        self.r('metal2', x - .23, y - .23, x + .23, y + .23)
        self.via('via1', x, y)
        if top >= 3:
            self.r('metal3', x - .23, y - .23, x + .23, y + .23)
            self.via('via2', x, y)

    def m2m3(self, x, y):
        self.r('metal2', x - .23, y - .23, x + .23, y + .23)
        self.r('metal3', x - .23, y - .23, x + .23, y + .23)
        self.via('via2', x, y)

    def col_free(self, x, y1, y2, net):
        lo, hi = min(y1, y2) - .7, max(y1, y2) + .7
        for (cx, a, b, n) in self.cols:
            if n != net and abs(cx - x) < COL_PITCH - 1e-6 and not (hi < a or lo > b):
                return False
        return True

    def column(self, x, y, net, bank):
        """Vertical M3 from (x, y) to the net's M4 track in `bank`, via3 at the track."""
        ty = self.track_y[(bank, net)]
        if not self.col_free(x, y, ty, net):
            raise RuntimeError(f'M3 column conflict {self.name} {net} x={x:.2f}')
        self.cols.append((x, min(y, ty), max(y, ty), net))
        self.r('metal3', x - .23, min(y, ty) - .38, x + .23, max(y, ty) + .38)
        self.r('metal4', x - .38, ty - .38, x + .38, ty + .38)
        self.via('via3', x, ty)
        self.net_x.setdefault((bank, net), []).append(x)

    def tcl(self, outdir):
        L = ['crashbackups stop', f'load {self.name}', 'units microns', 'box values 0 0 0 0']
        for (layer, x1, y1, x2, y2) in self.rects:
            L.append(f'box values {x1:.3f} {y1:.3f} {x2:.3f} {y2:.3f}')
            L.append(f'paint {layer}')
        i = 0
        for (name, layer, (x1, y1, x2, y2), *rest) in self.labels:
            is_port = rest[0] if rest else True
            L.append(f'box values {x1:.3f} {y1:.3f} {x2:.3f} {y2:.3f}')
            L.append(f'label {name} FreeSans 0.4 0 0 0 c {layer}')
            if is_port:
                i += 1
                L.append(f'port make {i}')
        L += ['select top cell', f'save {self.name}', f'gds write {self.name}.gds',
              'quit -noprompt']
        return '\n'.join(L) + '\n'


# ---------------------------------------------------------------------------
# One MOS device (multi-finger, shared diffusion) with its three route columns.
# ---------------------------------------------------------------------------

def mos_geometry(dev):
    hv = dev['kind'].endswith('06v0')
    p = dev['l'] + (.60 if hv else .52)
    nf = dev['m']
    w = dev['w']
    yoff = max(.70, w / 2 - .8)
    return p, nf, w, yoff


def mos_footprint(dev):
    p, nf, w, yoff = mos_geometry(dev)
    span = nf * p
    left = 2.6              # gate column (x0-1.8) and its pad
    right = 1.6             # source column (+0.8) and its pad
    return left + span + right


def draw_mos(lay, dev, x0, cy):
    """x0: first contact column. Returns dict of terminal access points."""
    p, nf, w, yoff = mos_geometry(dev)
    pmos = dev['kind'].startswith('pfet')
    hv = dev['kind'].endswith('06v0')
    if hv:
        diff, cont, fet = ('mvpdiff', 'mvpdc', 'hvpfet') if pmos else ('mvndiff', 'mvndc', 'hvnfet')
    else:
        diff, cont, fet = ('pdiff', 'pdc', None) if pmos else ('ndiff', 'ndc', None)
    xs = [x0 + i * p for i in range(nf + 1)]
    gates = [x0 + p / 2 + k * p for k in range(nf)]
    lay.r(diff, xs[0] - .18, cy - w / 2, xs[-1] + .18, cy + w / 2)
    gy = cy - max(yoff + .88, w / 2 + .70)
    half = max(.20, dev['l'] / 2)
    endcap = .36 if hv else .22
    for gx in gates:
        lay.r('polysilicon', gx - dev['l'] / 2, gy, gx + dev['l'] / 2, cy + w / 2 + endcap)
        if fet:
            lay.r(fet, gx - dev['l'] / 2, cy - w / 2, gx + dev['l'] / 2, cy + w / 2)
        lay.r('polycontact', gx - .115, gy - .115, gx + .115, gy + .115)
    lay.r('polysilicon', gates[0] - half, gy - .30, gates[-1] + half, gy + .30)
    for x in xs:
        lay.r(cont, x - .115, cy - w / 2 + .065, x + .115, cy + w / 2 - .065)
        lay.r('metal1', x - .18, cy - w / 2, x + .18, cy + w / 2)
    dy, sy = cy + yoff, cy - yoff
    drains = xs[0::2]
    sources = xs[1::2]
    for x in drains:
        lay.r('metal1', x - .28, cy - .28, x + .28, dy + .28)
        lay.via('via1', x, dy)
        lay.r('metal2', x - .28, dy - .28, x + .28, dy + .28)
    for x in sources:
        lay.r('metal1', x - .28, sy - .28, x + .28, cy + .28)
        lay.via('via1', x, sy)
        lay.r('metal2', x - .28, sy - .28, x + .28, sy + .28)
    xg = x0 - 1.8
    xd = x0 - .8
    xsrc = xs[-1] + .8           # beyond the last diffusion column (even nf ends on a drain)
    # Drain/source M2 straps to their route columns.
    lay.r('metal2', xd - .38, dy - .38, drains[-1] + .38, dy + .38)
    lay.r('metal2', sources[0] - .38, sy - .38, xsrc + .38, sy + .38)
    lay.m2m3(xd, dy)
    lay.m2m3(xsrc, sy)
    lay.r('metal1', xg - .38, gy - .30, gates[-1] + .35, gy + .30)
    lay.stack(xg, gy, 3)
    return {'d': (xd, dy), 's': (xsrc, sy), 'g': (xg, gy),
            'bottom': gy - .5, 'top': max(cy + w / 2 + (endcap + .08), dy + .5), 'left': x0 - 2.4, 'right': xsrc + .6}


def place_row(lay, devs, x_start, cy, gap=1.2):
    x = x_start
    placed = []
    for dev in devs:
        x0 = x + 2.4
        info = draw_mos(lay, dev, x0, cy)
        placed.append((dev, info))
        x = info['right'] + gap
    return placed, x


def tap_strip(lay, kind, x1, x2, y, net, stack_x, bank, hv=False):
    """Substrate/well tap strip with M1, joined to its net track by one column."""
    if hv:
        diff, cont = ('mvnsubdiff', 'mvnsubdiffcont') if kind == 'n' else ('mvpsubdiff', 'mvpsubdiffcont')
    else:
        diff, cont = ('nsubdiff', 'nsubdiffcont') if kind == 'n' else ('psubdiff', 'psubdiffcont')
    lay.r(diff, x1 - .37, y - .37, x2 + .37, y + .37)
    lay.r(cont, x1 - .30, y - .25, x2 + .30, y + .25)
    lay.r('metal1', min(x1, stack_x) - .40, y - .40, max(x2, stack_x) + .40, y + .40)
    lay.stack(stack_x, y, 3)
    lay.column(stack_x, y, net, bank)


POWER_NETS = ('VDD', 'VSS', 'VISL')


def build_tracks(lay, bank, nets, y0):
    y = y0
    for net in nets:
        wide = net in POWER_NETS
        y += (.2 if EDGE_PINS else .15) if wide else 0
        lay.track_y[(bank, net)] = y
        y += (EDGE_TRACK_PITCH if EDGE_PINS else TRACK_PITCH) + ((.2 if EDGE_PINS else .15) if wide else 0)
    return y


def finish_tracks(lay, ports):
    for (bank, net), xs in lay.net_x.items():
        y = lay.track_y[(bank, net)]
        if EDGE_PINS:
            half = .6 if net in POWER_NETS else .4
            x1, x2 = (lay.edge_x if net in ports else (min(xs) - .4, max(xs) + .4))
        else:
            half = .38 if net in POWER_NETS else .23
            x1, x2 = min(xs) - .38, max(xs) + .38
        lay.r('metal4', x1, y - half, x2, y + half)
    done = set()
    for net in list(ports) + sorted({n for _, n in lay.net_x}):
        if net in done:
            continue
        for bank in ('A', 'B'):
            if (bank, net) in lay.net_x:
                x = min(lay.net_x[(bank, net)])
                y = lay.track_y[(bank, net)]
                # Ports are pins; other nets get plain labels so extraction keeps names.
                if EDGE_PINS and net in ports:
                    x = lay.edge_x[0] + .4
                if net in ports or net not in ('VDD', 'VISL'):
                    lay.labels.append((net, 'metal4', (x - .3, y - .2, x + .3, y + .2), net in ports))
                done.add(net)
                break


def route_devices(lay, placed, bank):
    for dev, info in placed:
        for term in ('d', 's', 'g'):
            x, y = info[term]
            lay.column(x, y, dev[term], bank)


def _ordered(nets_iter):
    out = []
    for n in nets_iter:
        if n not in out:
            out.append(n)
    return out


def logic_block(lay, devs, x_start, y_base, extra_nets=(), edge_net=None):
    """NMOS row + p-tap, bank A, PMOS rows (one per well net, side by side in
    disjoint x ranges) + n-taps, bank B. Nets present in both banks are joined
    by M3 columns to the right of all devices."""
    # edge_net (the tapped/sensitive node): its devices go first in each row,
    # its track is the bank row nearest the PMOS row (top of bank A, bottom of
    # bank B) and the banks are joined at the left edge, keeping its wiring short.
    def first(d):
        return 0 if edge_net in (d['d'], d['s']) else 1
    nm = sorted([d for d in devs if d['kind'].startswith('nfet')], key=first)
    pm_all = sorted([d for d in devs if d['kind'].startswith('pfet')], key=first)
    wells = _ordered(d['b'] for d in pm_all)
    nets_a = _ordered([n for d in nm for n in (d['d'], d['g'], d['s'])] + ['VSS'])
    nets_b = _ordered([n for d in pm_all for n in (d['d'], d['g'], d['s'])] + wells + list(extra_nets))
    if edge_net in nets_a:
        nets_a = [n for n in nets_a if n != edge_net] + [edge_net]
    if edge_net in nets_b:
        nets_b = [edge_net] + [n for n in nets_b if n != edge_net]
    cy_n = y_base + max(max(mos_geometry(d)[3] + .88, d['w'] / 2 + .7) for d in nm) + 1.0
    placed_n, x_end_n = place_row(lay, nm, x_start, cy_n)
    top_n = max(info['top'] for _, info in placed_n)
    y_ptap = top_n + 1.2
    bank_a0 = y_ptap + 1.6
    bank_a1 = build_tracks(lay, 'A', nets_a, bank_a0)
    tap_strip(lay, 'p', x_start + .5, x_end_n - .5, y_ptap, 'VSS', x_start - 1.0, 'A')
    lay.r('pwell', x_start - 2.5, y_base - .5, x_end_n + 1.0, y_ptap + 1.2)
    route_devices(lay, placed_n, 'A')
    if not pm_all:                     # NMOS-only cell (iso_pd*): bank A only
        return {'x_max': x_end_n + 1.0, 'nets_a': nets_a, 'nets_b': [], 'y_top': bank_a1 + .5}
    x = x_start
    y_row_base = bank_a1 + 1.5
    rows = []
    for well in wells:
        pm = [d for d in pm_all if d['b'] == well]
        cy_p = y_row_base + max(max(mos_geometry(d)[3] + .88, d['w'] / 2 + .7) for d in pm) + .6
        placed_p, x_end_p = place_row(lay, pm, x, cy_p)
        top_p = max(info['top'] for _, info in placed_p)
        rows.append((well, x, x_end_p, placed_p, top_p))
        x = x_end_p + 6.5          # NW.2b: different-potential wells >= 1.7 um apart
    y_ntap = max(r[4] for r in rows) + 1.2
    bank_b0 = y_ntap + 1.6
    bank_b1 = build_tracks(lay, 'B', nets_b, bank_b0)
    x_max = max(x_end_n, x)
    for well, x1, x2, placed_p, _ in rows:
        route_devices(lay, placed_p, 'B')
        tap_strip(lay, 'n', x1 + .5, x2 - .5, y_ntap, well, x2 + .6, 'B')
        lay.r('nwell', x1 - 1.5, y_row_base - .3, x2 + 1.6, y_ntap + 1.2)
    # Bank joins at the right edge.
    if edge_net in nets_a and edge_net in nets_b:
        xl = x_start - 2.6
        ya = lay.track_y[('A', edge_net)]
        lay.column(xl, ya, edge_net, 'B')
        lay.net_x.setdefault(('A', edge_net), []).append(xl)
        lay.r('metal4', xl - .38, ya - .38, xl + .38, ya + .38)
        lay.via('via3', xl, ya)
    xj = x_max + 1.5
    for net in nets_a:
        if net in nets_b and net != edge_net:
            ya = lay.track_y[('A', net)]
            lay.column(xj, ya, net, 'B')
            lay.net_x.setdefault(('A', net), []).append(xj)
            lay.r('metal4', xj - .38, ya - .38, xj + .38, ya + .38)
            lay.via('via3', xj, ya)
            xj += COL_PITCH
    return {'x_max': xj + 1.0, 'nets_a': nets_a, 'nets_b': nets_b, 'y_top': bank_b1 + .5}


def tap_block(lay, devs, edge='NODE'):
    """ATB leaf/group layout with the tapped node kept local: banks outside the
    rows (A below NMOS, B above PMOS), the two T1 devices first in their rows
    with equal drain-column x, joined by one short M3 strap between the rows."""
    def first(d):
        return 0 if edge in (d['d'], d['s']) else 1
    nm = sorted([d for d in devs if d['kind'].startswith('nfet')], key=first)
    pm = sorted([d for d in devs if d['kind'].startswith('pfet')], key=first)
    assert {d['b'] for d in pm} == {'VDD'}
    assert nm[0]['d'] == edge and pm[0]['d'] == edge
    assert sum(edge in (d['d'], d['g'], d['s']) for d in devs) == 2
    nets_a = [n for n in _ordered([n for d in nm for n in (d['d'], d['g'], d['s'])] + ['VSS']) if n != edge]
    nets_b = [n for n in _ordered([n for d in pm for n in (d['d'], d['g'], d['s'])] + ['VDD']) if n != edge]
    if EDGE_PINS:      # supply tracks on the outer edges: VSS bottom, VDD top
        nets_a = ['VSS'] + [n for n in nets_a if n != 'VSS']
        nets_b = [n for n in nets_b if n != 'VDD'] + ['VDD']
    bank_a1 = build_tracks(lay, 'A', nets_a, 0.0)
    y_ptap = bank_a1 + 1.6
    goff_n = max(max(mos_geometry(d)[3] + .88, d['w'] / 2 + .7) for d in nm)
    cy_n = y_ptap + 1.0 + goff_n + .2
    placed_n, x_end_n = place_row(lay, nm, 0.0, cy_n)
    top_n = max(info['top'] for _, info in placed_n)
    y_row_base = top_n + 2.0
    goff_p = max(max(mos_geometry(d)[3] + .88, d['w'] / 2 + .7) for d in pm)
    cy_p = y_row_base + goff_p + .6
    placed_p, x_end_p = place_row(lay, pm, 0.0, cy_p)
    top_p = max(info['top'] for _, info in placed_p)
    y_ntap = top_p + 1.2
    bank_b0 = y_ntap + 1.6
    build_tracks(lay, 'B', nets_b, bank_b0)
    # Edge net: direct strap.
    (xn, yn), (xp, yp) = placed_n[0][1]['d'], placed_p[0][1]['d']
    assert abs(xn - xp) < 1e-9
    if not lay.col_free(xn, yn, yp, edge):
        raise RuntimeError('edge strap conflict')
    lay.cols.append((xn, yn, yp, edge))
    lay.r('metal3', xn - .23, yn - .38, xn + .23, yp + .38)
    ym = (yn + yp) / 2
    if EDGE_PINS:      # M4 stub from the strap to the left cell edge (set by atb_layout), pin at the edge
        lay.node_stub = (xn, ym)
    else:
        lay.labels.append((edge, 'metal3', (xn - .2, ym - .3, xn + .2, ym + .3), True))
    for placed, bank in ((placed_n, 'A'), (placed_p, 'B')):
        for dev, info in placed:
            for term in ('d', 's', 'g'):
                if dev[term] != edge:
                    x, y = info[term]
                    lay.column(x, y, dev[term], bank)
    tap_strip(lay, 'p', .5, x_end_n - .5, y_ptap, 'VSS', -1.0, 'A')
    lay.r('pwell', -2.5, y_ptap - 1.0, x_end_n + 1.0, top_n + .5)
    tap_strip(lay, 'n', .5, x_end_p - .5, y_ntap, 'VDD', x_end_p + .6, 'B')
    lay.r('nwell', -1.5, y_row_base - .3, x_end_p + 1.6, y_ntap + 1.2)
    xj = max(x_end_n, x_end_p + 1.6) + 1.5
    for net in nets_a:
        if net in nets_b:
            ya = lay.track_y[('A', net)]
            lay.column(xj, ya, net, 'B')
            lay.net_x.setdefault(('A', net), []).append(xj)
            lay.r('metal4', xj - .38, ya - .38, xj + .38, ya + .38)
            lay.via('via3', xj, ya)
            xj += COL_PITCH


# ---------------------------------------------------------------------------
# Pass-device array (island switch)
# ---------------------------------------------------------------------------

ROW_PITCH = 14.0
STRIPE_W = 1.2
STRIPE_PITCH = 2.4
M5_W = 4.0
M5_GAP = 1.0
EDGE_W = 12.0
EDGE_FEEDS = 4     # label points per edge bar = required ring/island-grid straps (see pass_array)


def pass_array(lay, nf, x0, y0, nets):
    """nf fingers of pfet W=10 L=0.28 in rows; drains VISL, sources VDD,
    gate GATE, well VMAX. Returns side-column x positions."""
    rows, per_row, total = design.array_shape(nf)
    assert total == nf, (nf, total)
    W = design.FINGER_W_UM
    p = design.PASS_L_UM + .52
    xs = [x0 + i * p for i in range(per_row + 1)]
    gates = [x0 + p / 2 + k * p for k in range(per_row)]
    xg, xv, xvisl, xvdd = x0 - 1.8, x0 - 3.0, x0 - 4.2, x0 - 5.4
    stripes = []
    k = 0
    xs0 = x0 + .6
    while xs0 + STRIPE_W / 2 <= xs[-1] + .4:
        stripes.append((xs0, 'VDD' if k % 2 == 0 else 'VISL'))
        xs0 += STRIPE_PITCH
        k += 1
    cys = [y0 + 6.0 + r * ROW_PITCH for r in range(rows)]
    for cy in cys:
        lay.r('pdiff', xs[0] - .18, cy - W / 2, xs[-1] + .18, cy + W / 2)
        gy = cy - W / 2 - .70
        for gx in gates:
            lay.r('polysilicon', gx - .14, gy, gx + .14, cy + W / 2 + .22)
            lay.r('polycontact', gx - .115, gy - .115, gx + .115, gy + .115)
        lay.r('polysilicon', gates[0] - .2, gy - .30, gates[-1] + .2, gy + .30)
        lay.r('metal1', xg - .38, gy - .30, gates[-1] + .35, gy + .30)
        lay.stack(xg, gy, 3)
        for i, x in enumerate(xs):
            lay.r('pdc', x - .115, cy - W / 2 + .065, x + .115, cy + W / 2 - .065)
            lay.r('metal1', x - .18, cy - W / 2, x + .18, cy + W / 2)
            if i % 2 == 0:   # drain -> VISL strap (upper half)
                lay.r('metal1', x - .28, cy + .40, x + .28, cy + W / 2)
                lay.r('via1', x - .18, cy + .50, x + .18, cy + W / 2 - .10)
            else:            # source -> VDD strap (lower half)
                lay.r('metal1', x - .28, cy - W / 2, x + .28, cy - .40)
                lay.r('via1', x - .18, cy - W / 2 + .10, x + .18, cy - .50)
        lay.r('metal2', xs[0] - .40, cy + .40, xs[-1] + .40, cy + W / 2)
        lay.r('metal2', xs[0] - .40, cy - W / 2, xs[-1] + .40, cy - .40)
        for sx, net in stripes:
            if net == 'VISL':
                lay.r('via2', sx - STRIPE_W / 2 + .1, cy + .55, sx + STRIPE_W / 2 - .1, cy + W / 2 - .15)
            else:
                lay.r('via2', sx - STRIPE_W / 2 + .1, cy - W / 2 + .15, sx + STRIPE_W / 2 - .1, cy - .55)
        # VMAX well tap strip above the row
        ty = cy + W / 2 + 1.6
        lay.r('nsubdiff', xs[0] - .37, ty - .37, xs[-1] + .37, ty + .37)
        lay.r('nsubdiffcont', xs[0] - .30, ty - .25, xs[-1] + .30, ty + .25)
        lay.r('metal1', xv - .40, ty - .40, xs[-1] + .40, ty + .40)
        lay.stack(xv, ty, 3)
    y_bot = cys[0] - W / 2 - 1.2
    y_top = cys[-1] + W / 2 + 1.6 + .6
    for sx, net in stripes:
        lay.r('metal3', sx - STRIPE_W / 2, y_bot, sx + STRIPE_W / 2, y_top)
    # Gate and well columns inside the array (vertical M3 at xg, xv).
    for x in (xg, xv):
        lay.r('metal3', x - .23, y_bot - .4, x + .23, y_top)
    for x in (xvisl, xvdd):
        lay.r('metal3', x - .23, y_bot - .4, x + .23, y_top)
    # Per-row M4 bars: VISL over the drain half, VDD over the source half.
    plate_l = xvdd - .6
    plate_r = xs[-1] + .6
    bars = {'VISL': [], 'VDD': []}
    for cy in cys:
        bars['VISL'].append((cy + .5, cy + W / 2 - .1))
        bars['VDD'].append((cy - W / 2 + .1, cy - .5))
    for net, rngs in bars.items():
        for a_, b_ in rngs:
            lay.r('metal4', plate_l, a_, plate_r, b_)
            for sx, sn in stripes:
                if sn == net:
                    lay.r('via3', sx - STRIPE_W / 2 + .12, a_ + .3, sx + STRIPE_W / 2 - .12, b_ - .3)
            xc = xvisl if net == 'VISL' else xvdd
            lay.r('via3', xc - .18, a_ + .3, xc + .18, b_ - .3)
    # M5 grid: interleaved vertical stripes, VDD joined by a top edge bar (ring
    # side), VISL by a bottom edge bar (island side). The top-level ring and
    # island grid are meant to abut these bars along their full length.
    m5 = []
    x = xs[0] - .2
    k = 0
    while x + M5_W <= plate_r + 1e-6:
        m5.append((x, 'VDD' if k % 2 == 0 else 'VISL'))
        x += M5_W + M5_GAP
        k += 1
    top_a, top_b = y_top + .8, y_top + .8 + EDGE_W
    bot_a, bot_b = y_bot - .8 - EDGE_W, y_bot - .8
    for x1, net in m5:
        if net == 'VDD':
            lay.r('metal5', x1, y_bot, x1 + M5_W, top_b)
        else:
            lay.r('metal5', x1, bot_a, x1 + M5_W, y_top)
        for a_, b_ in bars[net]:
            lay.r('via4', x1 + .3, a_ + .3, x1 + M5_W - .3, b_ - .3)
    xl, xr = m5[0][0], m5[-1][0] + M5_W
    lay.r('metal5', xl, top_a, xr, top_b)
    lay.r('metal5', xl, bot_a, xr, bot_b)
    lay.r('nwell', xv - 1.4, y_bot - .6, xs[-1] + 1.6, y_top + .9)
    # Port pads: an M4 strip under each full edge bar, tied up by a via4 field
    # everywhere except a small window that carries the label. Magic's RC
    # extraction drops a port whose label sits on a via cut. A single small pad
    # was measured to add a 0.46 ohm via bottleneck that the real abutment of
    # the ring to the M5 bar would not have.
    # EDGE_FEEDS label windows spread evenly along each bar stand in for the
    # ring / island grid meeting the bar along its length.
    xms = [xl + (xr - xl) * (i + .5) / EDGE_FEEDS for i in range(EDGE_FEEDS)]
    for net, (a_, b_) in (('VDD', (top_a, top_b)), ('VISL', (bot_a, bot_b))):
        ym = (a_ + b_) / 2
        lay.r('metal4', xl + .4, a_ + .4, xr - .4, b_ - .4)
        edges = [xl + .8] + [v for xm in xms for v in (xm - 2.0, xm + 2.0)] + [xr - .8]
        for i in range(0, len(edges), 2):
            lay.r('via4', edges[i], a_ + .8, edges[i + 1], b_ - .8)
        for xm in xms:
            lay.r('via4', xm - 2.0, a_ + .8, xm + 2.0, ym - 1.0)
            lay.labels.append((net, 'metal4', (xm - .4, ym + .1, xm + .4, b_ - 1.6), True))
    return {'xg': xg, 'xv': xv, 'xvisl': xvisl, 'xvdd': xvdd, 'y_bot': y_bot, 'y_top': y_top,
            'x_right': xs[-1] + 1.6, 'rows': rows, 'per_row': per_row, 'stripes': len(stripes)}


def isw_layout(name, nf):
    net = design.isw_netlist(name, nf)
    devs = [d for d in parse_devices(net) if d['name'] != 'XMP']
    _, ports = ports_of(net)
    lay = Layout(name)
    # Control strip stacked under the array; the array's side columns
    # (x0-5.4 .. x0-1.8) sit left of the strip's devices.
    blk = logic_block(lay, devs, 9.0, 0.0, extra_nets=('GATE', 'VMAX', 'VISL', 'VDD'))
    x0 = 9.0
    y0 = blk['y_top'] + EDGE_W + 3.0
    arr = pass_array(lay, nf, x0, y0, None)
    for key, n in (('xg', 'GATE'), ('xv', 'VMAX'), ('xvisl', 'VISL'), ('xvdd', 'VDD')):
        lay.column(arr[key], arr['y_bot'] - .4, n, 'B')
    finish_tracks(lay, [p for p in ports if p not in ('VISL', 'VDD')])
    return lay, {'array': arr, 'logic_x_max': blk['x_max']}


def atb_pad_exact_layout(name='atb_pad'):
    """Pin- and outline-identical v3 layout for ESD-08 upgraded atb_pad.

    Matches v2 exact bbox (-10.26, -0.5; 96.86, 82.30) and all 5 Metal4 edge pins
    (BUS y=14.8, SEL y=16.8, VDD y=19.0, VSS y=21.4, PAD y=35.6; x1=-9.78).
    Zones (clean >= 5 um LV/HV DUALGATE separation):
      - y = 0..10.5: LV 03v3 NMOS (atb_ctl) on left + XRESD (ppolyf_u W=4u L=2u) on right
      - y = 12.8..35.6: Bank A (all 5 v2 exact pins + control & PAD_INT tracks)
      - y = 37.5..52.5: LV 03v3 PMOS (VDD nwell, left) + HV 06v0 PMOS (VMAX nwell, right)
      - y = 54.0..68.0: Bank B (HV internal + stitched shared tracks)
      - y = 69.5..82.3: HV 06v0 NMOS row (MCDM, MOVN, MOVBN, MGPD, MGPD2, MTN, MSH) + HV ptap
      - x = -10.26..-3.0: SEL antenna diode (exact v2 left edge -10.26)
    """
    net = design.atb_pad_netlist(name)
    devs = parse_devices(net)
    _, ports = ports_of(net)
    lay = Layout(name)

    bx1, by1, bx2, by2 = -10.26, -0.50, 96.86, 82.30

    nm_lv = [d for d in devs if d['kind'] == 'nfet_03v3']
    nm_hv = [d for d in devs if d['kind'] == 'nfet_06v0']
    pm_lv = [d for d in devs if d['kind'] == 'pfet_03v3']
    pm_hv = [d for d in devs if d['kind'] == 'pfet_06v0']

    # Bank A tracks (exact v2 pin y coordinates preserved!)
    bank_a = {
        'NNA': 12.80,
        'BUS': 14.80,
        'SEL': 16.80,
        'VDD': 19.00,
        'VSS': 21.40,
        'SA': 23.60,
        'SD': 25.60,
        'TGONB': 27.60,
        'TGON': 29.60,
        'SHON': 31.60,
        'PAD_INT': 33.60,
        'PAD': 35.60,
    }
    for n, y in bank_a.items():
        lay.track_y[('A', n)] = y

    # Bank B tracks (above PMOS, below HV NMOS)
    bank_b_nets = ['VMAX', 'OVP', 'OVPB', 'GP', 'GPF', 'NNO', 'VDD', 'VSS', 'TGON', 'SHON', 'BUS', 'PAD_INT']
    yb = 54.00
    for n in bank_b_nets:
        wide = n in POWER_NETS
        yb += 0.10 if wide else 0.0
        lay.track_y[('B', n)] = round(yb, 3)
        yb += 1.20 + (0.10 if wide else 0.0)

    def place_row_free(devs_list, x_start, cy, bank_fn, gap=0.5):
        x = x_start
        placed = []
        for dev in devs_list:
            # Find first x where all 3 terminal M3 columns are conflict-free
            while True:
                x0 = x + 2.4
                p_g, nf_g, w_g, yoff_g = mos_geometry(dev)
                xs_g = [x0 + i * p_g for i in range(nf_g + 1)]
                gy_g = cy - max(yoff_g + .88, w_g / 2 + .70)
                pts = {'d': (x0 - .8, cy + yoff_g), 's': (xs_g[-1] + .8, cy - yoff_g), 'g': (x0 - 1.8, gy_g)}
                ok = True
                for t in ('d', 's', 'g'):
                    nt = dev[t]
                    bk = bank_fn(nt)
                    if not lay.col_free(pts[t][0], pts[t][1], lay.track_y[(bk, nt)], nt):
                        ok = False
                        break
                if ok:
                    break
                x += 0.30
            info = draw_mos(lay, dev, x + 2.4, cy)
            placed.append((dev, info))
            for t in ('d', 's', 'g'):
                nt = dev[t]
                lay.column(info[t][0], info[t][1], nt, bank_fn(nt))
            x = info['right'] + gap
        return placed, x

    # 1. Bottom LV NMOS row (y = 0..8)
    cy_n = 3.00
    placed_nlv, x_end_nlv = place_row_free(nm_lv, 0.0, cy_n, lambda n: 'A', gap=0.5)
    top_nlv = max(info['top'] for _, info in placed_nlv)
    y_ptap_lv = top_nlv + 1.10
    tap_strip(lay, 'p', 0.5, x_end_nlv - 0.5, y_ptap_lv, 'VSS', -1.0, 'A', hv=False)

    # 2. XRESD (ppolyf_u, W=4.0u, L=2.0u) on bottom right over pwell (x ~ 82..84, y ~ 2.5..6.5)
    # Horizontal resistor: body x=[rx1, rx2] (length=2.0), y=[ry1, ry2] (width=4.0)
    rx1, rx2 = 82.00, 84.00
    ry1, ry2 = 2.50, 6.50
    yc_r = (ry1 + ry2) / 2.0
    lay.r('ppolyres', rx1, ry1, rx2, ry2)
    # Poly endcaps extending 0.70 um each side; PRES.7 requires poly contact at EXACT 0.22 um from rpp edge!
    lay.r('polysilicon', rx1 - 0.70, ry1, rx1, ry2)
    lay.r('polysilicon', rx2, ry1, rx2 + 0.70, ry2)
    # Contact center at rx1 - 0.330 (0.23 um Magic polycontact -> 0.22 um CIF contact at exact rx1 - 0.220..0.440!)
    x_r_pad = rx1 - 0.330
    x_r_int = rx2 + 0.330
    for xc_r, rnet in ((x_r_pad, 'PAD'), (x_r_int, 'PAD_INT')):
        # 5 poly contacts along W=4.0 um for low contact resistance & high ESD current
        for ky in (-1.50, -0.75, 0.0, 0.75, 1.50):
            lay.r('polycontact', xc_r - 0.115, yc_r + ky - 0.115, xc_r + 0.115, yc_r + ky + 0.115)
        lay.r('metal1', xc_r - 0.30, ry1 + 0.10, xc_r + 0.30, ry2 - 0.10)
        for vy in (-1.0, 0.0, 1.0):
            lay.via('via1', xc_r, yc_r + vy)
            lay.via('via2', xc_r, yc_r + vy)
        lay.r('metal2', xc_r - 0.30, yc_r - 1.30, xc_r + 0.30, yc_r + 1.30)
        lay.r('metal3', xc_r - 0.30, yc_r - 1.30, xc_r + 0.30, yc_r + 1.30)
        lay.column(xc_r, yc_r, rnet, 'A')
    # Bottom pwell spans exact v2 left/bottom/right (-2.5, -0.5, 96.86) and encloses XRESD with substrate tap
    tap_strip(lay, 'p', 78.5, 87.5, 9.50, 'VSS', 88.5, 'A', hv=False)
    lay.r('pwell', -2.50, by1, bx2, 10.90)

    # 3. Middle PMOS row: LV PMOS (VDD well, left) + HV PMOS (VMAX well, right)
    cy_plv = 43.50
    placed_plv, x_end_plv = place_row_free(pm_lv, -2.0, cy_plv, lambda n: 'B' if n in ('NNO', 'VDD') else 'A', gap=0.25)
    top_plv = max(info['top'] for _, info in placed_plv)
    y_ntap_lv = top_plv + 1.15
    lay.r('nwell', -2.50, 38.20, x_end_plv + 0.80, y_ntap_lv + 1.10)
    tap_strip(lay, 'n', -1.5, x_end_plv - 0.5, y_ntap_lv, 'VDD', -2.0, 'B', hv=False)

    # Place HV PMOS in separate VMAX nwell >= 2.0 um right of LV nwell (NW.2b >= 1.7 um)
    x_phv_start = x_end_plv + 3.80
    cy_phv = 44.50
    placed_phv, x_end_phv = place_row_free(pm_hv, x_phv_start, cy_phv, lambda n: 'B', gap=0.25)
    top_phv = max(info['top'] for _, info in placed_phv)
    y_ntap_hv = top_phv + 1.15
    lay.r('nwell', x_phv_start - 0.90, 37.20, x_end_phv + 0.90, y_ntap_hv + 1.10)
    tap_strip(lay, 'n', x_phv_start + 0.5, x_end_phv - 0.5, y_ntap_hv, 'VMAX', x_end_phv + 0.3, 'B', hv=True)

    # 4. Top HV NMOS row (above Bank B, fits cleanly inside y <= 82.30)
    cy_nhv = 74.50
    placed_nhv, x_end_nhv = place_row_free(nm_hv, 0.0, cy_nhv, lambda n: 'B', gap=0.6)
    top_nhv = max(info['top'] for _, info in placed_nhv)
    y_ptap_hv = top_nhv + 1.05
    lay.r('pwell', -2.50, 69.20, max(x_end_nhv + 1.5, bx2), by2)
    tap_strip(lay, 'p', 0.5, x_end_nhv - 0.5, y_ptap_hv, 'VSS', -1.0, 'B', hv=True)

    # 5. Stitch shared Bank A <-> Bank B nets cleanly at right edge (strictly inside x <= 96.86)
    stitch_nets = ['VDD', 'VSS', 'TGON', 'SHON', 'BUS', 'PAD_INT']
    xj = x_end_phv + 1.40
    for n in stitch_nets:
        ya = lay.track_y[('A', n)]
        while not lay.col_free(xj, ya, lay.track_y[('B', n)], n):
            xj += 0.25
        lay.column(xj, ya, n, 'B')
        lay.net_x.setdefault(('A', n), []).append(xj)
        lay.r('metal4', xj - .38, ya - .38, xj + .38, ya + .38)
        lay.via('via3', xj, ya)
        xj += COL_PITCH

    # 6. SEL antenna diode + LVPWELL (INT-37) keeping exact v2/v4 left edge (-10.26)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import antenna_diodes as ad
    ysel = bank_a['SEL']
    side = SEL_DIODE_SIDE
    xd = -6.23   # psubdiff left = -9.380; LVPWELL (0.88 um enc) left = -10.260 (exact v2/v4 origin)
    d_shapes = ad._stack(xd, ysel, 4, side) + ad._tap(xd, ysel, side, 'W')
    for r_ in d_shapes:
        lay.r(*r_)
    dx = [r_ for r_ in d_shapes if r_[0] in ('ndiode', 'psubdiff')]
    LVPW_ENC = 0.88
    lay.r('pwell',
          round(min(r_[1] for r_ in dx) - LVPW_ENC, 3),
          round(min(r_[2] for r_ in dx) - LVPW_ENC, 3),
          round(max(r_[3] for r_ in dx) + LVPW_ENC, 3),
          round(max(r_[4] for r_ in dx) + LVPW_ENC, 3))
    lay.diodes = [('SEL', round(side * side, 4), round(4 * side, 4))]

    # 7. Draw M4 tracks: exact v2 port tracks (-9.78 .. 96.84) & uniform 0.76 um internal tracks (0 via3 notch!)
    port_set = set(ports)
    for (bank, n), xs in lay.net_x.items():
        y = lay.track_y[(bank, n)]
        if bank == 'A' and n in port_set:
            half = 0.60 if n in POWER_NETS else 0.40
            lay.r('metal4', -9.78, y - half, max(96.84, max(xs) + 0.38), y + half)
        else:
            half = 0.38
            lay.r('metal4', min(xs) - 0.38, y - half, max(xs) + 0.38, y + half)

    # 8. Exact v2 port labels at (-9.38, y) + internal labels for clean extraction
    for n in ports:
        y = bank_a[n]
        lay.labels.append((n, 'metal4', (-9.68, y - 0.20, -9.08, y + 0.20), True))
    for n in ('PAD_INT', 'VMAX', 'OVP', 'OVPB', 'GP', 'TGON', 'SHON'):
        bank = 'A' if ('A', n) in lay.net_x else 'B'
        if (bank, n) in lay.net_x:
            xc = min(lay.net_x[(bank, n)])
            yc = lay.track_y[(bank, n)]
            lay.labels.append((n, 'metal4', (xc - 0.30, yc - 0.20, xc + 0.30, yc + 0.20), False))

    return lay, {}


def atb_layout(name):
    if name == 'atb_pad':
        return atb_pad_exact_layout(name)
    net = design.atb_tap_netlist(name)
    devs = parse_devices(net)
    _, ports = ports_of(net)
    lay = Layout(name)
    global EDGE_PINS
    EDGE_PINS = True
    try:
        lay.node_stub = None
        if name == 'atb_pad':
            logic_block(lay, devs, 0.0, 0.0, edge_net='PAD')
        else:
            tap_block(lay, devs, 'NODE')
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import antenna_diodes as ad
        x1, _, x2, _ = bbox(lay)
        ysel = lay.track_y[('A', 'SEL')] if ('A', 'SEL') in lay.track_y else lay.track_y[('B', 'SEL')]
        side = SEL_DIODE_SIDE
        xd = x1 - 1.5 - side / 2
        for r_ in ad._stack(xd, ysel, 4, side) + ad._tap(xd, ysel, side, 'W'):
            lay.r(*r_)
        lay.diodes = [('SEL', round(side * side, 4), round(4 * side, 4))]
        # cell edges = extent of everything drawn so far, widened by the track ends of the port nets
        x1, _, x2, _ = bbox(lay)
        x1 -= .4
        lay.edge_x = (x1, x2)
        if lay.node_stub:
            xn, ym = lay.node_stub
            lay.via('via3', xn, ym)
            lay.r('metal4', x1, ym - .4, xn + .38, ym + .4)
            lay.labels.append(('NODE', 'metal4', (x1 + .1, ym - .2, x1 + .7, ym + .2), True))
        finish_tracks(lay, [p for p in ports if p != 'NODE'])
    finally:
        EDGE_PINS = False
    return lay, {}


def bbox(lay):
    xs = [r[1] for r in lay.rects] + [r[3] for r in lay.rects]
    ys = [r[2] for r in lay.rects] + [r[4] for r in lay.rects]
    return min(xs), min(ys), max(xs), max(ys)



# Exact v2 outlines and Metal4 pin rects (die-local = masters.json pin + origin) for pin-identical drop-in (Track 5)
ISO_EXACT_SPEC = {
    'iso_clamp': {
        'bbox': (-2.5, -0.5, 28.78, 28.46),
        'pins': {
            'A':   (0.22,  7.65, 25.60,  8.11),
            'VSS': (-1.38, 8.95, 15.98,  9.71),
            'Y':   (7.02, 10.55, 27.78, 11.01),
            'ISO': (11.82, 11.85, 28.78, 12.31),
            'VDD': (3.62, 23.65, 18.38, 24.41),
        },
        'bank_a_y': {'YN': 6.58, 'A': 7.88, 'VSS': 9.33, 'Y': 10.78, 'ISO': 12.08, 'ISON': 13.38},
        'bank_b_y': {'ISON': 22.63, 'VDD': 24.03, 'ISO': 25.43, 'YN': 26.68, 'A': 28.08},
    },
    'iso_clamp_x4': {
        'bbox': (-2.5, -0.5, 30.38, 30.68),
        'pins': {
            'A':   (0.22,  7.87, 25.60,  8.33),
            'VSS': (-1.38, 9.17, 15.98,  9.93),
            'Y':   (7.02, 10.77, 29.38, 11.23),
            'ISO': (11.82, 12.07, 30.38, 12.53),
            'VDD': (3.62, 25.87, 19.98, 26.63),
        },
        'bank_a_y': {'YN': 6.80, 'A': 8.10, 'VSS': 9.55, 'Y': 11.00, 'ISO': 12.30, 'ISON': 13.60},
        'bank_b_y': {'ISON': 24.85, 'VDD': 26.25, 'ISO': 27.65, 'YN': 28.90, 'A': 30.30},
    },
}


def iso_clamp_exact_layout(name):
    """Pin- and outline-identical v3 layout for PDN-19 gated-input iso_clamp / iso_clamp_x4."""
    spec = ISO_EXACT_SPEC[name]
    bx1, by1, bx2, by2 = spec['bbox']
    text = design.ISO_CELLS[name](name)
    devs = parse_devices(text)
    _, ports = ports_of(text)
    lay = Layout(name)

    # Order devices cleanly: MNAN1 & MNAN2 adjacent so NMID joins directly on M2 without a track!
    n_order = {'XMISON': 0, 'XMNAN1': 1, 'XMNAN2': 2, 'XMOUTN': 3}
    p_order = {'XMISOP': 0, 'XMNAP1': 1, 'XMNAP2': 2, 'XMOUTP': 3}
    nm = sorted([d for d in devs if d['kind'].startswith('nfet')], key=lambda d: n_order.get(d['name'], 9))
    pm = sorted([d for d in devs if d['kind'].startswith('pfet')], key=lambda d: p_order.get(d['name'], 9))

    # Populate fixed track_y for Bank A and Bank B (Y is routed via Bank B right-edge column too)
    for n, y in spec['bank_a_y'].items():
        lay.track_y[('A', n)] = y
    for n, y in spec['bank_b_y'].items():
        lay.track_y[('B', n)] = y
    # Add Y in bank B only if needed (MOUTP drain goes straight down to Bank A Y track!)
    lay.track_y[('B', 'Y')] = spec['bank_a_y']['Y']

    # Compact NMOS row at bottom (y_base = 0.0)
    cy_n = max(max(mos_geometry(d)[3] + .88, d['w'] / 2 + .7) for d in nm) + 0.8
    placed_n = []
    x = 0.0
    for dev in nm:
        x0 = x + 2.2
        info = draw_mos(lay, dev, x0, cy_n)
        placed_n.append((dev, info))
        x = info['right'] + 0.60
    top_n = max(info['top'] for _, info in placed_n)
    y_ptap = top_n + 0.95
    tap_strip(lay, 'p', 0.5, x - 0.8, y_ptap, 'VSS', -1.2, 'A')
    lay.r('pwell', bx1, by1, bx2, y_ptap + 1.1)

    # Route NMOS terminals (skip NMID from M4 tracks: join MNAN1.s -> MNAN2.d directly on M2!)
    lay.track_y[('A', 'NMID')] = spec['bank_a_y']['YN'] - 1.15
    for dev, info in placed_n:
        for term in ('d', 's', 'g'):
            lay.column(info[term][0], info[term][1], dev[term], 'A')

    # Compact PMOS row above Bank A (y_row_base = bank_a_top + 1.1)
    y_row_base = max(spec['bank_a_y'].values()) + 1.10
    cy_p = y_row_base + max(max(mos_geometry(d)[3] + .88, d['w'] / 2 + .7) for d in pm) + 0.45
    placed_p = []
    xp = 0.0
    for dev in pm:
        x0 = xp + 2.2
        info = draw_mos(lay, dev, x0, cy_p)
        placed_p.append((dev, info))
        xp = info['right'] + 0.60
    top_p = max(info['top'] for _, info in placed_p)
    y_ntap = spec['bank_b_y']['ISON'] - 1.35
    tap_strip(lay, 'n', 0.5, xp - 0.8, y_ntap, 'VDD', -1.2, 'B')
    lay.r('nwell', -1.5, y_row_base - 0.4, max(xp + 1.2, 23.0), y_ntap + 1.0)

    # Route PMOS terminals: MOUTP drain ('Y') drops cleanly down to Bank A 'Y' track!
    for dev, info in placed_p:
        for term in ('d', 's', 'g'):
            net = dev[term]
            if net == 'Y':
                lay.column(info[term][0], info[term][1], 'Y', 'A')
            else:
                lay.column(info[term][0], info[term][1], net, 'B')

    # Join shared Bank A <-> Bank B nets (ISON, ISO, YN, A) at right side inside bx2!
    xj = max(x, xp) + 0.7
    for net in ('ISON', 'ISO', 'YN', 'A'):
        ya = lay.track_y[('A', net)]
        lay.column(xj, ya, net, 'B')
        lay.net_x.setdefault(('A', net), []).append(xj)
        lay.r('metal4', xj - .38, ya - .38, xj + .38, ya + .38)
        lay.via('via3', xj, ya)
        xj += 1.20

    # Draw M4 tracks: exact v2 pin rects for the 5 ports, minimal spans for internal tracks!
    for (bank, net), xs in lay.net_x.items():
        y = lay.track_y[(bank, net)]
        if net in spec['pins'] and ((bank == 'A' and net != 'VDD') or (bank == 'B' and net == 'VDD')):
            px1, py1, px2, py2 = spec['pins'][net]
            # Ensure M4 spans both exact v2 pin rect and all via3 columns
            x1 = min(px1, min(xs) - .38)
            x2 = max(px2, max(xs) + .38)
            lay.r('metal4', x1, py1, x2, py2)
        else:
            half = .38 if net in POWER_NETS else .23
            lay.r('metal4', min(xs) - .38, y - half, max(xs) + .38, y + half)

    # Place port labels in exact canonical .subckt port order (A ISO Y VDD VSS)
    for net in ports:
        px1, py1, px2, py2 = spec['pins'][net]
        xc = px1 + 0.5
        yc = (py1 + py2) / 2
        lay.labels.append((net, 'metal4', (xc - .3, yc - .2, xc + .3, yc + .2), True))
    for net in ('ISON', 'YN'):
        if ('A', net) in lay.net_x:
            xc = min(lay.net_x[('A', net)])
            yc = lay.track_y[('A', net)]
            lay.labels.append((net, 'metal4', (xc - .3, yc - .2, xc + .3, yc + .2), False))

    return lay, {}


def generate(outdir, cells):
    """cells: list of (name, kind, nf or None). Writes <name>.tcl and <name>.spice."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    info = {}
    for name, kind, nf in cells:
        design.GEOM = False      # LVS reference: W/L/m only
        if kind == 'isw':
            lay, meta = isw_layout(name, nf)
            text = design.isw_netlist(name, nf)
        elif kind == 'logic':
            text = design.ISO_CELLS.get(name, design.iso_clamp_netlist)(name)
            if name in ISO_EXACT_SPEC:
                lay, meta = iso_clamp_exact_layout(name)
            else:
                lay = Layout(name)
                logic_block(lay, parse_devices(text), 0.0, 0.0)
                finish_tracks(lay, ports_of(text)[1])
                meta = {}
        else:
            lay, meta = atb_layout(name)
            text = design.atb_pad_netlist(name) if name == 'atb_pad' else design.atb_tap_netlist(name)
            dl = ''.join(f'DANT{i} VSS {n} diode_nd2ps_03v3 area={a:.4g}p pj={pj:.4g}u\n' for i, (n, a, pj) in enumerate(lay.diodes))
            text = text.replace('.ends', dl + '.ends', 1)
        design.GEOM = True
        (outdir / f'{name}.tcl').write_text(lay.tcl('/work/layout'))
        (outdir / f'{name}.spice').write_text(text)
        x1, y1, x2, y2 = bbox(lay)
        meta.update({'bbox_um': [round(x1, 3), round(y1, 3), round(x2, 3), round(y2, 3)],
                     'area_um2': round((x2 - x1) * (y2 - y1), 1), 'rects': len(lay.rects)})
        info[name] = meta
    return info


if __name__ == '__main__':
    import json
    out = sys.argv[1] if len(sys.argv) > 1 else '/tmp/isl_layout'
    print(json.dumps(generate(out, [('atb_leaf_s', 'atb', None), ('atb_pad', 'atb', None),
                                    ('isw_test', 'isw', 40)]), indent=1))
