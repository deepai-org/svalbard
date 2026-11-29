#!/usr/bin/env python3
"""Insert antenna diodes into a published block GDS at the nets the KLayout antenna deck flags (v0 fix for blocks
whose generator chain is not rerun; pt_wiredtx8 2026-11-29).

  antenna_diode_insert.py <in.gds> <antenna.lyrdb> <out.gds> <placements.json> [top]

For each ANT.16_*_ANT.4 (Metal3) / ANT.5 (Metal4) item the flagged metal piece is located in the cell that owns it
(so the diode joins that cell's own net and every instance of the cell gets it), and a diode stack is placed under it:
an N+/Psub diode (0.8 x 0.8 um, diode_nd2ps_03v3, DIODE_MK) in its own LVPWELL with its own p+ tap and a contact /
via stack up to the flagged layer, drawn once by Magic (antenna_diodes._stack/_tap, the generators' recipe; templates
antd_m3 / antd_m4, Magic DRC 0).  A site is legal when, in every placement of the owning cell in the top cell, the
template's lower layers keep clear of all existing shapes (bloated keep-outs per layer) and its top-metal pad touches
only the flagged net's metal.  Items whose net already got a diode are skipped.  Runs KLayout from the analog image."""
import json, os, subprocess, sys, tempfile
from pathlib import Path

IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
INNER = r'''
import klayout.db as db, re, json
ly = db.Layout(); ly.read('/w/in.gds')
TOPN = open('/w/top').read().strip()
top = ly.cell(TOPN) if TOPN else ly.top_cell()
dbu = ly.dbu; um = lambda v: int(round(v / dbu))
tmpl = {}
for k in (3, 4):
    t = db.Layout(); t.read(f'/w/antd_m{k}.gds'); tc = t.top_cell()
    ex = ly.cell(f'{TOPN}__antd_m{k}')
    if ex is not None: tmpl[k] = ex; continue
    c = ly.create_cell(f'{TOPN}__antd_m{k}'); c.copy_tree(tc); tmpl[k] = c
L = lambda l, d: ly.layer(l, d)
MET = {3: L(42, 0), 4: L(46, 0)}
# keep-outs: (layer, bloat um) for every layer of the template below its top metal
# metal / via layers: same-layer keep-out; device layers: the template's LVPWELL box (diode + tap) must keep FEOL_SPACE
# from every existing device-layer shape (COMP, poly, contact, wells, implants, markers), so no cross-layer rule can fire
KEEP = [((34, 0), .35), ((35, 0), .4), ((36, 0), .35), ((38, 0), .4), ((40, 0), .4)]
FEOL = [(22, 0), (30, 0), (33, 0), (21, 0), (12, 0), (204, 0), (31, 0), (32, 0), (115, 5), (110, 5), (62, 0)]
FEOL_SPACE = 0.9
def region(cell, lay):
    return db.Region(cell.begin_shapes_rec(lay))
items = re.findall(r'<item>.*?</item>', open('/w/ant.lyrdb').read(), re.S)
viol = []
for it in items:
    cat = re.search(r"<category>'?([^<']*)'?</category>", it).group(1)
    k = 3 if cat.endswith('ANT.4') else 4 if cat.endswith('ANT.5') else None
    m = re.search(r'polygon: \(([^)]*)\)', it)
    if k is None or not m: viol.append(dict(cat=cat, skipped='rule not handled')); continue
    pts = [db.DPoint(*map(float, p.split(','))) for p in m.group(1).split(';')]
    viol.append(dict(cat=cat, k=k, poly=db.DPolygon(pts)))
# placements of every cell in top: list of top-level DCplxTrans
inst_of = {}
def walk(cell, tr):
    inst_of.setdefault(cell.cell_index(), []).append(tr)
    for inst in cell.each_inst():
        sub = ly.cell(inst.cell_index)
        if inst.is_regular_array():
            for ia in range(inst.na):
                for ib in range(inst.nb):
                    d = db.Vector(inst.a.x * ia + inst.b.x * ib, inst.a.y * ia + inst.b.y * ib)
                    walk(sub, tr * db.ICplxTrans(d) * inst.cplx_trans)
        else:
            walk(sub, tr * inst.cplx_trans)
walk(top, db.ICplxTrans())
full = {k: region(top, MET[k]).merged() for k in (3, 4)}
keep_top = {lk: region(top, L(*lk)).merged() for lk, _ in KEEP}
feol_top = db.Region()
for lk in FEOL: feol_top += region(top, L(*lk))
feol_top = feol_top.merged()
done_nets, out = [], []
added = {k: [] for k in (3, 4)}          # template footprints already placed (top coords), per layer
rots = [db.ICplxTrans(1, a, False, 0, 0) for a in (0, 90, 180, 270)]
for v in viol:
    if 'k' not in v: out.append(v | {'poly': None}); continue
    k = v['k']; P = db.Polygon(v['poly'].to_itype(dbu))
    net_top = full[k].interacting(db.Region(P))
    if any(not (net_top & d).is_empty() for d in done_nets):
        out.append(dict(cat=v['cat'], poly=str(v['poly']), placed=False, reason='net already has a new diode')); continue
    # owning cell: deepest cell that holds a layer-k shape overlapping P
    owner, otr = top, db.ICplxTrans()
    it = top.begin_shapes_rec_touching(MET[k], P.bbox())
    while not it.at_end():
        sh = it.shape().polygon.transformed(it.trans())
        if sh.touches(P) or db.Region(sh).interacting(db.Region(P)).count():
            owner, otr = ly.cell(it.cell_index()), it.trans(); break
        it.next()
    trs = inst_of[owner.cell_index()]
    def search(kk, loc_net, tmpl_c):
        lower = {lk: region(tmpl_c, L(*lk)) for lk, _ in KEEP}
        fbox = region(tmpl_c, L(204, 0)); pad = region(tmpl_c, MET[kk])
        bb = loc_net.bbox(); cand = []
        step = max(um(.1), int((bb.width() + bb.height()) / 600))
        g = um(.01)
        for x in range(bb.left, bb.right + 1, step):
            for y in range(bb.bottom, bb.top + 1, step):
                cand.append(db.Point(round(x / g) * g, round(y / g) * g))
        cand.sort(key=lambda p: (p - bb.center()).length())
        win = []
        for tr in trs:
            W = db.Region(bb.transformed(tr).enlarged(um(12), um(12)))
            win.append(dict(tr=tr, keep={lk: keep_top[lk] & W for lk, _ in KEEP}, feol=feol_top & W, met={q: full[q] & W for q in (3, 4)}))
        for p in cand[:6000]:
            if (loc_net & db.Region(db.Box(p.x - 1, p.y - 1, p.x + 1, p.y + 1))).is_empty():
                continue
            for r in rots:
                ok = True
                pl = db.ICplxTrans(db.Vector(p.x, p.y)) * r
                for w in win:
                    T = w['tr'] * pl
                    if not (fbox.transformed(T).sized(um(FEOL_SPACE)) & w['feol']).is_empty(): ok = False; break
                    for (lk, bl) in KEEP:
                        s_ = lower[lk].transformed(T)
                        if s_.is_empty(): continue
                        if not (s_.sized(um(bl)) & w['keep'][lk]).is_empty(): ok = False; break
                    if not ok: break
                    pd = pad.transformed(T)
                    nt = w['met'][kk].interacting(pd)
                    if nt.count() != 1 or nt.interacting(loc_net.transformed(w['tr'])).is_empty(): ok = False; break
                    if not (pd.sized(um(.32)) & (w['met'][kk] - nt)).is_empty(): ok = False; break
                    if kk == 4 and not (region(tmpl_c, MET[3]).transformed(T).sized(um(.32)) & w['met'][3]).is_empty(): ok = False; break
                if ok: return (p, r, pl, lower, fbox, pad, kk, tmpl_c)
        return None
    locP = db.Region(P.transformed(otr.inverted()))
    loc_k = region(owner, MET[k]).merged().interacting(locP)
    if loc_k.is_empty(): loc_k = locP.merged()
    site = search(k, loc_k, tmpl[k])
    if site is None and k == 4:      # ANT.5: a diode on the net's Metal3 below protects the Metal4 partial net too
        v3 = region(owner, L(40, 0)).interacting(loc_k)
        loc_3 = region(owner, MET[3]).merged().interacting(v3)
        if not loc_3.is_empty(): site = search(3, loc_3, tmpl[3])
    if site is None:
        out.append(dict(cat=v['cat'], poly=str(v['poly']), cell=owner.name, placed=False, reason='no legal site')); continue
    p, r, pl, lower, fbox, pad, kk, tmpl_c = site
    owner.insert(db.CellInstArray(tmpl_c.cell_index(), pl))
    for tr in trs:
        T = tr * pl
        for (lk, _) in KEEP:
            keep_top[lk] += lower[lk].transformed(T)
        feol_top += fbox.transformed(T)
        full[kk] += pad.transformed(T)
        if kk == 4: full[3] += region(tmpl_c, MET[3]).transformed(T)
    done_nets.append(net_top)
    out.append(dict(cat=v['cat'], poly=str(v['poly']), cell=owner.name, placed=True, layer=f'metal{kk}', local_xy=[p.x * dbu, p.y * dbu], rot=r.angle, instances=len(trs)))
ly.write('/w/out.gds')
json.dump(out, open('/w/placements.json', 'w'), indent=1)
print('placed', sum(1 for o in out if o.get('placed')), 'of', len(out), 'unplaced', [o.get('reason') for o in out if o.get('placed') is False and o.get('reason') != 'net already has a new diode'])
'''


def run(src, lyrdb, dst, plj, top='', tdir=None):
    tdir = Path(tdir or Path(__file__).resolve().parent / 'antd_templates')
    with tempfile.TemporaryDirectory() as td:
        os.chmod(td, 0o777)
        Path(td, 'ins.py').write_text(INNER); Path(td, 'top').write_text(top)
        Path(td, 'in.gds').write_bytes(Path(src).read_bytes()); Path(td, 'ant.lyrdb').write_bytes(Path(lyrdb).read_bytes())
        for k in (3, 4):
            Path(td, f'antd_m{k}.gds').write_bytes((tdir / f'antd_m{k}.gds').read_bytes())
        r = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--user', f'{os.getuid()}:{os.getgid()}', '-v', f'{td}:/w',
                            '--entrypoint', '/bin/bash', IMAGE, '-c',
                            'export LD_LIBRARY_PATH=/foss/tools/klayout PYTHONPATH=/foss/tools/klayout/pymod; python3 /w/ins.py'],
                           capture_output=True, text=True, timeout=7200)
        if r.returncode or not Path(td, 'out.gds').exists():
            raise RuntimeError(r.stdout[-3000:] + r.stderr[-3000:])
        Path(dst).write_bytes(Path(td, 'out.gds').read_bytes()); Path(plj).write_text(Path(td, 'placements.json').read_text())
        return r.stdout


if __name__ == '__main__':
    print(run(*sys.argv[1:5], sys.argv[5] if len(sys.argv) > 5 else ''), end='')
