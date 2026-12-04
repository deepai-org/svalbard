"""Drawn wide Metal4 / Metal5 strap between two block pins (v2 PDN-18 / INT-39): a minimum-resistance Manhattan path on
a 1 um maze around every other shape on the chip. Used by kl_place.py for common.DRAWN_STRAPS entries with route=True.
    route(db, um, obs, A, B, widths) -> dict(m4=Region, m5=Region, land=[Region], r_wire, len_um, ...) or dict(error=...)
obs: {'Metal4': Region, 'Metal5': Region} every other-net shape on that layer (the caller adds Via4, FuseTop and Pad
to both). A, B: [(layer, Box)] pin shapes (dbu). widths: strap widths um, widest first; each cell of the path is drawn as
the widest square that clears obs by gap (gap_n below 10 um); the search minimises the strap resistance (sheet R / width
per cell), so the strap stays wide wherever there is room and narrows only through a gap (the pin approach). A layer
change is a Via4 array on the overlap of the two squares; a strap end on the other layer than its pin lands on the pin
with a Via4 array (land). R: Metal5 0.070 / Metal4 0.104 ohm/sq (tech LEF maximum, as island_trunks.py)."""
import heapq, os
import numpy as np

RS = {'Metal4': 0.104, 'Metal5': 0.070}
LAYERS = ('Metal4', 'Metal5')


def _raster(db, um, reg, x0, y0, nx, ny, g):
    """bool[ny, nx]: True where cell (j, i) = [x0 + i g, +g] x [y0 + j g, +g] overlaps reg"""
    out = np.zeros((ny, nx), dtype=bool)
    win = db.Box(um(x0), um(y0), um(x0 + nx*g), um(y0 + ny*g))
    for p in (reg & db.Region(win)).decompose_trapezoids_to_region().each():
        b = p.bbox()
        i0 = max(0, int((b.left/1000 - x0)//g)); i1 = min(nx, int(-((x0 - b.right/1000)//g)))
        j0 = max(0, int((b.bottom/1000 - y0)//g)); j1 = min(ny, int(-((y0 - b.top/1000)//g)))
        if i1 > i0 and j1 > j0: out[j0:j1, i0:i1] = True
    return out


def route(db, um, obs, A, B, widths, gap=2.0, gap_n=0.6, g=1.0, margin=200.0, pref=('Metal5', 'Metal4'), via_pen=0.05, die=None, m4_mult=1.0, end_wide=False):
    widths = sorted(widths, reverse=True); NL = len(widths)
    bb = db.Region([b for l, b in A + B]).bbox()
    x0 = bb.left/1000 - margin; y0 = bb.bottom/1000 - margin; x1 = bb.right/1000 + margin; y1 = bb.top/1000 + margin
    if die: x0 = max(x0, die[0]); y0 = max(y0, die[1]); x1 = min(x1, die[2]); y1 = min(y1, die[3])
    x0 = g*int(x0//g); y0 = g*int(y0//g)
    nx = int((x1 - x0)//g) + 1; ny = int((y1 - y0)//g) + 1
    # lev[layer, j, i]: index of the widest width whose square on the cell centre clears obs (-1: none). Cell (j, i) of the
    # rasters below is centred on (x0 + i g, y0 + j g); an obstacle grown by w/2 + gap that touches the cell blocks it
    lev = np.full((2, ny, nx), -1, dtype=np.int8)
    for li, ln in enumerate(LAYERS):
        for k in reversed(range(NL)):
            w = widths[k]; gp = gap if w >= 10 else gap_n
            free = ~_raster(db, um, obs[ln].sized(um(w/2 + gp)), x0 - g/2, y0 - g/2, nx, ny, g)
            lev[li][free] = k
    def targets(P):
        """strap end cells on a pin: on the pin's layer the narrowest square overlaps it by >= 0.5 um; on the other layer the
        cell centre lies on the pin (a Via4 array onto the pin under / over the strap end)"""
        t = np.zeros((2, ny, nx), dtype=bool); wn = widths[-1]
        for l, b in P:
            if l not in LAYERS: continue
            li = LAYERS.index(l)
            t[li] |= _raster(db, um, db.Region(b).sized(um(wn/2 - 0.5 - g/2)), x0 - g/2, y0 - g/2, nx, ny, g)
            t[1 - li] |= _raster(db, um, db.Region(b).sized(-um(min(g/2, min(b.width(), b.height())/2000 - 0.05))), x0 - g/2, y0 - g/2, nx, ny, g)
        return t & (lev >= 0)
    tA = targets(A); tB = targets(B)
    if not tA.any(): return dict(error='pin a: no free strap end on or over the pin')
    if not tB.any(): return dict(error='pin b: no free strap end on or over the pin')
    # A*: cost = resistance of the path (cell sheet R x g / width; a run against the layer's preferred direction x 1.5)
    hpref = LAYERS.index(pref[0])
    wid = np.array(widths)
    tj, ti = np.nonzero(tB.any(axis=0)); tjm, tjM, tim, tiM = tj.min(), tj.max(), ti.min(), ti.max()
    hmin = min(RS.values())*g/widths[0]
    def hcost(j, i): return hmin*(max(0, tjm - j, j - tjM) + max(0, tim - i, i - tiM))
    INF = float('inf'); dist = np.full((2, ny, nx), INF); prev = np.full((2, ny, nx), -1, dtype=np.int64); NN = ny*nx
    pq = []
    for s_ in zip(*np.nonzero(tA)): s_ = tuple(int(v) for v in s_); dist[s_] = 0.0; heapq.heappush(pq, (hcost(s_[1], s_[2]), 0.0, s_))
    tgt = None
    while pq:
        f, d, s_ = heapq.heappop(pq)
        if d > dist[s_]: continue
        li, j, i = s_
        if tB[li, j, i]: tgt = s_; break
        me = li*NN + j*nx + i; rs = RS[LAYERS[li]]*g*(m4_mult if li == 0 else 1.0); k0 = lev[li, j, i]
        for dj, di in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            jj, ii = j + dj, i + di
            if not (0 <= jj < ny and 0 <= ii < nx): continue
            k1 = lev[li, jj, ii]
            if k1 < 0: continue
            c = d + rs/wid[max(k0, k1)]*(1.0 if (di != 0) == (li == hpref) else 1.5)
            if c < dist[li, jj, ii]: dist[li, jj, ii] = c; prev[li, jj, ii] = me; heapq.heappush(pq, (c + hcost(jj, ii), c, (li, jj, ii)))
        lo = 1 - li; k1 = lev[lo, j, i]
        if k1 >= 0:
            wv = wid[max(k0, k1)]; c = d + via_pen + 4.5/max(1, int((wv - 0.2)/0.52)**2)
            if c < dist[lo, j, i]: dist[lo, j, i] = c; prev[lo, j, i] = me; heapq.heappush(pq, (c + hcost(j, i), c, (lo, j, i)))
    if tgt is None:
        if os.environ.get('STRAP_DEBUG'): np.savez_compressed(os.environ['STRAP_DEBUG'], lev=lev, tA=tA, tB=tB, seen=np.isfinite(dist), x0=x0, y0=y0, g=g)
        return dict(error=f'no path between the pins (explored {int(np.isfinite(dist).sum())} cells)')
    path = [tgt]
    while prev[path[-1]] >= 0:
        q = int(prev[path[-1]]); path.append((q//NN, (q % NN)//nx, q % nx))
    path.reverse()
    # draw: each cell's square, a band between consecutive cells as wide as the narrower one; Via4 where the layer changes
    met = {ln: db.Region() for ln in LAYERS}; vias = []; R = 0.0; L = 0.0; wmin = widths[0]
    def sq(li, j, i, k=None):
        h = widths[lev[li, j, i] if k is None else k]/2; cx = x0 + i*g; cy = y0 + j*g
        return db.Box(um(cx - h), um(cy - h), um(cx + h), um(cy + h))
    for a, b in zip(path, path[1:]):
        if a[0] != b[0]:
            k = max(lev[a], lev[b]); v = sq(*a, k=k); vias.append(v); met[LAYERS[a[0]]].insert(v); met[LAYERS[b[0]]].insert(v); continue
        k = max(lev[a], lev[b]); wk = widths[k]; wmin = min(wmin, wk); h = wk/2
        cxa, cya, cxb, cyb = x0 + a[2]*g, y0 + a[1]*g, x0 + b[2]*g, y0 + b[1]*g
        met[LAYERS[a[0]]].insert(db.Box(um(min(cxa, cxb) - h), um(min(cya, cyb) - h), um(max(cxa, cxb) + h), um(max(cya, cyb) + h)))
        R += RS[LAYERS[a[0]]]*g/wk; L += g
    land = []
    for s_, P in ((path[0], A), (path[-1], B)):
        b_ = sq(*s_, k=(int(lev[s_]) if end_wide else NL - 1)); met[LAYERS[s_[0]]].insert(b_)      # end_wide: the end square as wide as fits (more Via4 cuts onto the pin)
        if any(l == LAYERS[s_[0]] and b.overlaps(b_) for l, b in P): continue
        if any(l in LAYERS and b.overlaps(b_) for l, b in P):      # strap end on the other layer: Via4 onto the pin
            land.append(db.Region([b for l, b in P if l in LAYERS and b.overlaps(b_)]) & db.Region(b_))
    return dict(m4=met['Metal4'].merged(), m5=met['Metal5'].merged(), vias=vias, land=land, r_wire=round(R, 3), len_um=L, w_min=wmin,
                n_via=len(vias), ends=[LAYERS[s_[0]] for s_ in (path[0], path[-1])], end_box=(LAYERS[path[-1][0]], sq(*path[-1], k=NL - 1)))
