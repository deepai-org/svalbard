# Cross-domain well-merge check (INT-41; tool image, KLayout python):   tool.sh <chip> python3 /asm/kl_wellmerge.py
# Top LVS extracts metal only, so an NWELL (21/0) or DNWELL (12/0) of one block that touches or overlaps the same well of a
# neighbouring block merges the two wells (one well = one body net) and passes both DRC and LVS. This check takes each
# well layer of every top-level instance in chip coordinates, merges the whole chip, and fails on every merged well that
# holds wells of two or more top-level instances, unless the pair is on chips/<chip>/well_merge_allowed.txt
# ('<inst a> <inst b>  # reason', order-free, fnmatch globs). Decap arrays on the same rail net (common.DECAP_NETS) are one domain. Output /run/wellmerge.json.   SC_GDS overrides chip/pt_chip_top.gds.
import fnmatch, json, os, sys
import klayout.db as db
chip = os.environ.get('SIGNOFF_CHIP') or sys.argv[1]
os.makedirs(os.path.dirname('/run/' + os.environ.get('SC_OUT', 'wellmerge.json')) or '/run', exist_ok=True)
ly = db.Layout(); ly.read('/run/' + os.environ.get('SC_GDS', 'chip/pt_chip_top.gds')); top = ly.cell('pt_chip_top')
man = json.load(open('/run/chip/manifest.json')) if os.path.exists('/run/chip/manifest.json') else dict(instances=[])
mname = {(i['cell'], round(i['bbox'][0]), round(i['bbox'][1])): i['name'] for i in man['instances']}
af = f'/asm/../chips/{chip}/well_merge_allowed.txt'
allow = [l.split('#')[0].split() for l in open(af)] if os.path.exists(af) else []
allow = [a for a in allow if len(a) == 2]
sys.path.insert(0, '/asm'); from common import DECAP_NETS
master = {i['name']: i.get('master') for i in man['instances']}
def domain(n):      # decap arrays: their NWELL is their VDD rail (VDD, or DECAP_NETS for island decaps); other blocks: own domain
    return 'decap-well:' + DECAP_NETS.get(n, {}).get('VDD', 'VDD') if master.get(n) == 'decap' else n
def ok(a, b): return domain(a) == domain(b) or any((fnmatch.fnmatch(a, x) and fnmatch.fnmatch(b, y)) or (fnmatch.fnmatch(b, x) and fnmatch.fnmatch(a, y)) for x, y in allow)
out = dict(chip=chip, findings=[], wells={})
for lname, (l, d) in (('NWELL', (21, 0)), ('DNWELL', (12, 0))):
    li = ly.find_layer(l, d)
    if li is None: out['wells'][lname] = 0; continue
    per_cell = {}
    owners = []      # (instance name, region in top coords)
    for k, inst in enumerate(top.each_inst()):
        c = inst.cell
        if c.cell_index() not in per_cell:
            per_cell[c.cell_index()] = db.Region(c.begin_shapes_rec(li)).merged()
        r = per_cell[c.cell_index()]
        if r.is_empty(): continue
        x0, y0 = round(inst.bbox().left*ly.dbu), round(inst.bbox().bottom*ly.dbu)
        nm = next((mname[k_] for k_ in ((c.name, x0+dx, y0+dy) for dx in (0, -1, 1) for dy in (0, -1, 1)) if k_ in mname), f'{c.name}@{x0},{y0}')
        for t in inst.cell_inst.each_cplx_trans(): owners.append((nm, r.transformed(t)))
    topown = db.Region(top.shapes(li)).merged()
    if not topown.is_empty(): owners.append(('<top-level shapes>', topown))
    allr = db.Region()
    for _, r in owners: allr += r
    allr.merge()
    out['wells'][lname] = allr.count()
    for pi, poly in enumerate(allr.each()):
        pr = db.Region(poly)
        bb = poly.bbox()
        who = sorted({nm for nm, r in owners if r.bbox().touches(bb) and not r.interacting(pr).is_empty()})
        if len(who) < 2: continue
        bad = sorted({(a, b) for i, a in enumerate(who) for b in who[i+1:] if not ok(a, b)})
        if bad: out['findings'].append(dict(layer=lname, bbox=[round(v, 2) for v in (poly.bbox().left*ly.dbu, poly.bbox().bottom*ly.dbu, poly.bbox().right*ly.dbu, poly.bbox().top*ly.dbu)],
                                            instances=who, pairs=[list(p) for p in bad]))
json.dump(out, open('/run/' + os.environ.get('SC_OUT', 'wellmerge.json'), 'w'), indent=1)
for f in out['findings']: print('  ', f['layer'], f['bbox'], ' + '.join(f['instances']))
print(f"WELL MERGE CHECK {'FAIL' if out['findings'] else 'PASS'}: {len(out['findings'])} cross-instance merged well(s); wells {out['wells']}")
sys.exit(1 if out['findings'] else 0)
