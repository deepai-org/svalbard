"""LO reference spur from supply-modulated FB edge timing (LO-11 / LO-17).
Model: FB edge error e_k = a * v(t_k - tau) (v = rail ripple about nominal), a, tau fitted to a transient R+C divider run on
the same waveform (mmd_droop.py result with t_edges_s).  e_k is sampled at f_ref (that is what the PFD does), its spectrum
taken over many waveform periods, and each line is passed through the linear closed loop (loop_design.json r5: Icp, Kv,
R C1 C2 R3 C3) to the VCO: phi_vco = Ntot * 2 pi f_ref e(f) * |G/(1+G)|.  Spur dBc = 20 log10(phi_peak / 2).
usage: spur.py <result.json of the fit run> <vnom> <waveform.txt> <f_ref_hz> [f_lo_hz] [kv_hz_v] [icp_a]"""
import sys, json, numpy as np
res = json.load(open(sys.argv[1])); vnom = float(sys.argv[2]); W = np.loadtxt(sys.argv[3]); fref = float(sys.argv[4])
flo = float(sys.argv[5]) if len(sys.argv) > 5 else 2.44e9
kv = float(sys.argv[6]) if len(sys.argv) > 6 else 90e6
icp = float(sys.argv[7]) if len(sys.argv) > 7 else 100e-6
Tp = 1.024e-6
FIT_W = '/home/ubuntu/svalbard/.claude/worktrees/power-pincur/scratch/integration/m1-pdn/out/rf/droop_asbuilt_lo_mmd_all.txt'
WF = np.loadtxt(FIT_W)                             # the waveform the fit run was driven with (mmd_droop 'all')
vf = lambda t: np.interp(np.mod(t, Tp), WF[:, 0], WF[:, 1], period=Tp)
v = lambda t: np.interp(np.mod(t, Tp), W[:, 0], W[:, 1], period=Tp)
# --- fit e_k = a v(t_k - tau) + c  (the fit run starts the waveform at tset)
te = np.array(res['t_edges_s']); f_in = res['f_in']; N = res['N']; ts = res['tset_s']
te = te[te > ts + 2e-9]
k = np.round((te - te[0]) * f_in / N); e = te - te[0] - k * N / f_in
best = None
for tau in np.arange(0, 3e-9, 10e-12):
    x = vf(te - ts - tau); A = np.vstack([x, np.ones_like(x)]).T
    sol, r, *_ = np.linalg.lstsq(A, e, rcond=None); rr = np.sum((A @ sol - e) ** 2)
    if best is None or rr < best[0]: best = (rr, tau, sol[0], sol[1])
rr, tau, a, c = best
fit_rms = np.sqrt(rr / len(e)); e_rms = np.std(e)
# --- PFD-sampled error over many periods
ntot = flo / fref; M = 1 << 15
tk = np.arange(M) / fref
ek = a * v(tk - tau); ek -= ek.mean()
win = np.hanning(M); E = np.fft.rfft(ek * win) / (win.sum() / 2)          # amplitude per line (s)
f = np.fft.rfftfreq(M, 1 / fref)
L = json.load(open('/home/ubuntu/svalbard-lomdd/projects/programmable_transceiver_platform/analog/timing/lcvco/loop_design.json'))['r5']['loop']
R, C1, C2, R3, C3 = L['r_ohm'], L['c1_f'], L['c2_f'], L['r3_ohm'], L['c3_f']
s = 2j * np.pi * np.maximum(f, 1.0)
Z1 = 1 / (1 / (R + 1 / (s * C2)) + s * C1)
Z = Z1 / (1 + s * R3 * C3)                       # R3-C3 post-filter (ideal buffer approximation)
G = icp / (2 * np.pi) * Z * 2 * np.pi * kv / s / ntot
T = np.abs(G / (1 + G))
phi = ntot * 2 * np.pi * fref * np.abs(E) * T
dbc = 20 * np.log10(np.maximum(phi, 1e-20) / 2)
i = np.argsort(dbc)[::-1][:5]
out = dict(fit=dict(a_s_per_v=a, tau_s=tau, fit_rms_ps=fit_rms * 1e12, edge_rms_ps=e_rms * 1e12, n_edges=len(e)),
           fref=fref, ntot=ntot, kv=kv, icp=icp, worst_spurs=[dict(f_hz=float(f[j]), dbc=round(float(dbc[j]), 1),
           edge_amp_ps=round(float(abs(E[j]) * 1e12), 2), loop_T=round(float(T[j]), 5)) for j in i],
           pk_edge_ps=float(np.ptp(ek) / 2 * 1e12))
print(json.dumps(out, indent=1))
