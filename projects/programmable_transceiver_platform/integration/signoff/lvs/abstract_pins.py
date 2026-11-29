# KLayout: every abstract pin shape of every block lies on metal of its own net only (INT-38 guard, pre-route).
#   kl.sh lvs/abstract_pins.py -rd run=<assembly run dir in the container> [-rd out=<json>] [-rd only=<master,...>]
#        [-rd lef=<master>:<path>]   check that LEF file for the master instead of <run>/lef/<master>.lef (negative control)
# For each master in <run>/masters.json with a block GDS: the GDS is extracted by net (Metal1-5, Via1-4, MIM top plate;
# Via4 on FuseTop joins Metal5 to the plate only), nets named by their text labels. Each PIN RECT of <run>/lef/<master>.lef
# (moved by the master's origin into GDS coordinates) must overlap (area > 0) only metal of nets that carry the pin's own
# label. Findings: 'other net' (the rect covers metal of a net without that label: the INT-38 class, gating), 'no metal'
# (the rect covers no metal of its layer: reported). Exit 0 only if no 'other net' finding. Provider IO cells are skipped.
import json, os, re, sys, collections
import klayout.db as db

G = dict(globals()); RUN = G['run']
ROOTS = [r for r in ('/ext/', '/repo/') if os.path.isdir(r)]
LAYER = {'Metal1': (34, 0), 'Metal2': (36, 0), 'Metal3': (42, 0), 'Metal4': (46, 0), 'Metal5': (81, 0)}
masters = json.load(open(RUN+'/masters.json'))
only = set(filter(None, G.get('only', '').split(',')))
lef_override = dict(x.split(':', 1) for x in filter(None, G.get('lef', '').split(',')))
def val(v):
    return json.loads(v.replace("'", '"')) if isinstance(v, str) else v

def lef_pins(path):
    txt = open(path).read(); pins = collections.defaultdict(list)
    for pn, body in re.findall(r'\n  PIN (\S+)(.*?)\n  END \1', txt, re.S):
        lay = None
        for ln in body.split(';'):
            t = ln.split()
            if t[:1] == ['LAYER']: lay = t[1]
            elif t[:1] == ['RECT'] and lay in LAYER: pins[pn].append((lay, [float(x) for x in t[1:5]]))
    m = re.search(r'ORIGIN (\S+) (\S+)', txt)
    return pins, (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)

res = dict(run=RUN, masters={}, findings=[])
for name, m in sorted(masters.items()):
    if only and name not in only: continue
    gds = m.get('gds'); cell = m.get('cell')
    if not gds or not cell or name.startswith('gf180mcu_fd_io'): continue
    src = next((r+gds for r in ROOTS if os.path.exists(r+gds)), None)
    lefp = lef_override.get(name, f'{RUN}/lef/{name}.lef')
    if src is None or not os.path.exists(lefp): res['masters'][name] = 'skipped (no gds or lef)'; continue
    ly = db.Layout(); ly.read(src); c = ly.cell(cell)
    if c is None: res['masters'][name] = f'skipped (cell {cell} not in gds)'; continue
    l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, c, []))
    def mk(l, d, n):
        li = ly.find_layer(l, d); return l2n.make_polygon_layer(li, n) if li is not None else l2n.make_polygon_layer(n)
    M = {k: mk(*v, k) for k, v in LAYER.items()}
    V = [mk(35, 0, 'v1'), mk(38, 0, 'v2'), mk(40, 0, 'v3')]; v4 = mk(41, 0, 'v4'); ft = mk(75, 0, 'ft')
    v4m = v4 & ft; v4s = v4 - ft; l2n.register(v4m, 'v4m'); l2n.register(v4s, 'v4s')
    ML = [M['Metal1'], M['Metal2'], M['Metal3'], M['Metal4'], M['Metal5']]
    for x in ML+V+[ft, v4m, v4s]: l2n.connect(x)
    for k in range(3): l2n.connect(ML[k], V[k]); l2n.connect(V[k], ML[k+1])
    l2n.connect(ML[3], v4s); l2n.connect(v4s, ML[4]); l2n.connect(ML[4], v4m); l2n.connect(v4m, ft)
    for k, (ln, (l, d)) in enumerate(LAYER.items()):
        for dt in (10, 0):
            li = ly.find_layer(l, dt)
            if li is not None: l2n.connect(ML[k], l2n.make_text_layer(li, f'{ln}_t{dt}'))
    l2n.extract_netlist(); circ = l2n.netlist().circuit_by_name(cell)
    pins, lorg = lef_pins(lefp)
    org = val(m.get('origin')) or [0.0, 0.0]
    dx, dy = (org[0], org[1]) if lorg == (0.0, 0.0) else (-lorg[0], -lorg[1])
    # net polygons per layer, with labels
    netshapes = {ln: [] for ln in LAYER}
    for net in circ.each_net():
        labs = set(x for x in (net.name or '').split(',') if x)
        for ln in LAYER:
            r = l2n.shapes_of_net(net, M[ln], True)
            if not r.is_empty(): netshapes[ln].append((labs, r.merged()))
    nf = 0
    for pn, rects in pins.items():
        for ln, (x1, y1, x2, y2) in rects:
            box = db.Region(db.DBox(x1+dx, y1+dy, x2+dx, y2+dy).to_itype(ly.dbu))
            hits = [(labs, (r & box).area()) for labs, r in netshapes[ln] if not (r & box).is_empty()]
            where = [round(x1, 3), round(y1, 3), round(x2, 3), round(y2, 3)]
            if not hits:
                res['findings'].append(dict(kind='no metal', master=name, pin=pn, layer=ln, rect_lef=where)); continue
            bad = [(sorted(labs) or ['unlabelled'], round(a*1e-6, 3)) for labs, a in hits if pn not in labs]
            if bad:
                nf += 1
                res['findings'].append(dict(kind='other net', master=name, pin=pn, layer=ln, rect_lef=where, covers=bad[:4]))
    res['masters'][name] = f'{sum(len(v) for v in pins.values())} rects, {nf} on other-net metal'
bad = [f for f in res['findings'] if f['kind'] == 'other net']
res['pass'] = not bad
res['counts'] = dict(collections.Counter(f['kind'] for f in res['findings']))
json.dump(res, open(G.get('out', RUN+'/abstract_pins.json'), 'w'), indent=1)
print(f"ABSTRACT PINS {'PASS' if res['pass'] else 'FAIL'} | masters {len(res['masters'])} | {res['counts']}")
for f in bad[:20]: print('  ', json.dumps(f))
sys.exit(0 if res['pass'] else 1)
