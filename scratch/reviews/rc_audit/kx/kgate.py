"""Gate-net R with the KLayout R-network extractor, for nets Magic extresist will not resist (no S/D or port driver).
Net found by probing poly at a gate point. Conductors: poly 7.3 ohm/sq (Magic gf180mcuD allpolynonres; resistor bodies under
RES_MK 110/5 excluded), M1-M4 0.090, M5 0.040 (gf180mcuD 5LM, tm11k typ = sm141064 rsh_tm11k 40 mohm; precheck agent).
Vias 4.5 ohm/cut (0.26 um), poly contact 8.0 ohm/cut (0.22 um, Magic pc). Ports: source = the net's poly within 1 um of a
resistor body (the driving resistor's terminal) or, if --src x,y given, that point; sinks = each gate (poly AND COMP) of the net.
usage: python3 kgate.py <gds> <x,y gate point um> [--src x,y layer]   -> R(source -> each gate)"""
import os
for _v in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'): os.environ.setdefault(_v, '2')   # machine rule: tool threads <= 2-4
import sys, statistics, numpy as np
import klayout.db as db, klayout.pex as pex
gds = sys.argv[1]; gx, gy = map(float, sys.argv[2].split(','))
ly = db.Layout(); ly.read(gds); top = ly.top_cell(); um = lambda v: int(round(v / ly.dbu))
L = dict(PO=(30, 0), CO=(33, 0), M1=(34, 0), V1=(35, 0), M2=(36, 0), V2=(38, 0), M3=(42, 0), V3=(40, 0), M4=(46, 0), V4=(41, 0), M5=(81, 0))
reg = lambda k: db.Region(top.begin_shapes_rec(ly.layer(*k)))
comp, resmk = reg((22, 0)), reg((110, 5))
R = {}
pol = reg(L['PO']) - resmk; lpo = ly.layer(230, 0); top.shapes(lpo).insert(pol)
l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, top, []))
for k, v in L.items():
    R[k] = l2n.make_layer(lpo if k == 'PO' else ly.layer(*v), k)
for m in ('PO', 'M1', 'M2', 'M3', 'M4', 'M5'): l2n.connect(R[m])
l2n.connect(R['PO'], R['CO']); l2n.connect(R['CO'], R['M1'])
for a, v, b in (('M1', 'V1', 'M2'), ('M2', 'V2', 'M3'), ('M3', 'V3', 'M4'), ('M4', 'V4', 'M5')):
    l2n.connect(R[a], R[v]); l2n.connect(R[v], R[b])
l2n.extract_netlist()
n = l2n.probe_net(R['PO'], db.DPoint(gx, gy))
assert n is not None, 'no poly net at the gate point'
S = {k: l2n.shapes_of_net(n, R[k], True) for k in L}
gates = (S['PO'] & comp).merged()
if '--src' in sys.argv and sys.argv[sys.argv.index('--src') + 1] == 'mim':     # driver = the MIM plate of the net (AC-coupled input)
    capmk = reg((117, 5)); src = (S['M4'] & capmk).merged(); src_layer = 'M4'
else:
    src = (S['PO'] & resmk.sized(um(1.0))).merged() - gates; src_layer = 'PO'
ids = {k: i for i, k in enumerate(L)}
tech = pex.RExtractorTech()
for m, r in dict(PO=7.3, M1=0.09, M2=0.09, M3=0.09, M4=0.09, M5=0.04).items():
    c = pex.RExtractorTechConductor(); c.layer = ids[m]; c.resistance = r; tech.add_conductor(c)
for a, v, b, rc, s in (('PO', 'CO', 'M1', 8.0, 0.22), ('M1', 'V1', 'M2', 4.5, 0.26), ('M2', 'V2', 'M3', 4.5, 0.26), ('M3', 'V3', 'M4', 4.5, 0.26), ('M4', 'V4', 'M5', 4.5, 0.26)):
    vv = pex.RExtractorTechVia(); vv.cut_layer = ids[v]; vv.bottom_conductor = ids[a]; vv.top_conductor = ids[b]; vv.resistance = rc * s * s; tech.add_via(vv)
geo = {ids[k]: S[k] for k in L}
nsrc = src.count()
pports = {ids['PO']: [db.Polygon(p.bbox()) for p in gates.each()]}
if src_layer == 'PO': pports[ids['PO']] = [db.Polygon(p.bbox()) for p in src.each()] + pports[ids['PO']]
else: pports[ids['M4']] = [db.Polygon(p.bbox()) for p in src.each()]
w = pex.RNetExtractor(ly.dbu).extract(tech, geo, {}, pports)
nodes = list(w.each_node()); ix = {nd.to_s(): i for i, nd in enumerate(nodes)}; N = len(nodes); G = np.zeros((N, N))
for e in w.each_element():
    i, j = ix[e.a().to_s()], ix[e.b().to_s()]; g = 1 / max(e.resistance(), 1e-9); G[i, i] += g; G[j, j] += g; G[i, j] -= g; G[j, i] -= g
pn = [i for i, nd in enumerate(nodes) if nd.type() == pex.RNodeType.PolygonPort]
idx = lambda i: nodes[i].port_index()
lay = lambda i: nodes[i].layer()
if src_layer == 'PO':
    sp = [i for i in pn if idx(i) < nsrc]; gp = [i for i in pn if idx(i) >= nsrc]
else:
    sp = [i for i in pn if lay(i) == ids['M4']]; gp = [i for i in pn if lay(i) == ids['PO']]
# tie all source ports together (one driver terminal), ground it, inject 1 A at each gate in turn
s0 = sp[0]
for s in sp[1:]:
    G[s0] += G[s]; G[:, s0] += G[:, s]; G[s0, s0] -= 0
keep = [i for i in range(N) if i not in sp]
import scipy.sparse as _sp, scipy.sparse.linalg as _spl
_f = _spl.factorized(_sp.csc_matrix(G[np.ix_(keep, keep)]))
class _Z:   # Z[i, j] = response at i for unit current at j (sparse LU, no dense inverse)
    def __getitem__(self, ij):
        i, j = ij; e = np.zeros(len(keep)); e[j] = 1.0; return _f(e)[i]
    def __matmul__(self, x): return _f(x)
Z = _Z()
r = sorted(Z[keep.index(i), keep.index(i)] for i in gp)
Ia = np.zeros(len(keep)); [Ia.__setitem__(keep.index(i), 1 / len(gp)) for i in gp]
Va = Z @ Ia; ravg = float(np.mean([Va[keep.index(i)] for i in gp]))
print(f'gate net at ({gx},{gy}): poly {S["PO"].area()*ly.dbu**2:.0f} um2, gates {gates.count()} (area {gates.area()*ly.dbu**2:.0f} um2), source regions {nsrc}')
print(f'R(source -> gate) min {r[0]:.2f} median {statistics.median(r):.2f} max {r[-1]:.2f} ohm; all gates driven together (uniform current) mean {ravg:.2f} ohm')
