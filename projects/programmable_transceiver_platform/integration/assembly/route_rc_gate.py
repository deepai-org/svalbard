"""Post-route R/C gate (v2 plan, PDN-18 / INT-39): every protected net of chips/<chip>/route_rc_limits.txt has 0 um of
routed Metal1, no single-cut via, and a resistance below its class limit.
    python3 route_rc_gate.py <run dir> <rf|wired> [--json out.json]
R model (no RCX): the routed DEF wiring of the net as a resistor network (sheet R x length / width per segment, tech-LEF
maximum: Metal1-4 0.09, Metal5 0.06 ohm/sq; 4.5 ohm per via cut, cuts in parallel), plus every drawn strap of place.json
(drawn_straps, r_ohm) as a resistor between its two pins, and the pins of one net on the grid cell (pt_pdn: island bars,
LO island straps, drawn wide metal) taken as one node. R is the effective resistance between two pins (the network
solved, parallel paths count). Pins: the LEF pin rects of the placed blocks (route/../lef, DEF COMPONENTS); a routed
point on a pin rect's layer inside the rect (or a via whose lower landing is inside it) touches the pin.
Limits file, one class per line:   <class> <ohm> <net patterns ...> [key=value ...]
    mode=pairs    (default) the worst pin pair of the net (antenna diodes antd_* are not pins)
    mode=branch   RAIL_* branches: from the rail's switch outputs (VISL pins, in parallel) to each load pin of at least
                  heavy_ma (chips/<chip>/pin_currents.json avg_ma)
    long_um=L long_ohm=R   a pair whose pins are more than L um apart (Manhattan) has limit R
    m1_max=um single_max=n  v2 ratchet (spec/v2-plan.md, coordinator 2026-12-03): a class short of the plan's target is
                  gated at its achieved v2 value (+~10 %) so nothing regresses; default 0 / 0
Exit 1 on any fail (or a protected net missing from the routed DEF).
    --limits <file under chips/<chip>/>   default route_rc_limits.txt (the v2 plan targets: reported, not gating);
    run.sh gates on route_rc_ratchet_v2.txt (one line per net, max of the v1 and v2 builds: no regression)."""
import collections, fnmatch, glob, json, os, re, sys
import numpy as np

RSH = {'Metal1': .09, 'Metal2': .09, 'Metal3': .09, 'Metal4': .09, 'Metal5': .06}
DEFW = {'Metal1': .23, 'Metal2': .28, 'Metal3': .28, 'Metal4': .28, 'Metal5': .44}
R_CUT = 4.5
A = os.path.dirname(os.path.abspath(__file__))


def via_cuts(name):
    m = re.search(r'_(\d)X(\d)', name)
    if m: return int(m.group(1))*int(m.group(2))
    m = re.search(r'_(\d+)CUT', name, re.I)
    return int(m.group(1)) if m else 1


def parse_lef(files):
    """-> {macro: (w, h, {pin: [(layer, x0, y0, x1, y1)]})} (um)"""
    out = {}
    for f in files:
        mac = pin = layer = None; size = (0, 0); pins = {}
        for st in open(f).read().replace(';', ';\n').split('\n'):
            t = st.replace(';', '').split()
            if not t: continue
            if t[0] == 'MACRO': mac = t[1]; pins = {}; size = (0, 0)
            elif t[0] == 'SIZE' and mac: size = (float(t[1]), float(t[3]))
            elif t[0] == 'PIN': pin = t[1]; pins.setdefault(pin, [])
            elif t[0] == 'OBS': pin = None
            elif t[0] == 'LAYER': layer = t[1]
            elif t[0] == 'RECT' and pin: pins[pin].append((layer, *map(float, t[1:5])))
            elif t[0] == 'END' and len(t) > 1 and t[1] == mac: out[mac] = (size[0], size[1], pins); mac = None
            elif t[0] == 'END' and len(t) > 1 and t[1] == pin: pin = None
    return out


def orient(o, x, y):
    return {'N': (x, y), 'S': (-x, -y), 'W': (-y, x), 'E': (y, -x), 'FN': (-x, y), 'FS': (x, -y), 'FW': (y, x), 'FE': (-y, -x)}[o]


def parse_def(deff, want):
    """-> comps {inst: (macro, x, y, orient)}, nets {net: dict(rule, segs [(layer, (x,y), (x,y), w)], vias [(k, (x,y), cuts)])}"""
    ndr = {}; nets = {}; comps = {}; cur = None; rule = None; sect = None; buf = ''
    for l in open(deff):
        s_ = l.strip()
        if s_.startswith('NONDEFAULTRULES'): sect = 'ndr'; continue
        if s_.startswith('END NONDEFAULTRULES'): sect = None; continue
        if s_.startswith('COMPONENTS'): sect = 'comp'; continue
        if s_.startswith('END COMPONENTS'): sect = None; continue
        if sect == 'ndr':
            m = re.match(r'- (\S+)', s_)
            if m: rule = m.group(1); ndr[rule] = {}
            m = re.match(r'\+ LAYER (Metal\d) WIDTH (\d+)', s_)
            if m: ndr[rule][m.group(1)] = int(m.group(2))/1000
            continue
        if sect == 'comp':
            m = re.match(r'- (\S+) (\S+) .*\+ (?:FIXED|PLACED) \( (-?\d+) (-?\d+) \) (\S+)', s_)
            if m: comps[m.group(1)] = (m.group(2), int(m.group(3))/1000, int(m.group(4))/1000, m.group(5))
            continue
        if s_.startswith('NETS '): sect = 'nets'; continue
        if s_.startswith('END NETS'): sect = None; continue
        if sect != 'nets': continue
        m = re.match(r'- (\S+)', s_)
        if m: cur = m.group(1) if m.group(1) in want else None; rule = None; (nets.__setitem__(cur, dict(rule=None, segs=[], vias=[], conn=[])) if cur else None)
        if cur is None: continue
        if m or s_.startswith('('): nets[cur]['conn'] += re.findall(r'\(\s*(\S+)\s+(\S+)\s*\)', (s_[m.end():] if m else s_).split('+')[0])
        m2 = re.search(r'NONDEFAULTRULE (\S+)', s_)
        if m2: nets[cur]['rule'] = m2.group(1)
        t = re.search(r'\b(?:ROUTED|FIXED|COVER|NEW)\s+(Metal\d)\s+(TAPER\s+|TAPERRULE\s+\S+\s+)?(.*)', s_)
        if not t: continue
        ln, taper, rest = t.group(1), bool(t.group(2)), t.group(3)
        if ' RECT ' in ' '+rest: continue      # pin-access patch
        pts = re.findall(r'\(\s*(\S+)\s+(\S+)(?:\s+\S+)?\s*\)', rest); P = []; px = py = None
        for x, y in pts:
            x = px if x == '*' else int(x); y = py if y == '*' else int(y); P.append((x, y)); px, py = x, y
        r_ = nets[cur]['rule']; w = DEFW[ln] if (taper or not r_) else ndr.get(r_, {}).get(ln, DEFW[ln])
        for a, b in zip(P, P[1:]): nets[cur]['segs'].append((ln, a, b, w))
        v = re.search(r'\)\s+((?:HMC_)?Via(\d)\S*)', rest)
        if v and P: nets[cur]['vias'].append((int(v.group(2)), P[-1], via_cuts(v.group(1)), v.group(1)))
    return comps, nets


def pin_rects(comps, lef, inst, pin):
    if inst not in comps or comps[inst][0] not in lef: return []
    mac, px, py, o = comps[inst]; w, h, pins = lef[mac]
    cs = [orient(o, x, y) for x, y in ((0, 0), (w, 0), (0, h), (w, h))]
    ox, oy = px - min(c[0] for c in cs), py - min(c[1] for c in cs)
    out = []
    for ln, x0, y0, x1, y1 in pins.get(pin, []):
        a = orient(o, x0, y0); b = orient(o, x1, y1)
        out.append((ln, min(a[0], b[0])+ox, min(a[1], b[1])+oy, max(a[0], b[0])+ox, max(a[1], b[1])+oy))
    return out


class Net:
    """resistor network of one routed net; nodes (layer, x, y) in DEF units; terminals are extra nodes"""
    def __init__(self, rec):
        self.idx = {}; self.edges = []
        pts = collections.defaultdict(set)
        for ln, a, b, w in rec['segs']: pts[ln].update((a, b))
        for k, p, c, _ in rec['vias']: pts[f'Metal{k}'].add(p); pts[f'Metal{k+1}'].add(p)
        for ln, a, b, w in rec['segs']:
            on = sorted([p for p in pts[ln] if min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
                         and (a[0] == b[0] == p[0] or a[1] == b[1] == p[1])])
            for p, q in zip(on, on[1:]):
                L = (abs(p[0]-q[0])+abs(p[1]-q[1]))/1000
                self.add((ln, *p), (ln, *q), max(RSH[ln]*L/max(w, 1e-3), 1e-6))
        for k, p, c, _ in rec['vias']: self.add((f'Metal{k}', *p), (f'Metal{k+1}', *p), R_CUT/c)

    def node(self, k):
        if k not in self.idx: self.idx[k] = len(self.idx)
        return self.idx[k]

    def add(self, a, b, r): self.edges.append((self.node(a), self.node(b), r))

    def attach(self, term, rects, r=1e-4):
        """join term to every routed node inside one of rects (same layer; a via's lower landing counts)"""
        hit = 0
        for k in list(self.idx):
            if not isinstance(k, tuple) or len(k) != 3: continue
            ln, x, y = k
            for rl, x0, y0, x1, y1 in rects:
                if rl == ln and x0*1000-1 <= x <= x1*1000+1 and y0*1000-1 <= y <= y1*1000+1: self.add(term, k, r); hit += 1; break
        return hit

    def solve(self):
        n = len(self.idx); G = np.zeros((n, n))
        for a, b, r in self.edges:
            g = 1/r; G[a, a] += g; G[b, b] += g; G[a, b] -= g; G[b, a] -= g
        # connected components (an open net gives infinite R between its pieces)
        par = list(range(n))
        def f(i):
            while par[i] != i: par[i] = par[par[i]]; i = par[i]
            return i
        for a, b, r in self.edges: par[f(a)] = f(b)
        self.comp = [f(i) for i in range(n)]; self.G = G; self.Linv = {}

    def R(self, a, b):
        ia, ib = self.idx.get(a), self.idx.get(b)
        if ia is None or ib is None or self.comp[ia] != self.comp[ib]: return float('inf')
        c = self.comp[ia]
        if c not in self.Linv:
            m = [i for i in range(len(self.comp)) if self.comp[i] == c]
            self.Linv[c] = (m, {v: j for j, v in enumerate(m)}, np.linalg.pinv(self.G[np.ix_(m, m)]))
        m, pos, Li = self.Linv[c]; i, j = pos[ia], pos[ib]
        return float(Li[i, i] + Li[j, j] - 2*Li[i, j])


def load_limits(chip, fn='route_rc_limits.txt'):
    out = []
    for l in open(f'{A}/../chips/{chip}/{fn}'):
        l = l.split('#')[0].split()
        if not l: continue
        kv = dict(t.split('=', 1) for t in l[2:] if '=' in t)
        out.append(dict(cls=l[0], ohm=float(l[1]), pats=[t for t in l[2:] if '=' not in t], **kv))
    return out


def main():
    run, chip = sys.argv[1], sys.argv[2]
    deff = f'{run}/route/routed.def'
    lfile = sys.argv[sys.argv.index('--limits')+1] if '--limits' in sys.argv else 'route_rc_limits.txt'
    lim = load_limits(chip, lfile)
    place = json.load(open(f'{run}/place.json'))
    allnets = json.load(open(f'{run}/nets.json'))
    names = set(re.findall(r'^\s*- (\S+)', open(deff).read(), re.M))
    names |= set(allnets)
    names |= {x['net'] for x in place.get('routed_straps', []) if 'skipped' not in x and 'error' not in x}      # nets joined by straps alone leave the DEF
    # drawn straps: (net, (inst, pin), (inst, pin), r)
    straps = [s for s in place.get('drawn_straps', []) if 'error' not in s]
    from_common = {}
    try:
        sys.path.insert(0, A); import common as C
        for s in C.DRAWN_STRAPS.get(chip, []): from_common.setdefault(s['net'], []).append(s)
    except Exception: pass
    prot = {}
    for L in lim:
        for n in sorted(names):
            if any(fnmatch.fnmatchcase(n, p) for p in L['pats']) and n not in prot: prot[n] = L
    comps, nets = parse_def(deff, set(prot))
    lef = parse_lef(glob.glob(f'{run}/lef/*.lef'))
    pc = json.load(open(f'{A}/../chips/{chip}/pin_currents.json'))['rows']
    res = []; fail = 0
    for n, L in sorted(prot.items(), key=lambda e: (e[1]['cls'], e[0])):
        rec = nets.get(n)
        rst = [x for x in place.get('routed_straps', []) if x['net'] == n and 'skipped' not in x and 'error' not in x]      # skipped: routed instead
        if rec is None and rst: rec = dict(rule=None, segs=[], vias=[], conn=[])      # joined by its straps alone (not routed)
        if rec is None: res.append(dict(net=n, cls=L['cls'], ok=False, why='not in routed DEF')); fail += 1; continue
        m1_dbu = sum(abs(a[0]-b[0])+abs(a[1]-b[1]) for ln, a, b, w in rec['segs'] if ln == 'Metal1')
        m1 = m1_dbu / 1000
        single = sum(1 for k, p, c, nm in rec['vias'] if c < 2)
        g = Net(rec)
        # v4 Item 0: router may feed through an antenna diode's Metal2 pin rect (entering one side, exiting another without
        # a DEF wire bridging across the pin). Bridge routed nodes touching the same antd_* pin rect (0.8x0.8 um M2 ~0.09 ohm),
        # while keeping antd_* excluded from functional endpoint pins below.
        for i, p in rec['conn']:
            if i.startswith('antd_'):
                ar = pin_rects(comps, lef, i, p)
                if ar: g.attach(('ANTD', i, p), ar, r=0.045)
        pins = [(i, p) for i, p in rec['conn'] if not i.startswith('antd_') and i != 'PIN']
        pins = [('pdn', '*') if i == 'pdn' else (i, p) for i, p in pins]; pins = list(dict.fromkeys(pins))
        # drawn straps take their first pin off the routed net: put it back as a terminal
        for s in from_common.get(n, []):
            for e in (tuple(s['a']), tuple(s['b'])):
                if e not in pins: pins.append(e)
        # routed straps (common.ROUTED_STRAPS): both pins left the routed net; the strap is a pdn pin of the net
        for x in rst:
            for e in [tuple(x['a'])] + ([tuple(x['b'])] if x['b'] != 'bar' and not x.get('near') else [('pdn', '*')]):
                if e not in pins: pins.append(e)
        T = {}; nohit = []
        for i, p in pins:
            t = ('T', i, p)
            if i == 'pdn': t = ('T', 'pdn', '*')      # one node for the grid cell's own metal of this net (bars, islands)
            rects = pin_rects(comps, lef, i, p) if i != 'pdn' else [r for i2, p2 in rec['conn'] if i2 == 'pdn' for r in pin_rects(comps, lef, i2, p2)]
            hit = g.attach(t, rects)
            g.node(t)
            if not hit and not any(e == (i, p) for s in from_common.get(n, []) for e in (tuple(s['a']), tuple(s['b']))) \
               and not any(e == (i, p) for x in rst for e in [tuple(x['a'])] + ([tuple(x['b'])] if x['b'] != 'bar' and not x.get('near') else [])) and i != 'pdn': nohit.append(f'{i}.{p}')
            T[(i, p)] = (t, rects)
        for s, sp in zip(from_common.get(n, []), [x for x in straps if x['net'] == n]):
            g.add(T[tuple(s['a'])][0], T[tuple(s['b'])][0], sp['r_ohm'])
        for x in rst:
            # the net's pdn node stands for its drawn metal (bar, straps): a strap onto the bar, near a Metal3 pin (the router
            # hooks that pin to the strap) or onto an earlier strap of the net is a resistor from pin a to that node; a strap
            # between two pins is two halves through the node (a routed hook onto the strap lands mid-way, error <= R/2)
            if x['b'] == 'bar' or x.get('near') or not x.get('on_pin_b', True): g.add(T[tuple(x['a'])][0], ('T', 'pdn', '*'), x['r_ohm'])
            else:
                g.add(T[tuple(x['a'])][0], ('T', 'pdn', '*'), x['r_ohm']/2); g.add(('T', 'pdn', '*'), T[tuple(x['b'])][0], x['r_ohm']/2)
        g.solve()
        def ctr(e):
            r = T[e][1]
            return (sum(x[1]+x[3] for x in r)/2/len(r), sum(x[2]+x[4] for x in r)/2/len(r)) if r else None
        pairs = []; bad = []
        if L.get('mode') == 'branch':
            hv = float(L.get('heavy_ma', 5))
            src = [e for e in T if any(r['inst'] == e[0] and r['pin'] == e[1] and r['net'] == n for r in pc) and e[1] == 'VISL']
            loads = [e for e in T if e not in src and any(r['inst'] == e[0] and r['pin'] == e[1] and r['net'] == n and r['avg_ma'] >= hv for r in pc)]
            if not src: src = [e for e in T if e[0] == 'pdn']      # switch output hooked to the rail's bar: the bar is the source
            loads = [e for e in loads if T[e][0] not in [T[s_][0] for s_ in src]]
            if src:
                S = ('T', 'src', '*'); g.edges += [(g.node(S), g.node(T[e][0]), 1e-6) for e in src]; g.solve()
                pairs = [(('src', '*'), e, g.R(S, T[e][0])) for e in loads]
            else: bad.append('no source (VISL pin or grid bar) on the routed rail')
        else:
            ks = [k for k in T if k[0] != 'pdn']
            pairs = [(a, b, g.R(T[a][0], T[b][0])) for i, a in enumerate(ks) for b in ks[i+1:] if T[a][0] != T[b][0]]
        worst = None
        for a, b, r in pairs:
            ca, cb = (ctr(a) if a[0] != 'src' else None), ctr(b)
            d = abs(ca[0]-cb[0])+abs(ca[1]-cb[1]) if ca and cb else 0
            lim_ = float(L['long_ohm']) if 'long_um' in L and d > float(L['long_um']) else L['ohm']
            if worst is None or r/lim_ > worst[2]/worst[3]: worst = (a, b, r, lim_, d)
        if m1 > float(L.get('m1_max', 0)): bad.append(f'Metal1 {m1:.1f} um > {L.get("m1_max", 0)}')
        if single > int(L.get('single_max', 0)): bad.append(f'{single} single-cut via(s) > {L.get("single_max", 0)}')
        if nohit: bad.append('pin(s) not reached: ' + ' '.join(nohit))
        if worst and not worst[2] < worst[3]: bad.append(f'R {worst[2]:.1f} ohm >= {worst[3]:g} ({worst[0][0]}.{worst[0][1]} - {worst[1][0]}.{worst[1][1]})')
        if not pairs and L.get('mode') == 'branch': pass
        elif not pairs: bad.append('no pin pair')
        ok = not bad; fail += not ok
        res.append(dict(net=n, cls=L['cls'], ok=ok, r_ohm=None if not worst else round(worst[2], 2), limit=None if not worst else worst[3],
                        m1_um=round(m1, 1), single_cut=single, why='; '.join(bad),
                        branches=[dict(load=f'{b[0]}.{b[1]}', r=round(r, 2)) for a, b, r in pairs] if L.get('mode') == 'branch' else None))
        if '--full-precision' in sys.argv:
            res[-1].update(r_ohm=worst[2] if worst else None, m1_um=m1, unreached_pins=nohit)
    for r in res:
        print(f"  {'ok  ' if r['ok'] else 'FAIL'} {r['cls']:10s} {r['net']:14s} R {r.get('r_ohm')!s:>8} / {r.get('limit')!s:6} M1 {r.get('m1_um', '-')!s:>6} 1cut {r.get('single_cut', '-')!s:>3}  {r['why']}")
    if '--json' in sys.argv: json.dump(res, open(sys.argv[sys.argv.index('--json')+1], 'w'), indent=1)
    print(f'ROUTE RC GATE {"FAIL" if fail else "PASS"}: {fail} of {len(res)} protected nets fail ({chip}, {lfile})')
    sys.exit(1 if fail else 0)


if __name__ == '__main__':
    main()
