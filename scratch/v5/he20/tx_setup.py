#!/usr/bin/env python3
"""TX R+C Stage-1 LO waveform capture, zout/match design for L_bond in {0,1,2,3} nH, and solver benchmark."""
import json, math, subprocess, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

REPO = Path('/home/ubuntu/svalbard-v5b-he20')
RC = REPO / 'scratch/v5/he20/rc'
OUT = REPO / 'scratch/v5/he20/tx_work'
ANALOG_IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
MODELS = '/foss/pdks/gf180mcuD/libs.tech/ngspice'

F_LO = 2.44e9
T_LO = 1.0 / F_LO

CORNER_LIBS = {
    'tt': ('typical', 'res_typical', 'diode_typical', 'mimcap_typical'),
    'ss': ('ss', 'res_ss', 'diode_ss', 'mimcap_ss'),
}
CORNERS = {
    'tt_3p30': dict(corner='tt', temp=27, vdd=3.30, lo_amp=0.25, lo_cm=2.5),
    'ss_3p50': dict(corner='ss', temp=32, vdd=3.50, lo_amp=0.17, lo_cm=2.5),
}
BOARD = dict(balun_ratio_ohm=200.0, balun_loss_db=1.0, q_l=30.0, r_bond=0.25)


def run_ng(work: Path, name: str, timeout: int = 1800) -> float:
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


def header(corner: str, temp: float, includes: list, solver: str = 'sparse') -> str:
    mos, res, dio, mim = CORNER_LIBS[corner]
    lines = [
        f'* tx_he20 corner={corner} temp={temp} solver={solver}',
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


def copy_tx_rc(work: Path, need_txbuf=False, need_rfdriver=False):
    work.mkdir(parents=True, exist_ok=True)
    files = {
        'txmix_i.rc.spice': RC / 'txmix_i/pt_txmix_i.rc.spice',
        'txmix_q.rc.spice': RC / 'txmix_q/pt_txmix_q.rc.spice',
        'txsum.rc.spice': RC / 'txsum/pt_txsum.rc.spice',
    }
    if need_txbuf:
        files['lo_txbuf.rc.spice'] = RC / 'lo_txbuf/pt_lo_txbuf.rc.spice'
    if need_rfdriver:
        files['rfdriver.rc_gf.spice'] = RC / 'rfdriver/pt_rfdriver.rc_gf.spice'
    for dst, src in files.items():
        p = work / dst
        if not p.exists():
            p.write_text(src.read_text())
    return list(files.keys())


def run_stage1(ckey: str):
    c = CORNERS[ckey]
    work = OUT / f'stage1_{ckey}'
    incs = copy_tx_rc(work, need_txbuf=True, need_rfdriver=False)
    vdd, lo_amp, lo_cm = c['vdd'], c['lo_amp'], c['lo_cm']
    q = 0.25 / F_LO
    tsettle = 60e-9
    t_cut = 58e-9
    tstop = tsettle + 10.0 * T_LO
    deck = header(c['corner'], c['temp'], incs, solver='klu') + f"""
VDMI vdd_mi 0 {vdd}
VDMQ vdd_mq 0 {vdd}
VDS vdd_s 0 {vdd}
VDTB vdd_tb 0 {vdd}
VSS VSS 0 0
VENMI en_mi 0 {vdd}
VENMQ en_mq 0 {vdd}
VENS en_s 0 {vdd}
VSEL sel 0 0
VSAT satm 0 0
IBMI 0 ib_mi 10u
IBMQ 0 ib_mq 10u
Vbbip bbip 0 1.65
Vbbin bbin 0 1.65
Vbbqp bbqp 0 1.65
Vbbqn bbqn 0 1.65
Vdacip dacip 0 1.65
Vdacin dacin 0 1.65
Vdacqp dacqp 0 1.65
Vdacqn dacqn 0 1.65
VTB_IP tb_ip 0 SIN({lo_cm} {lo_amp} {F_LO})
VTB_IN tb_in 0 SIN({lo_cm} {-lo_amp} {F_LO})
VTB_QP tb_qp 0 SIN({lo_cm} {lo_amp} {F_LO} {q})
VTB_QN tb_qn 0 SIN({lo_cm} {-lo_amp} {F_LO} {q})
XTB tb_ip tb_in tb_qp tb_qn loip loin loqp loqn vdd_tb VSS pt_lo_txbuf
CLOW_ip loip 0 22f
CLOW_in loin 0 22f
CLOW_qp loqp 0 22f
CLOW_qn loqn 0 22f
XMI vdd_mi VSS bbip bbin dacip dacin loip loin ip in ib_mi en_mi sel satm atbmi_b atbmi_t pt_txmix_i
XMQ vdd_mq VSS bbqp bbqn dacqp dacqn loqp loqn qp qn ib_mq en_mq sel satm atbmq_b atbmq_t pt_txmix_q
XS vdd_s VSS ip in qp qn sp sn en_s atbs_cm pt_txsum
CSLOAD_P sp 0 35f
CSLOAD_N sn 0 35f
.control
tran 1p {tstop:.12g} {t_cut:.12g} 2p
wrdata s1.txt v(loip) v(loin) v(loqp) v(loqn) i(VDTB)
.endc
.end
"""
    (work / 's1.sp').write_text(deck)
    dt = run_ng(work, 's1')
    d = np.loadtxt(work / 's1.txt')
    t = d[:, 0]
    loip, loin, loqp, loqn, itb = d[:, 1], d[:, 3], d[:, 5], d[:, 7], d[:, 9]

    # Extract 1 exact periodic cycle starting at a rising zero-crossing of (loip - loin) near tsettle + 4*T_LO
    vi = loip - loin
    m = t >= tsettle + 3 * T_LO
    idx = np.where(m)[0]
    t0_zc = None
    for k in idx[:-1]:
        if vi[k] <= 0.0 < vi[k + 1]:
            t0_zc = float(t[k] + (t[k + 1] - t[k]) * (-vi[k]) / (vi[k + 1] - vi[k]))
            break
    assert t0_zc is not None, f'No zero-crossing in {ckey}'
    n_pts = 82  # ~5 ps spacing over 409.836 ps
    tg = np.linspace(0.0, T_LO, n_pts, endpoint=False)
    waves = {}
    max_wrap_err = 0.0
    for nm, arr in (('loip', loip), ('loin', loin), ('loqp', loqp), ('loqn', loqn)):
        y0 = np.interp(t0_zc + tg, t, arr)
        y_end = float(np.interp(t0_zc + T_LO, t, arr))
        max_wrap_err = max(max_wrap_err, abs(y_end - float(y0[0])))
        waves[nm] = y0.tolist()

    # Measure fundamental amplitude & Q-I phase
    tc = np.linspace(t0_zc, t0_zc + T_LO, 1001)
    zi = 2.0 * np.trapezoid(np.interp(tc, t, loip - loin) * np.exp(-2j * np.pi * F_LO * tc), tc) / T_LO
    zq = 2.0 * np.trapezoid(np.interp(tc, t, loqp - loqn) * np.exp(-2j * np.pi * F_LO * tc), tc) / T_LO
    q_lag = float((-np.degrees(np.angle(zq / zi))) % 360.0)
    idd_ma = round(float(-np.mean(itb[t >= tsettle]) * 1e3), 3)

    # Save reusable periodic PWL include file (r=0 repeats from t=0 every T_LO)
    pwl_lines = [f'* Periodic 1-cycle settled Stage-1 R+C pt_lo_txbuf LO waveform ({ckey}), T_LO={T_LO:.15g}']
    for nm, y0 in waves.items():
        pwl_lines.append(f'Vpwl_{nm} {nm}_pwl 0 PWL(')
        for ti, vi_val in zip(tg, y0):
            pwl_lines.append(f'+ {ti:.15g} {vi_val:.6f}')
        pwl_lines.append(f'+ {T_LO:.15g} {y0[0]:.6f}')
        pwl_lines.append('+ ) r=0')
        pwl_lines.append(f'Rpwl_{nm} {nm}_pwl {nm} 1.0')
    (OUT / f'lo_pwl_{ckey}.inc').write_text('\n'.join(pwl_lines) + '\n')

    info = dict(
        ckey=ckey, wall_s=dt, idd_lo_txbuf_mA=idd_ma,
        loi_fund_vpk=round(float(abs(zi)), 4), loq_fund_vpk=round(float(abs(zq)), 4),
        iq_amp_mismatch_dB=round(float(20 * np.log10(abs(zi) / abs(zq))), 4),
        q_lag_i_deg=round(q_lag, 3), max_period_wrap_mV=round(max_wrap_err * 1e3, 3),
        t0_zc_ns=round(t0_zc * 1e9, 4),
    )
    (OUT / f'stage1_{ckey}.json').write_text(json.dumps(info, indent=2) + '\n')
    return info


def run_zout(l_bond_nh: float):
    work = OUT / f'zout_lb{l_bond_nh:g}nH'
    copy_tx_rc(work, need_rfdriver=True)
    vdd = 3.30
    lb_str = (
        f'LB_P padx_p bx_p {l_bond_nh}n\nRB_P bx_p brd_p {BOARD["r_bond"]}\n'
        f'LB_N padx_n bx_n {l_bond_nh}n\nRB_N bx_n brd_n {BOARD["r_bond"]}\n'
    ) if l_bond_nh > 0 else 'RB_P padx_p brd_p 1m\nRB_N padx_n brd_n 1m\n'

    for solver in ('klu', 'sparse'):
        deck = header('tt', 27, ['rfdriver.rc_gf.spice'], solver=solver) + f"""
VDD vdd 0 {vdd}
VSS VSS 0 0
VEN en 0 {vdd}
VM mute 0 0
VB byp 0 0
VG0 g0 0 {vdd}
VG1 g1 0 {vdd}
VG2 g2 0 {vdd}
VG3 g3 0 {vdd}
IB 0 ib 10u
.model dclamp D(IS=1e-14)
DCL ib vdd dclamp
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
{lb_str}
LZP brd_p vdd 1u
LZN brd_n vdd 1u
IT brd_n brd_p DC 0 AC 1
.control
ac lin 1 {F_LO} {F_LO}
let y = 1/(v(brd_p)-v(brd_n))
wrdata zout.txt real(y) imag(y)
.endc
.end
"""
        (work / 'zout.sp').write_text(deck)
        dt = run_ng(work, 'zout', timeout=600)
        if (work / 'zout.txt').exists() and (work / 'zout.txt').stat().st_size > 10:
            zd = np.loadtxt(work / 'zout.txt')
            y = complex(float(zd[1]), float(zd[3]))
            w = 2 * math.pi * F_LO
            choke_l = float(1.0 / (2 * w * y.imag)) if y.imag > 0 else 20e-9
            return dict(
                l_bond_nH=l_bond_nh, solver=solver, wall_s=dt,
                y_real_mS=round(y.real * 1e3, 4), y_imag_mS=round(y.imag * 1e3, 4),
                r_out_ohm=round(1.0 / y.real, 2), choke_l_nH=round(choke_l * 1e9, 4),
                choke_l=choke_l,
            )
    raise RuntimeError(f'zout failed for L_bond={l_bond_nh} nH')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as ex:
        f_s1 = [ex.submit(run_stage1, c) for c in ('tt_3p30', 'ss_3p50')]
        f_zo = [ex.submit(run_zout, lb) for lb in (0.0, 2.0)]
        s1_res = [f.result() for f in f_s1]
        zo_res = [f.result() for f in f_zo]
    out = dict(stage1={r['ckey']: r for r in s1_res}, zout={str(r['l_bond_nH']): r for r in zo_res})
    (OUT / 'tx_setup.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=2), flush=True)


if __name__ == '__main__':
    main()
