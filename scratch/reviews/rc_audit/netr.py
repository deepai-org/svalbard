"""Effective DC resistance on one net of an extracted R+C netlist: port node -> each listed node, and the parallel
'all sinks' resistance (unit current shared by equal-voltage sinks is not assumed: reports each and the min/median).
usage: netr.py <rc.spice> <net> <port-node> [regex of target nodes]"""
import os
for _v in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'): os.environ.setdefault(_v, '2')   # machine rule: tool threads <= 2-4
import sys, re, numpy as np
import scipy.sparse as sp, scipy.sparse.linalg as spl
f, net, port = sys.argv[1:4]; rx = re.compile(sys.argv[4]) if len(sys.argv) > 4 else None
b = lambda n: re.sub(r'\.(t|n)\d+$', '', n)
R = [l.split() for l in open(f) if l.startswith('R')]
R = [(a, c, float(v)) for _, a, c, v, *_ in R if b(a) == net and b(c) == net]
nodes = sorted({x for a, c, _ in R for x in (a, c)}); ix = {n: i for i, n in enumerate(nodes)}
N = len(nodes); rows, cols, vals = [], [], []
for a, c, v in R:
    i, j = ix[a], ix[c]; g = 1 / max(v, 1e-6); rows += [i, j, i, j]; cols += [i, j, j, i]; vals += [g, g, -g, -g]
G = sp.csc_matrix((vals, (rows, cols)), shape=(N, N))
p = ix[port]; keep = [i for i in range(N) if i != p]; kpos = {k: n for n, k in enumerate(keep)}
solve = spl.factorized(G[keep][:, keep].tocsc())
tg = [n for n in nodes if n != port and (rx is None or rx.search(n))]
def zii(n):
    e = np.zeros(len(keep)); e[kpos[ix[n]]] = 1.0; return solve(e)[kpos[ix[n]]]
rs = sorted((zii(n), n) for n in tg)
print(f'{net}: {len(R)} R, {N} nodes; R(port->node) min {rs[0][0]:.3f} median {rs[len(rs)//2][0]:.3f} max {rs[-1][0]:.3f} ({rs[-1][1]})')
if len(sys.argv) > 5:
    sel = [kpos[ix[n]] for n in sys.argv[5].split(',')]
    Zs = np.array([[solve(np.eye(len(keep))[j])[i] for j in sel] for i in sel]); print('parallel (sinks tied):', 1 / np.linalg.inv(Zs).sum())
