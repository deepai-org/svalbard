# VDD_LO decap island (coordinator 2026-11-29: about 1.2 nF on VDD_LO at lo_vreg, MOS + MIM, no LO_CEXT pad).
# common.LO_ISLAND[chip]: the island is the regulator's outline plus the VDD_LO decap block north of it (+ the bridge between).
# The core grid gives way to the whole island; the island draws its own supply metal:
#   Metal5 rows (horizontal, 35 um pitch from y0): VSS 3 um, 2 um gap, VDD_LO 27 um, 3 um gap. The VDD_LO rows are an exposed
#     ISLAND_BARS bar of VDD_LO (pin of the routed VDD_LO net, Via4 onto the regulator's VOUT pin, which leaves the routed net)
#   Metal4 straps (vertical): VSS 21 um at the x of grid VSS straps that end at the island's south edge (they overlap those
#     stubs: the island VSS is the grid VSS), VDD_LO 6 um between them; Via4 at same-net row crossings
#   MIM (option B) in every Metal4 gap: Metal4 bottom plate (VSS) 1.2 um off all other Metal4 (MIMTM.1), Via4 from the VSS rows
#     onto it (MIMTM.2 0.4 enclosure, MIMTM.10: only the upper via), FuseTop 1.06 um inside (MIMTM.3) and 0.7 um off the VSS
#     rows (MIMTM.5), Via4 sea from the VDD_LO rows at 0.76 um pitch (MIMTM.4 / .9), CAP_MK = FuseTop (MIMTM.7), <= 9 000 um2 of
#     FuseTop per bottom plate (MIMTM.8b / .11); bottom plates under FuseTop need no slots (mslot.rb exempts them)
#   the decap block's Metal3 rail bars land on the island straps by Via3 (kl_place decap hookup)
import os
import klayout.db as db

PITCH = 35.0; VSS_W, GAP1, LO_W = 3.0, 2.0, 27.0
SVSS_W, SLO_W, S_PER = 21.0, 6.0, 140.0


def region(g):
    C, man, um = g['C'], g['man'], g['um']
    cfg = C.LO_ISLAND.get(g['CHIP']) if os.environ.get('LO_ISLAND', '1') != '0' else None      # LO_ISLAND=0: no island (v0 fallback)
    if not cfg or cfg['over'] not in man['blocks']: return None, None
    ob = man['blocks'][cfg['over']]['bbox']; bk = cfg['block']
    R = db.Region(db.Box(*[um(v) for v in ob])) + db.Region(db.Box(*[um(v) for v in bk]))
    R += db.Region(db.Box(um(bk[0]), um(ob[3]) - 10, um(bk[2]), um(bk[1]) + 10))      # bridge (regulator top to block bottom)
    for e_ in cfg.get('extra', []): R += db.Region(db.Box(*[um(v) for v in e_]))      # extra pieces beside the LO (own VSS ties)
    return cfg, R.merged()


def reserve(g):
    """Before the grid: the grid avoids the island; the VDD_LO rows become an exposed bar (g['bars'])."""
    cfg, R = region(g)
    if cfg is None: return
    um, avoid, man = g['um'], g['avoid'], g['man']
    bb = R.bbox(); y0 = um(cfg['y0']); P = um(PITCH)
    lo = db.Region(); vs = db.Region()
    k = (bb.bottom - y0) // P - 1
    while y0 + k*P < bb.top:
        b = y0 + k*P
        vs.insert(db.Box(bb.left, b, bb.right, b + um(VSS_W)))
        lo.insert(db.Box(bb.left, b + um(VSS_W + GAP1), bb.right, b + um(VSS_W + GAP1 + LO_W)))
        k += 1
    R_in = R.sized(-um(1.0))
    bd = dict(net=cfg['net'], rects=[], expose=True, vias=[(cfg['over'], cfg['pin'])], lo_island=True)
    g['C'].ISLAND_BARS.setdefault(g['CHIP'], []).append(bd)
    g['_LO'] = dict(cfg=cfg, R=R, rows_lo=(lo & R_in).merged(), rows_vss=(vs & R_in).merged(), bar=bd)
    for ln in ('Metal4', 'Metal5'): avoid[ln] = (avoid[ln] + R.sized(um(2.5))).merged()
    man['lo_island'] = dict(net=cfg['net'], bbox=[g['fu'](v) for v in (bb.left, bb.bottom, bb.right, bb.top)], area_mm2=round(R.area()/1e12, 4))


def bar_region(g, reg):
    """The bar code's cut VDD_LO rows (called with the bar's raw region): rows inside the island only."""
    return (g['_LO']['rows_lo'] & reg) if reg is not None else g['_LO']['rows_lo']


def draw(g, cell):
    """After the grid and the bars: VSS rows, straps, MIM, into `cell` (pt_island_bar). Returns the strap regions per net."""
    L = g.get('_LO')
    if not L: return None
    um, fu, man, LI, VIA, metal, blkmetal, noover, ring, padreg = (g[k] for k in ('um', 'fu', 'man', 'LI', 'VIA', 'metal', 'blkmetal', 'noover', 'ring', 'padreg'))
    via_fill = g['via_fill']; ly = g['ly']
    R = L['R']; cfg = L['cfg']; bb = R.bbox()
    lo5 = next(b['region'] for b in g['bars'] if b.get('lo_island'))
    keep5 = (blkmetal['Metal5'] + noover + padreg.sized(um(3)) + (ring['VDD'] + ring['VSS']).sized(um(2.5))).merged()
    keep4 = (blkmetal['Metal4'] + noover + padreg.sized(um(3)) + (ring['VDD'] + ring['VSS']).sized(um(2.5))).merged()
    vss5 = (L['rows_vss'] - keep5 - lo5.sized(um(1.5))).merged()
    vss5 = db.Region([p for p in vss5.each() if p.bbox().width() >= um(10) and p.bbox().height() >= um(2)])      # no clipped 1 um row slivers at piece edges (v1-rf10: floating 88 x 1 um piece)
    # VSS straps: grid VSS Metal4 stubs that end at the island's south edge, every S_PER um, extended through the island
    south = db.Region(db.Box(bb.left, bb.bottom - um(4), bb.right, bb.bottom))
    stubs = [p.bbox() for p in metal[('VSS', 'Metal4')].merged().interacting(south).each() if p.bbox().width() >= um(SVSS_W) - 10]
    # extra pieces (not touching the main south edge): VSS straps from any grid VSS Metal4 strap ending within 4 um of the
    # piece, extended through it (a vertical strap above or below the piece)
    xtra_sv = db.Region()
    for e_ in cfg.get('extra', []):
        eb = db.Box(*[um(v) for v in e_]); ring_ = db.Region(eb.enlarged(um(4), um(4))) - db.Region(eb)
        for p in metal[('VSS', 'Metal4')].merged().interacting(ring_).each():
            sb = p.bbox()
            if sb.height() < sb.width(): continue
            x0_, x1_ = max(sb.left, eb.left + um(1)), min(sb.right, eb.right - um(1))
            if x1_ - x0_ < um(3): continue
            xc_ = (x0_ + x1_) // 2; x0_, x1_ = max(x0_, xc_ - um(SLO_W/2)), min(x1_, xc_ + um(SLO_W/2))      # 6 um: a wide strap merged with plates / stubs into > 30 um Metal4 (v1-rf10 MSLOT4.1)
            xtra_sv.insert(db.Box(x0_, eb.bottom - um(3), x1_, eb.top + um(3)))
    stubs.sort(key=lambda b: b.left); chosen = []
    for b in stubs:
        if not chosen or b.left - chosen[-1].left >= um(S_PER) - um(1): chosen.append(b)
    sv = db.Region(); slo = db.Region()
    for b in chosen:
        sv.insert(db.Box(b.left, bb.bottom - um(3.0), b.left + um(SVSS_W), bb.top))      # 0.5 um onto the stub (it ends 2.5 um off)
    xs = [b.left for b in chosen]
    mids = [(a + um(SVSS_W) + c)//2 for a, c in zip(xs, xs[1:])]
    if xs: mids = [xs[0] - um(S_PER/2) + um(SVSS_W/2)] + mids + [xs[-1] + um(S_PER/2) + um(SVSS_W/2)]
    for m in mids: slo.insert(db.Box(m - um(SLO_W/2), bb.bottom, m + um(SLO_W/2), bb.top))
    Rm = R.sized(-um(1.0))
    sv = ((sv & (Rm + db.Region(db.Box(bb.left, bb.bottom - um(3.0), bb.right, bb.bottom + um(2))))) - (keep4 - metal[('VSS', 'Metal4')])).merged()
    sv = (sv + (xtra_sv - (keep4 - metal[('VSS', 'Metal4')]))).merged()      # extra-piece straps keep their 3 um overhang onto the grid stubs
    slo = ((slo & Rm) - keep4 - sv.sized(um(1.5))).merged()
    sv = db.Region([p for p in sv.each() if p.bbox().height() >= um(30)]); slo = db.Region([p for p in slo.each() if p.bbox().height() >= um(30)])
    # manufacturing grid (5 nm; plan-rf25e: metal4 / fusetop / cap_mk OFFGRID) and minimum widths (MT.1 0.44, M4.1 0.28)
    snap = lambda r_, w_: r_.snapped(5, 5).merged().sized(-um(w_/2)).sized(um(w_/2)).snapped(5, 5).merged()
    vss5 = snap(vss5, 0.5); sv = snap(sv, 0.4); slo = snap(slo, 0.4)
    for r, ln in ((vss5, 'Metal5'), (sv, 'Metal4'), (slo, 'Metal4')): cell.shapes(LI[ln]).insert(r)
    sv_tied = sv.interacting(metal[('VSS', 'Metal4')]).count()      # straps joined to the grid VSS stubs (>= 1 needed)
    nv = via_fill(cell, VIA['Via4'], sv & vss5, inset=0.4) + via_fill(cell, VIA['Via4'], slo & lo5, inset=0.4)
    # G.MIMTM / MP.10 (no MIM over sensitive matched analog circuitry): over the regulator, MIM only over its pass device (the
    # large COMP areas, > 2 000 um2 each: XM1 / XM2) and metal-only parts; its error amplifier, bias and resistor strings
    # (small COMP + 10 um, Poly2 off the pass device + 5 um) stay uncovered
    sens = db.Region()
    for i_ in g['top'].each_inst():
        if i_.cell.name != man['blocks'][cfg['over']].get('cell', man['blocks'][cfg['over']]['master']): continue
        comp_ = db.Region(i_.cell.begin_shapes_rec(ly.layer(22, 0))).transformed(i_.trans).merged()
        poly_ = db.Region(i_.cell.begin_shapes_rec(ly.layer(30, 0))).transformed(i_.trans).merged()
        big_ = db.Region([p_ for p_ in comp_.each() if p_.area() > 2000 * um(1) * um(1)])
        sens += (comp_ - big_).sized(um(10)) + (poly_ - big_.sized(um(2))).sized(um(5))
    sens.merge()
    # MIM in the Metal4 gaps
    gaps = ((Rm - keep4 - sens - (sv + slo).sized(um(1.2))).merged()).sized(-um(4)).sized(um(4)).snapped(5, 5)
    FT, CM, V4, M4 = ly.layer(75, 0), ly.layer(117, 5), VIA['Via4'], LI['Metal4']
    P_, C_ = um(0.76), um(0.26)
    def cuts(reg_):
        seen_ = set(); out_ = []
        for q_ in reg_.merged().each():
            for t_ in q_.decompose_trapezoids(1):
                b_ = t_.bbox()
                if b_.width() < C_ or b_.height() < C_: continue
                x_ = -(-b_.left // P_) * P_
                while x_ + C_ <= b_.right:
                    y_ = -(-b_.bottom // P_) * P_
                    while y_ + C_ <= b_.top:
                        if (x_, y_) not in seen_: seen_.add((x_, y_)); out_.append(db.Box(x_, y_, x_ + C_, y_ + C_))
                        y_ += P_
                    x_ += P_
        return out_
    units = []
    for p in gaps.each():
        b = p.bbox(); w = b.width() - um(2.12)
        if w <= um(5): continue
        seg = max(um(40), int(9.0e9 / w / 0.88))          # plate height for <= 9 000 um2 of FuseTop (88 % y fill)
        a = b.bottom
        while a < b.top:
            e = min(b.top, a + seg)
            box = db.Box(b.left, a, b.right, e - (um(1.2) if e < b.top else 0))
            for q in (db.Region(p) & db.Region(box)).merged().each(): units.append(db.Region(q))
            a = e
    bot = db.Region(); ftall = db.Region(); nft = 0; ftum2 = 0.0; nbad = 0; ncut = 0
    for u in units:
        if u.area() < um(10)*um(10): continue
        vc = u.sized(-um(0.4)) & vss5.sized(-um(0.3))
        u = u.snapped(5, 5).merged()
        ft = (u.sized(-um(1.06)) - vss5.sized(um(0.7))).merged().sized(-um(2.6)).sized(um(2.6)).snapped(5, 5).merged()
        ft = db.Region([q for q in ft.each() if q.area() >= um(6)*um(6)])
        tc = ft.sized(-um(0.4)) & lo5.sized(-um(0.3))
        ft = db.Region([q for q in ft.each() if not (db.Region(q) & tc).is_empty()])
        cv = [c for c in cuts(vc) if (ft & db.Region(c.enlarged(um(0.45), um(0.45)))).is_empty()]
        ct = cuts(tc)
        ft = ft.interacting(db.Region(ct))          # every top plate keeps >= 1 cut to the VDD_LO rows
        if ft.is_empty() or not cv or not ct: nbad += 1; continue
        if ft.area() > um(100)*um(100): nbad += 1; continue        # MIMTM.11 guard
        cell.shapes(M4).insert(u); bot += u
        cell.shapes(FT).insert(ft); cell.shapes(CM).insert(ft); ftall += ft
        for c in cv + ct: cell.shapes(V4).insert(c)
        nft += ft.count(); ftum2 += ft.area()/1e6; ncut += len(cv) + len(ct)
    nF = round(ftum2 * 2.0 / 1e6, 4)
    man['lo_island'].update(sens_excluded_mm2=round(sens.area()/1e12, 4), vss_straps_on_grid=sv_tied, vss_rows=vss5.count(), straps_vss=sv.count(), straps_lo=slo.count(), strap_via4=nv,
                            mim_plates=bot.count(), mim_top=nft, mim_um2=round(ftum2), mim_nF=nF, mim_skipped=nbad, mim_cuts=ncut,
                            vddlo_rows_mm2=round(lo5.area()/1e12, 4))
    vp = [b for ln, b in g['pin_shapes_die0'](cfg['over'], cfg['pin']) if ln == 'Metal4']
    # every VDD_LO row piece must be joined (Via4) to a VDD_LO strap or sit on the VOUT pin: the bar is many row pieces by
    # design, so place_lint's one-polygon bar check is replaced by this count for the island bar
    v4i_ = db.Region(cell.begin_shapes_rec(VIA['Via4']))
    vjoin_ = (slo + db.Region(vp)) & v4i_
    man['lo_island']['rows_unjoined'] = [[fu(q.bbox().left), fu(q.bbox().bottom)] for q in lo5.each() if db.Region(q).interacting(vjoin_).is_empty()]
    if vp: c_ = vp[0].center(); man['lo_island']['probe'] = ['Metal4', fu(c_.x), fu(c_.y)]      # mim_check: the island net
    L.update(sv=sv, slo=slo, bot=bot.merged(), ft=ftall.merged(), vss5=vss5, lo5=lo5)
    print(f"LO ISLAND {cfg['net']}: {man['lo_island']['area_mm2']} mm2, MIM {nft} top plates {round(ftum2)} um2 = {nF} nF, skipped {nbad}, straps VSS {sv.count()} / LO {slo.count()}")
    return {'VSS': sv, cfg['net']: slo}
