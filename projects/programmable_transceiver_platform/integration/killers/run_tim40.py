#!/usr/bin/env python3
"""TIM-40 ngspice bring-up verification for pt_pll_vreg2 (BOTH chips: pt_rf r1 & pt_wired r2).

Runs ngspice WITHOUT .ic on VG across tt (27 C) and ss (32 C) at VIN = 3.15 V and 3.30 V
on the exact shipped extracted netlists:
  - pt_rf    (r1): analog/pll_vreg/generated/pt_pll_vreg2_r1.ext.spice
  - pt_wired (r2): analog/pll_vreg/generated/pt_pll_vreg2.ext.spice

Scenarios (all WITHOUT .ic on VG):
  (a) normal_startup:     VIN 0->VDD in 10 us, BYP_TX=0, BYP_CDR=0, balanced load I_TX=7 mA, I_CDR=7 mA.
  (b) mismatch_byp:       BYP_TX=1, BYP_CDR=0 (starts regulated at BYP=0, then sets BYP_TX=1 at 400 us; also checks reverse BYP_TX=0, BYP_CDR=1).
  (c) byp_release_load:   Reset state BYP_TX=BYP_CDR=1 -> 0 at 200 us WITH active load I_TX=7 mA, I_CDR=7 mA (quantifies brownout depth & recovery time).
      byp_release_quiesc: Reset state BYP_TX=BYP_CDR=1 -> 0 at 200 us with quiescent/off PLLs I_TX=0.1 mA, I_CDR=0.1 mA (tests safe bring-up sequence: clear BYP before enabling PLLs).
  (d) asym_rx_only:       BYP_TX=0, BYP_CDR=0, I_TX=0 mA, I_CDR=10 mA (quantifies VOUT_CDR open-loop sag).
      asym_tx_only:       BYP_TX=0, BYP_CDR=0, I_TX=10 mA, I_CDR=0 mA (quantifies VOUT_CDR rise).
  Plus: parasitic internal resistance sensitivity check for (d) RX-only:
      r1 documented internal metal R_CDR_int = 26 ohm (pt_pll_vreg2_r1.README.md);
      r2 documented internal metal R_CDR_int = 3.85 ohm, R_VIN_int = 2.92 ohm (README.md).
"""
import concurrent.futures
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

OUT_DIR = Path('/home/ubuntu/svalbard/scratch/v3-k/tim40')
DECK_DIR = OUT_DIR / 'decks'
DECK_DIR.mkdir(parents=True, exist_ok=True)

IMG = 'docker.io/hpretl/iic-osic-tools@sha256:89641950bbf247c522188629992b6271e391e38372ca0f8e3c850480874948a3'
REPO = Path('/home/ubuntu/svalbard-v3b/projects/programmable_transceiver_platform')
PDK = '/foss/pdks/gf180mcuD'

REVS = {
    'r1_rf': {
        'chip': 'pt_rf',
        'rev': 'r1',
        'ext_path': REPO / 'analog/pll_vreg/generated/pt_pll_vreg2_r1.ext.spice',
        'r_cdr_int': 26.0,   # pt_pll_vreg2_r1.README.md
        'r_vin_int': 0.0,
    },
    'r2_wired': {
        'chip': 'pt_wired',
        'rev': 'r2',
        'ext_path': REPO / 'analog/pll_vreg/generated/pt_pll_vreg2.ext.spice',
        'r_cdr_int': 3.85,   # analog/pll_vreg/README.md
        'r_vin_int': 2.92,
    },
}

CORNERS = {
    'tt': ('typical', 27),
    'ss': ('ss', 32),
}
VIN_LIST = [3.15, 3.30]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for ch in iter(lambda: f.read(1 << 20), b''):
            h.update(ch)
    return h.hexdigest()


def hdr(lib: str, temp: int) -> str:
    res = {'typical': 'res_typical', 'ss': 'res_ss'}[lib]
    dio = {'typical': 'diode_typical', 'ss': 'diode_ss'}[lib]
    return (
        f'.include {PDK}/libs.tech/ngspice/design.ngspice\n'
        f'.lib {PDK}/libs.tech/ngspice/sm141064.ngspice {lib}\n'
        f'.lib {PDK}/libs.tech/ngspice/sm141064.ngspice {res}\n'
        f'.lib {PDK}/libs.tech/ngspice/sm141064.ngspice {dio}\n'
        f'.temp {temp}\n'
        f'.option klu method=gear reltol=1e-3 rshunt=1e12\n'
    )


def physical_load(name: str, node: str, i_ma: float) -> str:
    """Smooth physical ring-PLL current sink: I = 0 at V=0 (no unphysical negative rails),
    exact I = i_ma mA for V > 0.8 V (tanh transition centered at 0.35 V, width 0.08 V)."""
    if i_ma <= 0.0:
        return f'R_{name} {node} 0 1g'
    return f'B_{name} {node} 0 I = {i_ma*1e-3:.6e} * 0.5 * (1 + tanh((v({node}) - 0.35) / 0.08))'


def dut_block(rev_key: str, ext_rel_name: str, r_vin: float = 0.0, r_cdr: float = 0.0) -> str:
    vin_node = 'VIN_PIN' if r_vin > 0 else 'VIN'
    cdr_node = 'VOUT_CDR_PIN' if r_cdr > 0 else 'VOUT_CDR'
    lines = [f'.include /d/{ext_rel_name}']
    if r_vin > 0:
        lines.append(f'R_VIN_INT VIN {vin_node} {r_vin:g}')
    if r_cdr > 0:
        lines.append(f'R_CDR_INT {cdr_node} VOUT_CDR {r_cdr:g}')
    lines += [
        f'XDUT {vin_node} VOUT_TX {cdr_node} 0 BYP_TX BYP_CDR ATB_OUT ATB_G pt_pll_vreg2',
        'RAO ATB_OUT 0 1g',
        'RAG ATB_G 0 1g',
    ]
    return '\n'.join(lines) + '\n'


def build_deck(rev_key: str, ext_rel: str, cn: str, vin: float, scen: str):
    lib, temp = CORNERS[cn]
    base = f'* TIM-40 {rev_key} {cn} VIN={vin}V scen={scen} (NO .ic on VG)\n' + hdr(lib, temp)
    vecs = 'v(VIN) v(VOUT_TX) v(VOUT_CDR) v(xdut.VG) v(BYP_TX) v(BYP_CDR)'

    if scen == 'a_startup':
        d = base + dut_block(rev_key, ext_rel)
        d += f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\n'
        d += 'VBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
        d += physical_load('ITX', 'VOUT_TX', 7.0) + '\n'
        d += physical_load('ICDR', 'VOUT_CDR', 7.0) + '\n'
        d += '.tran 0.2u 500u 0 1u\n'

    elif scen == 'b_mismatch_tx1_cdr0':
        # Cold start regulated to 400 us, then assert BYP_TX=1 while BYP_CDR=0 until 900 us!
        d = base + dut_block(rev_key, ext_rel)
        d += f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\n'
        d += f'VBTX BYP_TX 0 PWL(0 0 400u 0 400.01u {vin})\n'
        d += 'VBCDR BYP_CDR 0 0\n'
        d += physical_load('ITX', 'VOUT_TX', 7.0) + '\n'
        d += physical_load('ICDR', 'VOUT_CDR', 7.0) + '\n'
        d += '.tran 0.2u 900u 0 1u\n'

    elif scen == 'b2_mismatch_tx0_cdr1':
        # Reverse check: BYP_TX=0, BYP_CDR=1 at 400 us
        d = base + dut_block(rev_key, ext_rel)
        d += f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\n'
        d += 'VBTX BYP_TX 0 0\n'
        d += f'VBCDR BYP_CDR 0 PWL(0 0 400u 0 400.01u {vin})\n'
        d += physical_load('ITX', 'VOUT_TX', 7.0) + '\n'
        d += physical_load('ICDR', 'VOUT_CDR', 7.0) + '\n'
        d += '.tran 0.2u 800u 0 1u\n'

    elif scen == 'c1_byp_rel_loaded':
        # Reset state BYP_TX=BYP_CDR=1 tracking VIN during ramp, settle to 200 us, release both 1->0 at 200 us (7 mA / 7 mA load)
        d = base + dut_block(rev_key, ext_rel)
        d += f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\n'
        d += f'VBTX BYP_TX 0 PWL(0 0 1u 0 11u {vin} 200u {vin} 200.01u 0)\n'
        d += f'VBCDR BYP_CDR 0 PWL(0 0 1u 0 11u {vin} 200u {vin} 200.01u 0)\n'
        d += physical_load('ITX', 'VOUT_TX', 7.0) + '\n'
        d += physical_load('ICDR', 'VOUT_CDR', 7.0) + '\n'
        d += '.tran 0.2u 800u 0 1u\n'

    elif scen == 'c2_byp_rel_quiesc':
        # Safe bring-up check: clear BYP_TX=BYP_CDR=1->0 at 200 us while PLLs are OFF (0.05 mA leakage), then step load ON at 600 us!
        d = base + dut_block(rev_key, ext_rel)
        d += f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\n'
        d += f'VBTX BYP_TX 0 PWL(0 0 1u 0 11u {vin} 200u {vin} 200.01u 0)\n'
        d += f'VBCDR BYP_CDR 0 PWL(0 0 1u 0 11u {vin} 200u {vin} 200.01u 0)\n'
        d += 'Ven_pll en_pll 0 PWL(0 0 600u 0 601u 1)\n'
        d += 'B_ITX VOUT_TX 0 I = (50e-6 + 7e-3 * v(en_pll)) * 0.5 * (1 + tanh((v(VOUT_TX) - 0.35) / 0.08))\n'
        d += 'B_ICDR VOUT_CDR 0 I = (50e-6 + 7e-3 * v(en_pll)) * 0.5 * (1 + tanh((v(VOUT_CDR) - 0.35) / 0.08))\n'
        d += '.tran 0.2u 1000u 0 1u\n'

    elif scen == 'd1_asym_rx_only':
        d = base + dut_block(rev_key, ext_rel)
        d += f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\n'
        d += 'VBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
        d += physical_load('ITX', 'VOUT_TX', 0.0) + '\n'
        d += physical_load('ICDR', 'VOUT_CDR', 10.0) + '\n'
        d += '.tran 0.2u 500u 0 1u\n'

    elif scen == 'd2_asym_tx_only':
        d = base + dut_block(rev_key, ext_rel)
        d += f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\n'
        d += 'VBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
        d += physical_load('ITX', 'VOUT_TX', 10.0) + '\n'
        d += physical_load('ICDR', 'VOUT_CDR', 0.0) + '\n'
        d += '.tran 0.2u 500u 0 1u\n'

    elif scen == 'd3_asym_rx_only_with_intR':
        info = REVS[rev_key]
        d = base + dut_block(rev_key, ext_rel, r_vin=info['r_vin_int'], r_cdr=info['r_cdr_int'])
        d += f'VVIN VIN 0 PWL(0 0 1u 0 11u {vin})\n'
        d += 'VBTX BYP_TX 0 0\nVBCDR BYP_CDR 0 0\n'
        d += physical_load('ITX', 'VOUT_TX', 0.0) + '\n'
        d += physical_load('ICDR', 'VOUT_CDR', 10.0) + '\n'
        d += '.tran 0.2u 500u 0 1u\n'

    else:
        raise ValueError(scen)

    return d, vecs


def run_deck(name: str, deck: str, vecs: str):
    cir = DECK_DIR / f'{name}.run.spice'
    txt = DECK_DIR / f'{name}.txt'
    log = DECK_DIR / f'{name}.log'
    full = (
        deck
        + f'.save {vecs}\n'
        + '.control\n'
        + 'set num_threads=1\n'
        + 'set wr_singlescale\n'
        + 'set wr_vecnames\n'
        + 'option numdgt=7\n'
        + 'run\n'
        + f'wrdata /d/{name}.txt {vecs}\n'
        + 'quit\n'
        + '.endc\n.end\n'
    )
    cir.write_text(full)
    t0 = time.time()
    cmd = [
        'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '4g',
        '--user', f'{os.getuid()}:{os.getgid()}', '-e', 'HOME=/tmp',
        '-v', f'{DECK_DIR}:/d',
        '--entrypoint', '/bin/bash', IMG, '-lc',
        f"printf 'set ngbehavior=hsa\\nset ng_nomodcheck\\nset num_threads=1\\n' > /tmp/.spiceinit && cd /tmp && ngspice -b /d/{name}.run.spice"
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    log.write_text(proc.stdout)
    dt = time.time() - t0
    ok = (proc.returncode == 0) and txt.exists() and txt.stat().st_size > 100
    return name, ok, dt


def load_wrdata(path: Path):
    with open(path) as f:
        hdr_toks = [k.lower() for k in f.readline().split()]
        cols = {k: [] for k in hdr_toks}
        for line in f:
            toks = line.split()
            if len(toks) == len(hdr_toks):
                for k, x in zip(hdr_toks, toks):
                    cols[k].append(float(x))
    return cols


def settling_time_after(t, y, t_start, y_final, tol):
    """Last time after t_start where |y - y_final| > tol, relative to t_start (in us)."""
    last_bad = t_start
    for tt, yy in zip(t, y):
        if tt >= t_start and abs(yy - y_final) > tol:
            last_bad = tt
    return round((last_bad - t_start) * 1e6, 2)


def analyze(path: Path, scen: str, vin: float):
    c = load_wrdata(path)
    t = c['time']
    vtx = c['v(vout_tx)']
    vcdr = c['v(vout_cdr)']
    vg = c['v(xdut.vg)']

    # Steady-state averages over last 20 us
    t_end = t[-1]
    tail = [i for i in range(len(t)) if t[i] >= t_end - 20e-6]
    tx_ss = sum(vtx[i] for i in tail) / len(tail)
    cdr_ss = sum(vcdr[i] for i in tail) / len(tail)
    vg_ss = sum(vg[i] for i in tail) / len(tail)

    if scen == 'a_startup':
        t90_tx = next((tt for tt, y in zip(t, vtx) if tt >= 1e-6 and y >= 0.90 * tx_ss), t_end) - 1e-6
        t90_cdr = next((tt for tt, y in zip(t, vcdr) if tt >= 1e-6 and y >= 0.90 * cdr_ss), t_end) - 1e-6
        t_set10_tx = settling_time_after(t, vtx, 1e-6, tx_ss, 0.010)
        t_set10_cdr = settling_time_after(t, vcdr, 1e-6, cdr_ss, 0.010)
        t_set50_tx = settling_time_after(t, vtx, 1e-6, tx_ss, 0.050)
        return {
            'vout_tx_ss_v': round(tx_ss, 4),
            'vout_cdr_ss_v': round(cdr_ss, 4),
            'vg_ss_v': round(vg_ss, 4),
            'dropout_tx_mv': round((vin - tx_ss) * 1e3, 1),
            'dropout_cdr_mv': round((vin - cdr_ss) * 1e3, 1),
            't90_tx_us': round(t90_tx * 1e6, 2),
            't90_cdr_us': round(t90_cdr * 1e6, 2),
            't_settle_50mv_tx_us': t_set50_tx,
            't_settle_10mv_tx_us': t_set10_tx,
            't_settle_10mv_cdr_us': t_set10_cdr,
            'overshoot_tx_mv': round((max(vtx) - tx_ss) * 1e3, 1),
            'overshoot_cdr_mv': round((max(vcdr) - cdr_ss) * 1e3, 1),
        }

    elif scen == 'b_mismatch_tx1_cdr0':
        pre = [i for i in range(len(t)) if 380e-6 <= t[i] <= 399e-6]
        cdr_pre = sum(vcdr[i] for i in pre) / len(pre)
        vg_pre = sum(vg[i] for i in pre) / len(pre)
        post = [i for i in range(len(t)) if t[i] >= 400e-6]
        cdr_min = min(vcdr[i] for i in post)
        vg_min = min(vg[i] for i in post)
        # Time from 400 us until VOUT_CDR drops below 2.0 V and below 1.0 V
        t_drop_2v = next(((t[i] - 400e-6) * 1e6 for i in post if vcdr[i] < 2.0), None)
        t_drop_1v = next(((t[i] - 400e-6) * 1e6 for i in post if vcdr[i] < 1.0), None)
        return {
            'vout_cdr_before_v': round(cdr_pre, 4),
            'vg_before_v': round(vg_pre, 4),
            'vout_tx_mismatched_v': round(tx_ss, 4),
            'vout_cdr_collapsed_v': round(cdr_ss, 4),
            'vout_cdr_min_v': round(cdr_min, 4),
            'vout_cdr_collapse_dv_v': round(cdr_pre - cdr_ss, 4),
            'vg_collapsed_v': round(vg_ss, 4),
            'vg_min_v': round(vg_min, 4),
            't_drop_below_2v_us': round(t_drop_2v, 2) if t_drop_2v is not None else None,
            't_drop_below_1v_us': round(t_drop_1v, 2) if t_drop_1v is not None else None,
        }

    elif scen == 'b2_mismatch_tx0_cdr1':
        pre = [i for i in range(len(t)) if 380e-6 <= t[i] <= 399e-6]
        tx_pre = sum(vtx[i] for i in pre) / len(pre)
        return {
            'vout_tx_before_v': round(tx_pre, 4),
            'vout_tx_after_v': round(tx_ss, 4),
            'vout_cdr_after_v': round(cdr_ss, 4),
            'vg_after_v': round(vg_ss, 4),
        }

    elif scen == 'c1_byp_rel_loaded':
        pre = [i for i in range(len(t)) if 180e-6 <= t[i] <= 199e-6]
        vg_pre = sum(vg[i] for i in pre) / len(pre)
        tx_pre = sum(vtx[i] for i in pre) / len(pre)
        post = [i for i in range(len(t)) if t[i] >= 200e-6]
        tx_min = min(vtx[i] for i in post)
        cdr_min = min(vcdr[i] for i in post)
        t_min_tx = (t[min(post, key=lambda i: vtx[i])] - 200e-6) * 1e6
        t_rec_50 = settling_time_after(t, vtx, 200e-6, tx_ss, 0.050)
        t_rec_10 = settling_time_after(t, vtx, 200e-6, tx_ss, 0.010)
        t_rec_cdr_50 = settling_time_after(t, vcdr, 200e-6, cdr_ss, 0.050)
        # Duration below 2.0 V and below 2.5 V
        t_below_2v = [t[i] for i in post if vtx[i] < 2.0]
        dur_below_2v = (t_below_2v[-1] - t_below_2v[0]) * 1e6 if len(t_below_2v) >= 2 else 0.0
        return {
            'vout_tx_bypass_v': round(tx_pre, 4),
            'vg_during_bypass_v': round(vg_pre, 4),
            'vout_tx_min_v': round(tx_min, 4),
            'vout_cdr_min_v': round(cdr_min, 4),
            'droop_tx_from_ss_v': round(tx_ss - tx_min, 4),
            'droop_cdr_from_ss_v': round(cdr_ss - cdr_min, 4),
            't_min_after_release_us': round(t_min_tx, 2),
            'duration_below_2p0v_us': round(dur_below_2v, 2),
            'vout_tx_recovered_v': round(tx_ss, 4),
            'vout_cdr_recovered_v': round(cdr_ss, 4),
            'vg_recovered_v': round(vg_ss, 4),
            't_recover_50mv_tx_us': t_rec_50,
            't_recover_50mv_cdr_us': t_rec_cdr_50,
            't_recover_10mv_tx_us': t_rec_10,
        }

    elif scen == 'c2_byp_rel_quiesc':
        pre = [i for i in range(len(t)) if 180e-6 <= t[i] <= 199e-6]
        vg_pre = sum(vg[i] for i in pre) / len(pre)
        rel_win = [i for i in range(len(t)) if 200e-6 <= t[i] <= 599e-6]
        set_win = [i for i in range(len(t)) if 570e-6 <= t[i] <= 599e-6]
        load_win = [i for i in range(len(t)) if t[i] >= 600e-6]
        tx_q_ss = sum(vtx[i] for i in set_win) / len(set_win)
        cdr_q_ss = sum(vcdr[i] for i in set_win) / len(set_win)
        tx_rel_min = min(vtx[i] for i in rel_win)
        cdr_rel_min = min(vcdr[i] for i in rel_win)
        tx_load_min = min(vtx[i] for i in load_win)
        cdr_load_min = min(vcdr[i] for i in load_win)
        t_rec_q_50 = settling_time_after([t[i] for i in rel_win], [vtx[i] for i in rel_win], 200e-6, tx_q_ss, 0.050)
        t_rec_load_10 = settling_time_after(t, vtx, 600e-6, tx_ss, 0.010)
        return {
            'vg_during_bypass_v': round(vg_pre, 4),
            'quiescent_release_vout_tx_min_v': round(tx_rel_min, 4),
            'quiescent_release_vout_cdr_min_v': round(cdr_rel_min, 4),
            'quiescent_settled_tx_v': round(tx_q_ss, 4),
            'quiescent_settled_cdr_v': round(cdr_q_ss, 4),
            'quiescent_t_recover_50mv_us': t_rec_q_50,
            'load_step_7mA_vout_tx_min_v': round(tx_load_min, 4),
            'load_step_7mA_vout_cdr_min_v': round(cdr_load_min, 4),
            'load_step_droop_tx_mv': round((tx_ss - tx_load_min) * 1e3, 1),
            'load_step_droop_cdr_mv': round((cdr_ss - cdr_load_min) * 1e3, 1),
            'load_step_t_settle_10mv_us': t_rec_load_10,
            'final_vout_tx_v': round(tx_ss, 4),
            'final_vout_cdr_v': round(cdr_ss, 4),
        }

    else:  # d1, d2, d3
        return {
            'vout_tx_ss_v': round(tx_ss, 4),
            'vout_cdr_ss_v': round(cdr_ss, 4),
            'vg_ss_v': round(vg_ss, 4),
            'vout_cdr_minus_tx_mv': round((cdr_ss - tx_ss) * 1e3, 1),
            'dropout_tx_mv': round((vin - tx_ss) * 1e3, 1),
            'dropout_cdr_mv': round((vin - cdr_ss) * 1e3, 1),
        }


def main():
    # Copy shipped ext.spice files into DECK_DIR so container sees them cleanly at /d/
    ext_meta = {}
    for rk, info in REVS.items():
        dst = DECK_DIR / f'{rk}.ext.spice'
        dst.write_text(info['ext_path'].read_text())
        ext_meta[rk] = {
            'chip': info['chip'],
            'rev': info['rev'],
            'source_path': str(info['ext_path']),
            'sha256': sha256_file(info['ext_path']),
            'r_cdr_int_ohm_doc': info['r_cdr_int'],
            'r_vin_int_ohm_doc': info['r_vin_int'],
        }

    scenarios = [
        'a_startup',
        'b_mismatch_tx1_cdr0',
        'b2_mismatch_tx0_cdr1',
        'c1_byp_rel_loaded',
        'c2_byp_rel_quiesc',
        'd1_asym_rx_only',
        'd2_asym_tx_only',
        'd3_asym_rx_only_with_intR',
    ]

    jobs = []
    for rk in ('r1_rf', 'r2_wired'):
        ext_rel = f'{rk}.ext.spice'
        for cn in ('tt', 'ss'):
            for vin in VIN_LIST:
                vtag = f'{vin:.2f}'.replace('.', 'p')
                for sc in scenarios:
                    name = f'{rk}_{cn}_{vtag}_{sc}'
                    deck, vecs = build_deck(rk, ext_rel, cn, vin, sc)
                    jobs.append((name, deck, vecs, rk, cn, vin, sc))

    print(f'Launching {len(jobs)} TIM-40 ngspice decks (max_workers=2, 1 CPU each -> <=2 CPUs total)...', flush=True)
    sim_status = {}
    t_all = time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = {ex.submit(run_deck, name, deck, vecs): (name, rk, cn, vin, sc) for name, deck, vecs, rk, cn, vin, sc in jobs}
        for fut in concurrent.futures.as_completed(futs):
            name, rk, cn, vin, sc = futs[fut]
            _, ok, dt = fut.result()
            sim_status[name] = {'ok': ok, 'seconds': round(dt, 2), 'rev': rk, 'corner': cn, 'vin': vin, 'scenario': sc}
            print(f'  [{name}] ok={ok} ({dt:.1f}s)', flush=True)

    print(f'All {len(jobs)} TIM-40 decks finished in {time.time() - t_all:.1f}s.', flush=True)

    results = {'netlists': ext_meta, 'results': {}, 'sim_status': sim_status}
    for name, st in sorted(sim_status.items()):
        if not st['ok']:
            print(f'ERROR: failed {name}', flush=True)
            continue
        rk, cn, vin, sc = st['rev'], st['corner'], st['vin'], st['scenario']
        pvtk = f'{cn}_{vin:.2f}V'
        results['results'].setdefault(rk, {}).setdefault(sc, {})[pvtk] = analyze(DECK_DIR / f'{name}.txt', sc, vin)

    # Compute explicit asymmetric sag deltas relative to balanced (a_startup)
    for rk in ('r1_rf', 'r2_wired'):
        r = results['results'].get(rk, {})
        for pvtk in list(r.get('a_startup', {}).keys()):
            bal = r['a_startup'][pvtk]['vout_cdr_ss_v']
            for dsc in ('d1_asym_rx_only', 'd2_asym_tx_only', 'd3_asym_rx_only_with_intR'):
                if dsc in r and pvtk in r[dsc]:
                    r[dsc][pvtk]['vout_cdr_vs_balanced_mv'] = round((r[dsc][pvtk]['vout_cdr_ss_v'] - bal) * 1e3, 1)

    (OUT_DIR / 'tim40_raw.json').write_text(json.dumps(results, indent=2) + '\n')
    print('Wrote', OUT_DIR / 'tim40_raw.json', flush=True)


if __name__ == '__main__':
    main()
