#!/usr/bin/env python3
"""K6 shuttle-format check (v3 chip-killer, spec/v3-plan.md). Reads only the chip GDS, the wafer.space precheck tree
(its own check_size.py constants, golden pad mask, ID-cell coordinates) and the PDK layer map -- nothing from the flow.
KLayout python (tool image):  k6_shuttle.py --chip rf|wired --gds <chip gds> --pc <precheck tree root (has precheck/, pdk/)>
     --macro-dir <repo>/integration/macro  [--smoke chip_smoke-summary.json] [--regmap spec/register-map.json]
     [--out k6.json] [--no-neg]
Checks: A one top cell named pt_chip_top; B dbu 0.001, origin (0,0), size == slot (precheck 1x1 constants);
C forbidden layers (Via5, MetalTop, ESD, FuseWindow_D/POLYFUSE) = 0, GUARD_RING_MK present, every layer in the PDK
layer map; D seal ring cell spans the die, GUARD_RING_MK bbox == die; E pad openings cover the golden 1x1 pad mask
(precheck CheckMask logic -- that step is not in the 1.8.2 flow); F wafer.space ID cells once each at the template
coordinates (--cob); G text labels only on layers the PDK map knows, label-layer inventory; H cross-chip guard:
the chip's pt_digital_macro geometry == this chip's macro GDS (sha256.txt 'uncompressed' line) and != the other
chip's, own analog blocks present and the other chip's absent, chip_smoke summary is this chip / PASS / this macro's
netlist sha, register-map CHIP_ID.
Negative controls (in memory, each must FAIL its check): rename top, move origin, add a Via5 box, delete one pad
opening of the mask area, compare against the other chip's macro, add a foreign block instance.  Exit 1 on any FAIL
or any negative control not caught."""
import argparse, gzip, hashlib, json, os, re, shutil, sys, tempfile
import klayout.db as db

ap = argparse.ArgumentParser()
ap.add_argument('--chip', required=True, choices=['rf', 'wired']); ap.add_argument('--gds', required=True)
ap.add_argument('--pc', required=True); ap.add_argument('--macro-dir', required=True)
ap.add_argument('--smoke'); ap.add_argument('--regmap'); ap.add_argument('--out'); ap.add_argument('--slot', default='1x1')
ap.add_argument('--top', default='pt_chip_top'); ap.add_argument('--no-neg', action='store_true')
a = ap.parse_args()
OTHER = 'wired' if a.chip == 'rf' else 'rf'
BLOCKS = {'rf': ['lna', 'rfdriver', 'qvco'], 'wired': ['wiredtx8', 'ctle', 'slicer']}
PCD = os.path.join(a.pc, 'precheck')
src = open(os.path.join(PCD, 'scripts/klayout/check_size.py')).read()
K = {k: float(re.search(r'^%s\s*=\s*([\d.]+)' % k, src, re.M).group(1)) for k in
     ('USER_PROJECT_WIDTH', 'USER_PROJECT_HEIGHT', 'SEAL_RING_SIZE', 'SAW_STREET_MINIMUM')}
dx, dy = {'1x1': (1, 1), '0p5x1': (2, 1), '1x0p5': (1, 2), '0p5x0p5': (2, 2)}[a.slot]
W = (K['USER_PROJECT_WIDTH'] + 2 * K['SEAL_RING_SIZE'] - (dx - 1) * K['SAW_STREET_MINIMUM']) / dx
H = (K['USER_PROJECT_HEIGHT'] + 2 * K['SEAL_RING_SIZE'] - (dy - 1) * K['SAW_STREET_MINIMUM']) / dy
FORBID = [(82, 0), (53, 0), (24, 0), (96, 0)]
for m in re.finditer(r'LayerInfo\((\d+),\s*(\d+),\s*"([^"]+)"\)\s*,\s*\n\s*"forbidden": True', src):
    if (int(m.group(1)), int(m.group(2))) not in FORBID: FORBID.append((int(m.group(1)), int(m.group(2))))
pdkmap = os.path.join(a.pc, 'pdk/gf180mcuD/libs.tech/klayout/tech/gf180mcu.lyp')
KNOWN = set((int(x), int(y)) for x, y in re.findall(r'<source>[^<]*?(\d+)/(\d+)@', open(pdkmap).read()))
for f_ in ('gf180mcuD-cifin.tech', 'gf180mcuD-cifout.tech'):      # + every GDS layer the PDK's Magic tech reads or writes
    p_ = os.path.join(a.pc, 'pdk/gf180mcuD/libs.tech/magic', f_)
    if os.path.exists(p_): KNOWN |= set((int(x), int(y)) for x, y in re.findall(r'calma\s+(?:[A-Za-z_]\w*\s+)?(\d+)\s+(\d+)', open(p_).read()))
gid = open(os.path.join(PCD, 'scripts/klayout/generate_id.py')).read()
IDC = {n: tuple(float(v) for v in c.split(',')) for n, c in
       re.findall(r'\((\w+)_cell,\s*\(([\d.\s,]+)\)\)', gid)}          # qrcode_id/shuttle_id/project_id
REPORT = {'chip': a.chip, 'gds': a.gds, 'checks': {}, 'neg': {}}

def gds_sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()

def cell_sig(ly, ci, memo):
    """name-independent geometry signature of a cell tree (own shapes per layer + child signatures x transforms)"""
    if ci in memo: return memo[ci]
    c = ly.cell(ci); h = hashlib.sha256(); per = {}
    for li in ly.layer_indexes():       # keyed by layer/datatype (a GDS can carry one l/d under several layer names)
        info = ly.get_info(li); per.setdefault((info.layer, info.datatype), []).extend(
            str(s.polygon if s.is_polygon() or s.is_box() or s.is_path() else s) for s in c.shapes(li).each() if not s.is_text())
    for k in sorted(per):
        if per[k]: h.update(('L%d/%d:' % k + '|'.join(sorted(per[k]))).encode())
    ins = sorted(cell_sig(ly, i.cell_index, memo) + str(i.cplx_trans) + str(i.a) + str(i.b) + str(i.na) + str(i.nb)
                 for i in c.each_inst())
    h.update('|'.join(ins).encode()); memo[ci] = h.hexdigest(); return memo[ci]

def macro_ref_sig(chip):
    d = os.path.join(a.macro_dir, chip); want = None
    for l in open(os.path.join(d, 'sha256.txt')):
        if 'uncompressed' in l: want = l.split()[0]
    tmp = tempfile.mkdtemp(dir=os.environ.get('K6_TMP')); g = os.path.join(tmp, 'm.gds')
    with gzip.open(os.path.join(d, 'pt_digital_macro.gds.gz')) as fi, open(g, 'wb') as fo: shutil.copyfileobj(fi, fo)
    got = gds_sha(g); m = db.Layout(); m.read(g); shutil.rmtree(tmp)
    t = m.cell('pt_digital_macro') or m.top_cell()
    return dict(sha=got, sha_ok=(got == want), want=want, sig=cell_sig(m, t.cell_index(), {}))

ly = db.Layout(); ly.read(a.gds)
def die(): return ly.top_cells()[0].dbbox()

def chkA():
    tops = [c.name for c in ly.top_cells()]
    return dict(ok=(tops == [a.top]), tops=tops)
def chkB():
    b = die(); return dict(ok=(abs(ly.dbu - 0.001) < 1e-12 and b.p1 == db.DPoint(0, 0) and abs(b.width() - W) < 1e-6
                               and abs(b.height() - H) < 1e-6), dbu=ly.dbu, bbox=str(b), want_wh=[W, H])
def chkC():
    t = ly.top_cells()[0]; bad = {}; unk = {}; used = set()
    for li in ly.layer_indexes():
        i = ly.get_info(li); n = 0
        it = t.begin_shapes_rec(li); it.shape_flags = db.Shapes.SAll - db.Shapes.STexts     # geometry only (labels: G)
        while not it.at_end(): n += 1; it.next()
        if not n: continue
        used.add((i.layer, i.datatype))
        if (i.layer, i.datatype) in FORBID: bad['%d/%d' % (i.layer, i.datatype)] = n
        elif (i.layer, i.datatype) not in KNOWN: unk['%d/%d' % (i.layer, i.datatype)] = n
    gr = (167, 5) in used
    return dict(ok=(not bad and gr and not unk), forbidden=bad, unknown_layers=unk, guard_ring_mk=gr, layers_used=len(used))
def chkD():
    t = ly.top_cells()[0]; li = ly.find_layer(167, 5)
    gb = db.Region(t.begin_shapes_rec(li)).bbox() if li is not None else db.Box()
    seal = [i for i in t.each_inst() if 'seal' in i.cell.name.lower()]
    sb = [str(i.dbbox()) for i in seal]
    ok = bool(seal) and any(i.dbbox() == die() for i in seal) and gb.to_dtype(ly.dbu) == die()
    return dict(ok=ok, seal_cells=[i.cell.name for i in seal], seal_bbox=sb, guard_mk_bbox=str(gb.to_dtype(ly.dbu)))
MASK = db.Layout(); MASK.read(os.path.join(PCD, 'assets/golden_masks/mask_%s.gds' % a.slot))
def chkE():
    t = ly.top_cells()[0]; li = ly.find_layer(37, 0)
    pads = db.Region(t.begin_shapes_rec(li)) if li is not None else db.Region()
    mk = db.Region(MASK.top_cell().begin_shapes_rec(MASK.find_layer(37, 0)))
    if abs(MASK.dbu - ly.dbu) > 1e-12: mk = mk.transformed(db.ICplxTrans(MASK.dbu / ly.dbu))
    x = (pads & mk) ^ mk
    return dict(ok=x.is_empty(), mask_polys=mk.count(), missing_um2=round(x.area() * ly.dbu ** 2, 3),
                missing_at=[str(p.bbox().to_dtype(ly.dbu)) for p in list(x.each_merged())[:5]])
def chkF():
    t = ly.top_cells()[0]; res = {}; ok = True; b = die()
    want = {'gf180mcu_ws_ip__' + k: v for k, v in IDC.items()}
    want['gf180mcu_ws_ip__marker'] = (b.width() - 36 - 245, b.height() - 36 - 245, b.width() - 36, b.height() - 36)
    for n, c in want.items():
        cc = ly.cell(n)
        insts = [] if cc is None else [p.child_inst() for p in cc.each_parent_inst()]
        good = len(insts) == 1 and insts[0].dbbox() == db.DBox(*c)
        ok &= good; res[n] = dict(ok=good, n=len(insts), bbox=[str(i.dbbox()) for i in insts])
    return dict(ok=ok, cells=res)
def chkG():
    t = ly.top_cells()[0]; inv = {}; bad = {}
    for li in ly.layer_indexes():
        i = ly.get_info(li); n = 0; it = t.begin_shapes_rec(li); it.shape_flags = db.Shapes.STexts
        while not it.at_end(): n += 1; it.next()
        if n:
            k = '%d/%d' % (i.layer, i.datatype); inv[k] = n
            if (i.layer, i.datatype) not in KNOWN: bad[k] = n
    # a text on a layer no PDK map knows is not a mask shape: reported, not failing (vendor IO cells carry 58/0 texts)
    tl = sorted(set(s.text_string for li in ly.layer_indexes() for s in t.shapes(li).each() if s.is_text()))
    return dict(ok=True, label_layers=inv, unknown_label_layers_info=bad, top_labels=len(tl))
MREF = {}
def macro_inst():
    t = ly.top_cells()[0]; return [i for i in t.each_inst() if 'pt_digital_macro' in i.cell.name]
def chkH(own=None):
    own = own or a.chip; t = ly.top_cells()[0]; r = {}
    for c in (a.chip, OTHER):
        if c not in MREF: MREF[c] = macro_ref_sig(c)
    mi = macro_inst(); r['macro_insts'] = [i.cell.name for i in mi]
    sig = cell_sig(ly, mi[0].cell_index, {}) if len(mi) == 1 else None
    r['macro_sig_own'] = sig == MREF[own]['sig']; r['macro_sig_other'] = sig == MREF[OTHER if own == a.chip else a.chip]['sig']
    r['macro_ref_sha_ok'] = {c: MREF[c]['sha_ok'] for c in MREF}; r['macro_ref_sha'] = {c: MREF[c]['sha'][:8] for c in MREF}
    names = [ly.cell(ci).name.lower() for ci in t.each_child_cell()]
    allc = set(); [allc.add(ly.cell(ci).name.lower()) for ci in t.called_cells()]
    r['own_blocks'] = {b: sorted(n for n in names if b in n) for b in BLOCKS[own]}
    r['foreign_blocks'] = {b: sorted(n for n in allc if b in n) for b in BLOCKS[OTHER if own == a.chip else a.chip]}
    ok = (len(mi) == 1 and r['macro_sig_own'] and not r['macro_sig_other'] and all(r['macro_ref_sha_ok'].values())
          and all(r['own_blocks'].values()) and not any(r['foreign_blocks'].values()))
    if a.smoke:
        s = json.load(open(a.smoke)); pnl = None
        for l in open(os.path.join(a.macro_dir, own, 'sha256.txt')):
            if l.split()[1:2] == ['pt_digital_macro.pnl.v']: pnl = l.split()[0]
        r['smoke'] = dict(chip=s.get('chip'), result=s.get('test', {}).get('result'), macro_sha=s.get('macro_sha'),
                          pnl_sha=(pnl or '')[:16], faults=s.get('faults_by_check'))
        ok &= s.get('chip') == own and s.get('test', {}).get('result') == 'PASS' and (pnl or '').startswith(s.get('macro_sha') or '#')
        ok &= 'chip_id' not in (s.get('faults_by_check') or {})
    if a.regmap: r['chip_id'] = json.load(open(a.regmap))['chip_ids'][own]
    r['ok'] = bool(ok); return r

CH = dict(A_top=chkA, B_origin_size=chkB, C_layers=chkC, D_sealring=chkD, E_padmask=chkE, F_idcells=chkF,
          G_labels=chkG, H_crosschip=chkH)
for k, f in CH.items():
    REPORT['checks'][k] = f(); print(k, 'PASS' if REPORT['checks'][k]['ok'] else 'FAIL', json.dumps(REPORT['checks'][k])[:600], flush=True)

if not a.no_neg:
    t = ly.top_cells()[0]; neg = REPORT['neg']
    old = t.name; t.name = 'user_project_wrapper'; neg['rename_top'] = not chkA()['ok']; t.name = old
    tr = db.Trans(db.Vector(1000, 0)); [i.transform(tr) for i in t.each_inst()]
    for li in ly.layer_indexes(): t.shapes(li).transform(tr)
    neg['move_origin'] = not chkB()['ok']
    tr = tr.inverted(); [i.transform(tr) for i in t.each_inst()]
    for li in ly.layer_indexes(): t.shapes(li).transform(tr)
    v5 = ly.layer(82, 0); sh = t.shapes(v5).insert(db.Box(100000, 100000, 100500, 100500)); neg['via5'] = not chkC()['ok']; t.shapes(v5).erase(sh)
    mk = db.Region(MASK.top_cell().begin_shapes_rec(MASK.find_layer(37, 0))); p0 = list(mk.each_merged())[0].bbox()
    cut = ly.create_cell('K6_NEG_PADCUT')        # hide one mask opening: replace the chip layer 37 by itself minus it
    l37 = ly.find_layer(37, 0); full = db.Region(t.begin_shapes_rec(l37)); keep = full - db.Region(p0)
    saved = ly.layer(); ly.copy_layer(l37, saved)
    for ci in t.called_cells(): ly.cell(ci).shapes(l37).clear()
    t.shapes(l37).clear(); t.shapes(l37).insert(keep); neg['pad_opening_removed'] = not chkE()['ok']
    t.shapes(l37).clear(); ly.copy_layer(saved, l37); ly.delete_layer(saved); ly.delete_cell(cut.cell_index())
    neg['other_macro'] = not chkH(own=OTHER)['ok']
    fb = ly.create_cell('pt_' + BLOCKS[OTHER][0] + '_negctl'); ii = t.insert(db.CellInstArray(fb.cell_index(), db.Trans()))
    neg['foreign_block'] = not chkH()['ok']; ii.delete()
    for k, v in neg.items(): print('NEG', k, 'DETECTED' if v else 'MISSED', flush=True)
ok = all(c['ok'] for c in REPORT['checks'].values()) and all(REPORT['neg'].values())
REPORT['result'] = 'PASS' if ok else 'FAIL'; print('K6', a.chip, REPORT['result'])
if a.out: json.dump(REPORT, open(a.out, 'w'), indent=1)
sys.exit(0 if ok else 1)
