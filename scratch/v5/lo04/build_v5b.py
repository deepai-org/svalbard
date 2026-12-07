#!/usr/bin/env python3
"""v5b/v5c: Clean capacitance-optimized RF cell!
- Zero extra M4 straps crossing IP/IN M3 buses (EXTRA_TS stops at N's TS bus; EXTRA_VDDC only P->H;
  VDD strapped on M5 directly over side VDD strap x=77.4; VSS strapped only in T1/T2!)
- Slimmer in-strip P/N buses (1.2 um)
- Low-Coff bank: 15 active cells (cell 7 empty), mim=7.8 um (or 7.6), sw_f=3, sw_w=3.0 um
- var_f=9, var_w=9.0 um; ncp=6, wf_cp=5.0 um; nn=36, np=36; hdr_f=72, hdr_w=16.0 um
- Exact v4 OXQ=162.4, bank_y=134.6, bank_top=226.6, njoin=229.6..237.6, bus[P/N], bottom strap pins!"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path

REPO = Path('/home/ubuntu/svalbard-v5b-qvco')
TIMING = REPO / 'projects/programmable_transceiver_platform/analog/timing'
sys.path.insert(0, str(TIMING))
sys.path.insert(0, str(TIMING / 'lcvco'))
import layout_engine as le
import rfstrip as R
import timing_flow as tf

WORK = REPO / 'scratch/v5/lo04/work_v5'

def run_magic(work, script, timeout=1800):
    cmd = ['nice', '-n', '10', 'docker', 'run', '--rm', '--network', 'none', '--cpus', '2', '--memory', '8g',
           '--user', f'{os.getuid()}:{os.getgid()}', '-e', 'HOME=/tmp',
           '--entrypoint', '/bin/bash', '-v', f'{work}:/work', '-w', '/work', tf.ANALOG_IMAGE,
           '-lc', f'magic -dnull -noconsole -rcfile /foss/pdks/gf180mcuD/libs.tech/magic/gf180mcuD.magicrc /work/{script}']
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    (Path(work) / (script + '.log')).write_text(r.stdout + r.stderr)
    return r

def run_netgen(work, c1, cell1, c2, cell2, out='lvs.txt'):
    setup = '/foss/pdks/gf180mcuD/libs.tech/netgen/gf180mcuD_setup.tcl'
    cmd = ['nice', '-n', '10', 'docker', 'run', '--rm', '--network', 'none', '--cpus', '2', '--memory', '8g',
           '--user', f'{os.getuid()}:{os.getgid()}', '-e', 'HOME=/tmp',
           '--entrypoint', '/bin/bash', '-v', f'{work}:/work', '-w', '/work', tf.ANALOG_IMAGE,
           '-lc', f'netgen -batch lvs "{c1} {cell1}" "{c2} {cell2}" {setup} {out}']
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    (Path(work) / (out + '.log')).write_text(r.stdout + r.stderr)
    txt = (Path(work) / out).read_text(errors='replace') if (Path(work) / out).exists() else ''
    uniq = 'Circuits match uniquely.' in txt
    prop_err = ('Property errors were found.' in txt) or ('Netlists do not match.' in txt)
    return dict(unique_match=bool(uniq and not prop_err), property_errors=prop_err, log=out)

D = dict(
    nn=36, ncp=6, np=36,
    wf_n=6.0, wf_cp=5.0, wf_p=5.5,
    tail_f=38, tail_w=16.0, tail_l=0.5,   # 2 rows x 38 x 16.0u / 0.5u = 1216u / 0.5u
    hdr_f=72, hdr_w=16.0,
    var_f=9, var_w=9.0, var_l=1.0,
    mim=7.8,
    sw_f=3, sw_w=3.2,
)
D.update(json.loads(os.environ.get('QVCO_V5_PARAMS', '{}')))

CELL_H = 11.5
OXQ = 162.4
XM = 40.2
CHAN = [('B0', 11.7), ('B1', 12.5), ('B2', 13.3), ('B3', 14.1), ('VSS', 14.9)]
STRAPS = {'VSS': (5.3, 1.0), 'VT': (6.6, 0.6), 'TS': (XM + 0.3, 2.0),
          'VDDC': (75.8, 1.2), 'VDD': (77.4, 1.4), 'CMLSEL': (78.8, 0.6), 'IBIAS': (79.8, 0.6)}
# Clean non-crossing internal straps:
EXTRA_VDDC = [(23.0, 2.6), (59.2, 2.6)]   # ONLY spans P_VDDC_bus .. H_VDDC_bus!
EXTRA_TS   = [(23.0, 2.6), (59.2, 2.6)]   # ONLY spans T1 .. N_TS_bus (stops below N's top P bus)!
EXTRA_VSS  = [(17.5, 2.0), (64.7, 2.0)]   # ONLY spans T1 .. T2 (stops below N)!

V4_CXP, V4_CXN, V4_W0, COLGAP = 11.7, 34.595, 34.295, 1.6

class XF(R.RF):
    def __init__(self, base=None):
        super().__init__()
        self.ox, self.sx = 0.0, 1
        if base is not None:
            self.cmds, self.shapes = base.cmds, base.shapes
    def rect(self, layer, x1, y1, x2, y2):
        super().rect(layer, self.ox + self.sx * x1, y1, self.ox + self.sx * x2, y2)
    def label(self, net, layer, x, y, port=None):
        super().label(net, layer, self.ox + self.sx * x, y, port)
    def inst(self, cell, x, y, flip=False):
        gx = self.ox + self.sx * x
        mirror = (self.sx < 0) != flip
        self.cmds += [f'getcell {cell}' + (' h' if mirror else '') + f' child 0 0 parent {R.s(gx)} {R.s(y)}']

def mim_geom(side):
    h = side / 2
    return dict(cap=(-h - 0.6, -h, h - 0.6, h), contact=(-h - 0.2, -h + 0.4, h - 1.0, h - 0.4),
                ring=(-h - 1.2, -h - 0.6, h + 1.2, h + 0.6), v4=(h + 0.45, -h - 0.265, h + 0.89, h + 0.265))

def via3_on(L, x, w, y1, y2):
    L.varea(3, x - w / 2 + 0.07, y1 + 0.07, x + w / 2 - 0.07, y2 - 0.07)

def hook(L, rect, x, w):
    x1, y1, x2, y2 = rect
    L.rect('metal3', min(x1, x - w / 2), y1, max(x2, x + w / 2), y2)
    via3_on(L, x, w, y1, y2)

def tap_hook(L, rect, x, w):
    net, x1, y1, x2, y2 = rect
    L.rect('metal1', min(x1, x - w / 2), y1, max(x2, x + w / 2), y2)
    L.rect('metal2', x - w / 2, y1, x + w / 2, y2)
    L.rect('metal3', x - w / 2, y1, x + w / 2, y2)
    L.varea(1, x - w / 2 + 0.07, y1 + 0.07, x + w / 2 - 0.07, y2 - 0.07)
    L.varea(2, x - w / 2 + 0.07, y1 + 0.07, x + w / 2 - 0.07, y2 - 0.07)
    via3_on(L, x, w, y1, y2)

def bank_cell(L, x0, y0, bnet, mimname, empty=False):
    g = mim_geom(D['mim'])
    rx = g['ring'][2]
    cy = y0 + CELL_H / 2
    cxp = x0 + (V4_CXP - 6.0)
    cxn = x0 + (V4_CXN - 6.0)
    if empty:
        return dict(xp=cxp, xn=cxn, width=V4_W0)
    L.inst(mimname, cxp, cy)
    sx0 = x0 + 16.0
    nf = D['sw_f']
    cols = ['VSS'] + ['X' if i % 2 == 0 else 'Y' for i in range(nf + 1)] + ['VSS']
    gates = [bnet] * (nf + 2)
    sw = D['sw_w']
    ys0 = y0 + (CELL_H - sw) / 2
    bw = round((sw - 0.94) / 3.0, 3)  # 0.15 margin each side + 2 x 0.32 gap
    b1 = (0.15, round(0.15 + bw, 3))
    b2 = (round(b1[1] + 0.32, 3), round(b1[1] + 0.32 + bw, 3))
    b3 = (round(b2[1] + 0.32, 3), round(sw - 0.15, 3))
    gs = L.strip(sx0, ys0, sw, 0.28, 'n', cols, gates, {'bot': bnet, 'top': bnet},
                 {'X': b1, 'Y': b2, 'VSS': b3}, taps='bot', tapnet='VSS')
    L.inst(mimname, cxn, cy, flip=True)
    xn_in = cxn - rx
    xp_in = cxp + rx
    b = gs['buses']
    xa, ya, xb_, yb = b['X']
    L.rect('metal4', xp_in - 0.5, ya, xa + 0.9, yb)
    L.varea(3, xa + 0.07, ya + 0.07, xa + 0.75, yb - 0.07)
    xa, ya, xb_, yb = b['Y']
    L.rect('metal4', xb_ - 0.9, ya, xn_in + 0.5, yb)
    L.varea(3, xb_ - 0.75, ya + 0.07, xb_ - 0.07, yb - 0.07)
    xa, ya, xb_, yb = b['VSS']
    vx = x0 + dict(CHAN)['VSS']
    L.rect('metal2', vx - 0.2, ya, xa + 0.3, yb)
    tn, tx1, ty1, tx2, ty2 = gs['taps']['bot']
    L.rect('metal1', vx - 0.19, ty1, tx1 + 0.3, ty2)
    L.rect('via1', vx - 0.13, (ty1 + ty2) / 2 - 0.13, vx + 0.13, (ty1 + ty2) / 2 + 0.13)
    bx = x0 + dict(CHAN)[bnet]
    for k in ('bot', 'top'):
        yb_ = gs['ybar'][k]
        L.rect('metal1', bx - 0.19, yb_ - 0.19, gs['xg'][0], yb_ + 0.19)
        L.rect('via1', bx - 0.13, yb_ - 0.13, bx + 0.13, yb_ + 0.13)
    return dict(xp=cxp, xn=cxn, width=V4_W0)

def core_layout(L, core):
    other = 'Q' if core == 'I' else 'I'
    P, N, OP, ON = core + 'P', core + 'N', other + 'P', other + 'N'
    TS, VDDC = 'TS' + core, 'VDDC' + core
    out = {}
    rows = {}
    h_t = D['tail_w'] + 6.0
    h_n = D['wf_n'] + 6.0
    h_cp = D['wf_cp'] + 6.0
    h_p = D['wf_p'] + 7.6
    h_h = D['hdr_w'] + 7.6
    h_v = D['var_w'] + 9.4
    sum_h = 2 * h_t + h_n + 2 * h_cp + h_p + h_h + h_v
    assert sum_h <= 134.601, f"sum_h={sum_h} > 134.6"
    y = 0.0
    rows['T1'] = y; y += h_t
    rows['T2'] = y; y += h_t + round(134.6 - sum_h, 3)
    rows['N']  = y; y += h_n
    rows['CA'] = y; y += h_cp
    rows['CB'] = y; y += h_cp
    rows['P']  = y; y += h_p
    rows['H']  = y; y += h_h
    rows['V']  = y; y += h_v
    bank_y = round(y, 3)
    assert abs(bank_y - 134.6) < 1e-6

    assign = {0: 'B3', 1: 'B2', 2: 'B3', 3: 'B1', 4: 'B3', 5: 'B2', 6: 'B3', 7: 'EMPTY',
              8: 'B3', 9: 'B2', 10: 'B3', 11: 'B0', 12: 'B3', 13: 'B2', 14: 'B3', 15: 'B1'}
    xs = {}
    for i in range(16):
        col, r = divmod(i, 8)
        bn = assign[i]
        yb = bank_y + r * CELL_H
        if col == 0:
            c = bank_cell(L, 6.0, yb, bn, 'mimu', empty=(bn == 'EMPTY'))
            xs.setdefault(0, c)
        else:
            w0 = V4_W0
            x1 = 6.0 + w0 + COLGAP
            sx0, ox0 = L.sx, L.ox
            L.ox = ox0 + sx0 * (x1 + w0)
            L.sx = -sx0
            c = bank_cell(L, 0.0, yb, bn, 'mimu', empty=(bn == 'EMPTY'))
            L.sx, L.ox = sx0, ox0
            xs.setdefault(1, dict(xp=x1 + w0 - c['xp'], xn=x1 + w0 - c['xn'], width=w0))
    bank_top = round(bank_y + 8 * CELL_H, 3)

    # Tank buses (M5) over MIM columns + slim M4 under-strap (2.0 um wide -> minimal C to M3!)
    hb = 3.4
    hb_m4 = 1.0
    cont = mim_geom(D['mim'])['contact']
    off = (cont[0] + cont[2]) / 2
    bus = {P: [round(xs[0]['xp'] + off, 4), round(xs[1]['xp'] - off, 4)],
           N: [round(xs[0]['xn'] - off, 4), round(xs[1]['xn'] + off, 4)]}
    ylo = rows['N'] - 0.5
    ptop, njoin = bank_top + 2.0, (bank_top + 3.0, bank_top + 11.0)
    for net, xl in bus.items():
        for x in xl:
            # Narrow M5 in row region below bank_y (from 6.8 um -> 3.6 um) to cut M5-to-M3 C while staying <0.1 ohm!
            L.rect('metal5', x - hb, bank_y - 1.0, x + hb, ptop if net == P else njoin[1])
            L.rect('metal5', x - 1.3, ylo, x + 1.3, bank_y)
            # M4 under-strap ONLY over N..P (ylo .. rows['H']-0.5) and V (rows['V'] .. bank_y-1.0); NO M4 over H!
            m4_p_top = rows['H'] - 0.5
            m4_v_bot = rows['V'] + 0.2
            L.rect('metal4', x - hb_m4, ylo, x + hb_m4, m4_p_top)
            L.varea(4, x - hb_m4 + 0.1, ylo + 0.2, x + hb_m4 - 0.1, m4_p_top - 0.2)
            L.rect('metal4', x - hb_m4, m4_v_bot, x + hb_m4, bank_y - 1.0)
            L.varea(4, x - hb_m4 + 0.1, m4_v_bot + 0.2, x + hb_m4 - 0.1, bank_y - 1.2)
    out['bus'] = bus
    xa, xb = min(bus[P]), max(bus[P])
    L.rect('metal4', xa - hb, bank_top + 0.6, xb + hb, ptop)
    for x in bus[P]:
        L.varea(4, x - hb + 0.1, bank_top + 0.7, x + hb - 0.1, ptop - 0.1)
    L.rect('metal5', min(bus[N]) - hb, njoin[0], max(bus[N]) + hb, njoin[1])
    out['ptop'], out['njoin'] = ptop, njoin

    chan_x = {0: [(n, 6.0 + x) for n, x in CHAN]}
    x1 = 6.0 + V4_W0 + COLGAP
    chan_x[1] = [(n, x1 + V4_W0 - x) for n, x in CHAN]
    yb0 = bank_y - 0.6
    for col in (0, 1):
        for n, x in chan_x[col]:
            L.rect('metal2', x - 0.2, yb0 - 0.2 - 0.8 * [c[0] for c in CHAN].index(n), x + 0.2, bank_top - 0.2)
    edge = {'B0': 0.8, 'B1': 1.6, 'B2': 2.4, 'B3': 3.2, 'VSS': STRAPS['VSS'][0]}
    for k, (n, _) in enumerate(CHAN):
        yh = yb0 - 0.8 * k
        xs_n = [x for col in (0, 1) for nn, x in chan_x[col] if nn == n]
        L.rect('metal3', edge[n] - 0.2, yh - 0.2, max(xs_n) + 0.2, yh + 0.2)
        for x in xs_n:
            L.rect('via2', x - 0.14, yh - 0.14, x + 0.14, yh + 0.14)
        L.rect('metal3', edge[n] - 0.2, -2.0, edge[n] + 0.2, yh + 0.2)
    out['edge'] = edge
    out['bank_top'] = bank_top

    st = dict(STRAPS)
    tank = {P: bus[P], N: bus[N]}
    def tank_hooks(g, nets):
        for net in nets:
            r = g['buses'].get(net)
            rects = [r] if r else []
            rects += [v[1:] for v in g.get('bars', {}).values() if v[0] == net]
            for rr in rects:
                for x in tank[net]:
                    hook(L, rr, x, 2 * hb_m4)
    def centred(n, pitch):
        return XM - n * pitch / 2

    # Tails T1, T2
    nt, tl, tw = D['tail_f'], D['tail_l'], D['tail_w']
    tpitch = 2 * R.CG + tl
    for key in ('T1', 'T2'):
        y0 = rows[key] + 2.4
        cols = ['VSS' if i % 2 == 0 else TS for i in range(nt + 1)]
        g = L.strip(centred(nt, tpitch), y0, tw, tl, 'n', cols, ['IBIAS'] * nt, {'bot': 'IBIAS', 'top': 'IBIAS'},
                    {TS: (0.6, tw / 2 - 0.5), 'VSS': (tw / 2 + 0.5, tw - 0.6)}, taps='both', tapnet='VSS')
        hook(L, g['buses'][TS], *st['TS'])
        for ex, ew in EXTRA_TS: hook(L, g['buses'][TS], ex, ew)
        hook(L, g['buses']['VSS'], *st['VSS'])
        for ex, ew in EXTRA_VSS: hook(L, g['buses']['VSS'], ex, ew)
        for k in ('bot', 'top'):
            hook(L, g['bars'][k][1:], *st['IBIAS'])
            tap_hook(L, g['taps'][k], *st['VSS'])
            for ex, ew in EXTRA_VSS: tap_hook(L, g['taps'][k], ex, ew)
        if key == 'T2':
            t2_top_tap = g['taps']['top'][4]

    # NMOS cross pair (slim 1.2um P/N buses -> low C!)
    n = 2 * D['nn']
    unit_c, unit_g = ['TS', 'P', 'TS', 'N'], ['N', 'N', 'P', 'P']
    rep = n // 4
    mp = {'TS': TS, 'P': P, 'N': N}
    cols = [mp[c] for c in unit_c * rep] + [TS]
    gates = [mp[c] for c in unit_g * rep]
    y0 = rows['N'] + 2.4
    wn = D['wf_n']
    # Put TS bus in the middle, P at bottom (0.2..1.4), TS (2.0..wn-2.0), N at top (wn-1.4..wn-0.2)
    g = L.strip(centred(n, 0.88), y0, wn, 0.28, 'n', cols, gates, {'bot': N, 'top': P},
                {P: (0.2, 1.4), TS: (2.0, wn - 2.0), N: (wn - 1.4, wn - 0.2)}, taps='both', tapnet='VSS')
    tank_hooks(g, (P, N))
    hook(L, g['buses'][TS], *st['TS'])
    for ex, ew in EXTRA_TS: hook(L, g['buses'][TS], ex, ew)
    n_ts_top = g['buses'][TS][3]
    for k in ('bot', 'top'):
        tap_hook(L, g['taps'][k], *st['VSS'])

    # Coupling pair
    n = 2 * D['ncp']
    rep = n // 4
    gpd, gnd = (ON, OP) if core == 'I' else (OP, ON)
    mpc = {'TS': TS, 'P': P, 'N': N, 'GN': gpd, 'GP': gnd}
    cols = [mpc[c] for c in unit_c * rep] + [TS]
    gates = [mpc[c] for c in ['GN', 'GN', 'GP', 'GP'] * rep]
    y0 = rows['CA' if core == 'I' else 'CB'] + 2.4
    g = L.strip(centred(n, 0.88), y0, D['wf_cp'], 0.28, 'n', cols, gates, {'bot': gpd, 'top': gnd},
                {P: (0.2, 1.4), TS: (1.8, 3.0), N: (3.4, 4.6)}, taps='both', tapnet='VSS')
    tank_hooks(g, (P, N))
    hook(L, g['buses'][TS], *st['TS'])
    for k in ('bot', 'top'):
        tap_hook(L, g['taps'][k], *st['VSS'])
    other_x = {OP: [OXQ - x for x in bus[P]], ON: [OXQ - x for x in bus[N]]}
    for k in ('bot', 'top'):
        net = g['bars'][k][0]
        x = min(other_x[net])
        hook(L, g['bars'][k][1:], x, 2 * hb_m4)

    # PMOS cross pair (slim 1.2um P/N buses -> low C!; VDDC hooked straight up to H!)
    n = 2 * D['np']
    rep = n // 4
    mpp = {'TS': VDDC, 'P': P, 'N': N}
    cols = [mpp[c] for c in unit_c * rep] + [VDDC]
    gates = [mpp[c] for c in unit_g * rep]
    y0 = rows['P'] + 3.2
    wp = D['wf_p']
    g = L.strip(centred(n, 0.88), y0, wp, 0.28, 'p', cols, gates, {'bot': N, 'top': P},
                {P: (0.2, 1.4), VDDC: (1.9, wp - 1.9), N: (wp - 1.4, wp - 0.2)}, taps='both', tapnet=VDDC)
    tank_hooks(g, (P, N))
    hook(L, g['buses'][VDDC], *st['VDDC'])
    for ex, ew in EXTRA_VDDC: hook(L, g['buses'][VDDC], ex, ew)
    p_vddc_bot = g['buses'][VDDC][1]
    for k in ('bot', 'top'):
        tap_hook(L, g['taps'][k], *st['VDDC'])
        if k == 'top':
            for ex, ew in EXTRA_VDDC: tap_hook(L, g['taps'][k], ex, ew)

    # Header PMOS
    n = D['hdr_f']
    cols = [VDDC if i % 2 == 0 else 'VDD' for i in range(n + 1)]
    y0 = rows['H'] + 3.2
    hw = D['hdr_w']
    g = L.strip(centred(n, 0.88), y0, hw, 0.28, 'p', cols, ['CMLSEL'] * n, {'bot': 'CMLSEL', 'top': 'CMLSEL'},
                {VDDC: (0.4, hw / 2 - 0.4), 'VDD': (hw / 2 + 0.4, hw - 0.4)}, taps='both', tapnet='VDD')
    hook(L, g['buses'][VDDC], *st['VDDC'])
    for ex, ew in EXTRA_VDDC: hook(L, g['buses'][VDDC], ex, ew)
    h_vddc_top = g['buses'][VDDC][3]
    hook(L, g['buses']['VDD'], *st['VDD'])
    for k in ('bot', 'top'):
        hook(L, g['bars'][k][1:], *st['CMLSEL'])
        tap_hook(L, g['taps'][k], *st['VDD'])

    # Varactors
    n = 2 * D['var_f']
    cols = ['VTUNE'] * (n + 1)
    gates = [P if i % 2 == 0 else N for i in range(n)]
    y0 = rows['V'] + 1.6
    vw = D['var_w']
    g = L.strip(centred(n, 1.6), y0, vw, D['var_l'], 'v', cols, gates, {'bot': N, 'top': P},
                {'VTUNE': (vw / 2 - 0.6, vw / 2 + 0.6)})
    tank_hooks(g, (P, N))
    hook(L, g['buses']['VTUNE'], *st['VT'])

    # Side straps (M4) from y = -2.0 (EXACT v4 pins!)
    tops = {'VSS': rows['CB'] + 11.0, 'VT': rows['V'] + 9.0, 'TS': rows['CB'] + 9.0,
            'VDDC': rows['H'] + hw / 2 + 3.5, 'VDD': rows['H'] + hw + 5.5,
            'CMLSEL': rows['H'] + hw + 5.5, 'IBIAS': rows['T2'] + tw + 4.5}
    for k, (x, w) in st.items():
        L.rect('metal4', x - w / 2, -2.0, x + w / 2, tops[k])
    # Parallel M5 directly over side VDD strap (x=77.4, w=1.4 -> ZERO crossing of IP/IN!)
    vx, vw_ = st['VDD']
    L.rect('metal5', vx - vw_ / 2, -1.0, vx + vw_ / 2, tops['VDD'])
    L.varea(4, vx - vw_ / 2 + 0.1, -0.8, vx + vw_ / 2 - 0.1, tops['VDD'] - 0.2)
    # Non-crossing EXTRA_TS: y=0.0 .. n_ts_top (never crosses N's top P bus or CA/CB!)
    for ex, ew in EXTRA_TS:
        L.rect('metal4', ex - ew / 2, 0.0, ex + ew / 2, n_ts_top + 0.2)
    # Non-crossing EXTRA_VDDC: p_vddc_bot .. h_vddc_top (only spans P->H, never crosses P's bottom N bus!)
    for ex, ew in EXTRA_VDDC:
        L.rect('metal4', ex - ew / 2, p_vddc_bot - 0.2, ex + ew / 2, h_vddc_top + 0.2)
    # Non-crossing EXTRA_VSS: y=0.0 .. t2_top_tap + 0.2 (only in T1/T2, tied to side VSS via M5 bar at y=7..10!)
    for ex, ew in EXTRA_VSS:
        L.rect('metal4', ex - ew / 2, 0.0, ex + ew / 2, t2_top_tap + 0.2)
    vss_xs = [st['VSS'][0]] + [ex for ex, _ in EXTRA_VSS]
    L.rect('metal5', min(vss_xs) - 0.5, 7.0, max(vss_xs) + 1.0, 10.0)
    for ex, ew in EXTRA_VSS:
        L.varea(4, ex - ew / 2 + 0.1, 7.1, ex + ew / 2 - 0.1, 9.9)
    L.varea(4, st['VSS'][0] - st['VSS'][1] / 2 + 0.1, 7.1, st['VSS'][0] + st['VSS'][1] / 2 - 0.1, 9.9)

    via3_on(L, st['VSS'][0], st['VSS'][1], tops['VSS'] - 1.0, tops['VSS'])
    L.rect('metal3', st['VSS'][0] - 0.5, tops['VSS'] - 1.0, st['VSS'][0] + 0.5, tops['VSS'])

    lab = {'VSS': 'VSS', 'VT': 'VTUNE', 'TS': TS, 'VDDC': VDDC, 'VDD': 'VDD', 'CMLSEL': 'CMLSEL', 'IBIAS': 'IBIAS'}
    sfx = '_' + core
    for k, (x, w) in st.items():
        nm = lab[k] if k in ('TS', 'VDDC', 'VSS') else lab[k] + sfx
        L.label(nm, 'metal4', x, -1.6)
    for n, x in out['edge'].items():
        if n != 'VSS': L.label(n + sfx, 'metal3', x, -1.6)
    for net, xl in bus.items():
        L.label(net, 'metal5', xl[0], out['bank_top'] + (1.0 if net == P else 7.0))

    out['rows'] = rows
    out['bank'] = dict(y=bank_y, top=bank_top, cols=xs)
    return out

def ref_netlist(cell='pt_lc_qvco_rf', split=True):
    lines = [f'* {cell}: v5 LVS reference']
    sfx = lambda c: ('_' + c) if split else ''
    k = 0
    def dev(s):
        nonlocal k; k += 1; lines.append(f'X{k} ' + s)
    assign = {0: 'B3', 1: 'B2', 2: 'B3', 3: 'B1', 4: 'B3', 5: 'B2', 6: 'B3', 7: 'EMPTY',
              8: 'B3', 9: 'B2', 10: 'B3', 11: 'B0', 12: 'B3', 13: 'B2', 14: 'B3', 15: 'B1'}
    for c, o in (('I', 'Q'), ('Q', 'I')):
        P, N, OP, ON, TS, VC = c + 'P', c + 'N', o + 'P', o + 'N', 'TS' + c, 'VDDC' + c
        VSS, VDD, IB, CS, VT = 'VSS', 'VDD' + sfx(c), 'IBIAS' + sfx(c), 'CMLSEL' + sfx(c), 'VTUNE' + sfx(c)
        for _ in range(2 * D['tail_f']): dev(f"{TS} {IB} {VSS} {VSS} nfet_03v3 w={D['tail_w']}u l={D['tail_l']}u")
        for _ in range(D['nn']):
            dev(f"{P} {N} {TS} {VSS} nfet_03v3 w={D['wf_n']}u l=0.28u")
            dev(f"{N} {P} {TS} {VSS} nfet_03v3 w={D['wf_n']}u l=0.28u")
        gpd, gnd = (ON, OP) if c == 'I' else (OP, ON)
        for _ in range(D['ncp']):
            dev(f"{P} {gpd} {TS} {VSS} nfet_03v3 w={D['wf_cp']}u l=0.28u")
            dev(f"{N} {gnd} {TS} {VSS} nfet_03v3 w={D['wf_cp']}u l=0.28u")
        for _ in range(D['np']):
            dev(f"{P} {N} {VC} {VC} pfet_03v3 w={D['wf_p']}u l=0.28u")
            dev(f"{N} {P} {VC} {VC} pfet_03v3 w={D['wf_p']}u l=0.28u")
        for _ in range(D['hdr_f']): dev(f"{VC} {CS} {VDD} {VDD} pfet_03v3 w={D['hdr_w']}u l=0.28u")
        for _ in range(D['var_f']):
            dev(f"{P} {VT} cap_nmos_03v3_b c_width={D['var_w']}u c_length={D['var_l']}u")
            dev(f"{N} {VT} cap_nmos_03v3_b c_width={D['var_w']}u c_length={D['var_l']}u")
        for i in range(16):
            bn = assign[i]
            if bn == 'EMPTY': continue
            x, y = f'X{c}{i}', f'Y{c}{i}'
            m = D['mim']
            dev(f"{P} {x} cap_mim_2f0_m4m5_noshield c_width={m}u c_length={m}u")
            dev(f"{N} {y} cap_mim_2f0_m4m5_noshield c_width={m}u c_length={m}u")
            b = bn + sfx(c)
            dev(f"{VSS} {b} {x} {VSS} nfet_03v3 w={D['sw_w']}u l=0.28u")
            dev(f"{y} {b} {VSS} {VSS} nfet_03v3 w={D['sw_w']}u l=0.28u")
            for j in range(D['sw_f']): dev(f"{x} {b} {y} {VSS} nfet_03v3 w={D['sw_w']}u l=0.28u")
    body = '\n'.join(lines[1:])
    nets = set()
    for ln in lines[1:]: nets.update(ln.split()[1:5])
    keep = sorted(n for n in nets if not n.startswith(('X', 'Y')) and '=' not in n and not n.endswith(('fet_03v3', '_b', 'noshield')))
    return lines[0] + f"\n.subckt {cell} " + ' '.join(keep) + '\n' + body + '\n.ends\n'

def build_and_extract(tag='v5b'):
    work = WORK / ('rf_' + tag)
    if work.exists(): shutil.rmtree(work)
    work.mkdir(parents=True)
    mt = ['crashbackups stop', 'units internal',
          f"set c [magic::gencell_makecell gf180mcu::cap_mim_2p0fF w {D['mim']} l {D['mim']}]",
          'load $c', 'save mimu', 'quit -noprompt']
    (work / 'mim.tcl').write_text('\n'.join(mt) + '\n')
    run_magic(work, 'mim.tcl')
    L = XF(); L.auto_port = True; info = {}
    for core, (ox, sx) in (('I', (0.0, 1)), ('Q', (OXQ, -1))):
        L.ox, L.sx = ox, sx
        info[core] = core_layout(L, core)
    (work / 'layout.tcl').write_text(R.magic_script('pt_lc_qvco_rf', L.cmds))
    run_magic(work, 'layout.tcl')
    (work / 'drc.tcl').write_text(R.drc_script('pt_lc_qvco_rf'))
    run_magic(work, 'drc.tcl')
    drc_txt = (work / 'drc-count.txt').read_text().strip()
    print(f"[{tag}] DRC: {drc_txt[:300]}")
    ext = ['crashbackups stop', 'load pt_lc_qvco_rf', 'select top cell', 'extract all', 'ext2spice lvs',
           'ext2spice -o pt_lc_qvco_rf.lvs.spice', 'quit -noprompt']
    (work / 'ext.tcl').write_text('\n'.join(ext) + '\n')
    run_magic(work, 'ext.tcl')
    (work / 'ref.spice').write_text(ref_netlist())
    lvs = run_netgen(work, 'pt_lc_qvco_rf.lvs.spice', 'pt_lc_qvco_rf', 'ref.spice', 'pt_lc_qvco_rf')
    print(f"[{tag}] LVS: {lvs}")
    rc_tcl = """crashbackups stop
load pt_lc_qvco_rf
flatten pt_lc_qvco_rf_flat
load pt_lc_qvco_rf_flat
select top cell
extract do resistance
extract all
ext2sim labels on
ext2sim
extresist tolerance 10
extresist ignore VSS
extresist ignore VDD_I
extresist ignore VDD_Q
extresist all
ext2spice lvs
ext2spice cthresh 0
ext2spice rthresh 0
ext2spice extresist on
ext2spice -o pt_lc_qvco_rf.rc.spice
quit -noprompt
"""
    (work / 'rc.tcl').write_text(rc_tcl)
    run_magic(work, 'rc.tcl')
    (work / 'info.json').write_text(json.dumps(info, indent=1, default=str))
    (work / 'params.json').write_text(json.dumps(D, indent=2))
    return work

if __name__ == '__main__':
    build_and_extract(sys.argv[1] if len(sys.argv) > 1 else 'v5b')
