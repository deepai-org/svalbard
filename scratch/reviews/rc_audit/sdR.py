"""Per-S/D-terminal DC resistance from the supply port (bodies excluded): sdR.py <rc.spice> <net>..."""
import re, sys, numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu
F = sys.argv[1]
b = lambda n: re.sub(r'\.(t|n)\d+$', '', n)
L = [l.split() for l in open(F)]
for net in sys.argv[2:]:
    R = [(t[1], t[2], float(t[3])) for t in L if t and t[0].startswith('R') and b(t[1]) == net and b(t[2]) == net]
    sd = {x for t in L if t and t[0].startswith('X') and re.search(r'[np]fet', ' '.join(t)) for x in (t[1], t[3]) if b(x) == net}
    nodes = sorted({x for a, c, _ in R for x in (a, c)}); ix = {n: i for i, n in enumerate(nodes)}
    r_, c_, v_ = [], [], []
    for a, c, v in R:
        i, j = ix[a], ix[c]; g = 1 / max(v, 1e-6); r_ += [i, j, i, j]; c_ += [i, j, j, i]; v_ += [g, g, -g, -g]
    N = len(nodes); G = coo_matrix((v_, (r_, c_)), shape=(N, N)).tocsc()
    p = ix[net]; keep = [i for i in range(N) if i != p]; lu = splu(G[keep][:, keep].tocsc())
    rs = []
    for n in sd:
        if n not in ix: continue
        e = np.zeros(N - 1); e[keep.index(ix[n])] = 1; rs.append((lu.solve(e)[keep.index(ix[n])], n))
    rs.sort()
    print(net, len(rs), 'S/D terminals; R port->terminal min %.2f median %.2f p90 %.2f max %.2f' % (rs[0][0], rs[len(rs)//2][0], rs[int(.9*len(rs))][0], rs[-1][0]))
