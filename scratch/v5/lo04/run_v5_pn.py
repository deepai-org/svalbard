#!/usr/bin/env python3
"""Qualified Phase-Noise (PN) verification on extracted R+C v5 pt_lc_qvco5 (rf_v5s).
Uses the qualified pnq + quasi-static flicker + loop_design.r5_main methodology:
  1. .op + .noise: exact vg_tail, gm_tail, and separate 1/f noise of filtered TAILG
     (XNB 1.44u/1u + 4 Mohm ppolyf + 36 pF) and own v5 tail (82x 15.5u/0.5u = 1271u/0.5u).
  2. Injected-noise transient white PN (SCALE=100, gamma=2.0, NT=4p, T=0.18us, ts=0.04us, +1.0 dB bias corr)
     on RC-extracted rf_v5s with load C matched to real lo_ext+lo_mmd+lo_obs+spiral (~2.45 GHz):
     TT Q=8.4, TT Q=3.5, SS Q=3.5, and SS PF85 (L*0.85) Q=3.5.
  3. Quasi-static Kg = df/dVg (+/-5 mV) on RC-extracted rf_v5s for exact filtered 1/f^3 corner.
  4. Closed-loop PLL integrated RMS jitter (ps) and RMS phase noise (deg rms) via loop_design.r5_main.
Strictly max 4 concurrent ngspice workers (nice -n 10, --cpus 1, OMP_NUM_THREADS=1).
"""
import json, math, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

REPO = Path('/home/ubuntu/svalbard-v5b-qvco')
TIMING = REPO / 'projects/programmable_transceiver_platform/analog/timing'
sys.path.insert(0, str(TIMING))
sys.path.insert(0, str(TIMING / 'lcvco'))
sys.path.insert(0, str(REPO / 'scratch/v5/lo04'))
import timing_flow as tf
import run_lcvco as rl
import run_qvco_r5_ext as rx
import pn_qual as pk
import loop_design as ld

RF_V5 = str(REPO / 'scratch/v5/lo04/work_v5/rf_v5s')
OUT = REPO / 'scratch/v5/lo04/sim_v5_pn2'
OUT.mkdir(parents=True, exist_ok=True)
PROC = OUT / '_proc'
PROC.mkdir(exist_ok=True)
rx.SIM = PROC

K, TK = 1.380649e-23, 300.15
SCALE, GAMMA, NT = 100.0, 2.0, 4e-12
LS_NOM = 2.4751e-9

def run_ng(work, name, deck, timeout=3600):
    (work / f'{name}.spice').write_text(deck)
    cmd = ['nice', '-n', '10', 'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '4g',
           '-e', 'OMP_NUM_THREADS=1', '--entrypoint', '/bin/bash',
           '-v', f'{work}:/work', '-w', '/work', tf.ANALOG_IMAGE,
           '-lc', f'ngspice -b {name}.spice > {name}.log 2>&1']
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, round(time.time() - t0, 1)

def measure_tail_op_and_noise(corner, temp, vq):
    """Measure exact vg_tail, gm_tail, and SEPARATE flicker PSD of filtered TAILG and own v5 tail."""
    wd = OUT / f'noise_{corner}'
    wd.mkdir(exist_ok=True)
    vds_t = 0.276 if corner == 'tt' else 0.164
    # Pass 1: find exact DC vg_tail and measure filtered TAILG noise
    deck1 = rl.hdr(corner, temp) + f"""
.option sparse
VDD vdd 0 {vq}
IB vdd ibias 10u
XNB ibias ibias 0 0 nfet_03v3 w=1.44u l=1.0u
RFLT ibias tailg 4meg
CFLT tailg 0 36p
VTEST vtest 0 dc 0 ac 1
.control
op
print v(ibias) v(tailg)
noise v(tailg) VTEST dec 10 1k 10meg
setplot noise1
wrdata tailg_noise.txt onoise_spectrum
quit
.endc
.end
"""
    run_ng(wd, 'tailg', deck1, timeout=300)
    log1 = (wd / 'tailg.log').read_text(errors='replace')
    vg = float(re.search(r'v\(ibias\)\s*=\s*([-+0-9.eE]+)', log1).group(1))

    # Pass 2: measure PURE own v5 tail noise (82x 15.5u/0.5u) biased from noiseless DC voltage source vg
    deck2 = rl.hdr(corner, temp) + f"""
.option sparse
VGAC g_own 0 dc {vg:.6f} ac 1
VDS_SRC vds_src 0 dc {vds_t}
RD_OWN vds_src d_own 1
XTAIL d_own g_own 0 0 nfet_03v3 w=15.5u l=0.5u m=82
.control
op
print i(VDS_SRC)
ac dec 1 1k 10k
let gm_tail = abs(-i(VDS_SRC))
print gm_tail
noise v(d_own) VGAC dec 10 1k 10meg
setplot noise1
wrdata tailown_noise.txt inoise_spectrum
quit
.endc
.end
"""
    rc, dt = run_ng(wd, 'tailown', deck2, timeout=300)
    log2 = (wd / 'tailown.log').read_text(errors='replace')
    gm = float(re.search(r'^0\s+1\.000000e\+03\s+([-+0-9.eE]+)', log2, re.M).group(1))
    d_tg = np.loadtxt(wd / 'tailg_noise.txt')
    d_ow = np.loadtxt(wd / 'tailown_noise.txt')
    return dict(
        corner=corner, vg_tail=vg, gm_tail=gm,
        f=d_tg[:, 0].tolist(),
        raw_tailg=d_tg[:, 1].tolist(),
        raw_tailown=d_ow[:, 1].tolist(),
    )

def make_rf_deck(work, name, corner, temp, vdie, vq, band, vt, qt, ls_scale, cw, rser, vg_val, T, extra_spice=''):
    fn = rx.processed(RF_V5, 'RC', cw, rser)
    (work / fn).write_text((PROC / fn).read_text())
    pn = rx.ports(RF_V5, 'RC')
    conn = {'VSS': '0', 'IP': 'ip', 'IN': 'in', 'QP': 'qp', 'QN': 'qn',
            'TSI': 'tsi', 'TSQ': 'tsq', 'VDDCI': 'vddci', 'VDDCQ': 'vddcq'}
    for p in pn:
        b = re.match(r'(B\d)_[IQ]', p)
        if b: conn[p] = b.group(1).lower()
        elif p.startswith('VDD_'): conn[p] = 'vdd'
        elif p.startswith('VTUNE'): conn[p] = 'vt'
        elif p.startswith('IBIAS'): conn[p] = 'ibias'
        elif p.startswith('CMLSEL'): conn[p] = 'cmlsel'
    xline = 'XRF ' + ' '.join(conn[p] for p in pn) + ' pt_lc_qvco_rf'
    bits = ''.join(f'VB{k} b{k} 0 {vdie if (band >> k) & 1 else 0}\n' for k in range(4))

    ls = LS_NOM * ls_scale
    w0 = 2 * math.pi * 2.45e9
    if qt is None:
        rs = 4.46
        csub, rsub = 17.7e-15, 224.0
        q_eff = (w0 * ls) / rs
    else:
        csub, rsub = 26.0e-15, 200.0
        g_sub = (w0 * csub) ** 2 * rsub / (1.0 + (w0 * csub * rsub) ** 2)
        g_tot = 1.0 / (qt * w0 * ls)
        g_ser = max(g_tot - g_sub, 0.5 * g_tot)
        xl = w0 * ls
        rs = (1.0 - math.sqrt(max(1.0 - 4.0 * (g_ser * xl) ** 2, 1e-6))) / (2.0 * g_ser)
        q_eff = qt

    # Matched capacitive + resistive load replicating real extracted lo_ext + lo_mmd + lo_mmd_qdum + lo_obs + spiral C
    # (~185 fF single-ended/node -> brings b=4 right to ~2.45-2.50 GHz matching real-load matrix!)
    load = """
CEXT_IP ip 0 185f
CEXT_IN in 0 185f
CEXT_QP qp 0 185f
CEXT_QN qn 0 185f
REXT_IP ip 0 12k
REXT_IN in 0 12k
REXT_QP qp 0 12k
REXT_QN qn 0 12k
"""
    deck = rl.hdr(corner, temp) + f""".include {fn}
.option method=gear reltol=1e-4 abstol=1e-13 vntol=1e-8
VDD vdd 0 {vq}
VCS cmlsel 0 0
VT vt 0 {vt}
VIB ibias 0 {vg_val:.6f}
{bits}{xline}
LI ip mi {ls:.6e}
RI mi in {rs:.4f}
CSIP ip sip {csub:.4e}
RSIP sip 0 {rsub:.2f}
CSIN in sin {csub:.4e}
RSIN sin 0 {rsub:.2f}
LQ qp mq {ls:.6e}
RQ mq qn {rs:.4f}
CSQP qp sqp {csub:.4e}
RSQP sqp 0 {rsub:.2f}
CSQN qn sqn {csub:.4e}
RSQN sqn 0 {rsub:.2f}
{load}
IKI ip in pulse(0 1m 0.5n 0.1n 0.1n 1n 1)
IKQ qp qn pulse(0 1m 0.7n 0.1n 0.1n 1n 1)
EDI di 0 ip in 1
{extra_spice}
.save v(di)
.control
set noinit
tran 2p {T:.4e} 0 4p
linearize v(di)
wrdata {name}.txt v(di)
quit
.endc
.end
"""
    return deck, ls, q_eff

def run_white_pn(case, vg_tail, gm_tail):
    name = case['name']
    wd = OUT / name
    wd.mkdir(exist_ok=True)
    ls = LS_NOM * case['ls_scale']
    ql = case['q_loaded']
    f0 = case['f_est']
    g_side = 2.0 / (ql * 2.0 * math.pi * f0 * ls)
    sn = math.sqrt(SCALE * 4.0 * K * TK * (1.0 + GAMMA) * g_side / (2.0 * NT))
    st = math.sqrt(SCALE * 4.0 * K * TK * GAMMA * gm_tail / (2.0 * NT))
    extra = (''.join(f'INZ{n} {n} 0 dc 0 trnoise({sn:.4e} {NT} 0 0)\n' for n in ('ip', 'in', 'qp', 'qn')) +
             ''.join(f'INT{n} {n} 0 dc 0 trnoise({st:.4e} {NT} 0 0)\n' for n in ('tsi', 'tsq')))
    deck, ls_used, q_eff = make_rf_deck(
        wd, name, case['corner'], case['temp'], case['vdie'], case['vq'],
        case['band'], case['vt'], case['qt'], case['ls_scale'], case['cw'], case['rser'],
        vg_tail, T=0.18e-6, extra_spice=extra
    )
    rc, dt = run_ng(wd, name, deck, timeout=3600)
    dat = np.loadtxt(wd / f'{name}.txt')
    t, x = dat[:, 0], dat[:, 1]
    ok, f, a, dr = pk.osc_check(t, x, 0.04e-6)
    fo, fr, l = pk.phase_psd(t, x, 0.04e-6, nseg_cycles=64)
    meas, nb = pk.band_avg(fr, l, 20e6, 150e6)
    l1m = meas - 10.0 * math.log10(SCALE) + 1.0  # +1.0 dB short-window bias correction
    rec = dict(
        case=name, corner=case['corner'], vq=case['vq'], band=case['band'], vt=case['vt'],
        qt=case['qt'], ls_scale=case['ls_scale'], q_loaded=ql, vg_tail=round(vg_tail, 5),
        gm_tail_ms=round(gm_tail * 1e3, 2), g_side_ms=round(g_side * 1e3, 2),
        oscillates=ok, f_hz=f, amp_diff_peak_v=a, amp_drift=dr,
        L1M_white_dbc_hz=round(l1m, 2), bins=nb, bias_corr_db=1.0, wall_s=dt
    )
    print(f"[PN_WHITE] {name:16s} osc={ok} f={f/1e9:.4f}G Vpk={a:.3f}V L(1M)={l1m:.2f} dBc/Hz ({dt:.0f}s)", flush=True)
    return rec

def run_qs_kg(case, vg_tail, d=0.005):
    fs = []
    for sgn in (-1, +1):
        nm = f"qs_{case['name']}_{'p' if sgn > 0 else 'm'}"
        wd = OUT / nm
        wd.mkdir(exist_ok=True)
        deck, _, _ = make_rf_deck(
            wd, nm, case['corner'], case['temp'], case['vdie'], case['vq'],
            case['band'], case['vt'], case['qt'], case['ls_scale'], case['cw'], case['rser'],
            vg_tail + sgn * d, T=40e-9
        )
        run_ng(wd, nm, deck, timeout=900)
        dat = np.loadtxt(wd / f'{nm}.txt')
        tc = pk.crossings(dat[:, 0], dat[:, 1])
        tc = tc[tc > 20e-9]
        fs.append((len(tc) - 1) / (tc[-1] - tc[0]))
    kg = (fs[1] - fs[0]) / (2 * d)
    print(f"[PN_KG] {case['name']:16s} Kg = {kg/1e6:+.1f} MHz/V (f-={fs[0]/1e9:.5f}G, f+={fs[1]/1e9:.5f}G)", flush=True)
    return kg

def main():
    for cw, rser in ((1.0, 0.0), (1.0, 5.0), (0.90, 5.0)):
        rx.processed(RF_V5, 'RC', cw, rser)

    n_tt = measure_tail_op_and_noise('tt', 27, 2.765)
    n_ss = measure_tail_op_and_noise('ss', 32, 2.756)
    print(f"[TAIL_NOISE] TT: Vg={n_tt['vg_tail']:.4f}V gm={n_tt['gm_tail']*1e3:.1f}mS | SS: Vg={n_ss['vg_tail']:.4f}V gm={n_ss['gm_tail']*1e3:.1f}mS", flush=True)

    cases = [
        dict(name='TT_b4_Q84',      corner='tt', temp=27, vdie=3.30, vq=2.765, band=4,  vt=1.40, qt=None, ls_scale=1.00, cw=1.00, rser=0.0, q_loaded=6.5,  f_est=2.45e9),
        dict(name='TT_b4_Q35',      corner='tt', temp=27, vdie=3.30, vq=2.765, band=4,  vt=1.40, qt=3.5,  ls_scale=1.00, cw=1.00, rser=0.0, q_loaded=3.10, f_est=2.45e9),
        dict(name='SS_b4_Q35',      corner='ss', temp=32, vdie=3.50, vq=2.756, band=4,  vt=1.40, qt=3.5,  ls_scale=1.00, cw=1.00, rser=5.0, q_loaded=3.10, f_est=2.45e9),
        dict(name='SS_PF85_b12_Q35',corner='ss', temp=32, vdie=3.50, vq=2.756, band=12, vt=1.40, qt=3.5,  ls_scale=0.85, cw=0.90, rser=5.0, q_loaded=3.07, f_est=2.45e9),
    ]
    noise_map = {'tt': n_tt, 'ss': n_ss}
    with ThreadPoolExecutor(max_workers=2) as ex:
        white_res = list(ex.map(lambda c: run_white_pn(c, noise_map[c['corner']]['vg_tail'], noise_map[c['corner']]['gm_tail']), cases))

    # Measure Kg = df/dVg on TT_b4_Q35 and SS_b4_Q35 (4 short 40ns runs)
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_tt = ex.submit(run_qs_kg, cases[1], n_tt['vg_tail'])
        f_ss = ex.submit(run_qs_kg, cases[2], n_ss['vg_tail'])
        kg_map = {'tt': f_tt.result(), 'ss': f_ss.result()}

    vco_cases = {}
    flick_summary = {}
    for wr in white_res:
        cn = wr['corner']
        nm = noise_map[cn]
        f = np.array(nm['f'])
        rtg = np.array(nm['raw_tailg'])
        row = np.array(nm['raw_tailown'])
        # ngspice wrdata of onoise_spectrum / inoise_spectrum is V/rtHz when > 1e-11, V^2/Hz otherwise
        sv_tg = rtg ** 2 if np.median(rtg) > 1e-11 else rtg
        sv_ow = row ** 2 if np.median(row) > 1e-11 else row
        # Total gate-referred noise on tail: filtered TAILG + own tail / 2 (2 uncorrelated cores)
        sv_tot = sv_tg + sv_ow / 2.0
        K_g = kg_map[cn]
        # +3 dB margin on flicker for NMOS/PMOS pair CM contribution (conservative, matching v4 flick.py)
        lfl_100k = float(10.0 * np.log10(2.0 * (K_g ** 2) * np.interp(1e5, f, sv_tot) / (2.0 * (1e5 ** 2))))
        l1m = wr['L1M_white_dbc_hz']
        f3 = 1e5 * 10.0 ** ((lfl_100k - (l1m + 20.0)) / 10.0)
        flick_summary[wr['case']] = dict(
            Kg_MHz_V=round(K_g / 1e6, 2),
            sv_tailg_100k_v2hz=float(np.interp(1e5, f, sv_tg)),
            sv_tailown_100k_v2hz=float(np.interp(1e5, f, sv_ow)),
            L_flicker_100k_dbc_hz=round(lfl_100k, 2),
            f3_corner_khz=round(f3 / 1e3, 1)
        )
        vco_cases[wr['case']] = (l1m, lfl_100k, f"v5 rf_v5s {wr['case']} extracted R+C")
        vco_cases[wr['case'] + '_plus3dB'] = (l1m + 3.0, lfl_100k + 3.0, f"v5 rf_v5s {wr['case']} +3 dB sensitivity")

    r5 = ld.r5_main(vco_cases)
    pll_summary = {}
    for k, v in r5['cases'].items():
        jps = v['worst_jitter_ps']['total']
        deg_rms = 360.0 * 2.45e9 * jps * 1e-12
        pll_summary[k] = dict(
            L1M_white_dbc_hz=v['vco_l1m_white'],
            L_flicker_100k_dbc_hz=v['vco_flicker_l100k'],
            f3_corner_khz=round(v['f3_corner_hz'] / 1e3, 1),
            worst_jitter_ps=round(jps, 4),
            worst_phase_noise_deg_rms=round(deg_rms, 3),
            worst_pm_deg=round(v['worst_pm_deg'], 1),
            mask_fail_points=v['mask_fail_points'],
            pass_lt_1p5_deg_rms=bool(deg_rms < 1.5 and v['pass_']),
        )
        print(f"[PLL_PN] {k:24s} L1M={v['vco_l1m_white']:6.2f} f3={v['f3_corner_hz']/1e3:6.1f}kHz "
              f"j_rms={jps:.3f}ps ({deg_rms:.3f} deg rms) PM={v['worst_pm_deg']:.1f}deg PASS={deg_rms < 1.5 and v['pass_']}", flush=True)

    summary = dict(
        bench_qualified=True,
        white_pn=white_res,
        flicker=flick_summary,
        pll_closed_loop=pll_summary,
        all_nominal_pass=all(pll_summary[w['case']]['pass_lt_1p5_deg_rms'] for w in white_res),
    )
    (REPO / 'scratch/v5/lo04/pn_v5_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print("\n=== SAVED scratch/v5/lo04/pn_v5_summary.json ===", flush=True)

if __name__ == '__main__':
    main()
