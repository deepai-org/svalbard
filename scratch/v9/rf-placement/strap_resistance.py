"""Finite-volume DC sheet model of a traced M4/M5 strap with individual Via4 cuts."""
import argparse
import json
from pathlib import Path
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('geometry', type=Path)
p.add_argument('--pitch', type=float, default=4)
args = p.parse_args()
if args.pitch <= 0: p.error('pitch must be positive')
g = json.loads(args.geometry.read_text())
layers = ('Metal4', 'Metal5')
rects = [rect for l in layers for group in g[l].values() for rect in group]


def axis(i):
    edges = sorted({round(r[j], 6) for r in rects for j in (i, i+2)})
    subdivisions = [np.linspace(a, b, int(np.ceil((b-a)/args.pitch))+1)[:-1] for a,b in zip(edges,edges[1:])]
    return np.concatenate([*subdivisions, edges[-1:]])


x, y = axis(0), axis(1)
dx, dy = np.diff(x), np.diff(y)
shape = len(dy), len(dx)


def raster(boxes):
    mask = np.zeros(shape, dtype=bool)
    for a,b,c,d in boxes:
        lo, hi = np.searchsorted(x, np.round([a,c],6))
        bottom, top = np.searchsorted(y, np.round([b,d],6))
        mask[bottom:top,lo:hi] = True
    return mask


nodes = {}
n = 2
edges_a, edges_b, conductance = [], [], []


def link(a, b, weight):
    use = (a >= 0) & (b >= 0) & (a != b)
    edges_a.append(a[use]); edges_b.append(b[use])
    conductance.append(np.broadcast_to(weight, a.shape)[use])


for layer, sheet in zip(layers, (.104, .070)):
    occupied = raster(g[layer]['conductor'])
    source = raster(g[layer]['source']) & occupied
    sink = raster(g[layer]['sink']) & occupied
    if np.any(source & sink): raise ValueError('overlapping terminal rectangles')
    free = occupied & ~(source | sink)
    ids = np.full(shape, -1, dtype=np.int32)
    ids[free] = np.arange(n, n + free.sum()); n += int(free.sum())
    ids[source] = 0; ids[sink] = 1
    nodes[layer] = ids
    # Equipotential contact metal extends to the shared face of the neighboring sheet cell.
    hleft, hright = ids[:,:-1], ids[:,1:]
    hdist = (np.where(hleft>=2, dx[:-1], 0) + np.where(hright>=2, dx[1:], 0))/2
    link(hleft, hright, dy[:,None]/(sheet*np.where(hdist>0, hdist, 1)))
    lower, upper = ids[:-1,:], ids[1:,:]
    vdist = (np.where(lower>=2, dy[:-1,None], 0) + np.where(upper>=2, dy[1:,None], 0))/2
    link(lower, upper, dx[None,:]/(sheet*np.where(vdist>0, vdist, 1)))

via = np.asarray(g['via4_centers']).reshape(-1,2)
i = np.searchsorted(x,via[:,0],side='right')-1
j = np.searchsorted(y,via[:,1],side='right')-1
v4,v5 = nodes['Metal4'][j,i],nodes['Metal5'][j,i]
if np.any(v4<0) or np.any(v5<0): raise ValueError('unenclosed Via4')
link(v4, v5, 1/4.5)
a,b,w = map(np.concatenate,(edges_a,edges_b,conductance))
matrix = coo_matrix((np.r_[w,w,-w,-w], (np.r_[a,b,a,b], np.r_[a,b,b,a])), shape=(n,n)).tocsr()
# Terminal 0 is grounded, terminal 1 receives a unit test current.
rhs = np.zeros(n-1); rhs[0] = 1
v = spsolve(matrix[1:,1:],rhs)
error = np.max(np.abs(matrix[1:,1:] @ v-rhs))
if not np.isfinite(v[0]) or v[0]<=0 or error>1e-6:
    raise ValueError(f'invalid sheet solve: R={v[0]}, residual={error}')
print(json.dumps(dict(net=args.geometry.stem, max_pitch_um=args.pitch, nodes=n,
                      resistance_ohm=v[0], via4_count=len(via), residual_A=error)))
