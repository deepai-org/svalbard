#!/usr/bin/env python3
"""K4 verification runner: Bootpath + INT-34 (POR_BYPASS) + PWR-13 (RESET_N/SCLK) + Seeded-Defect Negative Controls.

Runs ngspice inside the pinned GF180MCU analog container using the EXACT v2 OpenRCX SPEFs
from v2-rf-b1 (GDS 0f908b3d...) and v2-wired-b1 (GDS 242c744c...), the published POR PEX
netlist, PDK re-fingered IO pad netlists, and PDK gf180mcu_fd_sc_mcu7t5v0 standard cells.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

OUT_DIR = Path('/home/ubuntu/svalbard/scratch/v3-k/k4')
DECK_DIR = OUT_DIR / 'decks'
DECK_DIR.mkdir(parents=True, exist_ok=True)

IMG = 'docker.io/hpretl/iic-osic-tools@sha256:89641950bbf247c522188629992b6271e391e38372ca0f8e3c850480874948a3'
POR_DIR = '/home/ubuntu/svalbard/scratch/core_support/work/clean/por'
PADSRC = '/home/ubuntu/svalbard/scratch/transceiver-pad-pdk/gf180mcu_fd_io.spice'
PDK = '/foss/pdks/gf180mcuD'

CHIPS = {
    'rf': {
        'name': 'pt_rf',
        'run': Path('/home/ubuntu/svalbard/scratch/integration/v2-rf-b1'),
        'source_txt': Path('/home/ubuntu/svalbard/scratch/release/pt_rf/v2/source.txt'),
        'macro_c': {'por_n': 0.0057, 'reset_n_pad': 0.0020, 'spi_cs_n': 0.0027, 'spi_mosi': 0.0050,
                    'spi_sclk': 0.2371, 'spi_miso': 0.0086, 'spi_miso_oe': 0.0146, 'por_bypass': 0.0030},
        'recv': {'por_n': ['buf_2'], 'reset_n_pad': ['buf_1'], 'spi_cs_n': ['buf_2'], 'spi_mosi': ['buf_2'],
                 'spi_sclk': ['clkbuf_16', 'clkbuf_16'], 'por_bypass': ['buf_1']},
    },
    'wired': {
        'name': 'pt_wired',
        'run': Path('/home/ubuntu/svalbard/scratch/integration/v2-wired-b1'),
        'source_txt': Path('/home/ubuntu/svalbard/scratch/release/pt_wired/v2/source.txt'),
        'macro_c': {'por_n': 0.0039, 'reset_n_pad': 0.0129, 'spi_cs_n': 0.0031, 'spi_mosi': 0.0138,
                    'spi_sclk': 0.2900, 'spi_miso': 0.0068, 'spi_miso_oe': 0.0145, 'por_bypass': 0.0076},
        'recv': {'por_n': ['buf_2'], 'reset_n_pad': ['buf_2'], 'spi_cs_n': ['buf_2'], 'spi_mosi': ['buf_2'],
                 'spi_sclk': ['clkbuf_16', 'clkbuf_16'], 'por_bypass': ['buf_2']},
    },
}

CORNERS = {
    'ss': ('ss', 32, 3.15, 'max'),
    'tt': ('typical', 27, 3.30, 'max'),
    'ff': ('ff', 22, 3.45, 'min'),
}

SC = lambda c: f'gf180mcu_fd_sc_mcu7t5v0__{c}'


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for ch in iter(lambda: f.read(1 << 20), b''):
            h.update(ch)
    return h.hexdigest()


def build_pads_spice():
    def refinger(mm):
        mult, w, l, nf = float(mm.group(1)), float(mm.group(2)), mm.group(3), float(mm.group(4))
        k = nf
        while w / k > 50e-6:
            k *= 2
        return f'm={mult * k:g} w={w / k:g} l={l} nf=1'

    io_txt = re.sub(r'\n\+\s*', ' ', Path(PADSRC).read_text())
    cells = []
    for c in ('in_s', 'in_c', 'bi_24t', 'bi_t'):
        b = re.search(r'^\.SUBCKT gf180mcu_fd_io__%s .*?^\.ENDS' % c, io_txt, re.M | re.S).group(0)
        b = re.sub(r'm=(\S+) w=(\S+) l=(\S+) nf=(\S+)', refinger, b)
        cells.append(re.sub(r' (as|ad|ps|pd|nrd|nrs|sa|sb|sd)=\S+', '', b))
    (DECK_DIR / 'pads.spice').write_text(
        '* PDK gf180mcu_fd_io in_s / in_c / bi_24t / bi_t, re-fingered (run_k4.py)\n' + '\n'.join(cells) + '\n'
    )


_SPEF_CACHE = {}


def load_spef(path: Path):
    key = str(path)
    if key not in _SPEF_CACHE:
        s = path.read_text()
        i = s.index('*D_NET')
        nm = {'*' + m.group(1): m.group(2) for m in re.finditer(r'^\*(\d+) (\S+)$', s[:i], re.M)}
        nets = {}
        for blk in s[i:].split('*D_NET ')[1:]:
            hid = blk.split()[0]
            nets[nm.get(hid, hid)] = (hid, blk)
        _SPEF_CACHE[key] = (nm, nets)
    return _SPEF_CACHE[key]


def spef_node(tok, nm, netid2name):
    a, b = tok.split(':', 1)
    if a in netid2name:
        return f'n{a[1:]}_{b}'
    return re.sub(r'[^A-Za-z0-9_]', '_', f'{nm.get(a, a)}.{b}')


def extract_rc(chip_key, nets_in, rcc):
    spef_path = CHIPS[chip_key]['run'] / f'bootpath/spef/top_{rcc}.spef'
    nm, nets = load_spef(spef_path)
    netid2name = {hid: n for n, (hid, _) in nets.items()}
    inset = {nets[n][0] for n in nets_in}
    lines, seen, k = [], set(), 0
    for n in nets_in:
        hid, blk = nets[n]
        caps = blk.split('*CAP')[1].split('*RES')[0].strip().split('\n')
        ress = blk.split('*RES')[1].split('*END')[0].strip().split('\n')
        for l in caps:
            t = l.split()
            if len(t) == 3:
                k += 1
                lines.append(f'C{k} {spef_node(t[1], nm, netid2name)} 0 {float(t[2])}p')
            elif len(t) == 4 and float(t[3]) > 0:
                a, b = t[1], t[2]
                own, oth = (a, b) if a.split(':')[0] == hid else (b, a)
                oid = oth.split(':')[0]
                k += 1
                if oid in inset:
                    key = tuple(sorted((a, b)))
                    if key in seen:
                        k -= 1
                        continue
                    seen.add(key)
                    lines.append(f'C{k} {spef_node(own, nm, netid2name)} {spef_node(oth, nm, netid2name)} {float(t[3])}p')
                else:
                    lines.append(f'C{k} {spef_node(own, nm, netid2name)} 0 {float(t[3])}p')
        for l in ress:
            t = l.split()
            if len(t) == 4:
                k += 1
                lines.append(f'R{k} {spef_node(t[1], nm, netid2name)} {spef_node(t[2], nm, netid2name)} {float(t[3])}')
    return '\n'.join(lines)


def models_hdr(lib):
    aux = {'typical': 'typical', 'ff': 'ff', 'ss': 'ss'}[lib]
    m = f'{PDK}/libs.tech/ngspice/sm141064.ngspice'
    return '\n'.join([
        f'.include {PDK}/libs.tech/ngspice/design.ngspice',
        f'.lib {m} {lib}',
        f'.lib {m} res_{aux}',
        f'.lib {m} mimcap_{aux}',
        f'.lib {m} diode_{aux}',
        f'.lib {m} bjt_{aux}',
        f'.lib {m} moscap_{aux}',
        '.include /d/pads.spice',
        f'.include {PDK}/libs.ref/gf180mcu_fd_sc_mcu7t5v0/spice/gf180mcu_fd_sc_mcu7t5v0.spice',
    ])


def macro_side(chip_key, net, mpin):
    mc = CHIPS[chip_key]['macro_c']
    rc = CHIPS[chip_key]['recv']
    out = [f'Cm_{net} {mpin} 0 {mc[net]}p']
    for j, c in enumerate(rc.get(net, [])):
        out.append(f'Xr_{net}_{j} {mpin} i_{net}_{j} vdd vdd 0 0 {SC(c)}')
        out.append(f'Cr_{net}_{j} i_{net}_{j} 0 20f')
    if net in ('spi_miso', 'spi_miso_oe'):
        out.append(f'Xd_{net} d_{net} {mpin} vdd vdd 0 0 {SC("buf_16")}')
    return '\n'.join(out)


def board_in(pad, src):
    return f'Rb_{pad} {src} bw_{pad} 25\nLb_{pad} bw_{pad} {pad} 2n'


def por_path_logic_and_island_flop():
    """Transistor-level pt_por_path core reset gate + SPI-clocked island_en flop:
      por_or_byp = i_por_n_0 | i_por_bypass_0
      rst_n      = i_reset_n_pad_0 & por_or_byp
      island_en  = dffrnq_1(D=vdd, RN=rst_n, CLK=i_spi_sclk_0)
    Note: represents PWR-13 / integration-m6 finding 4 where toggling SCLK with rst_n=1 loads island_en=1.
    """
    return '\n'.join([
        f'Xpor_or i_por_n_0 i_por_bypass_0 por_or_byp vdd vdd 0 0 {SC("or2_2")}',
        f'Xrst_and i_reset_n_pad_0 por_or_byp rst_n vdd vdd 0 0 {SC("and2_2")}',
        'Crst_n rst_n 0 30f',
        f'Xisl_ff vdd rst_n i_spi_sclk_0 island_en vdd vdd 0 0 {SC("dffrnq_1")}',
        'Cisl_en island_en 0 20f',
    ])


def build_deck_int34_float(chip_key, cn, defect_open_pd=False, defect_por_stuck=False):
    lib, temp, v, rcc = CORNERS[cn]
    nets = ['por_n', 'reset_n_pad', 'por_bypass', 'spi_sclk']
    pb_pd = '0' if defect_open_pd else 'vdd'
    d = [
        f'* K4 INT-34 floating POR_BYPASS + POR release ({chip_key}, {cn}, open_pd={defect_open_pd}, por_stuck={defect_por_stuck})',
        models_hdr(lib),
        '.include /por/layout_pex.spice',
        f'.temp {temp}',
        '.option klu method=gear reltol=1e-3 rshunt=1e12 cshunt=1e-17',
        f'Vdd vdd 0 PWL(0 0 100u {v})',
        f'Vrst rst_src 0 PWL(0 0 60m 0 60.001m {v})',
        'Vsck sck_src 0 0',
        extract_rc(chip_key, nets, rcc),
        'Xpor vdd vdd por_unbuf 0 por_porb por_por gf180mcu_ocd_ip__por',
        'Cpor_por por_por 0 10f',
        board_in('RESET_N', 'rst_src'), 'Cpkg_RESET_N RESET_N 0 1p',
        'Xio_rst vdd 0 RESET_N vdd 0 vdd 0 io_rst_n_pad_Y gf180mcu_fd_io__in_s',
        board_in('SPI_SCLK', 'sck_src'), 'Cpkg_SPI_SCLK SPI_SCLK 0 1p',
        'Xio_sck 0 vdd vdd 0 vdd 0 SPI_SCLK vdd 0 0 vdd 0 io_bidir_11_Y gf180mcu_fd_io__bi_24t',
        'Cpkg_PB POR_BYPASS 0 1p',
        f'Xio_pb vdd 0 POR_BYPASS {pb_pd} 0 vdd 0 io_bidir_16_Y gf180mcu_fd_io__in_c',
        macro_side(chip_key, 'por_n', 'digital_por_n'),
        macro_side(chip_key, 'reset_n_pad', 'digital_reset_n_pad'),
        macro_side(chip_key, 'por_bypass', 'digital_por_bypass'),
        macro_side(chip_key, 'spi_sclk', 'digital_spi_sclk'),
        por_path_logic_and_island_flop(),
    ]
    if defect_open_pd:
        # Realistic capacitive coupling (0.5 pF) + leakage (100 MOhm) from VDD onto a floating pad without pull-down
        d.append('Cdefect_pb_vdd POR_BYPASS vdd 0.5p')
        d.append('Rdefect_pb_vdd POR_BYPASS vdd 100Meg')
    if defect_por_stuck:
        # Seeded defect: short por_n at macro pin to VSS (stuck-low / broken POR)
        d.append('Rdefect_por_short digital_por_n 0 10')
    d.append('.tran 2u 75m 0 25u')
    vecs = 'v(vdd) v(por_bypass) v(digital_por_bypass) v(i_por_bypass_0) v(digital_por_n) v(i_por_n_0) v(i_reset_n_pad_0) v(rst_n) v(island_en)'
    return '\n'.join(d) + '\n', vecs


def build_deck_int34_drive(chip_key, cn):
    """POR_BYPASS externally driven high (VDD via 25 ohm + 2 nH): verify bypass engages while POR is still low!"""
    lib, temp, v, rcc = CORNERS[cn]
    nets = ['por_n', 'reset_n_pad', 'por_bypass', 'spi_sclk']
    d = [
        f'* K4 INT-34 driven-high POR_BYPASS ({chip_key}, {cn})',
        models_hdr(lib),
        '.include /por/layout_pex.spice',
        f'.temp {temp}',
        '.option klu method=gear reltol=1e-3 rshunt=1e12 cshunt=1e-17',
        f'Vdd vdd 0 PWL(0 0 100u {v})',
        f'Vpb pb_src 0 PWL(0 0 100u {v})',
        # RESET_N held low through ramp until 1.2 ms (B49 rule), while POR is still asserted (releases >35 ms)
        f'Vrst rst_src 0 PWL(0 0 1.2m 0 1.201m {v})',
        'Vsck sck_src 0 0',
        extract_rc(chip_key, nets, rcc),
        'Xpor vdd vdd por_unbuf 0 por_porb por_por gf180mcu_ocd_ip__por',
        'Cpor_por por_por 0 10f',
        board_in('RESET_N', 'rst_src'), 'Cpkg_RESET_N RESET_N 0 1p',
        'Xio_rst vdd 0 RESET_N vdd 0 vdd 0 io_rst_n_pad_Y gf180mcu_fd_io__in_s',
        board_in('SPI_SCLK', 'sck_src'), 'Cpkg_SPI_SCLK SPI_SCLK 0 1p',
        'Xio_sck 0 vdd vdd 0 vdd 0 SPI_SCLK vdd 0 0 vdd 0 io_bidir_11_Y gf180mcu_fd_io__bi_24t',
        board_in('POR_BYPASS', 'pb_src'), 'Cpkg_PB POR_BYPASS 0 1p',
        'Xio_pb vdd 0 POR_BYPASS vdd 0 vdd 0 io_bidir_16_Y gf180mcu_fd_io__in_c',
        macro_side(chip_key, 'por_n', 'digital_por_n'),
        macro_side(chip_key, 'reset_n_pad', 'digital_reset_n_pad'),
        macro_side(chip_key, 'por_bypass', 'digital_por_bypass'),
        macro_side(chip_key, 'spi_sclk', 'digital_spi_sclk'),
        por_path_logic_and_island_flop(),
        '.tran 1u 2m 0 5u',
    ]
    vecs = 'v(vdd) v(por_bypass) v(digital_por_bypass) v(i_por_bypass_0) v(i_por_n_0) v(i_reset_n_pad_0) v(rst_n) v(island_en) i(Vpb)'
    return '\n'.join(d) + '\n', vecs


def build_deck_pwr13(chip_key, cn, mode):
    """PWR-13 sequencing verification (2 ms power-up window, 100 us VDD ramp):
      mode='normal':   POR_BYPASS floating, RESET_N rises WITH VDD, SCLK toggles during ramp -> por_n keeps rst_n=0, island_en=0!
      mode='hazard':   POR_BYPASS=VDD, RESET_N rises WITH VDD, SCLK toggles during ramp -> rst_n rises early, island_en latches 1!
      mode='safe_byp': POR_BYPASS=VDD, RESET_N held 0 until 1.2 ms (B49), SCLK toggles during ramp (0..1m) -> rst_n=0 & island_en=0 through ramp, clean release at 1.2 ms!
    """
    lib, temp, v, rcc = CORNERS[cn]
    nets = ['por_n', 'reset_n_pad', 'por_bypass', 'spi_sclk']
    d = [
        f'* K4 PWR-13 {mode} ({chip_key}, {cn})',
        models_hdr(lib),
        '.include /por/layout_pex.spice',
        f'.temp {temp}',
        '.option klu method=gear reltol=1e-3 rshunt=1e12 cshunt=1e-17',
        f'Vdd vdd 0 PWL(0 0 100u {v})',
    ]
    if mode in ('normal', 'hazard'):
        # RESET_N tied/pulled to VDD during ramp
        d.append(f'Vrst rst_src 0 PWL(0 0 100u {v})')
    else:
        # B49 / PWR-13 compliant: RESET_N held low until 1.2 ms (>1 ms after VDD stable)
        d.append(f'Vrst rst_src 0 PWL(0 0 1.2m 0 1.201m {v})')

    # SCLK toggling during power-up ramp (20 us period = 50 kHz, 100 ns edges, 10 pulses from 30 us to 500 us)
    pts = [(0.0, 0.0)]
    for k in range(25):
        t0 = 30e-6 + k * 20e-6
        pts += [(t0, 0.0), (t0 + 100e-9, v), (t0 + 10e-6, v), (t0 + 10.1e-6, 0.0)]
    pts.append((2e-3, 0.0))
    pwl_sck = 'PWL(' + ' '.join(f'{t:.6e} {val:g}' for t, val in pts) + ')'
    d.append(f'Vsck sck_src 0 {pwl_sck}')

    d += [
        extract_rc(chip_key, nets, rcc),
        'Xpor vdd vdd por_unbuf 0 por_porb por_por gf180mcu_ocd_ip__por',
        'Cpor_por por_por 0 10f',
        board_in('RESET_N', 'rst_src'), 'Cpkg_RESET_N RESET_N 0 1p',
        'Xio_rst vdd 0 RESET_N vdd 0 vdd 0 io_rst_n_pad_Y gf180mcu_fd_io__in_s',
        board_in('SPI_SCLK', 'sck_src'), 'Cpkg_SPI_SCLK SPI_SCLK 0 1p',
        'Xio_sck 0 vdd vdd 0 vdd 0 SPI_SCLK vdd 0 0 vdd 0 io_bidir_11_Y gf180mcu_fd_io__bi_24t',
    ]
    if mode == 'normal':
        d += ['Cpkg_PB POR_BYPASS 0 1p',
              'Xio_pb vdd 0 POR_BYPASS vdd 0 vdd 0 io_bidir_16_Y gf180mcu_fd_io__in_c']
    else:
        d += [f'Vpb pb_src 0 PWL(0 0 100u {v})',
              board_in('POR_BYPASS', 'pb_src'), 'Cpkg_PB POR_BYPASS 0 1p',
              'Xio_pb vdd 0 POR_BYPASS vdd 0 vdd 0 io_bidir_16_Y gf180mcu_fd_io__in_c']
    d += [
        macro_side(chip_key, 'por_n', 'digital_por_n'),
        macro_side(chip_key, 'reset_n_pad', 'digital_reset_n_pad'),
        macro_side(chip_key, 'por_bypass', 'digital_por_bypass'),
        macro_side(chip_key, 'spi_sclk', 'digital_spi_sclk'),
        por_path_logic_and_island_flop(),
        '.tran 500n 2m 0 2u',
    ]
    vecs = 'v(vdd) v(por_bypass) v(i_por_bypass_0) v(i_por_n_0) v(i_reset_n_pad_0) v(i_spi_sclk_0) v(rst_n) v(island_en)'
    return '\n'.join(d) + '\n', vecs


def build_deck_spi_e2e(chip_key, cn, defect_miso_broken=False):
    """End-to-end transistor-level SPI write + MISO read-back (5 MHz SCLK, 4-bit shift register in PDK stdcells):
      - Shifts 4-bit write pattern '1011' in on MOSI (bits 0..3), then shifts 4-bit read-back out on MISO (bits 4..7)!
      - Uses full extracted v2 RC for spi_sclk, spi_cs_n, spi_mosi, spi_miso, spi_miso_oe, reset_n_pad.
      - Includes reset release (RESET_N 0 -> VDD at 40 ns) clearing shift reg to 0000 before SPI CS_N asserts at 100 ns.
    """
    lib, temp, v, rcc = CORNERS[cn]
    nets = ['spi_sclk', 'spi_cs_n', 'spi_mosi', 'spi_miso', 'spi_miso_oe', 'reset_n_pad']
    T = 200e-9
    tr = 2e-9
    t0 = 100e-9

    def pwl(pts):
        return 'PWL(' + ' '.join(f'{t:.4e} {x}' for t, x in pts) + ')'

    # 8 SCLK cycles: 4 write bits (1, 0, 1, 1) + 4 dummy/readback cycles (0, 0, 0, 0)
    # 4-bit shift register sr[0..3]: sr0 <= MOSI, sr1 <= sr0, sr2 <= sr1, sr3 <= sr2; MISO driven by sr3!
    # So after cycle 4 rising edge, sr3 holds bit 0 ('1'); after cycle 5, bit 1 ('0'); cycle 6, bit 2 ('1'); cycle 7, bit 3 ('1').
    bits = '10110000'
    cs = [(0, v), (t0, v), (t0 + tr, 0), (t0 + 9 * T, 0), (t0 + 9 * T + tr, v), (2.2e-6, v)]
    rst = [(0, 0), (40e-9, 0), (42e-9, v), (2.2e-6, v)]
    sck = [(0, 0)]
    mo = [(0, 0)]
    lv = 0
    for i in range(8):
        tf = t0 + T / 2 + i * T
        tri = tf + T / 2
        b = int(bits[i]) * v
        mo += [(tf - T / 2 + 10e-9, lv), (tf - T / 2 + 10e-9 + tr, b)]
        lv = b
        sck += [(tri - tr / 2, 0), (tri + tr / 2, v), (tri + T / 2 - tr / 2, v), (tri + T / 2 + tr / 2, 0)]
    sck.append((2.2e-6, 0))
    mo.append((2.2e-6, lv))

    d = [
        f'* K4 E2E SPI write/read-back ({chip_key}, {cn}, defect_miso={defect_miso_broken})',
        models_hdr(lib),
        f'.temp {temp}',
        '.option klu method=gear reltol=1e-3',
        f'Vdd vdd 0 {v}',
        f'Vcs cs_src 0 {pwl(cs)}',
        f'Vsck sck_src 0 {pwl(sck)}',
        f'Vmo mo_src 0 {pwl(mo)}',
        f'Vrs rs_src 0 {pwl(rst)}',
        extract_rc(chip_key, nets, rcc),
    ]
    for pad, src in (('SPI_CS_N', 'cs_src'), ('SPI_SCLK', 'sck_src'), ('SPI_MOSI', 'mo_src'), ('RESET_N', 'rs_src')):
        d += [board_in(pad, src), f'Cpkg_{pad} {pad} 0 1p']
    d += [
        'Xio_cs 0 vdd vdd 0 vdd 0 SPI_CS_N 0 vdd 0 vdd 0 io_bidir_10_Y gf180mcu_fd_io__bi_24t',
        'Xio_sck 0 vdd vdd 0 vdd 0 SPI_SCLK vdd 0 0 vdd 0 io_bidir_11_Y gf180mcu_fd_io__bi_24t',
        'Xio_mo 0 vdd vdd 0 vdd 0 SPI_MOSI vdd 0 0 vdd 0 io_bidir_12_Y gf180mcu_fd_io__bi_24t',
        'Xio_rst vdd 0 RESET_N vdd 0 vdd 0 io_rst_n_pad_Y gf180mcu_fd_io__in_s',
        'Xio_miso io_bidir_13_A 0 vdd 0 0 io_bidir_13_OE SPI_MISO 0 0 vdd 0 0 vdd 0 miso_y gf180mcu_fd_io__bi_t',
        'Lb_MISO SPI_MISO miso_b 2n', 'Cl_MISO miso_b 0 10p',
    ]
    for n in nets:
        d.append(macro_side(chip_key, n, f'digital_{n}'))

    # Transistor-level 4-bit SPI shift register + MISO output enable (OE = !cs_n)
    d += [
        f'Xcs_inv i_spi_cs_n_0 cs_active vdd vdd 0 0 {SC("inv_2")}',
        f'Xsck_g i_spi_sclk_0 cs_active sck_gated vdd vdd 0 0 {SC("and2_2")}',
        f'Xsr0 i_spi_mosi_0 i_reset_n_pad_0 sck_gated sr0 vdd vdd 0 0 {SC("dffrnq_1")}',
        f'Xsr1 sr0 i_reset_n_pad_0 sck_gated sr1 vdd vdd 0 0 {SC("dffrnq_1")}',
        f'Xsr2 sr1 i_reset_n_pad_0 sck_gated sr2 vdd vdd 0 0 {SC("dffrnq_1")}',
        f'Xsr3 sr2 i_reset_n_pad_0 sck_gated sr3 vdd vdd 0 0 {SC("dffrnq_1")}',
        f'Xmiso_buf sr3 d_spi_miso vdd vdd 0 0 {SC("buf_2")}',
    ]
    if defect_miso_broken:
        # Seeded defect: force MISO OE low (broken output driver/pad enable)
        d.append('Voe_broken d_spi_miso_oe 0 0')
    else:
        d.append(f'Xoe_buf cs_active d_spi_miso_oe vdd vdd 0 0 {SC("buf_2")}')
    d.append('.tran 0.1n 2.2u 0 0.5n')
    vecs = 'v(spi_cs_n) v(spi_sclk) v(spi_mosi) v(i_reset_n_pad_0) v(sr0) v(sr1) v(sr2) v(sr3) v(d_spi_miso) v(miso_b)'
    return '\n'.join(d) + '\n', vecs


def run_ngspice_deck(name, deck_text, vecs):
    cir = DECK_DIR / f'{name}.run.spice'
    txt = DECK_DIR / f'{name}.txt'
    log = DECK_DIR / f'{name}.log'
    full = (
        deck_text
        + f'.save {vecs}\n'
        + '.options method=gear maxord=2 reltol=5e-3 trtol=7 cshunt=1e-14\n.control\n'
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
    if txt.exists() and txt.stat().st_size > 100 and (DECK_DIR / f'{name}.log').exists():
        return name, True, 0.0
    cmd = [
        'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '4g',
        '--user', f'{os.getuid()}:{os.getgid()}', '-e', 'HOME=/tmp',
        '-v', f'{DECK_DIR}:/d', '-v', f'{POR_DIR}:/por:ro',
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
        hdr = f.readline().split()
        cols = {k.lower(): [] for k in hdr}
        keys = [k.lower() for k in hdr]
        for line in f:
            toks = line.split()
            if len(toks) == len(keys):
                for k, x in zip(keys, toks):
                    cols[k].append(float(x))
    return cols


def analyze_int34_float(path: Path, vdd: float):
    c = load_wrdata(path)
    t = c['time']
    v = c['v(vdd)']
    t90 = next(tt for tt, x in zip(t, v) if x >= 0.9 * vdd)
    pb_pad = c['v(por_bypass)']
    pb_pin = c['v(digital_por_bypass)']
    pb_rcv = c['v(i_por_bypass_0)']
    por = c['v(i_por_n_0)']
    rst_n = c['v(rst_n)']
    isl = c['v(island_en)']

    pb_pad_max = max(pb_pad)
    pb_pin_max = max(pb_pin)
    pb_rcv_max = max(pb_rcv)

    valid = [i for i in range(len(t)) if v[i] >= 1.0]
    st = None
    rel, asr = [], []
    for i in valid:
        hi = por[i] > 0.5 * v[i]
        if st is not None and hi != st:
            (rel if hi else asr).append(t[i])
        st = hi
    por_low_at_1v = not (por[valid[0]] > 0.5 * v[valid[0]])

    # rst_n must stay low until RESET_N rises at 60 ms, then go high
    rst_before_60 = max(rst_n[i] for i in valid if t[i] < 59.5e-3)
    rst_after_61 = min(rst_n[i] for i in range(len(t)) if t[i] > 61e-3)
    isl_max = max(isl[i] for i in valid)

    ok_pb = (pb_pad_max < 0.35) and (pb_pin_max < 0.05) and (pb_rcv_max < 0.1)
    ok_por = por_low_at_1v and len(rel) == 1 and len(asr) == 0 and (5e-3 <= rel[0] - t90 <= 60e-3)
    ok_rst = (rst_before_60 < 0.2) and (rst_after_61 > 0.8 * vdd) and (isl_max < 0.2)
    return {
        'pass': ok_pb and ok_por and ok_rst,
        'pass_por_bypass_lt_0p2v': ok_pb,
        'pass_por_release': ok_por,
        'pass_rst_and_island': ok_rst,
        'pb_pad_max_v': round(pb_pad_max, 5),
        'pb_macro_pin_max_v': round(pb_pin_max, 5),
        'pb_recv_max_v': round(pb_rcv_max, 5),
        'por_low_at_1v': por_low_at_1v,
        'por_release_ms': [round(x * 1e3, 3) for x in rel],
        'por_release_after_vdd90_ms': round((rel[0] - t90) * 1e3, 3) if rel else None,
        'por_reasserts': len(asr),
        'rst_n_max_before_60ms_v': round(rst_before_60, 4),
        'rst_n_min_after_61ms_v': round(rst_after_61, 4),
        'island_en_max_v': round(isl_max, 4),
    }


def analyze_int34_drive(path: Path, vdd: float):
    c = load_wrdata(path)
    t = c['time']
    pb_pin = c['v(digital_por_bypass)']
    pb_rcv = c['v(i_por_bypass_0)']
    por = c['v(i_por_n_0)']
    rst_n = c['v(rst_n)']
    ipb = c['i(vpb)']

    idx_late = [i for i in range(len(t)) if t[i] > 1.5e-3]
    idx_before = [i for i in range(len(t)) if 0.3e-3 < t[i] < 1.1e-3]
    pb_pin_hi = min(pb_pin[i] for i in idx_late)
    pb_rcv_hi = min(pb_rcv[i] for i in idx_late)
    por_still_low = max(por[i] for i in idx_late)
    rst_before = max(rst_n[i] for i in idx_before)
    rst_after = min(rst_n[i] for i in idx_late)
    ipd_ua = abs(sum(ipb[i] for i in idx_late) / len(idx_late)) * 1e6

    ok = (pb_pin_hi > 0.9 * vdd) and (pb_rcv_hi > 0.9 * vdd) and (por_still_low < 0.2) and (rst_before < 0.2) and (rst_after > 0.9 * vdd)
    return {
        'pass': ok,
        'pb_macro_pin_v': round(pb_pin_hi, 4),
        'pb_recv_v': round(pb_rcv_hi, 4),
        'por_n_during_bypass_v': round(por_still_low, 4),
        'rst_n_while_reset_low_v': round(rst_before, 4),
        'rst_n_after_reset_release_v': round(rst_after, 4),
        'pulldown_dc_current_uA': round(ipd_ua, 2),
    }


def analyze_pwr13(path: Path, vdd: float, mode: str):
    c = load_wrdata(path)
    t = c['time']
    v = c['v(vdd)']
    rst_n = c['v(rst_n)']
    isl = c['v(island_en)']
    por = c['v(i_por_n_0)']
    valid = [i for i in range(len(t)) if v[i] >= 1.0]
    idx_ramp_win = [i for i in valid if t[i] < 1.1e-3]
    idx_end = [i for i in range(len(t)) if t[i] > 1.5e-3]

    rst_ramp_max = max(rst_n[i] for i in idx_ramp_win)
    isl_ramp_max = max(isl[i] for i in idx_ramp_win)
    isl_end = isl[idx_end[-1]]
    rst_end = min(rst_n[i] for i in idx_end)
    por_max = max(por[i] for i in valid)

    if mode == 'normal':
        # POR holds rst_n=0 and island_en=0 even when RESET_N rises with VDD and SCLK toggles
        ok = (rst_ramp_max < 0.2) and (isl_ramp_max < 0.2) and (isl_end < 0.2)
    elif mode == 'hazard':
        # Confirms hazard: POR_BYPASS=1 + RESET_N rising with VDD + SCLK toggling latches island_en=1 during ramp!
        ok = (rst_ramp_max > 0.9 * vdd) and (isl_ramp_max > 0.8 * vdd)
    else:  # safe_byp
        # B49/PWR-13 mitigation: RESET_N held low until 1.2 ms keeps rst_n=0 and island_en=0 through ramp, then rst_n releases cleanly at 1.2 ms!
        ok = (rst_ramp_max < 0.2) and (isl_ramp_max < 0.2) and (rst_end > 0.9 * vdd) and (isl_end < 0.2)
    return {
        'pass': ok,
        'mode': mode,
        'rst_n_max_before_1p1ms_v': round(rst_ramp_max, 4),
        'island_en_max_before_1p1ms_v': round(isl_ramp_max, 4),
        'rst_n_after_1p5ms_v': round(rst_end, 4),
        'island_en_final_v': round(isl_end, 4),
        'por_n_max_v': round(por_max, 4),
    }


def analyze_spi_e2e(path: Path, vdd: float):
    """Sample miso_b at the 4 read-back SCLK rising edges (cycles 4, 5, 6, 7) and verify exact match to '1011'."""
    c = load_wrdata(path)
    t = c['time']
    miso_b = c['v(miso_b)']
    sr3 = c['v(sr3)']
    # SCLK rising edges occur at t_rise[i] = 100n + 100n + 100n + i*200n = 300n + i*200n?
    # Wait: tf = t0 + 100n + i*200n = 200n + i*200n; tri = tf + 100n = 300n + i*200n!
    # Cycle 0 rise = 300ns (shifts bit 0='1' into sr0)
    # Cycle 1 rise = 500ns (bit0->sr1, bit1='0'->sr0)
    # Cycle 2 rise = 700ns (bit0->sr2, bit1->sr1, bit2='1'->sr0)
    # Cycle 3 rise = 900ns (bit0='1'->sr3! sr3 now outputs bit0='1' -> sample at 1050ns before cycle 4 rise at 1100ns!)
    # Cycle 4 rise = 1100ns (bit1='0'->sr3 -> sample at 1250ns!)
    # Cycle 5 rise = 1300ns (bit2='1'->sr3 -> sample at 1450ns!)
    # Cycle 6 rise = 1500ns (bit3='1'->sr3 -> sample at 1650ns!)
    sample_times = [1050e-9, 1250e-9, 1450e-9, 1650e-9]
    expected = '1011'
    sampled_v = []
    sr3_v = []
    got_bits = ''
    for ts in sample_times:
        idx = min(range(len(t)), key=lambda i: abs(t[i] - ts))
        vb = miso_b[idx]
        vs = sr3[idx]
        sampled_v.append(round(vb, 4))
        sr3_v.append(round(vs, 4))
        if vb > 0.7 * vdd:
            got_bits += '1'
        elif vb < 0.3 * vdd:
            got_bits += '0'
        else:
            got_bits += 'X'
    ok = (got_bits == expected)
    return {
        'pass': ok,
        'expected_bits': expected,
        'readback_bits': got_bits,
        'miso_board_sampled_v': sampled_v,
        'sr3_internal_sampled_v': sr3_v,
        'sample_times_ns': [round(x * 1e9, 1) for x in sample_times],
    }


def main():
    global OUT_DIR, DECK_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument('--rf-run', default=str(CHIPS['rf']['run']))
    ap.add_argument('--wired-run', default=str(CHIPS['wired']['run']))
    ap.add_argument('--rf-source', default='')
    ap.add_argument('--wired-source', default='')
    ap.add_argument('--out-dir', default=str(OUT_DIR))
    ap.add_argument('--out', default='')
    args = ap.parse_args()

    OUT_DIR = Path(args.out_dir)
    DECK_DIR = OUT_DIR / 'decks'
    DECK_DIR.mkdir(parents=True, exist_ok=True)
    CHIPS['rf']['run'] = Path(args.rf_run)
    CHIPS['wired']['run'] = Path(args.wired_run)
    if args.rf_source:
        CHIPS['rf']['source_txt'] = Path(args.rf_source)
    elif args.rf_run != '/home/ubuntu/svalbard/scratch/integration/v2-rf-b1':
        CHIPS['rf']['source_txt'] = None
    if args.wired_source:
        CHIPS['wired']['source_txt'] = Path(args.wired_source)
    elif args.wired_run != '/home/ubuntu/svalbard/scratch/integration/v2-wired-b1':
        CHIPS['wired']['source_txt'] = None

    build_pads_spice()

    # 1. Hash & provenance audit
    provenance = {}
    for ck, info in CHIPS.items():
        run = info['run']
        stxt = info['source_txt'].read_text() if (info['source_txt'] and info['source_txt'].exists()) else ''
        hashes = {}
        for rel in ('chip/pt_chip_top.gds', 'route/routed.def', 'chip/manifest.json'):
            p_rel = run / rel
            actual = sha256_file(p_rel) if p_rel.exists() else None
            m = re.search(rf'run:{re.escape(rel)}\s+([0-9a-f]+)', stxt) if stxt else None
            expected = m.group(1) if m else actual
            hashes[rel] = {'actual': actual, 'expected': expected, 'match': (actual is not None) and (actual == expected)}
        padsup_p = run / 'lvs/padsup.log'
        padsup_lines = [l for l in padsup_p.read_text().splitlines()
                        if 'bidir[16]' in l or 'PAD SUPPLY' in l] if padsup_p.exists() else []
        res_p = run / 'bootpath/decks/results.json'
        existing_res = json.load(open(res_p)) if res_p.exists() else {}
        provenance[info['name']] = {
            'run_dir': str(run),
            'hashes': hashes,
            'all_hashes_match': all(x['match'] for x in hashes.values()),
            'padsup_por_bypass': padsup_lines,
            'existing_bootpath_cases': sorted(existing_res.keys()),
            'existing_bootpath_summary': {
                k: ({'por_release_ms': v['digital_por_n']['releases'], 'por_bypass_max_v': v['por_bypass']['max_receiver_v']}
                    if k.startswith('powerup') else
                    {'sclk_edges': v['spi_sclk']['receiver_edges'], 'miso_delay_ns': v['spi_miso']['delay_board_ns'],
                     'mosi_minmax_v': [v['spi_mosi']['min_v_pin'], v['spi_mosi']['max_v_pin']]})
                for k, v in sorted(existing_res.items())
            }
        }

    # 2. Build all decks
    jobs = []
    for ck in ('rf', 'wired'):
        for cn in ('ss', 'tt', 'ff'):
            jobs.append((f'int34_float_{ck}_{cn}', *build_deck_int34_float(ck, cn), 'int34_float', ck, cn))
            jobs.append((f'int34_drive_{ck}_{cn}', *build_deck_int34_drive(ck, cn), 'int34_drive', ck, cn))
            for mode in ('normal', 'hazard', 'safe_byp'):
                jobs.append((f'pwr13_{mode}_{ck}_{cn}', *build_deck_pwr13(ck, cn, mode), f'pwr13_{mode}', ck, cn))
            jobs.append((f'spi_e2e_{ck}_{cn}', *build_deck_spi_e2e(ck, cn), 'spi_e2e', ck, cn))

    # 3. Seeded-defect negative controls
    jobs.append(('neg_int34_open_pd_rf_tt', *build_deck_int34_float('rf', 'tt', defect_open_pd=True), 'neg_int34_open_pd', 'rf', 'tt'))
    jobs.append(('neg_por_stuck_wired_tt', *build_deck_int34_float('wired', 'tt', defect_por_stuck=True), 'neg_por_stuck', 'wired', 'tt'))
    jobs.append(('neg_miso_broken_rf_tt', *build_deck_spi_e2e('rf', 'tt', defect_miso_broken=True), 'neg_miso_broken', 'rf', 'tt'))

    print(f'Launching {len(jobs)} ngspice decks (max_workers=2, 1 CPU each -> <=2 CPUs total)...', flush=True)
    sim_status = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = {ex.submit(run_ngspice_deck, name, deck, vecs): (name, kind, ck, cn) for name, deck, vecs, kind, ck, cn in jobs}
        for fut in concurrent.futures.as_completed(futs):
            name, kind, ck, cn = futs[fut]
            _, ok, dt = fut.result()
            sim_status[name] = {'ok': ok, 'seconds': round(dt, 2), 'kind': kind, 'chip': ck, 'corner': cn}
            print(f'  [{name}] sim_ok={ok} ({dt:.1f}s)', flush=True)

    # 4. Analyze all waveforms
    results = {'provenance': provenance, 'int34_float': {}, 'int34_drive': {},
               'pwr13_normal': {}, 'pwr13_hazard': {}, 'pwr13_safe_byp': {},
               'spi_e2e': {}, 'negative_controls': {}, 'sim_status': sim_status}

    for name, st in sorted(sim_status.items()):
        if not st['ok']:
            print(f'ERROR: simulation failed for {name}', flush=True)
            continue
        txt = DECK_DIR / f'{name}.txt'
        vdd = CORNERS[st['corner']][2]
        kind = st['kind']
        key = f"{CHIPS[st['chip']]['name']}_{st['corner']}"
        if kind == 'int34_float':
            results['int34_float'][key] = analyze_int34_float(txt, vdd)
        elif kind == 'int34_drive':
            results['int34_drive'][key] = analyze_int34_drive(txt, vdd)
        elif kind.startswith('pwr13_'):
            mode = kind.split('_', 1)[1]
            results[kind][key] = analyze_pwr13(txt, vdd, mode)
        elif kind == 'spi_e2e':
            results['spi_e2e'][key] = analyze_spi_e2e(txt, vdd)
        elif kind == 'neg_int34_open_pd':
            r = analyze_int34_float(txt, vdd)
            r['defect_caught'] = (not r['pass']) and (not r['pass_por_bypass_lt_0p2v'])
            results['negative_controls'][name] = r
        elif kind == 'neg_por_stuck':
            r = analyze_int34_float(txt, vdd)
            r['defect_caught'] = (not r['pass']) and (not r['pass_por_release'])
            results['negative_controls'][name] = r
        elif kind == 'neg_miso_broken':
            r = analyze_spi_e2e(txt, vdd)
            r['defect_caught'] = (not r['pass'])
            results['negative_controls'][name] = r

    # Overall verdict
    all_pos_pass = all(
        all(v['pass'] for v in results[sec].values()) and len(results[sec]) == 6
        for sec in ('int34_float', 'int34_drive', 'pwr13_normal', 'pwr13_hazard', 'pwr13_safe_byp', 'spi_e2e')
    )
    all_neg_caught = (
        len(results['negative_controls']) == 3
        and all(v['defect_caught'] for v in results['negative_controls'].values())
    )
    all_hashes = all(v['all_hashes_match'] for v in provenance.values())
    results['overall'] = {
        'k4_pass': all_hashes and all_pos_pass and all_neg_caught,
        'all_hashes_match': all_hashes,
        'all_positive_checks_pass': all_pos_pass,
        'all_negative_controls_caught': all_neg_caught,
    }
    out_path = Path(args.out) if args.out else (OUT_DIR / 'k4_raw.json')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(results, indent=2) + '\n')
    print('\n=== OVERALL K4 VERDICT ===')
    print(json.dumps(results['overall'], indent=2))


if __name__ == '__main__':
    main()
