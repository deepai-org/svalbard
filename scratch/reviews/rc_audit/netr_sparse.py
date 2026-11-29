"""Sparse version of netr.py for large nets: DC resistance from the port node to the sinks of one net, all sinks tied.
usage: netr_sparse.py <rc.spice> <net> <port-node> <comma-separated sink nodes>"""
import sys, re, numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
f, net, port, sinks = sys.argv[1:5]
b = lambda n: re.sub(r'\.(t|n)\d+$', '', n)
R = [l.split() for l in open(f) if l.startswith('R')]
R = [(a, c, float(v)) for _, a, c, v, *_ in R if b(a) == net and b(c) == net]
sk = set(sinks.split(','))
# tie all sinks into one node 'SINK'
m = lambda n: 'SINK' if n in sk else n
nodes = sorted({m(x) for a, c, _ in R for x in (a, c)}); ix = {n: i for i, n in enumerate(nodes)}
rows, cols, vals = [], [], []
for a, c, v in R:
    i, j = ix[m(a)], ix[m(c)]
    if i == j: continue
    g = 1 / max(v, 1e-6); rows += [i, j, i, j]; cols += [i, j, j, i]; vals += [g, g, -g, -g]
N = len(nodes); G = coo_matrix((vals, (rows, cols)), shape=(N, N)).tocsr()
p = ix[port]; s = ix['SINK']
keep = [i for i in range(N) if i != p]; Gr = G[keep][:, keep]
I = np.zeros(N - 1); I[keep.index(s)] = 1.0
v = spsolve(Gr.tocsc(), I)
print(f'{net}: {len(R)} R, {N} nodes; R(port -> {len(sk)} sinks tied) = {v[keep.index(s)]:.3f} ohm')
