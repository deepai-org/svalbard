#!/usr/bin/env python3
"""Extracted R+C TX Chain Bench (txmix_i/q.rc + txsum.rc + rfdriver.rc_gf + real Stage-1 R+C lo_txbuf LO).

Characterizes in full-coverage R+C ngspice (sparse solver, gear):
  1. AM-AM / AM-PM / H2 / H3 / IDD across baseband amplitude (0.04..1.0 Vdiff) for:
     - COB-matched 1:1 (50 ohm) balun + 20 nH bias choke across L_bond in {1.0, 2.0, 3.0} nH (tt_3p30)
     - Register trim sweep: rfdriver.gain.code in {8, 12, 15} and txmix.sat_mode in {0, 1} (L_bond=2.0 nH, tt_3p30)
     - Slow corner ss_3p50 (L_bond=2.0 nH, gain=15, sat=0)
     - Legacy RFT-06 match (200 ohm 4:1 balun + 2.11 nH choke) at L_bond in {1.0, 2.0, 3.0} nH for direct COB comparison
  2. Wideband SSB bandwidth / memory / IRR / LO-feedthrough / IM3 check at f_bb = 30.5 MHz and 61.0 MHz.
"""
import argparse, json, math, subprocess, time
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
    'tt_3p30': dict(corner='tt', temp=27, vdd=3.30),
    'ss_3p50': dict(corner='ss', temp=32, vdd=3.50),
}

SETUP = json.loads((OUT / 'tx_setup.json').read_text())
CH_RFT06 = SETUP['zout']['0.0']['choke_l']  # 2.1095 nH (L_bond=0 match)


def pad_and_board(l_bond_nh: float, balun_ohm: float, choke_l_h: float, balun_loss_db: float = 1.0, q_l: float = 30.0) -> str:
    w = 2.0 * math.pi * F_LO
    t = 'RPADP pad_p padx_p 2\nRPADN pad_n padx_n 2\nCPADP padx_p 0 1p\nCPADN padx_n 0 1p\n'
    if l_bond_nh > 0:
        t += (f'LBOND_P padx_p bx_p {l_bond_nh}n\nRBOND_P bx_p brd_p 0.25\n'
              f'LBOND_N padx_n bx_n {l_bond_nh}n\nRBOND_N bx_n brd_n 0.25\n')
    else:
        t += 'RBOND_P padx_p brd_p 1m\nRBOND_N padx_n brd_n 1m\n'
    t += 'VFEED fdx vdd_d 0\n'
    t += (f'LFP brd_p fp {choke_l_h:.6g}\nRFP fp fdx {w * choke_l_h / q_l:.6g}\n'
          f'LFN brd_n fn {choke_l_h:.6g}\nRFN fn fdx {w * choke_l_h / q_l:.6g}\n'
          'CBKP brd_p bp 100p\nCBKN brd_n bn 100p\nRBDC bp 0 1e6\nRBDCN bn 0 1e6\n')
    nr = math.sqrt(balun_ohm / 50.0)
    a = 10.0 ** (balun_loss_db / 20.0)
    r_ser = 50.0 * (a * a - 1.0) / (2.0 * a)
    r_sh = 50.0 * (a + 1.0) / (a - 1.0)
    t += (f'ETB s1 s2 bp bn {1.0 / nr:.6g}\nVTBS s1 s3 0\nFTB bp bn VTBS {1.0 / nr:.6g}\nRS2 s2 0 1e6\n'
          f'RAS1 s3 s3x {r_sh:.6g}\nVAS s3x s2 0\nRAP s3 lp {r_ser / 2.0:.6g}\nRAN s2 ln {r_ser / 2.0:.6g}\n'
          f'RAS2 lp ln {r_sh:.6g}\nRLOAD lp ln 50\n')
    return t


def ctone(t, y, f, t0, t1):
    n = int(round((t1 - t0) / 1.0e-12)) + 1
    tg = np.linspace(t0, t1, n)
    yg = np.interp(tg, t, y)
    return 2.0 * np.trapezoid(yg * np.exp(-2j * np.pi * f * tg), tg) / (t1 - t0)


def dbm(vpk: float, rl: float = 50.0) -> float:
    p = (vpk * vpk) / (2.0 * rl)
    return float(10.0 * math.log10(p / 1e-3)) if p > 0 else -999.0


def run_tx_case(
    tag: str, *, ckey: str = 'tt_3p30', vin: float = 0.25, sat: int = 0, gain: int = 15,
    l_bond_nh: float = 2.0, balun_ohm: float = 50.0, choke_l_h: float = 20e-9,
    fbb: float = None, tsettle_ns: float = 3.5, tmax_ps: float = 8.0,
) -> dict:
    work = OUT / 'sweeps' / tag
    res_path = work / 'result.json'
    if res_path.exists():
        return json.loads(res_path.read_text())

    work.mkdir(parents=True, exist_ok=True)
    for dst, src in [
        ('txmix_i.rc.spice', RC / 'txmix_i/pt_txmix_i.rc.spice'),
        ('txmix_q.rc.spice', RC / 'txmix_q/pt_txmix_q.rc.spice'),
        ('txsum.rc.spice', RC / 'txsum/pt_txsum.rc.spice'),
        ('rfdriver.rc_gf.spice', RC / 'rfdriver/pt_rfdriver.rc_gf.spice'),
        ('lo_pwl.inc', OUT / f'lo_pwl_{ckey}.inc'),
    ]:
        if not (work / dst).exists():
            (work / dst).write_text(src.read_text())

    c = CORNERS[ckey]
    mos, res, dio, mim = CORNER_LIBS[c['corner']]
    vdd = c['vdd']
    g = [vdd * ((gain >> k) & 1) for k in range(4)]

    if fbb is None:
        bb = (
            f'Vbbip bbip 0 {1.65 + vin / 2.0:.6f}\n'
            f'Vbbin bbin 0 {1.65 - vin / 2.0:.6f}\n'
            'Vbbqp bbqp 0 1.65\nVbbqn bbqn 0 1.65\n'
        )
        win = 6.0 * T_LO
    else:
        a = vin / 2.0
        bb = (
            f'Vbbip bbip 0 SIN(1.65 {a:.6f} {fbb:.12g} 0 0 90)\n'
            f'Vbbin bbin 0 SIN(1.65 {-a:.6f} {fbb:.12g} 0 0 90)\n'
            f'Vbbqp bbqp 0 SIN(1.65 {a:.6f} {fbb:.12g} 0 0 0)\n'
            f'Vbbqn bbqn 0 SIN(1.65 {-a:.6f} {fbb:.12g} 0 0 0)\n'
        )
        win = 1.0 / fbb

    tsettle = tsettle_ns * 1e-9
    tstop = tsettle + win
    tstart = max(0.0, tsettle - 0.5e-9)

    deck = f"""* tx_he20 {tag}
.include {MODELS}/design.ngspice
.lib {MODELS}/sm141064.ngspice {mos}
.lib {MODELS}/sm141064.ngspice {res}
.lib {MODELS}/sm141064.ngspice {dio}
.lib {MODELS}/sm141064.ngspice {mim}
.temp {c['temp']}
.options method=gear reltol=1e-3 abstol=1e-12 vntol=1e-6
.include txmix_i.rc.spice
.include txmix_q.rc.spice
.include txsum.rc.spice
.include rfdriver.rc_gf.spice
.include lo_pwl.inc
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
.model dclamp D(IS=1e-14)
DCL_MI ib_mi vdd_mi dclamp
DCL_MQ ib_mq vdd_mq dclamp
DCL_D ib_d vdd_d dclamp
VSE se 0 0
{bb}Vdacip dacip 0 1.65
Vdacin dacin 0 1.65
Vdacqp dacqp 0 1.65
Vdacqn dacqn 0 1.65
XMI vdd_mi VSS bbip bbin dacip dacin loip loin ip in ib_mi en_mi sel satm atbmi_b atbmi_t pt_txmix_i
XMQ vdd_mq VSS bbqp bbqn dacqp dacqn loqp loqn qp qn ib_mq en_mq sel satm atbmq_b atbmq_t pt_txmix_q
XS vdd_s VSS ip in qp qn sp sn en_s atbs_cm pt_txsum
XD vdd_d VSS sp sn pad_p pad_n ib_d en_d mute byp g0 g1 g2 g3 se atbd_b atbd_p atbd_c pt_rfdriver
{pad_and_board(l_bond_nh, balun_ohm, choke_l_h)}
.save v(lp) v(ln) v(sp) v(sn) i(VDD) i(VDS)
.control
tran {tmax_ps / 2.0:g}p {tstop:.12g} {tstart:.12g} {tmax_ps:g}p
wrdata w.txt v(lp)-v(ln) v(sp)-v(sn) i(VDD) i(VDS)
.endc
.end
"""
    (work / 'sim.sp').write_text(deck)
    (work / '.spiceinit').write_text('set ngbehavior=hs\nset num_threads=1\n')
    t0 = time.time()
    cmd = [
        'nice', '-n', '10',
        'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '6g',
        '--entrypoint', '/bin/bash', '-e', 'OMP_NUM_THREADS=1',
        '-v', f'{work.resolve()}:/work', ANALOG_IMAGE, '-c',
        'cd /work && /foss/tools/bin/ngspice -b sim.sp > sim.log 2>&1',
    ]
    subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    dt = round(time.time() - t0, 1)

    d = np.loadtxt(work / 'w.txt')
    t, y, vsum, idd_d, idd_s = d[:, 0], d[:, 1], d[:, 3], d[:, 5], d[:, 7]
    m = t >= tsettle
    out = dict(
        tag=tag, ckey=ckey, vin=vin, sat=sat, gain=gain, l_bond_nH=l_bond_nh,
        balun_ohm=balun_ohm, choke_l_nH=round(choke_l_h * 1e9, 3),
        fbb_MHz=(round(fbb / 1e6, 3) if fbb else None),
        wall_s=dt,
        idd_rfdriver_mA=round(float(-np.mean(idd_d[m]) * 1e3), 2),
        idd_txsum_mA=round(float(-np.mean(idd_s[m]) * 1e3), 2),
    )

    if fbb is None:
        z1 = ctone(t, y, F_LO, tsettle, tstop)
        z2 = ctone(t, y, 2 * F_LO, tsettle, tstop)
        z3 = ctone(t, y, 3 * F_LO, tsettle, tstop)
        zs = ctone(t, vsum, F_LO, tsettle, tstop)
        out.update(
            out_re=float(z1.real), out_im=float(z1.imag),
            out_vpk=round(float(abs(z1)), 5),
            out_phase_deg=round(float(math.degrees(np.angle(z1))), 3),
            pout_dBm=round(dbm(abs(z1)), 3),
            sum_vpk_mV=round(float(abs(zs) * 1e3), 2),
            h2_dBc=round(20.0 * math.log10(max(abs(z2), 1e-12) / max(abs(z1), 1e-12)), 2),
            h3_dBc=round(20.0 * math.log10(max(abs(z3), 1e-12) / max(abs(z1), 1e-12)), 2),
        )
    else:
        z_lsb = ctone(t, y, F_LO - fbb, tsettle, tstop)
        z_lo  = ctone(t, y, F_LO,       tsettle, tstop)
        z_usb = ctone(t, y, F_LO + fbb, tsettle, tstop)
        z_l3  = ctone(t, y, F_LO - 3 * fbb, tsettle, tstop)
        z_u3  = ctone(t, y, F_LO + 3 * fbb, tsettle, tstop)
        p_lsb, p_lo, p_usb = dbm(abs(z_lsb)), dbm(abs(z_lo)), dbm(abs(z_usb))
        p_l3, p_u3 = dbm(abs(z_l3)), dbm(abs(z_u3))
        wanted = 'lsb' if p_lsb >= p_usb else 'usb'
        pw, pi = (p_lsb, p_usb) if wanted == 'lsb' else (p_usb, p_lsb)
        p_im3 = max(p_l3, p_u3)
        out.update(
            wanted=wanted, pout_dBm=round(pw, 3),
            lsb_dBm=round(p_lsb, 3), usb_dBm=round(p_usb, 3), lo_dBm=round(p_lo, 3),
            lsb3_dBm=round(p_l3, 3), usb3_dBm=round(p_u3, 3),
            irr_dB=round(pw - pi, 2), lo_supp_dBc=round(pw - p_lo, 2), im3_dBc=round(pw - p_im3, 2),
            wanted_re=float((z_lsb if wanted == 'lsb' else z_usb).real),
            wanted_im=float((z_lsb if wanted == 'lsb' else z_usb).imag),
        )

    res_path.write_text(json.dumps(out, indent=2) + '\n')
    return out


def build_jobs() -> list:
    jobs = []
    # 1. Baseline COB 50-ohm 1:1 balun + 20 nH bias choke, tt_3p30, L_bond=2.0 nH, gain=15, sat=0
    for v in (0.04, 0.08, 0.14, 0.22, 0.32, 0.45, 0.60, 0.80, 1.00):
        jobs.append((f'cob50_tt_lb2_g15_s0_v{int(v*1000):04d}',
                     dict(ckey='tt_3p30', vin=v, sat=0, gain=15, l_bond_nh=2.0, balun_ohm=50.0, choke_l_h=20e-9)))
    # 2. Bondwire variation: L_bond = 1.0 nH and 3.0 nH (COB 50-ohm 1:1 balun, tt_3p30, gain=15, sat=0)
    for lb in (1.0, 3.0):
        for v in (0.06, 0.16, 0.32, 0.55, 1.00):
            jobs.append((f'cob50_tt_lb{int(lb)}_g15_s0_v{int(v*1000):04d}',
                         dict(ckey='tt_3p30', vin=v, sat=0, gain=15, l_bond_nh=lb, balun_ohm=50.0, choke_l_h=20e-9)))
    # 3. Register trim sweep: gain=12 (reset), gain=8, sat=1 (L_bond=2.0 nH, tt_3p30)
    for gcode in (12, 8):
        for v in (0.06, 0.16, 0.32, 0.55, 1.00):
            jobs.append((f'cob50_tt_lb2_g{gcode}_s0_v{int(v*1000):04d}',
                         dict(ckey='tt_3p30', vin=v, sat=0, gain=gcode, l_bond_nh=2.0, balun_ohm=50.0, choke_l_h=20e-9)))
    for v in (0.04, 0.10, 0.22, 0.45, 1.00):
        jobs.append((f'cob50_tt_lb2_g15_s1_v{int(v*1000):04d}',
                     dict(ckey='tt_3p30', vin=v, sat=1, gain=15, l_bond_nh=2.0, balun_ohm=50.0, choke_l_h=20e-9)))
    # 4. Slow corner ss_3p50 (L_bond=2.0 nH, gain=15, sat=0)
    for v in (0.06, 0.16, 0.32, 0.55, 1.00):
        jobs.append((f'cob50_ss350_lb2_g15_s0_v{int(v*1000):04d}',
                     dict(ckey='ss_3p50', vin=v, sat=0, gain=15, l_bond_nh=2.0, balun_ohm=50.0, choke_l_h=20e-9)))
    # 5. Legacy RFT-06 200-ohm 4:1 balun + 2.11 nH choke comparison on COB (L_bond = 1, 2, 3 nH)
    for v in (0.14, 0.32, 0.60, 1.00):
        jobs.append((f'rft06_tt_lb2_g15_s0_v{int(v*1000):04d}',
                     dict(ckey='tt_3p30', vin=v, sat=0, gain=15, l_bond_nh=2.0, balun_ohm=200.0, choke_l_h=CH_RFT06)))
    for lb in (1.0, 3.0):
        jobs.append((f'rft06_tt_lb{int(lb)}_g15_s0_v0320',
                     dict(ckey='tt_3p30', vin=0.32, sat=0, gain=15, l_bond_nh=lb, balun_ohm=200.0, choke_l_h=CH_RFT06)))
    # 6. SSB bandwidth / memory / IRR / LO-leakage check in full R+C (f_bb = 61 MHz & 30.5 MHz)
    jobs.append(('cob50_tt_lb2_g15_s0_ssb61M',
                 dict(ckey='tt_3p30', vin=0.25, sat=0, gain=15, l_bond_nh=2.0, balun_ohm=50.0, choke_l_h=20e-9, fbb=F_LO / 40.0)))
    jobs.append(('cob50_tt_lb2_g15_s0_ssb30p5M',
                 dict(ckey='tt_3p30', vin=0.25, sat=0, gain=15, l_bond_nh=2.0, balun_ohm=50.0, choke_l_h=20e-9, fbb=F_LO / 80.0)))
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', type=int, default=4)
    args = ap.parse_args()
    jobs = build_jobs()
    print(f'Launching {len(jobs)} extracted R+C TX SPICE runs (jobs={args.jobs})...', flush=True)

    def _run(item):
        tag, kw = item
        r = run_tx_case(tag, **kw)
        print(f"TX {tag:30s}: Pout={r['pout_dBm']:+6.2f} dBm  IDD_drv={r['idd_rfdriver_mA']:5.1f}mA  ({r['wall_s']}s)", flush=True)
        return tag, r

    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        res = dict(ex.map(_run, jobs))

    summary_path = OUT / 'tx_spice_summary.json'
    summary_path.write_text(json.dumps(res, indent=2) + '\n')
    print(f'Done! Saved {len(res)} TX R+C results to {summary_path}', flush=True)


if __name__ == '__main__':
    main()
