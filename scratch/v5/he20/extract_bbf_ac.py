#!/usr/bin/env python3
"""Extract exact complex frequency response H(f) & group delay of pt_bbfilter_i (TX and RX modes)
from generated/bbfilter_i.ext.spice via ngspice AC analysis."""
import json, math, os, subprocess, sys, time
from pathlib import Path
import numpy as np

REPO = Path('/home/ubuntu/svalbard-v5b-he20')
RFRX_DIR = REPO / 'projects/programmable_transceiver_platform/analog/rf_rx'
sys.path.insert(0, str(RFRX_DIR))
import bbf_bench as B
import bbf_fd as F
import netlists as N

ANALOG_IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
MODELS = '/foss/pdks/gf180mcuD/libs.tech/ngspice'
CORNER_LIBS = {
    'tt': ('typical', 'res_typical', 'diode_typical', 'mimcap_typical'),
    'ss': ('ss', 'res_ss', 'diode_ss', 'mimcap_ss'),
}
OUT = REPO / 'scratch/v5/he20/bbf_ac'


def run_bbf_ac(tag: str, corner: str, temp: float, vdd: float, mode: str, cap_m: int, qt: int, pga_db: int = 0):
    work = OUT / tag
    work.mkdir(parents=True, exist_ok=True)
    nl_src = RFRX_DIR / 'generated/bbfilter_i.ext.spice'
    (work / 'bbfilter_i.ext.spice').write_text(nl_src.read_text())

    extra = ('dir_tx',) if mode == 'tx' else ()
    on = B.on_for(db=pga_db, m=cap_m, qt=qt, extra=extra)
    out_p, out_n = ('out_tx_p', 'out_tx_n') if mode == 'tx' else ('out_rx_p', 'out_rx_n')
    mos, res, dio, mim = CORNER_LIBS[corner]
    hdr = '\n'.join([
        f'* bbf_ac {tag}',
        f'.include {MODELS}/design.ngspice',
        f'.lib {MODELS}/sm141064.ngspice {mos}',
        f'.lib {MODELS}/sm141064.ngspice {res}',
        f'.lib {MODELS}/sm141064.ngspice {dio}',
        f'.lib {MODELS}/sm141064.ngspice {mim}',
        f'.temp {temp}',
        '.options reltol=1e-3 abstol=1e-12 vntol=1e-6 klu',
    ]) + '\n'
    body = B.deck('bbfilter_i.ext.spice', vdd, on, 'bbfilter_i', cm=1.65, src=mode)
    deck = hdr + body + f"""
.control
op
let idd = -i(VDD)
print idd
ac lin 400 100k 80Meg
let vo = v({out_p}) - v({out_n})
wrdata ac.txt real(vo) imag(vo)
.endc
.end
"""
    (work / 'deck.sp').write_text(deck)
    (work / '.spiceinit').write_text('set ngbehavior=hs\nset num_threads=1\n')
    t0 = time.time()
    cmd = [
        'nice', '-n', '10',
        'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '4g',
        '--entrypoint', '/bin/bash', '-e', 'OMP_NUM_THREADS=1',
        '-v', f'{work}:/work', ANALOG_IMAGE, '-c',
        'cd /work && /foss/tools/bin/ngspice -b deck.sp > deck.log 2>&1',
    ]
    subprocess.run(cmd, check=False, timeout=600)
    dt = round(time.time() - t0, 1)
    d = np.loadtxt(work / 'ac.txt')
    f = d[:, 0]
    h = d[:, 1] + 1j * d[:, 3]
    mag_db = 20.0 * np.log10(np.maximum(np.abs(h), 1e-15))
    ph = np.unwrap(np.angle(h))
    # Group delay -dphi/dw in ns
    dw = 2.0 * np.pi * np.gradient(f)
    gd_ns = -np.gradient(ph) / dw * 1e9

    dc_db = float(mag_db[0])
    rel_db = mag_db - dc_db
    # Interpolate key frequencies
    def at_f(arr, f_mhz):
        return round(float(np.interp(f_mhz * 1e6, f, arr)), 3)

    # -3 dB cutoff
    idx3 = np.where(rel_db <= -3.0)[0]
    f3_mhz = round(float(np.interp(-3.0, rel_db[idx3[0]-1:idx3[0]+1][::-1], f[idx3[0]-1:idx3[0]+1][::-1]) / 1e6), 3) if len(idx3) and idx3[0] > 0 else None
    gd_0 = at_f(gd_ns, 1.0)
    gd_9p1 = at_f(gd_ns, 9.1)
    gd_9p5 = at_f(gd_ns, 9.53)
    inband = f <= 9.1e6
    gd_var_ns = round(float(np.max(gd_ns[inband]) - np.min(gd_ns[inband])), 2)

    return dict(
        tag=tag, corner=corner, temp_C=temp, vdd_V=vdd, mode=mode,
        cap_code=cap_m, bw=cap_m >> 3, fc_fine=cap_m & 7, qt=qt, pga_dB=pga_db,
        wall_s=dt,
        dc_gain_dB=round(dc_db, 3),
        f3dB_MHz=f3_mhz,
        peaking_dB=round(float(np.max(rel_db[f <= 15e6])), 3),
        droop_9p1MHz_dB=at_f(rel_db, 9.1),
        droop_9p53MHz_dB=at_f(rel_db, 9.53),
        rej_20MHz_dB=at_f(rel_db, 20.0),
        rej_30MHz_dB=at_f(rel_db, 30.0),
        gd_1MHz_ns=gd_0,
        gd_9p1MHz_ns=gd_9p1,
        gd_9p53MHz_ns=gd_9p5,
        gd_variation_0_to_9p1MHz_ns=gd_var_ns,
        f_hz=f.tolist(),
        h_re=np.real(h).tolist(),
        h_im=np.imag(h).tolist(),
    )


def main():
    from concurrent.futures import ThreadPoolExecutor
    # Extract key TX and RX Wi-Fi 20 MHz trim settings:
    # - TX reset (cap=8, qt=6 -> f3 ~ 13.75 MHz tt, good for 40 MS/s DAC ZOH image rejection w/ low droop)
    # - RX CNV-01 Wi-Fi 20 MHz trim (cap=12, qt=6 -> f3 ~ 10.5 MHz tt) and slightly wider cap=8 (f3 ~ 13.75 MHz)
    # - RX at PGA=12 dB (sensitivity AGC) and PGA=0 dB (high input)
    # - ss 3.50V corner (cap=8 for RX/TX)
    cases = [
        ('tx_tt_m8_q6',      'tt', 27, 3.30, 'tx', 8,  6, 0),
        ('tx_ss350_m8_q6',   'ss', 32, 3.50, 'tx', 8,  6, 0),
        ('rx_tt_m12_q6_p12', 'tt', 27, 3.30, 'rx', 12, 6, 12),
        ('rx_tt_m8_q6_p12',  'tt', 27, 3.30, 'rx', 8,  6, 12),
        ('rx_tt_m12_q6_p0',  'tt', 27, 3.30, 'rx', 12, 6, 0),
        ('rx_ss350_m8_q6_p12', 'ss', 32, 3.50, 'rx', 8, 6, 12),
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(lambda c: run_bbf_ac(*c), cases))
    summary = {r['tag']: r for r in results}
    (OUT / 'bbf_ac_summary.json').write_text(json.dumps(summary, indent=1) + '\n')
    for r in results:
        print(f"{r['tag']:22s} f3={r['f3dB_MHz']}MHz dc={r['dc_gain_dB']}dB pk={r['peaking_dB']}dB "
              f"d9.1={r['droop_9p1MHz_dB']}dB d9.53={r['droop_9p53MHz_dB']}dB rej20={r['rej_20MHz_dB']}dB "
              f"gd_var={r['gd_variation_0_to_9p1MHz_ns']}ns ({r['wall_s']}s)", flush=True)


if __name__ == '__main__':
    main()
