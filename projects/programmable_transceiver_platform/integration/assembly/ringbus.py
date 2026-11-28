#!/usr/bin/env python3
"""ringbus.py <rf|wired> <place run dir> [--out report.md] [--gate]  |  ringbus.py --selftest

Provider pad-ring supply bus check (debug_pads, host): the IO cells' DVDD / DVSS buses, fed from the bond pads of the
supply cells (gf180mcu_fd_io__dvdd / __dvss), carry the IO cells' driver current along the ring. Per bus net:
  * bus cross-section from the PDK IO cell GDS (gf180mcu_fd_io__bi_24t): every Metal3/4/5 band labelled DVDD (DVSS) at
    the cell's side edge, height per band; conductance per um = sum h / Rs, capacity = sum h x J (MANDATE 2 limits:
    Metal1-4 20.9, Metal5 45 mA/um).
  * ring: the IO cells of pads.json in perimeter order (cell centres; corners assumed to carry the buses, length =
    Manhattan distance between neighbours). Sources: supply cells of that bus, ideal (0 V) at their bond pad; the core
    grid stubs (DVDD = VDD, DVSS = VSS here) are ignored, which is pessimistic. Loads: pin_currents.json avg_ma of
    debug_pads and host (VDD on DVDD, VSS on DVSS), spread evenly over the instance's bond sites (bond_map.txt).
  * results: per segment current vs capacity; per load cell the drop vs 50 mV (ring-bus limit, see DROP_MV); per source the
    current into the bus vs its Via cuts inside the bus bands (5.6 mA per cut, cuts of the supply cell between band layers).
The M1 / M2 parts of the buses are not counted (pessimistic). The IO library's own internal metal is not checked."""
import sys, os, json, math, re
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = '/repo' if os.path.isdir('/repo/projects') else os.path.abspath(os.path.join(HERE, '../../../..'))
INT = os.path.join(REPO, 'projects/programmable_transceiver_platform/integration')
K = 10.0
J = {'Metal3': 2.09*K, 'Metal4': 2.09*K, 'Metal5': 4.5*K}
RS = {'Metal3': 0.090, 'Metal4': 0.090, 'Metal5': 0.060}       # ohm/sq (tech LEF, as hook_em.py)
V_CUT = 0.56*K
# Ring-bus IR limit 50 mV (coordinator 2026-11-28): the pad-ring DVDD / DVSS buses feed the IO cells (bi_24t drivers /
# receivers), whose supply tolerance is a wide 3.3 V I/O window; the 10 mV per-connection rule is the core-grid budget share
# (spec/power-delivery.md) and does not apply to the ring. 50 mV is well inside the IO cells' tolerance.
DROP_MV = 50.0
IO_GDS = '/foss/pdks/gf180mcuD/libs.ref/gf180mcu_fd_io/gds/gf180mcu_fd_io.gds'
LAY = {'Metal3': 42, 'Metal4': 46, 'Metal5': 81}; VIAS = {'Via3': 40, 'Via4': 41}
SRC = {'DVDD': 'gf180mcu_fd_io__dvdd', 'DVSS': 'gf180mcu_fd_io__dvss'}
NETOF = {'VDD': 'DVDD', 'VSS': 'DVSS'}


def bus_bands():
    """{'DVDD': [(layer, h um)], 'DVSS': [...]} and {'DVDD': cuts in the dvdd cell's DVDD bands, ...} from the PDK GDS"""
    import klayout.db as db
    ly = db.Layout(); ly.read(IO_GDS)
    c = ly.cell('gf180mcu_fd_io__bi_24t'); out = {'DVDD': [], 'DVSS': []}
    for ln, l in LAY.items():
        r = db.Region(c.begin_shapes_rec(ly.layer(l, 0))).merged()
        seen = set()
        for s in c.shapes(ly.layer(l, 10)).each():
            if not s.is_text() or s.text.string not in out: continue
            p = s.text.trans.disp
            for poly in r.interacting(db.Region(db.Box(p.x-5, p.y-5, p.x+5, p.y+5))).each():
                b = poly.bbox()
                if (ln, b.bottom, b.top) in seen: continue
                seen.add((ln, b.bottom, b.top))
                # band height at the cell's side edge (the cross-section the ring current passes)
                edge = (db.Region(poly) & db.Region(db.Box(p.x-200, b.bottom, p.x+200, b.top))).merged()
                h = sum(q.bbox().height() for q in edge.each())/1000.0
                if h > 0: out[s.text.string].append((ln, h))
    cuts = {}
    for net, cn in SRC.items():
        cs = ly.cell(cn); band = db.Region()
        for ln, l in LAY.items():
            r = db.Region(cs.begin_shapes_rec(ly.layer(l, 0))).merged()
            for s in cs.shapes(ly.layer(l, 10)).each():
                if s.is_text() and s.text.string == net:
                    p = s.text.trans.disp; band += r.interacting(db.Region(db.Box(p.x-5, p.y-5, p.x+5, p.y+5)))
        n = 0
        for v, l in VIAS.items():
            n_ = db.Region(cs.begin_shapes_rec(ly.layer(l, 0))) & band.merged()
            n += n_.count()
        cuts[net] = n
    return out, cuts


def solve(order, length, src, load):
    """1-D ring ladder. order: node ids around the ring; length[i] um from node i to i+1 (cyclic); src: set of source
    nodes (0 V); load: node -> mA. Returns (V mV per node, I mA per segment i->i+1) for a bus of resistance per um rpu
    (applied by the caller: lengths here are ohms already)."""
    import numpy as np
    n = len(order); idx = {k: i for i, k in enumerate(order)}
    free = [i for i in range(n) if order[i] not in src]
    if not free: return {k: 0.0 for k in order}, [0.0]*n
    if not src: raise ValueError('no source on the bus')
    fi = {i: k for k, i in enumerate(free)}
    A = np.zeros((len(free), len(free))); b = np.zeros(len(free))
    for i in range(n):
        j = (i+1) % n; g = 1.0/max(length[i], 1e-9)
        for a_, c_ in ((i, j), (j, i)):
            if a_ in fi:
                A[fi[a_], fi[a_]] += g
                if c_ in fi: A[fi[a_], fi[c_]] -= g
    for k, ma in load.items():
        i = idx[k]
        if i in fi: b[fi[i]] -= ma          # current drawn out of the node: V negative (drop), mA x ohm = mV
    x = np.linalg.solve(A, b) if len(free) else []
    V = [0.0]*n
    for i, k in fi.items(): V[i] = x[k]
    I = [(V[i]-V[(i+1) % n])/max(length[i], 1e-9) for i in range(n)]
    return {order[i]: V[i] for i in range(n)}, I


def check_bus(bands, cuts, order, pos_len_um, srcs, loads):
    """-> (ok, lines). bands [(layer, h)], pos_len_um per segment, srcs set, loads {node: mA}"""
    gpu = sum(h/RS[ln] for ln, h in bands)              # 1/ohm per um... conductance x length: R = L / gpu
    cap = sum(h*J[ln] for ln, h in bands)
    R = [L/gpu if gpu > 0 else 1e9 for L in pos_len_um]
    V, I = solve(order, R, srcs, loads)
    bad = []; lines = []
    imax = max((abs(x) for x in I), default=0.0)
    if imax > cap: bad.append(f'segment current {imax:.1f} mA > bus capacity {cap:.1f} mA')
    for k, ma in loads.items():
        if ma > 0 and -V[k] > DROP_MV: bad.append(f'{k}: drop {-V[k]:.1f} mV > {DROP_MV} mV')
    # source current = sum of currents of its two segments
    n = len(order); idx = {k: i for i, k in enumerate(order)}
    for s in srcs:
        i = idx[s]; isrc = I[i] - I[(i-1) % n]          # out of the node into both segments
        if isrc > cuts*V_CUT: bad.append(f'source {s}: {isrc:.1f} mA > {cuts} cuts x {V_CUT} mA')
    worst = max(loads, key=lambda k: -V[k]) if loads else None
    lines.append(f'bus capacity {cap:.0f} mA, R {1000/gpu:.3f} mohm/um, max segment {imax:.1f} mA, worst load drop '
                 + (f'{-V[worst]:.2f} mV at {worst}' if worst else 'n/a'))
    return not bad, lines + bad


def ring(chip, rundir):
    P = json.load(open(os.path.join(rundir, 'pads.json')))['io']
    bond = {}
    for l in open(os.path.join(INT, f'chips/{chip}/bond_map.txt')):
        if l.startswith('#') or not l.strip(): continue
        f = l.split(); bond[f[0]] = (f[2], f[3])
    rows = json.load(open(os.path.join(INT, f'chips/{chip}/pin_currents.json')))['rows']
    cur = {}
    for r in rows:
        if r['inst'] in ('debug_pads', 'host') and r['pin'] in ('VDD', 'VSS'): cur[(r['inst'], r['pin'])] = r['avg_ma']
    xs = [v['bbox'] for v in P.values()]; X0 = min(b[0] for b in xs); X1 = max(b[2] for b in xs); Y0 = min(b[1] for b in xs); Y1 = max(b[3] for b in xs)
    def s_of(b):            # perimeter coordinate, clockwise from the south-west corner
        cx, cy = (b[0]+b[2])/2, (b[1]+b[3])/2
        d = {'W': cx-X0, 'N': Y1-cy, 'E': X1-cx, 'S': cy-Y0}; e = min(d, key=d.get)
        W_, H_ = X1-X0, Y1-Y0
        return {'W': cy-Y0, 'N': H_+(cx-X0), 'E': H_+W_+(Y1-cy), 'S': 2*H_+W_+(X1-cx)}[e], (cx, cy)
    order = sorted(P, key=lambda k: s_of(P[k]['bbox'])[0])
    cen = {k: s_of(P[k]['bbox'])[1] for k in order}
    seg = [abs(cen[order[i]][0]-cen[order[(i+1) % len(order)]][0]) + abs(cen[order[i]][1]-cen[order[(i+1) % len(order)]][1]) for i in range(len(order))]
    bands, cuts = bus_bands()
    res = {}
    for pin, net in (('VDD', 'DVDD'), ('VSS', 'DVSS')):
        srcs = {k for k in order if P[k]['cell'] == SRC[net]}
        loads = {}
        for inst in ('debug_pads', 'host'):
            sites = [k for k in order if bond.get(k, ('', ''))[1] == inst]
            for k in sites: loads[k] = loads.get(k, 0.0) + cur.get((inst, pin), 0.0)/max(1, len(sites))
        ok, lines = check_bus(bands[net], cuts[net], order, seg, srcs, loads)
        dbg = {k: loads[k] for k in loads if bond.get(k, ('', ''))[1] == 'debug_pads'}
        res[net] = dict(ok=ok, lines=lines, sources=len(srcs), debug_sites=sorted(dbg), debug_mA=round(sum(dbg.values()), 2),
                        host_mA=round(sum(loads.values())-sum(dbg.values()), 2), bands=bands[net], cuts=cuts[net])
    return res


def selftest():
    """must-fail cases on the solver/check with a synthetic bus (10 um Metal5, 100 um pitch, 8 cells, 1 source)"""
    bands = [('Metal5', 10.0)]; order = [f'c{i}' for i in range(8)]; seg = [100.0]*8; src = {'c0'}
    cases = [('known-good: 5 mA at the next cell', {'c1': 5.0}, 100, True),
             ('over capacity: 900 mA (cap 450)', {'c4': 900.0}, 1000, False),
             ('IR: 200 mA four cells away (240 mV > 50)', {'c4': 200.0}, 1000, False),
             ('IR just over the limit: 45 mA four cells away (54 mV)', {'c4': 45.0}, 1000, False),
             ('IR just under the limit: 40 mA four cells away (48 mV)', {'c4': 40.0}, 1000, True),
             ('too few source cuts: 60 mA through 5 cuts', {'c1': 60.0}, 5, False),
             ('no source on the bus', {'c1': 1.0}, 100, False)]
    nf = 0
    for name, ld, cu, want in cases:
        try: ok, lines = check_bus(bands, cu, order, seg, set() if 'no source' in name else src, ld)
        except ValueError as e: ok, lines = False, [str(e)]
        st = 'pass' if ok == want else 'BROKEN'; nf += st != 'pass'
        print(f'{st:6s} {name}: {"OK" if ok else "FAIL"} ({"; ".join(lines)})')
    # known answer: 1 mA at c1, 100 um of 10 um Metal5 at 0.06 ohm/sq both ways round (100 vs 700 um) -> 0.6 || 4.2 ohm
    V, I = solve(order, [L/(10/0.06) for L in seg], src, {'c1': 1.0})
    ka = -V['c1']; exp = 1.0*(0.6*4.2/(0.6+4.2))
    st = 'pass' if abs(ka-exp) < 1e-6 else 'BROKEN'; nf += st != 'pass'
    print(f'{st:6s} known answer drop {ka:.4f} mV (expect {exp:.4f})')
    print('selftest', 'OK' if nf == 0 else f'FAILED {nf}'); return nf == 0


if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == '--selftest': sys.exit(0 if selftest() else 1)
    if len(a) < 2: print(__doc__); sys.exit(2)
    r = ring(a[0], a[1]); txt = [f'# Pad-ring supply bus, pt_{a[0]}', '', f'Run `{a[1]}`. Generated by integration/assembly/ringbus.py.', '']
    for net, v in r.items():
        txt.append(f"## {net}: {'OK' if v['ok'] else 'FAIL'}")
        txt.append(f"Sources {v['sources']} supply cells; Via3/4 cuts in the supply cell's {net} bands {v['cuts']}; bands {v['bands']}")
        txt.append(f"Loads: debug_pads {v['debug_mA']} mA on {', '.join(v['debug_sites'])}; host {v['host_mA']} mA")
        txt += ['- ' + l for l in v['lines']] + ['']
    t = '\n'.join(txt)+'\n'
    if '--out' in a: open(a[a.index('--out')+1], 'w').write(t)
    print(t)
    sys.exit(1 if '--gate' in a and not all(v['ok'] for v in r.values()) else 0)
