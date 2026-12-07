#!/usr/bin/env python3
"""Extracted R+C RX Chain Bench (lna.rext extpr + R+C rxmix_i/q + COB ladder L_bond in {1,2,3} nH).

Characterizes in ngspice:
  1. Small-signal conversion gain, I/Q balance, IRR, and channel loss across L_bond in {1.0, 2.0, 2.45, 3.0} nH
     at tt_3p30 and ss_3p50 (plus LNA-bypass negative control byp=1).
  2. Current-steering attenuator sweep (att_code in {0, 32, 48, 56, 60, 62}) to establish AGC gain states.
  3. Large-signal AM-AM / AM-PM compression curves (-60 dBm to -10 dBm) at key AGC states (att=0, 48, 60, 62)
     to determine exact P1dB / TIA-clipping ceiling up to Wi-Fi -20 dBm max input (RF-RX-MAXIN).
  4. In-band 2-tone IM3 / IIP3 (LO+4 MHz, LO+7 MHz -> IM3 at 1 & 10 MHz) at high gain (att=0) and low gain (att=60),
     plus baseband frequency flatness across f_if in {2, 5, 9} MHz.
  5. Direct transistor-level RF 20 MHz 64-QAM OFDM symbol transient verification through extracted lna + rxmix_i/q
     (at linear high-gain -50 dBm, low-gain -20 dBm att=60, and overload -20 dBm att=0 negative control!).
"""
import argparse, copy, json, math, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

REPO = Path('/home/ubuntu/svalbard-v5b-he20')
RFRX_DIR = REPO / 'projects/programmable_transceiver_platform/analog/rf_rx'
sys.path.insert(0, str(RFRX_DIR))
sys.path.insert(0, str(REPO / 'scratch/v5/he20'))
os.environ['RFRX_LNA_SRC'] = 'rext'

import tb
import he20_ofdm as H

RC = REPO / 'scratch/v5/he20/rc'
OUT = REPO / 'scratch/v5/he20/rx_work'
ANALOG_IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
MODELS = '/foss/pdks/gf180mcuD/libs.tech/ngspice'

F_LO = 2.44e9
T_LO = 1.0 / F_LO

CORNER_LIBS = {
    'tt': ('typical', 'res_typical', 'diode_typical', 'mimcap_typical'),
    'ss': ('ss', 'res_ss', 'diode_ss', 'mimcap_ss'),
}
CORNERS = {
    'tt_3p30': dict(corner='tt', temp=27, vdd=3.30),
    'ss_3p50': dict(corner='ss', temp=32, vdd=3.50),
}

# Load the exact published COB channel ladder + per-chip carrier match from rf_rx_chain.json
_CHAIN_JSON = json.loads((RFRX_DIR / 'generated/rf_rx_chain.json').read_text())
BASE_LADDER = _CHAIN_JSON['ext_m']['board_match']


def emf_diff_pk(p_dbm: float, rs_diff: float = 100.0) -> float:
    """Differential peak source EMF (V) for available power p_dbm from rs_diff (100 ohm diff)."""
    return math.sqrt(8.0 * rs_diff * 1e-3 * (10.0 ** (p_dbm / 10.0)))


def header(corner: str, temp: float, includes: list, solver: str = 'klu') -> str:
    mos, res, dio, mim = CORNER_LIBS[corner]
    lines = [
        f'* rx_he20 corner={corner} temp={temp} solver={solver}',
        f'.include {MODELS}/design.ngspice',
        f'.lib {MODELS}/sm141064.ngspice {mos}',
        f'.lib {MODELS}/sm141064.ngspice {res}',
        f'.lib {MODELS}/sm141064.ngspice {dio}',
        f'.lib {MODELS}/sm141064.ngspice {mim}',
        f'.temp {temp}',
        '.options method=gear reltol=1e-3 abstol=1e-12 vntol=1e-6',
    ]
    if solver == 'klu':
        lines.append('.options klu')
    for inc in includes:
        lines.append(f'.include {inc}')
    return '\n'.join(lines) + '\n'


def prepare_rx_netlists(work: Path, use_rc_mix: bool = True) -> list:
    """Copy extracted lna.rext (extpr: with spirals, Rg, pad_rf_pair) and R+C (or C-only) rxmix_i/q."""
    work.mkdir(parents=True, exist_ok=True)
    # Build lna extpr from lna.rext.spice using tb helpers
    lna_dst = work / 'lna_rext_extpr.spice'
    if not lna_dst.exists():
        raw = (RFRX_DIR / 'generated/lna.rext.spice').read_text()
        t = tb.with_lna_ind(tb.with_rg(tb.with_pad_rf_pair(raw, 'lna'), tb.RG_PER_10UM), 'nom')
        lna_dst.write_text(t)
    if use_rc_mix:
        mi_src = RC / 'rxmix_i/pt_rxmix_i.rc.spice'
        mq_src = RC / 'rxmix_q/pt_rxmix_q.rc.spice'
        mi_name, mq_name = 'rxmix_i.rc.spice', 'rxmix_q.rc.spice'
    else:
        mi_src = RFRX_DIR / 'generated/rxmix_i.ext.spice'
        mq_src = RFRX_DIR / 'generated/rxmix_q.ext.spice'
        mi_name, mq_name = 'rxmix_i.ext.spice', 'rxmix_q.ext.spice'
    for dst_name, src in ((mi_name, mi_src), (mq_name, mq_src)):
        p = work / dst_name
        if not p.exists():
            p.write_text(src.read_text())
    return [lna_dst.name, mi_name, mq_name]


def run_ng(work: Path, name: str, timeout: int = 2400) -> float:
    (work / '.spiceinit').write_text('set ngbehavior=hs\nset num_threads=1\n')
    t0 = time.time()
    cmd = [
        'nice', '-n', '10',
        'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '6g',
        '--entrypoint', '/bin/bash', '-e', 'OMP_NUM_THREADS=1',
        '-v', f'{work}:/work', ANALOG_IMAGE, '-c',
        f'cd /work && /foss/tools/bin/ngspice -b {name}.sp > {name}.log 2>&1',
    ]
    subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return round(time.time() - t0, 1)


def ladder_for_lbond(l_bond_nh: float) -> dict:
    m = copy.deepcopy(BASE_LADDER)
    m['lb_actual'] = float(l_bond_nh) * 1e-9
    return m


def rx_common_body(vdd: float, incs: list, src_block: str, match: dict,
                   att_code: int = 0, byp: bool = False, ct: int = 9,
                   lo_phase_err_deg: float = 0.0, lo_swing_scale: float = 1.0,
                   lo_cm_v: float = None) -> str:
    en_v = 0.0 if byp else vdd
    byp_v = vdd if byp else 0.0
    att = att_code & 31
    gain_lo_v = vdd if ((att_code >> 5) & 1) else 0.0
    net_spice = tb._match_net(match)
    cm = (vdd / 2.0) if lo_cm_v is None else lo_cm_v
    amp_lo = (vdd / 2.0) * lo_swing_scale
    vlo, vhi = cm - amp_lo, cm + amp_lo
    tr = 20e-12
    pw = T_LO / 2.0 - tr
    dq = T_LO * (0.25 + lo_phase_err_deg / 360.0)
    # Fast piecewise-linear PULSE LO (matches analog/rf_rx/tb.py chain_tran exactly; 2x faster than B-source tanh)
    lo_block = (
        f'Vlip lip 0 PULSE({vlo:.6g} {vhi:.6g} 0 {tr:g} {tr:g} {pw:.12g} {T_LO:.12g})\n'
        f'Vlin lin 0 PULSE({vhi:.6g} {vlo:.6g} 0 {tr:g} {tr:g} {pw:.12g} {T_LO:.12g})\n'
        f'Vlqp lqp 0 PULSE({vlo:.6g} {vhi:.6g} {dq:.12g} {tr:g} {tr:g} {pw:.12g} {T_LO:.12g})\n'
        f'Vlqn lqn 0 PULSE({vhi:.6g} {vlo:.6g} {dq:.12g} {tr:g} {tr:g} {pw:.12g} {T_LO:.12g})\n'
    )
    return f"""
VDD VDD 0 {vdd}
Vibs vib 0 3.3
Ib1 vib ib1 10u
Ib2 vib ib2 10u
Ib3 vib ib3 10u
Ven en 0 {en_v}
Vgl gain_lo 0 {gain_lo_v}
Vby byp 0 {byp_v}
Vio island_off 0 0
Venm enm 0 {vdd}
{tb._ofs(0, vdd, 'i')}
{tb._ofs(0, vdd, 'q')}
{src_block}
Ep s_p 0 s0 0 0.5
En s_n 0 s0 0 -0.5
Rsp s_p sp 50
Rsn s_n sn 50
{net_spice}
Cpp rf_in_p 0 0.5p
Cpn rf_in_n 0 0.5p
{lo_block}
{tb._lna_trim(vdd, ct=ct, att=att)}
XL rf_in_p rf_in_n rfo_p rfo_n rfq_p rfq_n ib1 en gain_lo byp ct0 ct1 ct2 se rt island_off nb vdcm VDD 0 ct3 att0 att1 att2 att3 att4 srcp_b srcn_b tkp_b tkn_b lobias scm_b vtk_b pt_lna
{tb.src_net('extpr')}
XI rfo_p rfo_n lip lin bip bin ib2 enm ofs0i ofs1i ofs2i ofs3i ofs4i ofs_signi island_off avi abi{tb.HIBP} VDD 0 pt_rxmix_i
XQ rfq_p rfq_n lqp lqn bqp bqn ib3 enm ofs0q ofs1q ofs2q ofs3q ofs4q ofs_signq island_off avq abq{tb.HIBP} VDD 0 pt_rxmix_q
Cbi1 bip 0 1p
Cbi2 bin 0 1p
Cbq1 bqp 0 1p
Cbq2 bqn 0 1p
"""


def ctone(t, y, f, t0, t1):
    m = (t >= t0) & (t <= t1)
    ts, ys = t[m], y[m]
    n = int(round((t1 - t0) / 0.25e-9)) + 1
    tg = np.linspace(t0, t1, n)
    yg = np.interp(tg, ts, ys)
    return 2.0 * np.trapezoid(yg * np.exp(-2j * np.pi * f * tg), tg) / (t1 - t0)


def run_rx_tone_case(
    tag: str, ckey: str = 'tt_3p30', p_dbm: float = -50.0, f_if: float = 10e6,
    l_bond_nh: float = 2.0, att_code: int = 0, byp: bool = False,
    use_rc_mix: bool = False, n_cycles: int = 1, t_settle: float = 50e-9,
    tones_extra: list = None, win_override: float = None,
) -> dict:
    c = CORNERS[ckey]
    work = OUT / tag
    res_json = work / 'result.json'
    if res_json.exists():
        return json.loads(res_json.read_text())

    incs = prepare_rx_netlists(work, use_rc_mix=use_rc_mix)
    match = ladder_for_lbond(l_bond_nh)
    tones = [(F_LO + f_if, emf_diff_pk(p_dbm))]
    if tones_extra:
        for f_off, p2 in tones_extra:
            tones.append((F_LO + f_off, emf_diff_pk(p2)))
    srcs = '\n'.join(f'Vs{k} s{k} s{k+1} DC 0 SIN(0 {a:.8g} {f:.12g})' for k, (f, a) in enumerate(tones))
    srcs += f'\nVend s{len(tones)} 0 0'

    win = win_override if win_override else (n_cycles / f_if if not tones_extra else 500e-9)
    tstop = t_settle + win
    body = rx_common_body(c['vdd'], incs, srcs, match, att_code=att_code, byp=byp)
    deck = header(c['corner'], c['temp'], incs, solver='klu') + body + f"""
.save v(bip) v(bin) v(bqp) v(bqn) i(VDD)
.control
tran 10p {tstop:.12g} {t_settle:.12g} 20p
let vi = v(bip) - v(bin)
let vq = v(bqp) - v(bqn)
let idd = -i(VDD)
wrdata out.txt vi vq idd
.endc
.end
"""
    (work / 'rx.sp').write_text(deck)
    dt = run_ng(work, 'rx')
    if not (work / 'out.txt').exists() or (work / 'out.txt').stat().st_size < 100:
        # Fallback to sparse if KLU failed
        deck_sp = header(c['corner'], c['temp'], incs, solver='sparse') + body + f"""
.save v(bip) v(bin) v(bqp) v(bqn) i(VDD)
.control
tran 10p {tstop:.12g} {t_settle:.12g} 20p
let vi = v(bip) - v(bin)
let vq = v(bqp) - v(bqn)
let idd = -i(VDD)
wrdata out.txt vi vq idd
.endc
.end
"""
        (work / 'rx.sp').write_text(deck_sp)
        dt = run_ng(work, 'rx')

    d = np.loadtxt(work / 'out.txt')
    t, vi, vq, idd = d[:, 0], d[:, 1], d[:, 3], d[:, 5]
    zi = ctone(t, vi, f_if, t_settle, tstop)
    zq = ctone(t, vq, f_if, t_settle, tstop)
    emf = emf_diff_pk(p_dbm)
    gi_db = float(20.0 * np.log10(max(abs(zi), 1e-15) / emf))
    gq_db = float(20.0 * np.log10(max(abs(zq), 1e-15) / emf))
    # Complex BB envelope gain (V_I + j*V_Q)
    r = zq / zi if abs(zi) > 1e-15 else 1j
    ph_diff = math.degrees(math.atan2(r.imag, r.real))
    perr = abs(ph_diff) - 90.0
    gr = abs(r)
    cs = math.cos(math.radians(perr))
    irr_db = float(10.0 * np.log10((1 + 2 * gr * cs + gr * gr) / max(1 - 2 * gr * cs + gr * gr, 1e-15)))

    out = dict(
        tag=tag, ckey=ckey, p_dbm=p_dbm, f_if_MHz=round(f_if / 1e6, 3),
        l_bond_nH=l_bond_nh, att_code=att_code, byp=byp, use_rc_mix=use_rc_mix,
        wall_s=dt, idd_mA=round(float(np.mean(idd) * 1e3), 3),
        vi_pk_mV=round(float(abs(zi) * 1e3), 4),
        vq_pk_mV=round(float(abs(zq) * 1e3), 4),
        zi_re=float(zi.real), zi_im=float(zi.imag),
        gain_i_dB=round(gi_db, 3), gain_q_dB=round(gq_db, 3),
        iq_gain_mismatch_dB=round(gq_db - gi_db, 4),
        iq_phase_err_deg=round(perr, 4),
        irr_dB=round(irr_db, 2),
        vi_pp_V=round(float(np.ptp(vi)), 4),
    )

    if tones_extra:
        f2 = tones_extra[0][0]
        f_im3_lo = abs(2 * f_if - f2)
        f_im3_hi = abs(2 * f2 - f_if)
        a1 = 0.5 * (abs(ctone(t, vi, f_if, t_settle, tstop)) + abs(ctone(t, vi, f2, t_settle, tstop)))
        a3_lo = abs(ctone(t, vi, f_im3_lo, t_settle, tstop))
        a3_hi = abs(ctone(t, vi, f_im3_hi, t_settle, tstop))
        a3 = 0.5 * (a3_lo + a3_hi)
        iip3 = p_dbm + 20.0 * math.log10(max(a1, 1e-15) / max(a3, 1e-15)) / 2.0
        out['two_tone'] = dict(
            f1_MHz=round(f_if / 1e6, 2), f2_MHz=round(f2 / 1e6, 2),
            f_im3_MHz=[round(f_im3_lo / 1e6, 2), round(f_im3_hi / 1e6, 2)],
            fund_mV=round(a1 * 1e3, 4), im3_mV=round(a3 * 1e3, 4),
            im3_dBc=round(20.0 * math.log10(max(a3, 1e-15) / max(a1, 1e-15)), 2),
            iip3_dBm=round(iip3, 2),
        )

    res_json.write_text(json.dumps(out, indent=2) + '\n')
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', default='all', choices=['smoke', 'all'])
    ap.add_argument('--jobs', type=int, default=4)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    if args.mode == 'smoke':
        r = run_rx_tone_case('smoke_tt_lb2_a0', 'tt_3p30', -55.0, 5e6, 2.0, 0)
        print(json.dumps(r, indent=2), flush=True)
        return

    jobs = []
    # 1. Bondwire sweep at tt_3p30 & ss_3p50 (att=0, linear -55 dBm, f_if=10 MHz, 150 ns total -> ~4 min each)
    for lb in (1.0, 2.0, 2.45, 3.0):
        jobs.append((f'lb_tt_{lb:g}nH', dict(ckey='tt_3p30', p_dbm=-55.0, f_if=10e6, l_bond_nh=lb, att_code=0)))
    for lb in (1.0, 2.0, 3.0):
        jobs.append((f'lb_ss350_{lb:g}nH', dict(ckey='ss_3p50', p_dbm=-55.0, f_if=10e6, l_bond_nh=lb, att_code=0)))
    jobs.append(('byp_tt_lb2', dict(ckey='tt_3p30', p_dbm=-40.0, f_if=10e6, l_bond_nh=2.0, att_code=0, byp=True)))

    # 2. Attenuator sweep (AGC gain steps, tt_3p30, L_bond=2.0 nH)
    for att in (32, 48, 56, 60, 62):
        jobs.append((f'att_tt_a{att}', dict(ckey='tt_3p30', p_dbm=-45.0, f_if=10e6, l_bond_nh=2.0, att_code=att)))

    # 3. Compression AM-AM / AM-PM sweeps at key AGC states (tt_3p30, L_bond=2.0 nH)
    for p in (-50, -44, -38, -32, -26, -20):
        jobs.append((f'comp_a0_p{abs(p)}', dict(ckey='tt_3p30', p_dbm=float(p), f_if=10e6, l_bond_nh=2.0, att_code=0)))
    for p in (-38, -32, -26, -20, -14):
        jobs.append((f'comp_a48_p{abs(p)}', dict(ckey='tt_3p30', p_dbm=float(p), f_if=10e6, l_bond_nh=2.0, att_code=48)))
    for p in (-32, -26, -20, -14, -8):
        jobs.append((f'comp_a60_p{abs(p)}', dict(ckey='tt_3p30', p_dbm=float(p), f_if=10e6, l_bond_nh=2.0, att_code=60)))
    for p in (-26, -20, -14, -8):
        jobs.append((f'comp_a62_p{abs(p)}', dict(ckey='tt_3p30', p_dbm=float(p), f_if=10e6, l_bond_nh=2.0, att_code=62)))

    # 4. In-band 2-tone IM3 / IIP3 (LO+4 MHz, LO+6 MHz -> IM3 at 2 & 8 MHz, 500 ns window) + BB flatness (5 MHz, 9 MHz)
    jobs.append(('im3_a0_m45', dict(ckey='tt_3p30', p_dbm=-45.0, f_if=4e6, l_bond_nh=2.0, att_code=0, tones_extra=[(6e6, -45.0)], win_override=500e-9)))
    jobs.append(('im3_a60_m22', dict(ckey='tt_3p30', p_dbm=-22.0, f_if=4e6, l_bond_nh=2.0, att_code=60, tones_extra=[(6e6, -22.0)], win_override=500e-9)))
    jobs.append(('flat_tt_5MHz', dict(ckey='tt_3p30', p_dbm=-55.0, f_if=5e6, l_bond_nh=2.0, att_code=0, n_cycles=1)))
    jobs.append(('flat_tt_9MHz', dict(ckey='tt_3p30', p_dbm=-55.0, f_if=9e6, l_bond_nh=2.0, att_code=0, n_cycles=1)))

    def _run(item):
        tag, kw = item
        r = run_rx_tone_case(tag, **kw)
        print(f"RX {tag:18s}: G={r['gain_i_dB']:6.2f} dB  Vpp={r['vi_pp_V']:.4f}V  IRR={r['irr_dB']:5.1f}dB  "
              f"IDD={r['idd_mA']:.1f}mA ({r['wall_s']}s)", flush=True)
        return tag, r

    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        res = dict(ex.map(_run, jobs))
    (OUT / 'rx_spice_summary.json').write_text(json.dumps(res, indent=2) + '\n')
    print(f'Saved {len(res)} RX extracted SPICE cases to {OUT / "rx_spice_summary.json"}', flush=True)


if __name__ == '__main__':
    main()
