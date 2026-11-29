"""Independent R cross-check with the KLayout R-network extractor (klayout.pex.RNetExtractor, KLayout 0.30.9), not Magic.
Net geometry: KLayout LayoutToNetlist on the GDS (M1..M5, Via1..4, Contact on Metal1). Conductors and vias use the
shuttle stack for gf180mcuD 5LM as in the Magic tech (M1-M4 0.090, M5 0.040 ohm/sq, Via 4.5 ohm/cut 0.26 um).
Ports: vertex port at the net's pin label; polygon ports = every Contact (CO) of the net on Metal1 (device taps; the contact
and diffusion R are NOT included: compare with Magic's port->tap R minus the contact). Prints R(pin -> each tap) stats.
usage (in the analog image): python3 knet.py <gds> <net label> <label layer/dt> [cell]"""
import os
for _v in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'): os.environ.setdefault(_v, '2')   # machine rule: tool threads <= 2-4
import sys, statistics
import klayout.db as db, klayout.pex as pex
gds, net, lab = sys.argv[1], sys.argv[2], tuple(map(int, sys.argv[3].split('/')))
ly = db.Layout(); ly.read(gds); top = ly.top_cell() if len(sys.argv) < 5 else ly.cell(sys.argv[4])
L = dict(CO=(33, 0), M1=(34, 0), V1=(35, 0), M2=(36, 0), V2=(38, 0), M3=(42, 0), V3=(40, 0), M4=(46, 0), V4=(41, 0), M5=(81, 0))
TXT = {(34, 10): 'M1', (36, 10): 'M2', (42, 10): 'M3', (46, 10): 'M4', (81, 10): 'M5'}
l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(ly, top, []))
R = {k: l2n.make_layer(ly.layer(*v), k) for k, v in L.items()}
T = {m: l2n.make_text_layer(ly.layer(*k), m + 't') for k, m in TXT.items()}
for m in ('M1', 'M2', 'M3', 'M4', 'M5'): l2n.connect(R[m])
for a, v, b in (('M1', 'V1', 'M2'), ('M2', 'V2', 'M3'), ('M3', 'V3', 'M4'), ('M4', 'V4', 'M5')):
    l2n.connect(R[a], R[v]); l2n.connect(R[v], R[b])
l2n.connect(R['CO'], R['M1'])
for m, t in T.items(): l2n.connect(R[m], t)
l2n.extract_netlist()
nl = l2n.netlist(); c = nl.circuit_by_name(top.name)
n = c.net_by_name(net)
assert n is not None, f'net {net} not found'
shapes = {k: l2n.shapes_of_net(n, R[k], True) for k in L}
lp = next(t for (ll, dt), t in zip(TXT, T.values()) if (ll, dt) == lab)
lab_m = TXT[lab]
pins = [s for s in ly.top_cell().begin_shapes_rec(ly.layer(*lab))]
pt = None
for it in ly.top_cell().begin_shapes_rec(ly.layer(*lab)):
    if it.shape().is_text() and it.shape().text_string == net:
        pt = it.trans() * it.shape().text_pos; break
ids = {k: i for i, k in enumerate(L)}
tech = pex.RExtractorTech()
rsh = dict(M1=0.09, M2=0.09, M3=0.09, M4=0.09, M5=0.04)
for m, r in rsh.items():
    cc = pex.RExtractorTechConductor(); cc.layer = ids[m]; cc.resistance = r; tech.add_conductor(cc)
for a, v, b in (('M1', 'V1', 'M2'), ('M2', 'V2', 'M3'), ('M3', 'V3', 'M4'), ('M4', 'V4', 'M5')):
    vv = pex.RExtractorTechVia(); vv.cut_layer = ids[v]; vv.bottom_conductor = ids[a]; vv.top_conductor = ids[b]
    vv.resistance = 4.5 * 0.26 * 0.26; vv.merge_distance = 0.0; tech.add_via(vv)
geo = {ids[k]: shapes[k] for k in L if k != 'CO'}
taps = [p for p in shapes['CO'].each()]
ex = pex.RNetExtractor(ly.dbu)
netw = ex.extract(tech, geo, {ids[lab_m]: [pt]}, {ids['M1']: [db.Polygon(p.bbox()) for p in taps]})
# effective R pin -> each tap: nodal solve
import numpy as np
nodes = list(netw.each_node()); ix = {nd.to_s(): i for i, nd in enumerate(nodes)}
N = len(nodes); G = np.zeros((N, N))
for e in netw.each_element():
    i, j = ix[e.a().to_s()], ix[e.b().to_s()]; g = 1 / max(e.resistance(), 1e-9)
    G[i, i] += g; G[j, j] += g; G[i, j] -= g; G[j, i] -= g
pin = next(i for i, nd in enumerate(nodes) if nd.type() == pex.RNodeType.VertexPort)
keep = [i for i in range(N) if i != pin]; import scipy.sparse as _sp, scipy.sparse.linalg as _spl
_f = _spl.factorized(_sp.csc_matrix(G[np.ix_(keep, keep)]))
class _Z:   # Z[i, j] = response at i for unit current at j (sparse LU, no dense inverse)
    def __getitem__(self, ij):
        i, j = ij; e = np.zeros(len(keep)); e[j] = 1.0; return _f(e)[i]
    def __matmul__(self, x): return _f(x)
Z = _Z()
tp = [i for i, nd in enumerate(nodes) if nd.type() == pex.RNodeType.PolygonPort]
rs = sorted(Z[keep.index(i), keep.index(i)] for i in tp)
print(f'{net}: pin {pt} on {lab_m}; taps {len(tp)}; R(pin->tap) min {rs[0]:.2f} median {statistics.median(rs):.2f} max {rs[-1]:.2f} ohm (metal + vias only)')
