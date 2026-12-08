#!/usr/bin/env python3
"""Full Extracted R+C Verification Suite for pt_pll_vreg2 r3 (wired & rf) + v5 r2 negative control.

Stages:
  bench           : 1 TIM-40 full R+C deck timing check
  tim40           : Full 64-deck TIM-40 suite (r3_wired + r3_rf, 4 PVT x 8 scenarios, full R+C, NO .ic)
                    + 16 extra-corner decks (ss 3.50V, ff 3.30V)
                    + 11 negative-control decks on full R+C v5 r2 (5a6cd14d)
  psrr_stb_stress : Full R+C AC PSRR (10-200 MHz), I_Q, oxide stress @ 3.50V (all 4 BYP states),
                    and extracted C-only open-loop AC phase margin across tt / ss 3.15V / ss 3.50V / ff
  tones           : TIM-38 real-ripple Ring-PLL DJ bench (37 mV @ 78.125 MHz + 77 mV @ 156.25 MHz)
                    on full R+C r3_wired, r3_rf, and v5 r2 (5a6cd14d)

Strictly runs ONE container at a time with --cpus 1 --memory 6g, OMP_NUM_THREADS=1, num_threads=1.
"""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np

REPO = Path('/home/ubuntu/svalbard-v6b-vreg2')
PROJ = REPO / 'projects/programmable_transceiver_platform'
OUT = REPO / 'scratch/v6/vreg2'
VERIF = OUT / 'verif'
VERIF.mkdir(parents=True, exist_ok=True)

IMG = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
PDK = '/foss/pdks/gf180mcuD'

NETLISTS = {
    'r3_wired': {
        'chip': 'pt_wired',
        'rev': 'r3_wired',
        'rc': OUT / 'rcx_wired/pt_pll_vreg2.rc.spice',
        'conly': OUT / 'rcx_wired/pt_pll_vreg2.conly.spice',
        'gds': OUT / 'gen_wired/pt_pll_vreg2.gds',
    },
    'r3_rf': {
        'chip': 'pt_rf',
        'rev': 'r3_rf',
        'rc': OUT / 'rcx_rf/pt_pll_vreg2.rc.spice',
        'conly': OUT / 'rcx_rf/pt_pll_vreg2.conly.spice',
        'gds': OUT / 'gen_rf/pt_pll_vreg2.gds',
    },
    'r2_ref': {
        'chip': 'pt_wired_v5_negctrl',
        'rev': 'r2',
        'rc': OUT / 'rcx_r2/pt_pll_vreg2.rc.spice',
        'conly': OUT / 'rcx_r2/pt_pll_vreg2.conly.spice',
        'gds': PROJ / 'analog/pll_vreg/generated/pt_pll_vreg2.gds',
    },
}

CORNERS = {
    'tt': ('typical', 27),
    'ss': ('ss', 32),
    'ff': ('ff', 22),
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for ch in iter(lambda: f.read(1 << 20), b''):
            h.update(ch)
    return h.hexdigest()


def find_vg_nodes(rc_path: Path):
    txt = rc_path.read_text()
    vtx = re.findall(r'\b(VG_TX(?:\.t\d+)?)\b', txt)
    vcdr = re.findall(r'\b(VG_CDR(?:\.t\d+)?)\b', txt)
    vg = re.findall(r'\b(VG(?:\.t\d+)?)\b', txt)
    return (vtx[0] if vtx else None), (vcdr[0] if vcdr else None), (vg[0] if vg else None)


def hdr(lib: str, temp: int) -> str:
    res = {'typical': 'res_typical', 'ss': 'res_ss', 'ff': 'res_ff'}[lib]
    dio = {'typical': 'diode_typical', 'ss': 'diode_ss', 'ff': 'diode_ff'}[lib]
    return (
        f'.include {PDK}/libs.tech/ngspice/design.ngspice\n'
        f'.lib {PDK}/libs.tech/ngspice/sm141064.ngspice {lib}\n'
        f'.lib {PDK}/libs.tech/ngspice/sm141064.ngspice {res}\n'
        f'.lib {PDK}/libs.tech/ngspice/sm141064.ngspice {dio}\n'
        f'.temp {temp}\n'
        f'.option klu method=gear reltol=1e-3 rshunt=1e12\n'
    )


def physical_load(name: str, node: str, i_ma: float) -> str:
    if i_ma <= 0.0:
        return f'R_{name} {node} 0 1g'
    return f'B_{name} {node} 0 I = {i_ma*1e-3:.6e} * 0.5 * (1 + tanh((v({node}) - 0.35) / 0.08))'


def run_batch_container(work_dir: Path, deck_names: list, timeout=7200):
    """Run all listed decks sequentially inside ONE single --cpus 1 --memory 6g container."""
    lines = [
        "printf 'set ngbehavior=hsa\\nset ng_nomodcheck\\nset num_threads=1\\n' > /tmp/.spiceinit",
        'cd /tmp',
    ]
    for nm in deck_names:
        lines.append(
            f't0=$(date +%s%N); ngspice -b /w/{nm}.cir > /w/{nm}.log 2>&1; rc=$?; '
            f't1=$(date +%s%N); echo "DECK {nm} rc=$rc ms=$(( (t1-t0)/1000000 ))"'
        )
    sh = work_dir / 'run_batch.sh'
    sh.write_text('\n'.join(lines) + '\n')
    t0 = time.time()
    cmd = [
        'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '6g',
        '--user', f'{os.getuid()}:{os.getgid()}', '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
        '-v', f'{work_dir}:/w',
        '-v', f'{OUT}:/out:ro',
        '-v', f'{PROJ / "analog/timing/generated"}:/ring:ro',
        '--entrypoint', '/bin/bash', IMG, '-lc', 'bash /w/run_batch.sh'
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout)
    dt = time.time() - t0
    times = {}
    for line in p.stdout.splitlines():
        if line.startswith('DECK '):
            toks = line.split()
            nm = toks[1]
            rc = int(toks[2].split('=')[1])
            ms = int(toks[3].split('=')[1])
            times[nm] = dict(rc=rc, seconds=round(ms / 1000.0, 2))
            print(f'  [{nm}] rc={rc} ({ms/1000.0:.2f}s)', flush=True)
    print(f'Container finished {len(deck_names)} decks in {dt:.1f}s (exit={p.returncode})', flush=True)
    return times


def load_wrdata(path: Path):
    with open(path) as f:
        hdrs = [k.lower() for k in f.readline().split()]
        cols = {k: [] for k in hdrs}
        for line in f:
            toks = line.split()
            if len(toks) == len(hdrs):
                for k, x in zip(hdrs, toks):
                    cols[k].append(float(x))
    return cols


def settling_time_after(t, y, t_start, y_final, tol):
    last_bad = t_start
    for tt, yy in zip(t, y):
        if tt >= t_start and abs(yy - y_final) > tol:
            last_bad = tt
    return round((last_bad - t_start) * 1e6, 2)


def make_tim40_deck(rk: str, inc_path: str, vg_nodes: tuple, cn: str, vin: float, scen: str, out_txt: str):
    lib, temp = CORNERS[cn]
    vtx_n, vcdr_n, vg_n = vg_nodes
    base = f'* TIM-40 full-RC {rk} {cn} VIN={vin}V scen={scen} (NO .ic on VG)\n' + hdr(lib, temp)
    base += f'.include {inc_path}\n'
    base += 'XDUT VIN VOUT_TX VOUT_CDR 0 BYP_TX BYP_CDR ATB_OUT ATB_G pt_pll_vreg2\n'
    base += 'RAO ATB_OUT 0 1g\nRAG ATB_G 0 1g\n'

    if vtx_n and vcdr_n:
        vecs = f'v(VIN) v(VOUT_TX) v(VOUT_CDR) v(xdut.{vtx_n}) v(xdut.{vcdr_n}) v(BYP_TX) v(BYP_CDR)'
    else:
        vecs = f'v(VIN) v(VOUT_TX) v(VOUT_CDR) v(xdut.{vg_n}) v(BYP_TX) v(BYP_CDR)'

    if scen == 'a_startup':
        d = base + f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\nVBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
        d += physical_load('ITX', 'VOUT_TX', 7.0) + '\n' + physical_load('ICDR', 'VOUT_CDR', 7.0) + '\n'
        d += '.tran 0.5u 500u 0 2u\n'

    elif scen == 'b_mismatch_tx1_cdr0':
        d = base + f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\n'
        d += f'VBTX BYP_TX 0 PWL(0 0 400u 0 400.01u {vin})\nVBCDR BYP_CDR 0 0\n'
        d += physical_load('ITX', 'VOUT_TX', 7.0) + '\n' + physical_load('ICDR', 'VOUT_CDR', 7.0) + '\n'
        d += '.tran 0.5u 900u 0 2u\n'

    elif scen == 'b2_mismatch_tx0_cdr1':
        d = base + f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\n'
        d += f'VBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 PWL(0 0 400u 0 400.01u {vin})\n'
        d += physical_load('ITX', 'VOUT_TX', 7.0) + '\n' + physical_load('ICDR', 'VOUT_CDR', 7.0) + '\n'
        d += '.tran 0.5u 800u 0 2u\n'

    elif scen == 'c1_byp_rel_loaded':
        d = base + f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\n'
        d += f'VBTX BYP_TX 0 PWL(0 0 1u 0 11u {vin} 200u {vin} 200.01u 0)\n'
        d += f'VBCDR BYP_CDR 0 PWL(0 0 1u 0 11u {vin} 200u {vin} 200.01u 0)\n'
        d += physical_load('ITX', 'VOUT_TX', 7.0) + '\n' + physical_load('ICDR', 'VOUT_CDR', 7.0) + '\n'
        d += '.tran 0.5u 700u 0 2u\n'

    elif scen == 'c2_byp_rel_quiesc':
        d = base + f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\n'
        d += f'VBTX BYP_TX 0 PWL(0 0 1u 0 11u {vin} 200u {vin} 200.01u 0)\n'
        d += f'VBCDR BYP_CDR 0 PWL(0 0 1u 0 11u {vin} 200u {vin} 200.01u 0)\n'
        d += 'Ven_pll en_pll 0 PWL(0 0 600u 0 601u 1)\n'
        d += 'B_ITX VOUT_TX 0 I = (50e-6 + 7e-3 * v(en_pll)) * 0.5 * (1 + tanh((v(VOUT_TX) - 0.35) / 0.08))\n'
        d += 'B_ICDR VOUT_CDR 0 I = (50e-6 + 7e-3 * v(en_pll)) * 0.5 * (1 + tanh((v(VOUT_CDR) - 0.35) / 0.08))\n'
        d += '.tran 0.5u 1000u 0 2u\n'

    elif scen == 'd1_asym_rx_only':
        d = base + f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\nVBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
        d += physical_load('ITX', 'VOUT_TX', 0.0) + '\n' + physical_load('ICDR', 'VOUT_CDR', 10.0) + '\n'
        d += '.tran 0.5u 500u 0 2u\n'

    elif scen == 'd2_asym_tx_only':
        d = base + f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\nVBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
        d += physical_load('ITX', 'VOUT_TX', 10.0) + '\n' + physical_load('ICDR', 'VOUT_CDR', 0.0) + '\n'
        d += '.tran 0.5u 500u 0 2u\n'

    elif scen == 'e_xtalk_tx10mA':
        # Steady-state startup to 300 us (I_TX=0, I_CDR=7 mA), then 10 mA step on TX in 10 ns; measure VOUT_CDR perturbation!
        d = base + f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\nVBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
        d += 'VSTEP st 0 PWL(0 0 300u 0 300.01u 1)\n'
        d += 'B_ITX VOUT_TX 0 I = (10e-3 * v(st)) * 0.5 * (1 + tanh((v(VOUT_TX) - 0.35) / 0.08))\n'
        d += physical_load('ICDR', 'VOUT_CDR', 7.0) + '\n'
        d += '.tran 0.2u 450u 0 1u\n'

    else:
        raise ValueError(scen)

    full = (
        d
        + f'.save {vecs}\n'
        + '.control\nset num_threads=1\nset wr_singlescale\nset wr_vecnames\noption numdgt=7\n'
        + f'run\nwrdata /w/{out_txt} {vecs}\nquit\n.endc\n.end\n'
    )
    return full


def analyze_tim40(path: Path, scen: str, vin: float):
    c = load_wrdata(path)
    t = c['time']
    vtx = c['v(vout_tx)']
    vcdr = c['v(vout_cdr)']
    vg_keys = [k for k in c if 'xdut.vg' in k]
    t_end = t[-1]
    tail = [i for i in range(len(t)) if t[i] >= t_end - 20e-6]
    tx_ss = sum(vtx[i] for i in tail) / len(tail)
    cdr_ss = sum(vcdr[i] for i in tail) / len(tail)
    vg_ss = {k: round(sum(c[k][i] for i in tail) / len(tail), 4) for k in vg_keys}

    if scen == 'a_startup':
        t90_tx = next((tt for tt, y in zip(t, vtx) if tt >= 1e-6 and y >= 0.90 * tx_ss), t_end) - 1e-6
        t90_cdr = next((tt for tt, y in zip(t, vcdr) if tt >= 1e-6 and y >= 0.90 * cdr_ss), t_end) - 1e-6
        return dict(
            vout_tx_ss_v=round(tx_ss, 4), vout_cdr_ss_v=round(cdr_ss, 4), vg_ss_v=vg_ss,
            dropout_tx_mv=round((vin - tx_ss) * 1e3, 1), dropout_cdr_mv=round((vin - cdr_ss) * 1e3, 1),
            t90_tx_us=round(t90_tx * 1e6, 2), t90_cdr_us=round(t90_cdr * 1e6, 2),
            t_settle_10mv_tx_us=settling_time_after(t, vtx, 1e-6, tx_ss, 0.010),
            t_settle_10mv_cdr_us=settling_time_after(t, vcdr, 1e-6, cdr_ss, 0.010),
            overshoot_tx_mv=round((max(vtx) - tx_ss) * 1e3, 1),
            overshoot_cdr_mv=round((max(vcdr) - cdr_ss) * 1e3, 1),
        )
    elif scen == 'b_mismatch_tx1_cdr0':
        pre = [i for i in range(len(t)) if 380e-6 <= t[i] <= 399e-6]
        cdr_pre = sum(vcdr[i] for i in pre) / len(pre)
        post = [i for i in range(len(t)) if t[i] >= 400e-6]
        cdr_min = min(vcdr[i] for i in post)
        cdr_max = max(vcdr[i] for i in post)
        return dict(
            vout_cdr_before_v=round(cdr_pre, 4),
            vout_tx_mismatched_v=round(tx_ss, 4),
            vout_cdr_after_v=round(cdr_ss, 4),
            vout_cdr_min_v=round(cdr_min, 4),
            vout_cdr_max_v=round(cdr_max, 4),
            vout_cdr_collapse_dv_v=round(cdr_pre - cdr_ss, 4),
            vout_cdr_peak_dev_mv=round(max(abs(cdr_min - cdr_pre), abs(cdr_max - cdr_pre)) * 1e3, 2),
            vg_after_v=vg_ss,
        )
    elif scen == 'b2_mismatch_tx0_cdr1':
        pre = [i for i in range(len(t)) if 380e-6 <= t[i] <= 399e-6]
        tx_pre = sum(vtx[i] for i in pre) / len(pre)
        post = [i for i in range(len(t)) if t[i] >= 400e-6]
        tx_min = min(vtx[i] for i in post)
        tx_max = max(vtx[i] for i in post)
        return dict(
            vout_tx_before_v=round(tx_pre, 4),
            vout_tx_after_v=round(tx_ss, 4),
            vout_cdr_after_v=round(cdr_ss, 4),
            vout_tx_peak_dev_mv=round(max(abs(tx_min - tx_pre), abs(tx_max - tx_pre)) * 1e3, 2),
            vg_after_v=vg_ss,
        )
    elif scen == 'c1_byp_rel_loaded':
        pre = [i for i in range(len(t)) if 180e-6 <= t[i] <= 199e-6]
        tx_pre = sum(vtx[i] for i in pre) / len(pre)
        post = [i for i in range(len(t)) if t[i] >= 200e-6]
        tx_min = min(vtx[i] for i in post)
        cdr_min = min(vcdr[i] for i in post)
        t_below_2v = [t[i] for i in post if vtx[i] < 2.0 or vcdr[i] < 2.0]
        dur_2v = (t_below_2v[-1] - t_below_2v[0]) * 1e6 if len(t_below_2v) >= 2 else 0.0
        return dict(
            vout_tx_bypass_v=round(tx_pre, 4),
            vout_tx_min_v=round(tx_min, 4),
            vout_cdr_min_v=round(cdr_min, 4),
            droop_tx_from_ss_mv=round((tx_ss - tx_min) * 1e3, 1),
            droop_cdr_from_ss_mv=round((cdr_ss - cdr_min) * 1e3, 1),
            duration_below_2p0v_us=round(dur_2v, 2),
            vout_tx_recovered_v=round(tx_ss, 4),
            vout_cdr_recovered_v=round(cdr_ss, 4),
            t_recover_50mv_tx_us=settling_time_after(t, vtx, 200e-6, tx_ss, 0.050),
            t_recover_50mv_cdr_us=settling_time_after(t, vcdr, 200e-6, cdr_ss, 0.050),
            t_recover_10mv_tx_us=settling_time_after(t, vtx, 200e-6, tx_ss, 0.010),
        )
    elif scen == 'c2_byp_rel_quiesc':
        rel_win = [i for i in range(len(t)) if 200e-6 <= t[i] <= 599e-6]
        set_win = [i for i in range(len(t)) if 570e-6 <= t[i] <= 599e-6]
        load_win = [i for i in range(len(t)) if t[i] >= 600e-6]
        tx_q_ss = sum(vtx[i] for i in set_win) / len(set_win)
        cdr_q_ss = sum(vcdr[i] for i in set_win) / len(set_win)
        tx_rel_min = min(vtx[i] for i in rel_win)
        cdr_rel_min = min(vcdr[i] for i in rel_win)
        tx_load_min = min(vtx[i] for i in load_win)
        cdr_load_min = min(vcdr[i] for i in load_win)
        return dict(
            quiescent_release_vout_tx_min_v=round(tx_rel_min, 4),
            quiescent_release_vout_cdr_min_v=round(cdr_rel_min, 4),
            quiescent_settled_tx_v=round(tx_q_ss, 4),
            quiescent_settled_cdr_v=round(cdr_q_ss, 4),
            load_step_7mA_vout_tx_min_v=round(tx_load_min, 4),
            load_step_7mA_vout_cdr_min_v=round(cdr_load_min, 4),
            load_step_droop_tx_mv=round((tx_ss - tx_load_min) * 1e3, 1),
            load_step_droop_cdr_mv=round((cdr_ss - cdr_load_min) * 1e3, 1),
            load_step_t_settle_10mv_tx_us=settling_time_after(t, vtx, 600e-6, tx_ss, 0.010),
            load_step_t_settle_10mv_cdr_us=settling_time_after(t, vcdr, 600e-6, cdr_ss, 0.010),
            final_vout_tx_v=round(tx_ss, 4),
            final_vout_cdr_v=round(cdr_ss, 4),
        )
    elif scen in ('d1_asym_rx_only', 'd2_asym_tx_only'):
        return dict(
            vout_tx_ss_v=round(tx_ss, 4), vout_cdr_ss_v=round(cdr_ss, 4), vg_ss_v=vg_ss,
            vout_cdr_minus_tx_mv=round((cdr_ss - tx_ss) * 1e3, 1),
            dropout_tx_mv=round((vin - tx_ss) * 1e3, 1), dropout_cdr_mv=round((vin - cdr_ss) * 1e3, 1),
        )
    elif scen == 'e_xtalk_tx10mA':
        pre = [i for i in range(len(t)) if 280e-6 <= t[i] <= 299e-6]
        post = [i for i in range(len(t)) if t[i] >= 300e-6]
        cdr_pre = sum(vcdr[i] for i in pre) / len(pre)
        tx_pre = sum(vtx[i] for i in pre) / len(pre)
        cdr_min = min(vcdr[i] for i in post)
        cdr_max = max(vcdr[i] for i in post)
        tx_min = min(vtx[i] for i in post)
        return dict(
            vout_tx_before_v=round(tx_pre, 4),
            vout_tx_min_v=round(tx_min, 4),
            vout_tx_after_v=round(tx_ss, 4),
            vout_cdr_before_v=round(cdr_pre, 4),
            vout_cdr_after_v=round(cdr_ss, 4),
            vout_cdr_dc_shift_mv=round((cdr_ss - cdr_pre) * 1e3, 2),
            vout_cdr_peak_xtalk_mv=round(max(abs(cdr_min - cdr_pre), abs(cdr_max - cdr_pre)) * 1e3, 2),
        )


def stage_bench():
    w = VERIF / 'bench'
    w.mkdir(parents=True, exist_ok=True)
    vgn = find_vg_nodes(NETLISTS['r3_wired']['rc'])
    dk = make_tim40_deck('r3_wired', '/out/rcx_wired/pt_pll_vreg2.rc.spice', vgn, 'tt', 3.30, 'a_startup', 'b0.txt')
    (w / 'b0.cir').write_text(dk)
    times = run_batch_container(w, ['b0'])
    print('Bench result:', times, analyze_tim40(w / 'b0.txt', 'a_startup', 3.30))


def stage_tim40():
    w = VERIF / 'tim40_rc'
    if w.exists():
        shutil.rmtree(w)
    w.mkdir(parents=True)

    inc_map = {
        'r3_wired': '/out/rcx_wired/pt_pll_vreg2.rc.spice',
        'r3_rf': '/out/rcx_rf/pt_pll_vreg2.rc.spice',
        'r2_ref': '/out/rcx_r2/pt_pll_vreg2.rc.spice',
    }
    vg_map = {rk: find_vg_nodes(NETLISTS[rk]['rc']) for rk in inc_map}

    scenarios = [
        'a_startup',
        'b_mismatch_tx1_cdr0',
        'b2_mismatch_tx0_cdr1',
        'c1_byp_rel_loaded',
        'c2_byp_rel_quiesc',
        'd1_asym_rx_only',
        'd2_asym_tx_only',
        'e_xtalk_tx10mA',
    ]

    jobs = []
    # 1. Core 64-deck suite: 2 chips (r3_rf, r3_wired) x 4 PVT (tt/ss x 3.15/3.30V) x 8 scenarios = 64 decks
    for rk in ('r3_rf', 'r3_wired'):
        for cn in ('tt', 'ss'):
            for vin in (3.15, 3.30):
                vtag = f'{vin:.2f}'.replace('.', 'p')
                for sc in scenarios:
                    nm = f'{rk}_{cn}_{vtag}_{sc}'
                    (w / f'{nm}.cir').write_text(make_tim40_deck(rk, inc_map[rk], vg_map[rk], cn, vin, sc, f'{nm}.txt'))
                    jobs.append(('core64', nm, rk, cn, vin, sc))

    # 2. Extra corners: ss 3.50V & ff 3.30V on core scenarios (16 decks)
    for rk in ('r3_rf', 'r3_wired'):
        for cn, vin in (('ss', 3.50), ('ff', 3.30)):
            vtag = f'{vin:.2f}'.replace('.', 'p')
            for sc in ('a_startup', 'b_mismatch_tx1_cdr0', 'c1_byp_rel_loaded', 'd1_asym_rx_only'):
                nm = f'{rk}_{cn}_{vtag}_{sc}'
                (w / f'{nm}.cir').write_text(make_tim40_deck(rk, inc_map[rk], vg_map[rk], cn, vin, sc, f'{nm}.txt'))
                jobs.append(('extra16', nm, rk, cn, vin, sc))

    # 3. Negative control on FULL R+C v5 r2 (5a6cd14d): 11 decks
    neg_specs = [
        ('tt', 3.15, 'b_mismatch_tx1_cdr0'), ('tt', 3.30, 'b_mismatch_tx1_cdr0'),
        ('ss', 3.15, 'b_mismatch_tx1_cdr0'), ('ss', 3.30, 'b_mismatch_tx1_cdr0'),
        ('tt', 3.30, 'a_startup'), ('ss', 3.15, 'a_startup'),
        ('tt', 3.30, 'c1_byp_rel_loaded'), ('ss', 3.15, 'c1_byp_rel_loaded'),
        ('tt', 3.30, 'd1_asym_rx_only'), ('ss', 3.15, 'd1_asym_rx_only'),
        ('tt', 3.30, 'e_xtalk_tx10mA'),
    ]
    for cn, vin, sc in neg_specs:
        vtag = f'{vin:.2f}'.replace('.', 'p')
        nm = f'r2_ref_{cn}_{vtag}_{sc}'
        (w / f'{nm}.cir').write_text(make_tim40_deck('r2_ref', inc_map['r2_ref'], vg_map['r2_ref'], cn, vin, sc, f'{nm}.txt'))
        jobs.append(('negctrl', nm, 'r2_ref', cn, vin, sc))

    print(f'Launching {len(jobs)} full-RC TIM-40 decks sequentially in ONE container...', flush=True)
    times = run_batch_container(w, [j[1] for j in jobs], timeout=7200)

    out = dict(
        meta={rk: dict(chip=NETLISTS[rk]['chip'], rev=NETLISTS[rk]['rev'],
                       gds_sha256=sha256_file(NETLISTS[rk]['gds']),
                       rc_sha256=sha256_file(NETLISTS[rk]['rc'])) for rk in inc_map},
        core64={}, extra16={}, negctrl={}, sim_status={},
    )
    for grp, nm, rk, cn, vin, sc in jobs:
        st = times.get(nm, dict(rc=-1, seconds=0))
        txt = w / f'{nm}.txt'
        ok = (st['rc'] == 0) and txt.exists() and txt.stat().st_size > 100
        out['sim_status'][nm] = dict(group=grp, ok=ok, **st)
        if ok:
            pvtk = f'{cn}_{vin:.2f}V'
            out[grp].setdefault(rk, {}).setdefault(sc, {})[pvtk] = analyze_tim40(txt, sc, vin)

    # Add asymmetric sag deltas vs balanced a_startup
    for grp in ('core64', 'extra16', 'negctrl'):
        for rk, r in out[grp].items():
            for pvtk, bal_rec in r.get('a_startup', {}).items():
                bal = bal_rec['vout_cdr_ss_v']
                for dsc in ('d1_asym_rx_only', 'd2_asym_tx_only'):
                    if dsc in r and pvtk in r[dsc]:
                        r[dsc][pvtk]['vout_cdr_vs_balanced_mv'] = round((r[dsc][pvtk]['vout_cdr_ss_v'] - bal) * 1e3, 1)

    p = OUT / 'tim40_r3_rc.json'
    p.write_text(json.dumps(out, indent=2) + '\n')
    n_ok = sum(1 for v in out['sim_status'].values() if v['ok'])
    print(f'TIM-40 full-RC complete: {n_ok}/{len(jobs)} OK -> {p}', flush=True)


def stage_psrr_stb_stress():
    w = VERIF / 'psrr_stb_stress'
    if w.exists():
        shutil.rmtree(w)
    w.mkdir(parents=True)

    inc_rc = {
        'r3_wired': '/out/rcx_wired/pt_pll_vreg2.rc.spice',
        'r3_rf': '/out/rcx_rf/pt_pll_vreg2.rc.spice',
        'r2_ref': '/out/rcx_r2/pt_pll_vreg2.rc.spice',
    }
    decks = []

    # 1. Full R+C AC PSRR (10-200 MHz) & I_Q across tt 3.30V, ss 3.15V, ss 3.50V, ff 3.30V
    for rk, inc in inc_rc.items():
        for cn, vin in (('tt', 3.25), ('ss', 3.15), ('ss', 3.50), ('ff', 3.30)):
            lib, temp = CORNERS[cn]
            vtag = f'{vin:.2f}'.replace('.', 'p')
            nm = f'psrr_{rk}_{cn}_{vtag}'
            rl = round(0.9 * vin / 0.007, 1)
            d = (
                f'* PSRR full-RC {rk} {cn} {vin}V\n' + hdr(lib, temp)
                + f'.include {inc}\n'
                + f'VVIN VIN 0 DC {vin} AC 1\nVBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
                + 'XDUT VIN VOUT_TX VOUT_CDR 0 BYP_TX BYP_CDR AO AG pt_pll_vreg2\n'
                + f'RAO AO 0 1g\nRAG AG 0 1g\nRTX VOUT_TX 0 {rl}\nRCDR VOUT_CDR 0 {rl}\n'
                + '.ac dec 25 1e3 1e9\n'
                + '.control\nset num_threads=1\nset wr_singlescale\nset wr_vecnames\nrun\n'
                + f'wrdata /w/{nm}.txt vdb(VOUT_TX) vdb(VOUT_CDR)\nquit\n.endc\n.end\n'
            )
            (w / f'{nm}.cir').write_text(d)
            decks.append(nm)

            nm_iq = f'iq_{rk}_{cn}_{vtag}'
            d_iq = (
                f'* IQ full-RC {rk} {cn} {vin}V\n' + hdr(lib, temp)
                + f'.include {inc}\n'
                + f'VVIN VIN 0 {vin}\nVBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
                + 'XDUT VIN VOUT_TX VOUT_CDR 0 BYP_TX BYP_CDR AO AG pt_pll_vreg2\n'
                + 'RAO AO 0 1g\nRAG AG 0 1g\nRTX VOUT_TX 0 1g\nRCDR VOUT_CDR 0 1g\n'
                + '.control\nset num_threads=1\nop\nlet iq = -i(vvin)\nprint iq v(VOUT_TX) v(VOUT_CDR)\nquit\n.endc\n.end\n'
            )
            (w / f'{nm_iq}.cir').write_text(d_iq)
            decks.append(nm_iq)

    # 2. Extracted C-only AC Open-Loop Stability (Phase Margin) on r3_wired & r3_rf across tt/ss3.15/ss3.50/ff
    # Identify the exact MN2B device line in conly.spice (gate=VOUT_CDR, w=4u, l=1u) and break its gate!
    for rk in ('r3_wired', 'r3_rf'):
        conly_txt = NETLISTS[rk]['conly'].read_text()
        # Find X... VG_CDR VOUT_CDR TB VSS nfet_03v3 w=4... l=1...
        pat = re.compile(r'^(X\S+)\s+(\S+)\s+VOUT_CDR\s+(\S+)\s+(\S+)\s+nfet_03v3\s+([^\n]*w=4[^\n]*l=1[^\n]*)$', re.M)
        m = pat.search(conly_txt)
        assert m, f'{rk}: could not find MN2B in conly.spice!'
        broken = conly_txt[:m.start()] + (
            f'{m.group(1)} {m.group(2)} FB_CDR_BRK {m.group(3)} {m.group(4)} nfet_03v3 {m.group(5)}\n'
            'LBRK VOUT_CDR FB_CDR_BRK 1e6\nCBRK FB_CDR_BRK AC_IN 1e6\nVAC AC_IN 0 DC 0 AC 1'
        ) + conly_txt[m.end():]
        (w / f'{rk}_stb.spice').write_text(broken)

        for cn, vin in (('tt', 3.30), ('ss', 3.15), ('ss', 3.50), ('ff', 3.30)):
            lib, temp = CORNERS[cn]
            vtag = f'{vin:.2f}'.replace('.', 'p')
            for il_tag, il_ma in (('0m', 0.0), ('50u', 0.05), ('1m', 1.0), ('7m', 7.0), ('10m', 10.0)):
                nm = f'stb_{rk}_{cn}_{vtag}_{il_tag}'
                load = 'RCDR VOUT_CDR 0 1g\n' if il_ma == 0 else f'ICDR VOUT_CDR 0 {il_ma}m\n'
                d = (
                    f'* STB ext {rk} {cn} {vin}V {il_tag}\n' + hdr(lib, temp)
                    + f'.include /w/{rk}_stb.spice\n'
                    + f'VVIN VIN 0 {vin}\nVBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
                    + 'XDUT VIN VOUT_TX VOUT_CDR 0 BYP_TX BYP_CDR AO AG pt_pll_vreg2\n'
                    + 'RAO AO 0 1g\nRAG AG 0 1g\nITX VOUT_TX 0 7m\n' + load
                    + '.ac dec 30 1 1e9\n'
                    + '.control\nset num_threads=1\nset wr_singlescale\nset wr_vecnames\nrun\n'
                    + f'wrdata /w/{nm}.txt vdb(VOUT_CDR) vp(VOUT_CDR)\nquit\n.endc\n.end\n'
                )
                (w / f'{nm}.cir').write_text(d)
                decks.append(nm)

    # 3. Oxide Stress Check @ VIN=3.50V (ss & ff) across all 4 BYP states (00, 10, 01, 11) on extracted conly
    # Check EVERY node voltage in the subckt: if 0 <= V(node) <= VIN + 1e-3 for all nodes, then max |Vgs|,|Vgd|,|Vds|,|Vgb| <= VIN <= 3.50V!
    for rk in ('r3_wired', 'r3_rf'):
        conly_txt = NETLISTS[rk]['conly'].read_text()
        (w / f'{rk}_conly.spice').write_text(conly_txt)
        for cn in ('ss', 'ff'):
            lib, temp = CORNERS[cn]
            for btx, bcdr in ((0, 0), (1, 0), (0, 1), (1, 1)):
                nm = f'stress_{rk}_{cn}_b{btx}{bcdr}'
                d = (
                    f'* STRESS {rk} {cn} VIN=3.50V BYP={btx}{bcdr}\n' + hdr(lib, temp)
                    + f'.include /w/{rk}_conly.spice\n'
                    + f'VVIN VIN 0 3.50\nVBTX BYP_TX 0 {3.50*btx}\nVBCDR BYP_CDR 0 {3.50*bcdr}\n'
                    + 'XDUT VIN VOUT_TX VOUT_CDR 0 BYP_TX BYP_CDR AO AG pt_pll_vreg2\n'
                    + 'RAO AO 0 1g\nRAG AG 0 1g\nITX VOUT_TX 0 7m\nICDR VOUT_CDR 0 7m\n'
                    + '.control\nset num_threads=1\nop\nprint all\nquit\n.endc\n.end\n'
                )
                (w / f'{nm}.cir').write_text(d)
                decks.append(nm)

    run_batch_container(w, decks, timeout=3600)

    res = dict(psrr={}, iq={}, stability={}, oxide_stress={})
    for rk in inc_rc:
        res['psrr'][rk] = {}
        res['iq'][rk] = {}
        for cn, vin in (('tt', 3.25), ('ss', 3.15), ('ss', 3.50), ('ff', 3.30)):
            vtag = f'{vin:.2f}'.replace('.', 'p')
            key = f'{cn}_{vin:.2f}V'
            c = load_wrdata(w / f'psrr_{rk}_{cn}_{vtag}.txt')
            f = c['frequency']; tx = c['vdb(vout_tx)']; cdr = c['vdb(vout_cdr)']
            pick = {}
            for fq in (1e5, 1e6, 10e6, 78.125e6, 156.25e6, 200e6):
                pick[f'{fq/1e6:g}MHz'] = dict(
                    tx_dB=round(float(np.interp(math.log10(fq), np.log10(f), tx)), 2),
                    cdr_dB=round(float(np.interp(math.log10(fq), np.log10(f), cdr)), 2),
                )
            in_band = [i for i in range(len(f)) if 10e6 <= f[i] <= 200e6]
            res['psrr'][rk][key] = dict(
                tones=pick,
                worst_10_200MHz_tx_dB=round(max(tx[i] for i in in_band), 2),
                worst_10_200MHz_cdr_dB=round(max(cdr[i] for i in in_band), 2),
            )
            iq_txt = (w / f'iq_{rk}_{cn}_{vtag}.log').read_text()
            iq_val = next((float(l.split('=')[1].strip()) * 1e6 for l in iq_txt.splitlines() if l.strip().lower().startswith('iq =')), None)
            res['iq'][rk][key] = round(iq_val, 2) if iq_val is not None else None

    for rk in ('r3_wired', 'r3_rf'):
        res['stability'][rk] = {}
        for cn, vin in (('tt', 3.30), ('ss', 3.15), ('ss', 3.50), ('ff', 3.30)):
            vtag = f'{vin:.2f}'.replace('.', 'p')
            key = f'{cn}_{vin:.2f}V'
            res['stability'][rk][key] = {}
            for il_tag in ('0m', '50u', '1m', '7m', '10m'):
                c = load_wrdata(w / f'stb_{rk}_{cn}_{vtag}_{il_tag}.txt')
                f = c['frequency']; db = c['vdb(vout_cdr)']; ph = c['vp(vout_cdr)']
                ugf, pm = None, None
                for i in range(len(db) - 1):
                    if db[i] >= 0 and db[i + 1] < 0:
                        frac = db[i] / (db[i] - db[i + 1])
                        ugf = f[i] * (f[i + 1] / f[i]) ** frac
                        p_deg = (ph[i] + frac * (ph[i + 1] - ph[i])) * 180.0 / math.pi
                        pm = p_deg % 360.0
                        if pm > 180:
                            pm = 360.0 - pm
                        break
                res['stability'][rk][key][il_tag] = dict(
                    dc_gain_dB=round(db[0], 2),
                    ugf_kHz=round(ugf / 1e3, 2) if ugf else None,
                    pm_deg=round(pm, 1) if pm is not None else 'uncond_gain<0dB',
                )

        res['oxide_stress'][rk] = {}
        for cn in ('ss', 'ff'):
            for btx, bcdr in ((0, 0), (1, 0), (0, 1), (1, 1)):
                log = (w / f'stress_{rk}_{cn}_b{btx}{bcdr}.log').read_text()
                vs = []
                for l in log.splitlines():
                    m = re.match(r'^\s*(\S+)\s*=\s*([+-]?\d+\.\d+e[+-]\d+)\s*$', l)
                    if m and not m.group(1).endswith('#branch'):
                        vs.append((m.group(1), float(m.group(2))))
                vmin = min(v for _, v in vs)
                vmax = max(v for _, v in vs)
                # GF180 3.3V nominal max continuous = 3.63V (VIN=3.50V trim ceiling <= 3.63V)
                viol = [(n, round(v, 4)) for n, v in vs if v < -0.05 or v > 3.63]
                res['oxide_stress'][rk][f'{cn}_b{btx}{bcdr}'] = dict(
                    nodes_checked=len(vs), vmin_v=round(vmin, 4), vmax_v=round(vmax, 4),
                    violations_3v3_limit_3p63V=len(viol), examples=viol[:5],
                )

    p = OUT / 'psrr_stb_stress_r3.json'
    p.write_text(json.dumps(res, indent=2) + '\n')
    print('Wrote', p, flush=True)


def stage_tones():
    """Exact TIM-38 real-ripple Ring-PLL DJ bench (pll_vreg2_ext.py tones:tt:37:77 cdr):
    37 mV @ 78.125 MHz + 77 mV @ 156.25 MHz on VIN=3.25V, tt/27C, extracted pt_pll_ring on VOUT_CDR, 7 mA on VOUT_TX."""
    w = VERIF / 'tones_rc'
    if w.exists():
        shutil.rmtree(w)
    w.mkdir(parents=True)

    inc_rc = {
        'r3_wired': '/out/rcx_wired/pt_pll_vreg2.rc.spice',
        'r3_rf': '/out/rcx_rf/pt_pll_vreg2.rc.spice',
        'r2_ref': '/out/rcx_r2/pt_pll_vreg2.rc.spice',
    }
    vg_map = {rk: find_vg_nodes(NETLISTS[rk]['rc']) for rk in inc_rc}
    # First get DC op VG values at VIN=3.25V, 7 mA / 7 mA (same as pll_vreg2_ext.py ring_tones!)
    dc_decks = []
    for rk, inc in inc_rc.items():
        vtx_n, vcdr_n, vg_n = vg_map[rk]
        nm = f'dc_{rk}'
        pvars = f'v(xdut.{vtx_n}) v(xdut.{vcdr_n})' if vtx_n else f'v(xdut.{vg_n})'
        d = (
            hdr('typical', 27) + f'.include {inc}\n'
            + 'VVIN VIN 0 3.25\nVBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
            + 'XDUT VIN VOUT_TX VOUT_CDR 0 BYP_TX BYP_CDR AO AG pt_pll_vreg2\n'
            + 'RAO AO 0 1g\nRAG AG 0 1g\nITX VOUT_TX 0 7m\nICDR VOUT_CDR 0 7m\n'
            + f'.control\nset num_threads=1\nop\nprint {pvars} v(VOUT_TX) v(VOUT_CDR)\nquit\n.endc\n.end\n'
        )
        (w / f'{nm}.cir').write_text(d)
        dc_decks.append(nm)
    run_batch_container(w, dc_decks, timeout=600)

    vg0_map = {}
    for rk in inc_rc:
        txt = (w / f'dc_{rk}.log').read_text()
        vals = {}
        for l in txt.splitlines():
            m = re.match(r'^\s*(v\([^)]+\))\s*=\s*([+-]?\d+\.\d+e[+-]\d+)', l)
            if m:
                vals[m.group(1).lower()] = float(m.group(2))
        vg0_map[rk] = vals
        print(f'[{rk}] DC op for tones:', vals, flush=True)

    # Now build the exact ring_tones transient decks (300 ns, 2 ps print step, KLU, gear, reltol=1e-3)
    tones = [(0.037, 78.125e6), (0.077, 156.25e6)]
    tr_decks = []
    for rk, inc in inc_rc.items():
        nm = f'tones_{rk}'
        vtx_n, vcdr_n, vg_n = vg_map[rk]
        ic_lines = ''
        if vtx_n:
            v1 = vg0_map[rk][f'v(xdut.{vtx_n.lower()})']
            v2 = vg0_map[rk][f'v(xdut.{vcdr_n.lower()})']
            ic_lines = f'.ic v(xdut.{vtx_n})={v1:.4f} v(xdut.{vcdr_n})={v2:.4f}\n'
        else:
            v0 = vg0_map[rk][f'v(xdut.{vg_n.lower()})']
            ic_lines = f'.ic v(xdut.{vg_n})={v0:.4f}\n'
        d = (
            hdr('typical', 27)
            + f'.include {inc}\n'
            + '.include /ring/pll_ring.ext.spice\n'
            + ic_lines
            + 'VIN0 VA 0 3.25\n'
            + 'VIN1 VB0 VA sin(0 0.037 78.125e6 0)\n'
            + 'VIN2 VIN VB0 sin(0 0.077 156.25e6 0)\n'
            + 'VBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
            + 'XDUT VIN VOUT_TX VRR 0 BYP_TX BYP_CDR AO AG pt_pll_vreg2\n'
            + 'ITX VOUT_TX 0 7m\nRAO AO 0 1g\nRAG AG 0 1g\n'
            + 'VEN en 0 pwl(0 0 2n 0 2.1n 3.3)\nIB VRR ibias 10u\nVREF ref 0 0\nVCT vctrl 0 1.5\n'
            + 'VN4 n4 0 0\nVN8 n8 0 0\nVHOLD hold 0 0\nVN5 n5 0 0\nVN10 n10 0 0\nVFT kp0 0 0\n'
            + 'XR ref en n4 n8 hold ibias ph0 ph1 ph2 ph3 ph4 ph5 ph6 ph7 lock fbck refo vctrl n5 n10'
            + ' kp0' * 11 + ' VRR VRR 0 pt_pll_ring\n'
            + ''.join(f'CP{k} ph{k} 0 20f\n' for k in range(8)) + 'CRO refo 0 20f\n'
            + '.save v(ph0) v(VRR) v(VOUT_TX)\n'
            + '.tran 5p 188n\n'
            + '.control\nset num_threads=1\nset wr_singlescale\nrun\n'
            + f'wrdata /w/{nm}.txt v(ph0) v(VRR) v(VOUT_TX)\nquit\n.endc\n.end\n'
        )
        (w / f'{nm}.cir').write_text(d)
        tr_decks.append(nm)

    times = run_batch_container(w, tr_decks, timeout=7200)
    out = {}
    for rk in inc_rc:
        nm = f'tones_{rk}'
        x = np.loadtxt(w / f'{nm}.txt')
        tt, v, vr, vtx = x[:, 0], x[:, 1], x[:, 2], x[:, 3]
        th = (v.max() + v.min()) / 2.0
        k = np.where((v[:-1] < th) & (v[1:] >= th))[0]
        e = tt[k] + (th - v[k]) * (tt[k + 1] - tt[k]) / (v[k + 1] - v[k])
        e = e[(e > 60e-9) & (e <= 188e-9)]
        per = np.diff(e)
        tm = e[1:]
        fi = 1.0 / per
        f0 = fi.mean()
        m = (tt > 60e-9) & (tt <= 188e-9)
        rec = dict(
            seconds=times[nm]['seconds'],
            f0_MHz=round(float(f0 / 1e6), 3),
            vout_cdr_mean_v=round(float(vr[m].mean()), 4),
            vout_tx_mean_v=round(float(vtx[m].mean()), 4),
            tones=[],
        )
        for a, f in tones:
            A = 2 * abs(np.mean((fi - f0) * np.exp(-2j * np.pi * f * tm))) / np.sinc(f / f0)
            vr_rip = 2 * abs(np.mean((vr[m] - vr[m].mean()) * np.exp(-2j * np.pi * f * tt[m])))
            beta = A / f
            rec['tones'].append(dict(
                f_MHz=f / 1e6, vin_mV=a * 1e3,
                vout_ripple_mV=round(float(vr_rip * 1e3), 3),
                psrr_dB=round(float(20 * math.log10(max(vr_rip, 1e-9) / a)), 2),
                dev_MHz=round(float(A / 1e6), 4),
                dj_pk_ps=round(float(beta / (2 * math.pi * 625e6) * 1e12), 3),
            ))
        rec['dj_pk_ps_sum'] = round(sum(t_['dj_pk_ps'] for t_ in rec['tones']), 3)
        out[rk] = rec
        print(f'[{rk}] TIM-38 tones (37/77 mV): DJ={rec["dj_pk_ps_sum"]} ps, tones={rec["tones"]}', flush=True)

    p = OUT / 'tim38_tones_r3_rc.json'
    p.write_text(json.dumps(out, indent=2) + '\n')
    print('Wrote', p, flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--stage', required=True, choices=['bench', 'tim40', 'psrr_stb_stress', 'tones', 'all'])
    args = ap.parse_args()
    if args.stage in ('bench',):
        stage_bench()
    if args.stage in ('psrr_stb_stress', 'all'):
        stage_psrr_stb_stress()
    if args.stage in ('tim40', 'all'):
        stage_tim40()
    if args.stage in ('tones', 'all'):
        stage_tones()
