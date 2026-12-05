#!/usr/bin/env python3
"""RFT-06: End-to-end extracted RF TX chain bench with real extracted pt_lo_txbuf LO.

Runs pt_txmix_i + pt_txmix_q + pt_txsum + pt_rfdriver (i13) driven either by:
  - ideal rail-to-rail square LO (baseline matching analog/rf_tx/run_benches.py & RFT-07), or
  - real extracted pt_lo_txbuf (C-only or R+C), via:
      * twostage (default for R+C rf_tx):
          Stage 1: pt_lo_txbuf driving real extracted pt_txmix_i + pt_txmix_q + pt_txsum
                   for tsettle + win (default 60 ns + win), capturing exact dynamically-loaded
                   settled LO waveforms at the txmix_i/q gate ports + lo_txbuf IDD.
          Stage 2: pt_txmix_i + pt_txmix_q + pt_txsum + pt_rfdriver (i13) + matched board load
                   driven by the exact Stage-1 settled LO waveforms for 5 ns + win (phase-aligned).
      * cosim: single-netlist direct co-simulation of all 5 blocks for tsettle + win.

Re-run in minutes once the LO-16 R+C-fixed pt_lo_txbuf lands:
  python3 run_rft06.py --txbuf /path/to/new_lo_txbuf.rc.spice --txbuf-label lo16_fixed_rc

Read-only on repos; writes all decks, logs, waveforms, and JSON summaries under --outdir.
"""
import argparse
import json
import math
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

V4B_ANALOG = Path('/home/ubuntu/svalbard-v4b/projects/programmable_transceiver_platform/analog')
RFTX_GEN = V4B_ANALOG / 'rf_tx' / 'generated'
TIMING_GEN = V4B_ANALOG / 'timing' / 'generated'
RC_DIR = Path('/home/ubuntu/svalbard/scratch/v4b-sims/rc')
DEFAULT_OUT = Path('/home/ubuntu/svalbard/scratch/v4b-sims/rft06')

ANALOG_IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
MODELS = '/foss/pdks/gf180mcuD/libs.tech/ngspice'
CORNER_LIBS = {
    'tt': ('typical', 'res_typical', 'diode_typical', 'mimcap_typical'),
    'ss': ('ss', 'res_ss', 'diode_ss', 'mimcap_ss'),
    'ff': ('ff', 'res_ff', 'diode_ff', 'mimcap_ff'),
}

F_LO = 2.44e9
T_LO = 1.0 / F_LO
F_BB = F_LO / 40.0  # 61.0 MHz exact integer sub-harmonic (40 LO cycles = 1 BB cycle)

BOARD = dict(
    choke_l_bias_tee=20e-9,
    balun_ratio_ohm=200.0,
    balun_loss_db=1.0,
    q_l=30.0,
)

# Realistic per-corner differential input into pt_lo_txbuf (from lo_ext a4 + 2.1 mm M4 line, jtxb.py / tvp.py)
# jtxb.py measured 1.08 Vppd (0.27 V/leg) at tt and 0.74 Vppd (0.185 V/leg) at ss; using tvp.py conservative levels.
DEFAULT_LO_AMP = {'tt': 0.25, 'ss': 0.17, 'ff': 0.25}
DEFAULT_LO_CM = 2.5

CORNER_PRESETS = {
    'tt_3p30': dict(corner='tt', temp=27, vdd=3.30),
    'ss_3p15': dict(corner='ss', temp=32, vdd=3.15),
    'ss_3p50': dict(corner='ss', temp=32, vdd=3.50),
    'ff_3p35': dict(corner='ff', temp=22, vdd=3.35),
}

MODE_PRESETS = {
    'cw_sat': dict(vin_i=1.0, vin_q=0.0, sat=1, fbb=None),
    'cw_lin': dict(vin_i=0.3, vin_q=0.0, sat=0, fbb=None),
    'ssb_lin': dict(vin_i=0.3, vin_q=0.3, sat=0, fbb=F_BB),
    'ssb_sat': dict(vin_i=1.0, vin_q=1.0, sat=1, fbb=F_BB),
}


def uniquify_subckts(text: str, prefix: str, keep=('pt_lo_txbuf',)) -> str:
    """Rename internal subckts (e.g. p_nfet_*) so hierarchical C-only netlists never collide."""
    keep_l = {k.lower() for k in keep}
    names = []
    for line in text.splitlines():
        tok = line.strip().split()
        if len(tok) >= 2 and tok[0].lower() == '.subckt' and tok[1].lower() not in keep_l:
            names.append(tok[1])
    if not names:
        return text
    out = text
    for n in sorted(set(names), key=len, reverse=True):
        out = re.sub(rf'(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])', f'{prefix}__{n}', out)
    return out


def rf_netlists(rf_view: str) -> dict:
    if rf_view == 'rc':
        return {
            'txmix_i': RC_DIR / 'txmix_i' / 'pt_txmix_i.rc.spice',
            'txmix_q': RC_DIR / 'txmix_q' / 'pt_txmix_q.rc.spice',
            'txsum': RC_DIR / 'txsum' / 'pt_txsum.rc.spice',
            'rfdriver': RC_DIR / 'rfdriver' / 'pt_rfdriver.rc_gf.spice',
        }
    elif rf_view == 'conly':
        return {
            'txmix_i': RFTX_GEN / 'txmix_i.ext.spice',
            'txmix_q': RFTX_GEN / 'txmix_q.ext.spice',
            'txsum': RFTX_GEN / 'txsum.ext.spice',
            'rfdriver': RFTX_GEN / 'rfdriver.ext.spice',
        }
    raise ValueError(f'Unknown rf_view: {rf_view}')


def header(corner: str, temp: float, includes: list, solver: str = 'sparse') -> str:
    mos, res, dio, mim = CORNER_LIBS[corner]
    lines = [
        f'* RFT-06 bench corner={corner} temp={temp} solver={solver}',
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


def pad_load(p='pad_p', n='pad_n', match=None, feed='vdd_d') -> str:
    t = f'RPADP {p} padx_p 2\nRPADN {n} padx_n 2\nCPADP padx_p 0 1p\nCPADN padx_n 0 1p\n'
    t += f'VFEED fdx {feed} 0\n'
    feed = 'fdx'
    if not match:
        lb = BOARD['choke_l_bias_tee']
        return t + (
            f'LFP padx_p {feed} {lb}\nLFN padx_n {feed} {lb}\n'
            'CBKP padx_p lp 10n\nCBKN padx_n ln 10n\nRLOAD lp ln 50\nRLDC lp 0 1e6\nRLDCN ln 0 1e6\n'
        )
    w = 2 * math.pi * match['f']
    q, lr = match['q_l'], match['choke_l']
    t += (
        f'LFP padx_p fp {lr}\nRFP fp {feed} {w * lr / q}\nLFN padx_n fn {lr}\nRFN fn {feed} {w * lr / q}\n'
        'CBKP padx_p bp 100p\nCBKN padx_n bn 100p\nRBDC bp 0 1e6\nRBDCN bn 0 1e6\n'
    )
    nr = float(math.sqrt(match['balun_ratio_ohm'] / 50.0))
    a = 10 ** (match['balun_loss_db'] / 20.0)
    r_ser = 50.0 * (a * a - 1) / (2 * a)
    r_sh = 50.0 * (a + 1) / (a - 1)
    t += (
        f'ETB s1 s2 bp bn {1 / nr:.6g}\nVTBS s1 s3 0\nFTB bp bn VTBS {1 / nr:.6g}\nRS2 s2 0 1e6\n'
        f'RAS1 s3 s3x {r_sh:.6g}\nVAS s3x s2 0\nRAP s3 lp {r_ser / 2:.6g}\nRAN s2 ln {r_ser / 2:.6g}\n'
        f'RAS2 lp ln {r_sh:.6g}\nRLOAD lp ln 50\n'
    )
    return t


def design_match(y_pad: complex, f: float = F_LO) -> dict:
    w = 2 * math.pi * f
    b = y_pad.imag
    choke = float(1.0 / (2 * w * b)) if b > 0 else BOARD['choke_l_bias_tee']
    return dict(
        f=float(f),
        q_l=BOARD['q_l'],
        choke_l=choke,
        balun_ratio_ohm=BOARD['balun_ratio_ohm'],
        balun_loss_db=BOARD['balun_loss_db'],
        r_out_ohm=float(1.0 / y_pad.real),
        pad_susceptance_S=float(b),
    )


def zout_deck(rfdriver_inc: str, corner='tt', temp=27, vdd=3.3, gain=15, f=F_LO, out='zout.txt', solver='klu') -> str:
    g = [vdd * ((gain >> k) & 1) for k in range(4)]
    return header(corner, temp, [rfdriver_inc], solver=solver) + f"""
VDD vdd 0 {vdd}
VSS VSS 0 0
VEN en 0 {vdd}
VM mute 0 0
VB byp 0 0
VG0 g0 0 {g[0]}
VG1 g1 0 {g[1]}
VG2 g2 0 {g[2]}
VG3 g3 0 {g[3]}
IB 0 ib 10u
VIP inps 0 2.82
VIN inns 0 2.82
RIP inps inp 0.001
RIN inns inn 0.001
VSE se 0 0
X1 vdd VSS inp inn pad_p pad_n ib en mute byp g0 g1 g2 g3 se ab ap ac pt_rfdriver
RPP pad_p padx_p 2
RPN pad_n padx_n 2
CPP padx_p 0 1p
CPN padx_n 0 1p
LZP padx_p vdd 1u
LZN padx_n vdd 1u
IT padx_n padx_p DC 0 AC 1
.control
ac lin 1 {f} {f}
let y = 1/(v(padx_p)-v(padx_n))
wrdata {out} real(y) imag(y)
.endc
.end
"""


def bb_sources(name, vdiff_i, vdiff_q, fbb=None, cm=1.65, phase_shift_deg=0.0) -> str:
    if fbb is None:
        return (
            f'V{name}ip {name}ip 0 DC {cm + vdiff_i / 2}\nV{name}in {name}in 0 DC {cm - vdiff_i / 2}\n'
            f'V{name}qp {name}qp 0 DC {cm + vdiff_q / 2}\nV{name}qn {name}qn 0 DC {cm - vdiff_q / 2}\n'
        )
    a, b = vdiff_i / 2, vdiff_q / 2
    phi_i = (90.0 + phase_shift_deg) % 360.0
    phi_q = (0.0 + phase_shift_deg) % 360.0
    return (
        f'V{name}ip {name}ip 0 SIN({cm} {a} {fbb} 0 0 {phi_i:.6f})\n'
        f'V{name}in {name}in 0 SIN({cm} {-a} {fbb} 0 0 {phi_i:.6f})\n'
        f'V{name}qp {name}qp 0 SIN({cm} {b} {fbb} 0 0 {phi_q:.6f})\n'
        f'V{name}qn {name}qn 0 SIN({cm} {-b} {fbb} 0 0 {phi_q:.6f})\n'
    )


def ideal_lo_block(vdd, f_lo) -> str:
    t = 1.0 / f_lo
    q = t / 4.0
    return (
        f'VDTB vdd_tb 0 {vdd}\n'
        f'Vloip loip_s 0 PULSE(0 {vdd} 0 30p 30p {t / 2 - 30e-12} {t})\n'
        f'Vloin loin_s 0 PULSE({vdd} 0 0 30p 30p {t / 2 - 30e-12} {t})\n'
        f'Rloip loip_s loip 50\nRloin loin_s loin 50\n'
        f'Vloqp loqp_s 0 PULSE(0 {vdd} {q} 30p 30p {t / 2 - 30e-12} {t})\n'
        f'Vloqn loqn_s 0 PULSE({vdd} 0 {q} 30p 30p {t / 2 - 30e-12} {t})\n'
        f'Rloqp loqp_s loqp 50\nRloqn loqn_s loqn 50\n'
    )


def txbuf_lo_block(vdd, f_lo, lo_amp, lo_cm, lo_wire_ff) -> str:
    q = 0.25 / f_lo
    wire = ''.join(f'CLOW_{n} lo{n} 0 {lo_wire_ff}f\n' for n in ('ip', 'in', 'qp', 'qn')) if lo_wire_ff > 0 else ''
    return (
        f'VDTB vdd_tb 0 {vdd}\n'
        f'VTB_IP tb_ip 0 SIN({lo_cm} {lo_amp} {f_lo})\n'
        f'VTB_IN tb_in 0 SIN({lo_cm} {-lo_amp} {f_lo})\n'
        f'VTB_QP tb_qp 0 SIN({lo_cm} {lo_amp} {f_lo} {q})\n'
        f'VTB_QN tb_qn 0 SIN({lo_cm} {-lo_amp} {f_lo} {q})\n'
        'XTB tb_ip tb_in tb_qp tb_qn loip loin loqp loqn vdd_tb VSS pt_lo_txbuf\n'
        + wire
    )


def stage1_lo_deck(includes, *, corner, temp, vdd, vin_i, vin_q, sat, fbb,
                   tsettle, lo_amp, lo_cm, lo_wire_ff, out='stage1.txt') -> tuple:
    """Stage 1: real pt_lo_txbuf driving real extracted pt_txmix_i + pt_txmix_q + pt_txsum.
    Captures exact dynamically-loaded settled LO gate waveforms from t_cut = tsettle - 5 ns to tstop."""
    bb = bb_sources('bb', vin_i, vin_q, fbb)
    dac = bb_sources('dac', 0.0, 0.0, None)
    lo = txbuf_lo_block(vdd, F_LO, lo_amp, lo_cm, lo_wire_ff)
    win = (1.0 / fbb) if fbb else (8.0 / F_LO)
    t_pre = 5e-9
    t_cut = max(0.0, tsettle - t_pre)
    tstop = tsettle + win
    # Load txsum output with rfdriver input capacitance (~35 fF/leg) so mixer/summer operate at exact DC/AC point
    deck = header(corner, temp, includes, solver='klu') + f"""
VDMI vdd_mi 0 {vdd}
VDMQ vdd_mq 0 {vdd}
VDS vdd_s 0 {vdd}
VSS VSS 0 0
VENMI en_mi 0 {vdd}
VENMQ en_mq 0 {vdd}
VENS en_s 0 {vdd}
VSEL sel 0 0
VSAT satm 0 {vdd * sat}
IBMI 0 ib_mi 10u
IBMQ 0 ib_mq 10u
{bb}{dac}{lo}
XMI vdd_mi VSS bbip bbin dacip dacin loip loin ip in ib_mi en_mi sel satm atbmi_b atbmi_t pt_txmix_i
XMQ vdd_mq VSS bbqp bbqn dacqp dacqn loqp loqn qp qn ib_mq en_mq sel satm atbmq_b atbmq_t pt_txmix_q
XS vdd_s VSS ip in qp qn sp sn en_s atbs_cm pt_txsum
CSLOAD_P sp 0 35f
CSLOAD_N sn 0 35f
.control
tran 2p {tstop:.12g} {t_cut:.12g} 5p
wrdata {out} v(loip) v(loin) v(loqp) v(loqn) i(VDTB) v(sp)-v(sn)
.endc
.end
"""
    return deck, t_cut, tsettle, tstop


def write_pwl_inc(work: Path, t, waves: dict, t_cut: float, dt_pwl: float = 5e-12) -> str:
    """Resample Stage-1 settled LO waveforms onto uniform dt_pwl grid starting at t=0 and emit ngspice PWL.
    Each PWL voltage source drives the mixer LO gate through a 1 ohm series resistor (RC pole > 2 THz,
    zero phase/amplitude impact) to prevent ideal V-source-into-cap PWL slope-discontinuity timestep stalls."""
    t_end = float(t[-1] - t_cut)
    npts = int(math.ceil(t_end / dt_pwl)) + 1
    tg = np.linspace(0.0, t_end, npts)
    lines = ['* Settled real pt_lo_txbuf LO gate waveforms (from Stage 1)']
    for node, sig in waves.items():
        yg = np.interp(tg + t_cut, t, sig)
        lines.append(f'Vpwl_{node} {node}_pwl 0 PWL(')
        for ti, vi in zip(tg, yg):
            lines.append(f'+ {ti:.12g} {vi:.6f}')
        lines.append('+ )')
        lines.append(f'Rpwl_{node} {node}_pwl {node} 1.0')
    fn = 'lo_pwl.inc'
    (work / fn).write_text('\n'.join(lines) + '\n')
    return fn


def chain_deck(includes, lo_spice_block, match, *, corner, temp, vdd, vin_i, vin_q, sat, fbb,
               tsettle, phase_shift_deg=0.0, gain=15, out='w.txt', solver='sparse') -> tuple:
    g = [vdd * ((gain >> k) & 1) for k in range(4)]
    bb = bb_sources('bb', vin_i, vin_q, fbb, phase_shift_deg=phase_shift_deg)
    dac = bb_sources('dac', 0.0, 0.0, None)
    win = (1.0 / fbb) if fbb else (8.0 / F_LO)
    tstop = tsettle + win
    tstart = max(0.0, tsettle - 1e-9)
    dt = '2p'
    tmax = '4p'
    deck = header(corner, temp, includes, solver=solver) + f"""
VDMI vdd_mi 0 {vdd}
VDMQ vdd_mq 0 {vdd}
VDS vdd_s 0 {vdd}
VDD vdd_d 0 {vdd}
VSS VSS 0 0
VENMI en_mi 0 {vdd}
VENMQ en_mq 0 {vdd}
VENS en_s 0 {vdd}
VEND en_d 0 {vdd}
VSEL sel 0 0
VSAT satm 0 {vdd * sat}
VMUTE mute 0 0
VBYP byp 0 0
VG0 g0 0 {g[0]}
VG1 g1 0 {g[1]}
VG2 g2 0 {g[2]}
VG3 g3 0 {g[3]}
IBMI 0 ib_mi 10u
IBMQ 0 ib_mq 10u
IBD 0 ib_d 10u
* Rail compliance clamps on ideal bias sources (prevents bogus ~4 V DC root per RFT-07 start_diag.py)
.model dclamp D(IS=1e-14)
DCL_MI ib_mi vdd_mi dclamp
DCL_MQ ib_mq vdd_mq dclamp
DCL_D ib_d vdd_d dclamp
VSE se 0 0
{bb}{dac}{lo_spice_block}
XMI vdd_mi VSS bbip bbin dacip dacin loip loin ip in ib_mi en_mi sel satm atbmi_b atbmi_t pt_txmix_i
XMQ vdd_mq VSS bbqp bbqn dacqp dacqn loqp loqn qp qn ib_mq en_mq sel satm atbmq_b atbmq_t pt_txmix_q
XS vdd_s VSS ip in qp qn sp sn en_s atbs_cm pt_txsum
XD vdd_d VSS sp sn pad_p pad_n ib_d en_d mute byp g0 g1 g2 g3 se atbd_b atbd_p atbd_c pt_rfdriver
{pad_load(match=match)}
.control
tran {dt} {tstop:.12g} {tstart:.12g} {tmax}
wrdata {out} v(lp)-v(ln) v(sp)-v(sn) v(loip) v(loin) v(loqp) v(loqn) i(VDMI) i(VDMQ) i(VDS) i(VDD) i(VDTB)
.endc
.end
"""
    return deck, tsettle, tstop


def run_ngspice_docker(work: Path, name: str, timeout: int = 3600) -> float:
    (work / '.spiceinit').write_text('set ngbehavior=hs\nset num_threads=1\n')
    t0 = time.time()
    cmd = [
        'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '6g',
        '--entrypoint', '/bin/bash', '-e', 'OMP_NUM_THREADS=1',
        '-v', f'{work}:/work', ANALOG_IMAGE, '-c',
        f'cd /work && /foss/tools/bin/ngspice -b {name}.sp > {name}.log 2>&1',
    ]
    subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return round(time.time() - t0, 1)


def ctone(t, y, f, t0, t1):
    n = int(round((t1 - t0) / 0.5e-12)) + 1
    tt = np.linspace(t0, t1, n)
    yy = np.interp(tt, t, y)
    return 2.0 * np.trapezoid(yy * np.exp(-2j * np.pi * f * tt), tt) / (t1 - t0)


def dbm(vpk_diff, rl=50.0):
    p = (vpk_diff ** 2) / (2.0 * rl)
    return float(10.0 * np.log10(p / 1e-3)) if p > 0 else -999.0


def lo_metrics(t, loip, loin, loqp, loqn, t0, t1):
    m = (t >= t0) & (t <= t1)
    ts = t[m]
    vi = loip[m] - loin[m]
    vq = loqp[m] - loqn[m]
    zi = ctone(t, loip - loin, F_LO, t0, t1)
    zq = ctone(t, loqp - loqn, F_LO, t0, t1)

    def crossings(sig):
        r, f = [], []
        for i in range(len(sig) - 1):
            if sig[i] <= 0.0 < sig[i + 1]:
                r.append(ts[i] - sig[i] / (sig[i + 1] - sig[i]) * (ts[i + 1] - ts[i]))
            elif sig[i] >= 0.0 > sig[i + 1]:
                f.append(ts[i] + sig[i] / (sig[i] - sig[i + 1]) * (ts[i + 1] - ts[i]))
        return r, f

    ri, fi = crossings(vi)
    rq, _ = crossings(vq)
    f_meas = duty = qi_zc = None
    if len(ri) >= 3:
        per = (ri[-1] - ri[0]) / (len(ri) - 1)
        f_meas = 1.0 / per
        dlist = []
        for rt_ in ri:
            af = [ft for ft in fi if ft > rt_]
            if af:
                dlist.append((af[0] - rt_) / per)
        if dlist:
            duty = float(np.mean(dlist))
        if len(rq) >= 2:
            ph = []
            for rt_ in ri:
                aq = [qt for qt in rq if qt >= rt_ - 0.1 * per]
                if aq:
                    ph.append(((aq[0] - rt_) % per) / per * 360.0)
            if ph:
                qi_zc = float(np.mean(ph))
    qi_fund = None
    if abs(zi) > 1e-4 and abs(zq) > 1e-4:
        qi_fund = float((-np.degrees(np.angle(zq / zi))) % 360.0)
        if qi_fund > 180.0:
            qi_fund -= 360.0
    tm = 0.5 * (t0 + t1)
    w1 = abs(ctone(t, loip - loin, F_LO, t0, tm))
    w2 = abs(ctone(t, loip - loin, F_LO, tm, t1))
    return dict(
        loip_min_V=round(float(np.min(loip[m])), 3),
        loip_max_V=round(float(np.max(loip[m])), 3),
        loqp_min_V=round(float(np.min(loqp[m])), 3),
        loqp_max_V=round(float(np.max(loqp[m])), 3),
        loi_diff_vpp=round(float(np.max(vi) - np.min(vi)), 3),
        loq_diff_vpp=round(float(np.max(vq) - np.min(vq)), 3),
        loi_fund_vpk=round(float(abs(zi)), 3),
        loq_fund_vpk=round(float(abs(zq)), 3),
        f_lo_meas_GHz=round(f_meas / 1e9, 4) if f_meas else None,
        n_rise_i=len(ri),
        n_rise_q=len(rq),
        duty_i=round(duty, 4) if duty is not None else None,
        q_lag_i_zc_deg=round(qi_zc, 2) if qi_zc is not None else None,
        q_lag_i_fund_deg=round(qi_fund, 2) if qi_fund is not None else None,
        lo_settle_ratio=round(w2 / max(w1, 1e-9), 4),
    )


def parse_chain(work: Path, name: str, t0: float, t1: float, fbb, lo_txbuf_ma_override=None):
    f = work / f'{name}.txt'
    if not f.exists():
        return dict(error=f'missing waveform; see {work / (name + ".log")}')
    d = np.loadtxt(f)
    t, y = d[:, 0], d[:, 1::2]
    res = {}
    if fbb is None:
        pad = abs(ctone(t, y[:, 0], F_LO, t0, t1))
        sm = abs(ctone(t, y[:, 1], F_LO, t0, t1))
        h2 = abs(ctone(t, y[:, 0], 2 * F_LO, t0, t1))
        h3 = abs(ctone(t, y[:, 0], 3 * F_LO, t0, t1))
        res.update(
            pad_fund_mVpk_diff=round(1e3 * pad, 3),
            pad_dBm_50ohm=round(dbm(pad), 2),
            sum_fund_mVpk_diff=round(1e3 * sm, 3),
            h2_dBc=round(20 * math.log10(h2 / max(pad, 1e-12) + 1e-15), 2),
            h3_dBc=round(20 * math.log10(h3 / max(pad, 1e-12) + 1e-15), 2),
        )
    else:
        for lab, freq in (
            ('lsb', F_LO - fbb),
            ('lo', F_LO),
            ('usb', F_LO + fbb),
            ('lsb3', F_LO - 3 * fbb),
            ('usb3', F_LO + 3 * fbb),
        ):
            a = abs(ctone(t, y[:, 0], freq, t0, t1))
            res[f'{lab}_dBm'] = round(dbm(a), 2)
        res['wanted'] = 'usb' if res['usb_dBm'] >= res['lsb_dBm'] else 'lsb'
        w, u = (res['usb_dBm'], res['lsb_dBm']) if res['wanted'] == 'usb' else (res['lsb_dBm'], res['usb_dBm'])
        res['pout_dBm'] = w
        res['irr_dB'] = round(w - u, 2)
        res['lo_supp_dBc'] = round(w - res['lo_dBm'], 2)
        res['im3_dBc'] = round(w - max(res['lsb3_dBm'], res['usb3_dBm']), 2)
    m = (t >= t0) & (t <= t1)
    sup = {
        k: round(-1e3 * float(np.mean(y[m, idx])), 3)
        for idx, k in ((6, 'txmix_i'), (7, 'txmix_q'), (8, 'txsum'), (9, 'rfdriver'), (10, 'lo_txbuf'))
    }
    if lo_txbuf_ma_override is not None:
        sup['lo_txbuf'] = round(lo_txbuf_ma_override, 3)
    sup['total_rf_tx'] = round(sum(sup.values()), 3)
    res['supply_mA'] = sup
    res['lo_wave'] = lo_metrics(t, y[:, 2], y[:, 3], y[:, 4], y[:, 5], t0, t1)
    return res


def main():
    ap = argparse.ArgumentParser(description='RFT-06 extracted TX chain bench with real pt_lo_txbuf')
    ap.add_argument('--txbuf', default='ideal', help='Path to pt_lo_txbuf .spice netlist, or "ideal"')
    ap.add_argument('--txbuf-label', default=None, help='Run label (defaults to basename or ideal)')
    ap.add_argument('--rf-view', default='rc', choices=('rc', 'conly'), help='rf_tx netlist view (default: rc)')
    ap.add_argument('--sim-mode', default='auto', choices=('auto', 'twostage', 'cosim'),
                    help='twostage (fast exact handoff) or cosim (single deck); auto=twostage for rc, cosim for conly')
    ap.add_argument('--solver', default='auto', choices=('auto', 'klu', 'sparse'),
                    help='auto=sparse for rc (KLU OP fallback rule), klu for conly')
    ap.add_argument('--corners', default='tt_3p30,ss_3p50,ss_3p15', help='Comma-separated corner presets')
    ap.add_argument('--modes', default='cw_sat,ssb_lin,ssb_sat', help='Comma-separated mode presets')
    ap.add_argument('--lo-amp', type=float, default=None, help='Override LO input amplitude per leg (V)')
    ap.add_argument('--lo-cm', type=float, default=DEFAULT_LO_CM, help='LO input CM into lo_txbuf (V)')
    ap.add_argument('--lo-wire-ff', type=float, default=22.0, help='Local wire C on lo_txbuf->txmix nets (fF)')
    ap.add_argument('--tsettle-ns', type=float, default=None, help='LO buffer settling time before window (ns)')
    ap.add_argument('--jobs', type=int, default=6, help='Parallel ngspice workers')
    ap.add_argument('--outdir', default=str(DEFAULT_OUT), help='Output directory')
    args = ap.parse_args()

    outroot = Path(args.outdir).resolve()
    outroot.mkdir(parents=True, exist_ok=True)
    is_ideal = args.txbuf == 'ideal'
    label = args.txbuf_label or ('ideal' if is_ideal else Path(args.txbuf).stem.replace('.', '_'))
    sim_mode = ('twostage' if (args.rf_view == 'rc' and not is_ideal) else 'cosim') if args.sim_mode == 'auto' else args.sim_mode
    solver = ('sparse' if args.rf_view == 'rc' else 'klu') if args.solver == 'auto' else args.solver
    run_tag = f'{args.rf_view}__{label}'
    work = outroot / run_tag
    work.mkdir(parents=True, exist_ok=True)

    nets = rf_netlists(args.rf_view)
    rf_inc = []
    for blk, src in nets.items():
        dst = work / f'{blk}.spice'
        if not dst.exists() or dst.stat().st_size == 0:
            tmp = work / f'.{blk}.{os.getpid()}.tmp'
            tmp.write_text(src.read_text())
            tmp.replace(dst)
        rf_inc.append(f'{blk}.spice')

    txbuf_inc = None
    if not is_ideal:
        tb_src = Path(args.txbuf).resolve()
        dst = work / 'lo_txbuf.spice'
        if not dst.exists() or dst.stat().st_size == 0:
            tmp = work / f'.lo_txbuf.{os.getpid()}.tmp'
            tmp.write_text(uniquify_subckts(tb_src.read_text(), 'lotxbuf', keep=('pt_lo_txbuf',)))
            tmp.replace(dst)
        txbuf_inc = 'lo_txbuf.spice'

    # Step 1: Measure rfdriver output admittance at tt/3.3V and design board match
    zfile = work / 'match.json'
    if zfile.exists():
        match = json.loads(zfile.read_text())
    else:
        zwork = work / 'zout'
        zwork.mkdir(exist_ok=True)
        (zwork / 'rfdriver.spice').write_text((work / 'rfdriver.spice').read_text())
        (zwork / 'zout.sp').write_text(zout_deck('rfdriver.spice', solver='klu'))
        run_ngspice_docker(zwork, 'zout', timeout=600)
        zd = np.loadtxt(zwork / 'zout.txt')
        match = design_match(complex(float(zd[1]), float(zd[3])))
        zfile.write_text(json.dumps(match, indent=2) + '\n')
    print(f'[{run_tag}] solver={solver} sim_mode={sim_mode} match: L={match["choke_l"]*1e9:.3f}nH R={match["r_out_ohm"]:.1f}ohm', flush=True)

    tsettle_s = (args.tsettle_ns * 1e-9) if args.tsettle_ns is not None else (5e-9 if is_ideal else 60e-9)
    corners = [c.strip() for c in args.corners.split(',') if c.strip()]
    modes = [m.strip() for m in args.modes.split(',') if m.strip()]

    tasks = []
    for ck in corners:
        cpar = CORNER_PRESETS[ck]
        lo_amp = args.lo_amp if args.lo_amp is not None else DEFAULT_LO_AMP[cpar['corner']]
        for mk in modes:
            tasks.append((f'{ck}__{mk}', ck, mk, cpar, MODE_PRESETS[mk], lo_amp))

    def run_one(item):
        name, ck, mk, cpar, mpar, lo_amp = item
        cw = work / name
        cw.mkdir(exist_ok=True)
        cached = cw / 'result.json'
        if cached.exists():
            old = json.loads(cached.read_text())
            if 'error' not in old and old.get('solver') == solver and old.get('sim_mode') == ('ideal' if is_ideal else sim_mode):
                brief = {k: old.get(k) for k in ('pad_dBm_50ohm', 'pout_dBm', 'irr_dB', 'lo_supp_dBc', 'supply_mA', 'lo_wave') if k in old}
                print(f'[{run_tag}] {name} (CACHED): {json.dumps(brief)}', flush=True)
                return name, old
        for fn in rf_inc:
            (cw / fn).write_text((work / fn).read_text())
        if txbuf_inc:
            (cw / txbuf_inc).write_text((work / txbuf_inc).read_text())

        wall_s1 = 0.0
        tb_ma_override = None
        if is_ideal:
            deck, t0, t1 = chain_deck(
                rf_inc, ideal_lo_block(cpar['vdd'], F_LO), match,
                corner=cpar['corner'], temp=cpar['temp'], vdd=cpar['vdd'],
                vin_i=mpar['vin_i'], vin_q=mpar['vin_q'], sat=mpar['sat'], fbb=mpar['fbb'],
                tsettle=tsettle_s, out=f'{name}.txt', solver=solver,
            )
            (cw / f'{name}.sp').write_text(deck)
            wall_s2 = run_ngspice_docker(cw, name, timeout=3600)
        elif sim_mode == 'twostage':
            # Stage 1: pt_lo_txbuf + txmix_i + txmix_q + txsum
            s1_inc = ['txmix_i.spice', 'txmix_q.spice', 'txsum.spice', txbuf_inc]
            s1_deck, t_cut, t_s1_0, t_s1_1 = stage1_lo_deck(
                s1_inc, corner=cpar['corner'], temp=cpar['temp'], vdd=cpar['vdd'],
                vin_i=mpar['vin_i'], vin_q=mpar['vin_q'], sat=mpar['sat'], fbb=mpar['fbb'],
                tsettle=tsettle_s, lo_amp=lo_amp, lo_cm=args.lo_cm, lo_wire_ff=args.lo_wire_ff,
                out='stage1.txt',
            )
            (cw / 'stage1.sp').write_text(s1_deck)
            wall_s1 = run_ngspice_docker(cw, 'stage1', timeout=1800)
            s1_file = cw / 'stage1.txt'
            if not s1_file.exists():
                # Retry Stage 1 with sparse solver if KLU failed OP
                (cw / 'stage1.sp').write_text(s1_deck.replace('.options klu', '* fallback sparse'))
                wall_s1 += run_ngspice_docker(cw, 'stage1', timeout=1800)
            d1 = np.loadtxt(s1_file)
            t_s1, y_s1 = d1[:, 0], d1[:, 1::2]
            m1 = (t_s1 >= t_s1_0) & (t_s1 <= t_s1_1)
            tb_ma_override = -1e3 * float(np.mean(y_s1[m1, 4]))
            pwl_fn = write_pwl_inc(cw, t_s1, dict(loip=y_s1[:, 0], loin=y_s1[:, 1], loqp=y_s1[:, 2], loqn=y_s1[:, 3]), t_cut)
            phase_shift = (360.0 * mpar['fbb'] * t_cut) % 360.0 if mpar['fbb'] else 0.0
            lo_blk = f'VDTB vdd_tb 0 {cpar["vdd"]}\n.include {pwl_fn}\n'
            deck, t0, t1 = chain_deck(
                rf_inc, lo_blk, match,
                corner=cpar['corner'], temp=cpar['temp'], vdd=cpar['vdd'],
                vin_i=mpar['vin_i'], vin_q=mpar['vin_q'], sat=mpar['sat'], fbb=mpar['fbb'],
                tsettle=(t_s1_0 - t_cut), phase_shift_deg=phase_shift, out=f'{name}.txt', solver=solver,
            )
            (cw / f'{name}.sp').write_text(deck)
            wall_s2 = run_ngspice_docker(cw, name, timeout=3600)
        else:
            # Direct single-netlist cosim
            lo_blk = txbuf_lo_block(cpar['vdd'], F_LO, lo_amp, args.lo_cm, args.lo_wire_ff)
            deck, t0, t1 = chain_deck(
                rf_inc + [txbuf_inc], lo_blk, match,
                corner=cpar['corner'], temp=cpar['temp'], vdd=cpar['vdd'],
                vin_i=mpar['vin_i'], vin_q=mpar['vin_q'], sat=mpar['sat'], fbb=mpar['fbb'],
                tsettle=tsettle_s, out=f'{name}.txt', solver=solver,
            )
            (cw / f'{name}.sp').write_text(deck)
            wall_s2 = run_ngspice_docker(cw, name, timeout=3600)

        res = parse_chain(cw, name, t0, t1, mpar['fbb'], lo_txbuf_ma_override=tb_ma_override)
        res.update(
            case=name, corner_key=ck, mode=mk,
            corner=cpar['corner'], temp_C=cpar['temp'], vdd_V=cpar['vdd'],
            lo_amp_V_per_leg=None if is_ideal else lo_amp,
            lo_cm_V=None if is_ideal else args.lo_cm,
            sim_mode='ideal' if is_ideal else sim_mode,
            solver=solver,
            tsettle_ns=round(tsettle_s * 1e9, 3),
            wall_s1=wall_s1, wall_s2=wall_s2,
        )
        (cw / 'result.json').write_text(json.dumps(res, indent=2) + '\n')
        brief = {k: res.get(k) for k in ('pad_dBm_50ohm', 'pout_dBm', 'irr_dB', 'lo_supp_dBc', 'supply_mA', 'lo_wave', 'error') if k in res}
        print(f'[{run_tag}] {name} (s1={wall_s1}s s2={wall_s2}s): {json.dumps(brief)}', flush=True)
        return name, res

    summary = dict(
        tag=run_tag,
        rf_view=args.rf_view,
        rf_netlists={k: str(v) for k, v in nets.items()},
        txbuf=args.txbuf,
        txbuf_label=label,
        sim_mode='ideal' if is_ideal else sim_mode,
        solver=solver,
        lo_wire_ff=args.lo_wire_ff,
        match=match,
        results={},
    )
    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        for name, res in ex.map(run_one, tasks):
            summary['results'][name] = res

    outjson = outroot / f'{run_tag}.json'
    if outjson.exists():
        prev = json.loads(outjson.read_text())
        merged = prev.get('results', {})
        merged.update(summary['results'])
        summary['results'] = merged
    outjson.write_text(json.dumps(summary, indent=2) + '\n')
    print(f'Wrote {outjson}', flush=True)


if __name__ == '__main__':
    main()
