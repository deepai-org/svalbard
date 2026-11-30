"""r7 logic check (LO-17): copy of scratch/lo/r4_loop/mmdmodel5.py with option gfall: G <= M1 & P0 captured on the
FALLING edge of the cell-1 clock (cell-0 Q1 1->0) instead of its rising edge.  Ratio must be exactly N for N = 16..63."""
def run(N, gfall, ncell=5, cycles=6000):
    m = N.bit_length() - 1; P = [(N >> k) & 1 for k in range(ncell)]
    E = [1 if i < m else 0 for i in range(ncell)]
    st = [[0, 0, 0] for _ in range(ncell)]; G = 0; outs = []; prev = 0
    for t in range(cycles):
        Q1, Q2, _ = st[0]; d1 = int(not Q1 and not Q2)
        st[0] = [d1, int(Q1 and G), 0]
        if gfall and Q1 == 1 and d1 == 0:          # cell-1 clock falls: capture M1 & P0 (M1 updated at the last rise)
            G = int(st[1][2] and P[0])
        edge = (d1 == 1 and Q1 == 0); i = 1
        while edge and i < ncell:
            Q1_, Q2_, M = st[i]
            if i == 1 and not gfall: G = int(M and P[0])
            modin = 1 if i == ncell - 1 else (st[i + 1][2] | (1 - E[i + 1]))
            d1_ = int(not Q1_ and not Q2_)
            st[i] = [d1_, int(M and P[i] and E[i]), int(modin and d1_)]
            edge = (d1_ == 1 and Q1_ == 0); i += 1
        if st[2][2] == 1 and prev == 0: outs.append(t)
        prev = st[2][2]
    d = [b - a for a, b in zip(outs, outs[1:])]; return set(d[5:])
for gf in (0, 1):
    bad = [N for N in range(16, 64) if run(N, gf) != {N}]
    print('gfall' if gf else 'rise ', 'bad', bad[:12], len(bad))
