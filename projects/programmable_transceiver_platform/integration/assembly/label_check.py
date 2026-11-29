#!/usr/bin/env python3
# Port-label check (publish gate; KLayout python):  klayout -b -r label_check.py -rd root=<repo> -rd masters=<masters.json>[,..]
#                                                   [-rd only=<key,..>] [-rd out=<json>]
# The chip abstract (kl_abstract.py) makes a pin from EVERY top-cell label (metal under the label), and an extractor
# drives a net from the label it picks, so a stale label away from the real pin can mislead both (RFT-07: rfdriver kept
# pre-publish VSS / VDD labels 87 um from its pins; the old R+C view was fed from there, +0.6 dB).
# Rules, per block top cell, labels on the Metal1-5 label layers (purpose 10) of nets that are LEF pins:
#   with a published LEF next to the GDS (<stem>.lef or <cell>.lef):
#     OFF_PIN   a label of port P not inside any LEF PIN P rect on its layer (LEF frame = GDS bbox lower-left, + ORIGIN)
#     NO_LABEL  a LEF pin with no label on it (the abstract would not see it)
#   without a LEF (pins come from the labels themselves):
#     SPLIT     same-name labels more than 25 um apart on DISCONNECTED metal (same-name sites joined by one metal net
#               are listed as EXEMPT with the reason); and, for every block, different port names on one metal net
#               (Magic extresist divides that net's R by the name count). Metal-only connectivity: a spiral inductor or a
#               metal resistor joins its terminals, so A+B on an inductor is listed and needs the owner's look. Formerly: labels of one net more than 25 um apart (each becomes a chip pin site and a possible extraction port;
#               one is stale unless the block really has several pin sites; listed for review)
# Exit status 1 when any OFF_PIN / NO_LABEL exists (SPLIT is reported, not gating: multi-site pins are legal).
import json, os, re, sys, collections
import klayout.db as db
root = os.path.abspath(globals().get('root', '.')); masters = globals().get('masters', '')
only = set(x for x in globals().get('only', '').split(',') if x); out = globals().get('out', '')
METALS = [('Metal1', (34, 0), (34, 10)), ('Metal2', (36, 0), (36, 10)), ('Metal3', (42, 0), (42, 10)),
          ('Metal4', (46, 0), (46, 10)), ('Metal5', (81, 0), (81, 10))]
LEFL = {'Metal1': 'Metal1', 'Metal2': 'Metal2', 'Metal3': 'Metal3', 'Metal4': 'Metal4', 'Metal5': 'Metal5',
        'met1': 'Metal1', 'met2': 'Metal2', 'met3': 'Metal3', 'met4': 'Metal4', 'met5': 'Metal5'}


def lef_pins(path):
    t = open(path).read(); pins = collections.defaultdict(list); org = (0.0, 0.0)
    m = re.search(r'^\s*ORIGIN\s+([-\d.]+)\s+([-\d.]+)', t, re.M)
    if m: org = (float(m.group(1)), float(m.group(2)))
    cur = layer = None
    for l in t.splitlines():
        w = l.split()
        if not w: continue
        if w[0] == 'PIN' and len(w) > 1: cur, layer = w[1], None
        elif w[0] == 'END' and cur and len(w) > 1 and w[1] == cur: cur = None
        elif cur and w[0] == 'LAYER': layer = LEFL.get(w[1], w[1])
        elif cur and w[0] == 'RECT' and layer:
            x0, y0, x1, y1 = map(float, w[1:5]); pins[cur].append((layer, (x0, y0, x1, y1)))
    return pins, org


def check(key, gds, cell):
    ly = db.Layout(); ly.read(gds)
    c = ly.cell(cell) if cell and ly.cell(cell) else sorted(ly.top_cells(), key=lambda t: -t.bbox().area())[0]
    b = c.dbbox(); labs = []
    for ln, d, l in METALS:
        li = ly.find_layer(*l)
        if li is None: continue
        for s in c.shapes(li).each():      # top-cell labels: what the chip abstract (kl_abstract.py) turns into pins
            if s.is_text(): labs.append((s.text_string, ln, s.dtext.x, s.dtext.y))
    stem = os.path.splitext(gds)[0]
    lef = next((p for p in (stem + '.lef', os.path.join(os.path.dirname(gds), c.name + '.lef')) if os.path.exists(p)), None)
    rep = dict(gds=os.path.relpath(gds, root), cell=c.name, lef=os.path.relpath(lef, root) if lef else None, off_pin=[], no_label=[], split=[])
    if lef:
        pins, org = lef_pins(lef)
        tol = 0.0015
        seen = collections.Counter()
        for name, ln, x, y in labs:
            if name not in pins: continue          # internal net label: not a port
            lx, ly_ = x - b.left - org[0], y - b.bottom - org[1]
            on = [r for L, r in pins[name] if L == ln and r[0] - tol <= lx <= r[2] + tol and r[1] - tol <= ly_ <= r[3] + tol]
            if on: seen[name] += 1
            else: rep['off_pin'].append(dict(net=name, layer=ln, at_um=[round(x, 3), round(y, 3)]))
        rep['no_label'] = sorted(p for p in pins if not seen[p])
    # metal connectivity (Metal1-5 + Via1-4, whole hierarchy): which electrical net each label sits on
    l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, c, []))
    ml = {n: l2n.make_layer(ly.layer(*d), n) for n, d, _ in METALS}
    vl = [l2n.make_layer(ly.layer(*v), f'v{i}') for i, v in enumerate([(35, 0), (38, 0), (40, 0), (41, 0)])]
    for n in ml: l2n.connect(ml[n])
    names = [n for n, _, _ in METALS]
    for i, v in enumerate(vl): l2n.connect(v); l2n.connect(ml[names[i]], v); l2n.connect(v, ml[names[i + 1]])
    l2n.extract_netlist()
    def netid(ln, x, y):
        n = l2n.probe_net(ml[ln], db.DPoint(x, y)); return n.cluster_id if n else None
    sites = [(name, ln, x, y, netid(ln, x, y)) for name, ln, x, y in labs]
    rep['exempt'] = []
    if not lef:
        by = collections.defaultdict(list)
        for s in sites: by[s[0]].append(s)
        for name, L in by.items():
            far = [(a, q) for i, a in enumerate(L) for q in L[i + 1:] if max(abs(a[2] - q[2]), abs(a[3] - q[3])) > 25]
            if not far: continue
            lab = [[l, round(x, 2), round(y, 2)] for _, l, x, y, _ in L]
            if all(a[4] is not None and a[4] == q[4] for a, q in far):
                rep['exempt'].append(dict(net=name, why='same name, one metal net joins every site', labels=lab))
            else:
                rep['split'].append(dict(net=name, why='same name on disconnected metal (or a label on no metal)', labels=lab))
    # different port names on one metal net (Magic extresist writes the net's R once per name: R / k); all blocks
    pn = set(lef_pins(lef)[0]) if lef else None
    bynet = collections.defaultdict(set)
    for name, ln, x, y, nid in sites:
        if nid is not None and (pn is None or name in pn): bynet[nid].add(name)
    for nid, ns in bynet.items():
        if len(ns) > 1: rep['split'].append(dict(net='+'.join(sorted(ns)), why='different names on one metal net'))
    return rep


res = {}
if globals().get('selftest'):
    # must-fail: copy a LEF-backed block, add a stray port label 40 um from its pins (the RFT-07 case) -> OFF_PIN;
    # must-pass: the unmodified copy
    import tempfile
    v = next(v for mf in masters.split(',') for k, v in json.load(open(mf)).items()
             if str(v.get('gds', '')).endswith('.gds') and os.path.exists(os.path.join(root, os.path.splitext(v['gds'])[0] + '.lef')))
    src = os.path.join(root, v['gds']); ok = check('pass', src, v.get('cell'))
    ly = db.Layout(); ly.read(src); c = ly.cell(v.get('cell')) or ly.top_cell()
    pins, _ = lef_pins(os.path.splitext(src)[0] + '.lef'); net, (L, r) = next((n, p[0]) for n, p in pins.items() if p)
    ln = dict((n, l) for n, d, l in METALS)[L]; b = c.dbbox()
    c.shapes(ly.layer(*ln)).insert(db.DText(net, db.DTrans(b.left + r[0] + 40.0, b.bottom + r[1])))
    d = tempfile.mkdtemp(); g = os.path.join(d, os.path.basename(src)); ly.write(g)
    import shutil; shutil.copy(os.path.splitext(src)[0] + '.lef', os.path.splitext(g)[0] + '.lef')
    bad_ = check('fail', g, v.get('cell'))
    good = not (ok['off_pin'] or ok['no_label']) and bool(bad_['off_pin'])
    print('LABEL CHECK SELFTEST', 'PASS' if good else 'FAIL', os.path.basename(src), net, len(bad_['off_pin']))
    sys.exit(0 if good else 1)
for mf in masters.split(','):
    for k, v in json.load(open(mf)).items():
        if only and k not in only: continue
        if v.get('kind') == 'provider' or not str(v.get('gds', '')).endswith('.gds'): continue
        p = os.path.join(root, v['gds'])
        if not os.path.exists(p): res[k] = dict(gds=v['gds'], error='missing'); continue
        if k in res: continue
        res[k] = check(k, p, v.get('cell'))
bad = {k: r for k, r in res.items() if r.get('off_pin') or r.get('no_label')}
split = {k: r['split'] for k, r in res.items() if r.get('split')}
summary = dict(blocks=len(res), with_lef=sum(1 for r in res.values() if r.get('lef')), gate_fail=sorted(bad), split_review=sorted(split))
if out: open(out, 'w').write(json.dumps(dict(summary=summary, blocks=res), indent=1) + '\n')
summary['exempt'] = sorted(k for k, r in res.items() if r.get('exempt'))
print(json.dumps(summary))
for k, r in sorted(res.items()):
    for e in r.get('exempt', []): print('EXEMPT', k, e['net'], e['why'])
for k, r in sorted(bad.items()): print('FAIL', k, json.dumps({'off_pin': r['off_pin'][:8], 'no_label': r['no_label'][:8]}))
for k, s in sorted(split.items()): print('SPLIT', k, json.dumps(s)[:300])
sys.exit(1 if bad else 0)
