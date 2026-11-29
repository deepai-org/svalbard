"""R between two tied node sets of one net: netr2.py <rc.spice> <net> <setA regex on device lines> <setB regex>
set = terminals (on <net>) of the device lines matching the regex."""
import sys, re, numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
f, net, ra, rb = sys.argv[1:5]
b = lambda n: re.sub(r'\.(t|n)\d+$', '', n)
lines = [l.split() for l in open(f)]
R = [(t[1], t[2], float(t[3])) for t in lines if t and t[0].startswith('R') and b(t[1]) == net and b(t[2]) == net]
def term(rx):
    return {x for t in lines if t and t[0][0] in 'XM' and re.search(rx, ' '.join(t)) for x in t[1:] if b(x) == net and '=' not in x}
A, B = term(ra), term(rb)
m = lambda n: 'A' if n in A else ('B' if n in B else n)
nodes = sorted({m(x) for a, c, _ in R for x in (a, c)} | {'A', 'B'}); ix = {n: i for i, n in enumerate(nodes)}
r_, c_, v_ = [], [], []
for a, c, v in R:
    i, j = ix[m(a)], ix[m(c)]
    if i == j: continue
    g = 1 / max(v, 1e-6); r_ += [i, j, i, j]; c_ += [i, j, j, i]; v_ += [g, g, -g, -g]
N = len(nodes); G = coo_matrix((v_, (r_, c_)), shape=(N, N)).tocsr()
s = ix['B']; keep = [i for i in range(N) if i != s]; I = np.zeros(N - 1); I[keep.index(ix['A'])] = 1
v = spsolve(G[keep][:, keep].tocsc(), I)
print(f'{net}: |A|={len(A)} |B|={len(B)} R(A-B) = {v[keep.index(ix["A"])]:.3f} ohm')
