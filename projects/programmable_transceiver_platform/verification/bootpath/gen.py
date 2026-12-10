#!/usr/bin/env python3
"""Dead-chip rule 1, part B: analog boot path of the routed chip (ngspice decks).

    gen.py <chip> <asm_run> <spef_dir> <out_dir>

Extracted: top-level route RC of the boot nets (OpenRCX on <asm_run>/route/routed.def, <spef_dir>/top_{max,min}.spef);
the POR as its published block R+C PEX netlist. Modelled: pads (PDK transistor netlists), macro-side receivers / drivers
(PDK standard-cell transistor netlists named by the macro netlist, plus the port net C of the macro's own SPEF), the board.
Writes one deck per (corner, case): power-up (VDD ramp, POR, RESET_N, POR_BYPASS) and spi (pads at steady VDD, SPI
transaction, MISO out, crosstalk aggressors).
"""
import re, sys, os

CHIP, RUN, SPEF, OUT = sys.argv[1:5]
os.makedirs(OUT, exist_ok=True)
PDK = '/foss/pdks/gf180mcuD'
POR_PEX = '/por/layout_pex.spice'
# corner: (model lib, temp C, VDD V, rules corner for the route RC). Untrimmed supply: 3.15 / 3.30 / 3.45 V.
CORNERS = {'ss': ('ss', 32, 3.15, 'max'), 'tt': ('typical', 27, 3.30, 'max'), 'ff': ('ff', 22, 3.45, 'min')}
# macro-side port-net C from the macro's own post-route SPEF (pF), per chip; receivers / drivers from the macro netlist
_MC = {'rf': {'por_n': 0.0057, 'reset_n_pad': 0.0020, 'spi_cs_n': 0.0027, 'spi_mosi': 0.0050, 'spi_sclk': 0.2371,
               'spi_miso': 0.0086, 'spi_miso_oe': 0.0146, 'por_bypass': 0.0030},
        'wired': {'por_n': 0.0039, 'reset_n_pad': 0.0129, 'spi_cs_n': 0.0031, 'spi_mosi': 0.0138, 'spi_sclk': 0.2900,
                  'spi_miso': 0.0068, 'spi_miso_oe': 0.0145, 'por_bypass': 0.0076}}
_RC = {'rf': {'por_n': ['buf_2'], 'reset_n_pad': ['buf_1'], 'spi_cs_n': ['buf_2'], 'spi_mosi': ['buf_2'],
              'spi_sclk': ['clkbuf_16', 'clkbuf_16'], 'por_bypass': ['buf_1']},
       'wired': {'por_n': ['buf_2'], 'reset_n_pad': ['buf_2'], 'spi_cs_n': ['buf_2'], 'spi_mosi': ['buf_2'],
                 'spi_sclk': ['clkbuf_16', 'clkbuf_16'], 'por_bypass': ['buf_2']}}
MACRO_C, RECV = _MC[CHIP], _RC[CHIP]      # macro max SPEF port-net totals (pF) and receivers from each chip's v1 macro netlist
DRV = {'spi_miso': 'buf_16', 'spi_miso_oe': 'buf_16'}
# aggressors (nets outside the deck whose coupling to a boot net is >= 40 fF and that can toggle): full-swing sources
AGGR = ['LO_FB', 'd2h_pin[0]', 'd2h_pin[7]', 'd2h_pin[8]', 'd2h_pin[6]']
SC = lambda c: f'gf180mcu_fd_sc_mcu7t5v0__{c}'
# PDK pad netlists: devices wider than the 06v0 model bins (> 50 um per finger) are split into parallel fingers with the
# same total width (as scratch/pads-core/esdopt/backfeed/gen.py), geometry-dependent parasitic parameters dropped.
PADSRC = os.environ.get('PADSRC', os.path.join(os.path.dirname(__file__), 'models', 'gf180mcu_fd_io.spice'))
def refinger(mm):
    mult, w, l, nf = float(mm.group(1)), float(mm.group(2)), mm.group(3), float(mm.group(4)); k = nf
    while w / k > 50e-6: k *= 2
    return f'm={mult*k:g} w={w/k:g} l={l} nf=1'
_io = re.sub(r'\n\+\s*', ' ', open(PADSRC).read()); _cells = []
for c in ('in_s', 'in_c', 'bi_24t', 'bi_t'):
    b = re.search(r'^\.SUBCKT gf180mcu_fd_io__%s .*?^\.ENDS' % c, _io, re.M | re.S).group(0)
    b = re.sub(r'm=(\S+) w=(\S+) l=(\S+) nf=(\S+)', refinger, b)
    _cells.append(re.sub(r' (as|ad|ps|pd|nrd|nrs|sa|sb|sd)=\S+', '', b))
open(f'{OUT}/pads.spice', 'w').write('* PDK gf180mcu_fd_io in_s / in_c / bi_24t / bi_t, re-fingered (gen.py)\n' + '\n'.join(_cells) + '\n')


def load_spef(path):
    s = open(path).read(); i = s.index('*D_NET')
    nm = {'*' + m.group(1): m.group(2) for m in re.finditer(r'^\*(\d+) (\S+)$', s[:i], re.M)}
    nets = {}
    for blk in s[i:].split('*D_NET ')[1:]:
        hid = blk.split()[0]; nets[nm.get(hid, hid)] = (hid, blk)
    return nm, nets


def node(tok, nm, netid2name):
    a, b = tok.split(':', 1)
    if a in netid2name:                       # internal node of a net
        return f'n{a[1:]}_{b}'
    return re.sub(r'[^A-Za-z0-9_]', '_', f'{nm.get(a, a)}.{b}')   # instance pin


# v4 Item 0: include real physical antenna diodes (macro-side gf180mcu_fd_sc_mcu7t5v0__antenna cells on input receivers
# from pt_digital_macro.pnl.v + top-level pt_antdiode / pt_antdiode_s instances from routed.def). Set BOOT_ANTDIODES=0 for
# unclamped negative control.
USE_ANTDIODES = os.environ.get('BOOT_ANTDIODES', '1') != '0'
_DEF_ANTD = {}
_deff = os.path.join(RUN, 'route', 'routed.def')
if os.path.isfile(_deff):
    _deftxt = open(_deff).read()
    _DEF_ANTD = dict(re.findall(r'-\s+(antd_\S+)\s+(pt_antdiode(?:_s)?)\b', _deftxt))


def rc(nets_in, corner, aggr_on):
    nm, nets = load_spef(f'{SPEF}/top_{corner}.spef')
    netid2name = {hid: n for n, (hid, _) in nets.items()}
    inset = {nets[n][0] for n in nets_in}
    lines, seen, k = [], set(), 0
    antd_done = set()
    for n in nets_in:
        hid, blk = nets[n]
        if USE_ANTDIODES and '*CONN' in blk:
            conn = blk.split('*CONN')[1].split('*CAP')[0]
            for a, b in re.findall(r'\*[IP]\s+(\S+):(\S+)', conn):
                iname = nm.get(a, a)
                if iname.startswith('antd_') and (iname, b) not in antd_done:
                    antd_done.add((iname, b))
                    cell = _DEF_ANTD.get(iname, 'pt_antdiode')
                    geom = 'area=0.81p pj=3.6u' if cell == 'pt_antdiode_s' else 'area=36p pj=24u'
                    rs = '25' if cell == 'pt_antdiode_s' else '10'      # physical contact + well resistance (also aids ngspice convergence)
                    nd = re.sub(r'[^A-Za-z0-9_]', '_', f'{iname}.{b}')
                    lines.append(f'R_{iname} {nd} {nd}_d {rs}')
                    lines.append(f'D_{iname} 0 {nd}_d diode_nd2ps_03v3 {geom}')
        caps = blk.split('*CAP')[1].split('*RES')[0].strip().split('\n')
        ress = blk.split('*RES')[1].split('*END')[0].strip().split('\n')
        for l in caps:
            t = l.split()
            if len(t) == 3:
                k += 1; lines.append(f'C{k} {node(t[1], nm, netid2name)} 0 {float(t[2])}p')
            elif len(t) == 4 and float(t[3]) > 0:
                a, b = t[1], t[2]
                own, oth = (a, b) if a.split(':')[0] == hid else (b, a)
                oid = oth.split(':')[0]; oname = netid2name.get(oid)
                k += 1
                if oid in inset:
                    key = tuple(sorted((a, b)))
                    if key in seen: k -= 1; continue
                    seen.add(key); lines.append(f'C{k} {node(own, nm, netid2name)} {node(oth, nm, netid2name)} {float(t[3])}p')
                elif aggr_on and oname in AGGR:
                    lines.append(f'C{k} {node(own, nm, netid2name)} agg_{re.sub(r"[^A-Za-z0-9]", "_", oname)} {float(t[3])}p')
                else:
                    lines.append(f'C{k} {node(own, nm, netid2name)} 0 {float(t[3])}p')
        for l in ress:
            t = l.split()
            if len(t) == 4:
                k += 1; lines.append(f'R{k} {node(t[1], nm, netid2name)} {node(t[2], nm, netid2name)} {float(t[3])}')
    return '\n'.join(lines)


def models(lib):
    aux = {'typical': 'typical', 'ff': 'ff', 'ss': 'ss'}[lib]
    m = f'{PDK}/libs.tech/ngspice/sm141064.ngspice'
    return '\n'.join([f'.include {PDK}/libs.tech/ngspice/design.ngspice', f'.lib {m} {lib}',
                      f'.lib {m} res_{aux}', f'.lib {m} mimcap_{aux}', f'.lib {m} diode_{aux}', f'.lib {m} bjt_{aux}', f'.lib {m} moscap_{aux}',
                      '.include /d/pads.spice',
                      f'.include {PDK}/libs.ref/gf180mcu_fd_sc_mcu7t5v0/spice/gf180mcu_fd_sc_mcu7t5v0.spice'])


def macro_side(net, mpin):
    """macro port node mpin (digital.<net>): port-net C + receivers (outputs i_<net>_<k>) + macro antenna diodes or driver."""
    out = [f'Cm_{net} {mpin} 0 {MACRO_C[net]}p']
    for j, c in enumerate(RECV.get(net, [])):
        out.append(f'Xr_{net}_{j} {mpin} i_{net}_{j} vdd vdd 0 0 {SC(c)}')
        out.append(f'Cr_{net}_{j} i_{net}_{j} 0 20f')
        if USE_ANTDIODES:
            # Verified in integration/macro/{rf,wired}/pt_digital_macro.pnl.v: 1 gf180mcu_fd_sc_mcu7t5v0__antenna cell per
            # input receiver (area=0.2052p pj=1.86u n+/p-sub + p+/nwell). Uses 03v3 diode models (same Vf/Cj, avoids ngspice-46
            # timestep-too-small on 06v0 IKR=0/1e-30) with 25 ohm physical contact/well series R.
            out.append(f'Rant_{net}_{j} {mpin} {mpin}_ant{j} 25')
            out.append(f'Dantn_{net}_{j} 0 {mpin}_ant{j} diode_nd2ps_03v3 area=0.2052p pj=1.86u')
            out.append(f'Dantp_{net}_{j} {mpin}_ant{j} vdd diode_pd2nw_03v3 area=0.2052p pj=1.86u')
    if net in DRV:
        out.append(f'Xd_{net} d_{net} {mpin} vdd vdd 0 0 {SC(DRV[net])}')
    return '\n'.join(out)


def board_in(pad, src):
    """board driver on a package pin: source -> 25 ohm -> 2 nH bond -> pad"""
    return f'Rb_{pad} {src} bw_{pad} 25\nLb_{pad} bw_{pad} {pad} 2n'


def powerup(cn):
    lib, temp, v, rcc = CORNERS[cn]
    nets = ['por_n', 'reset_n_pad', 'por_bypass']
    d = [f'* {CHIP} boot path, power-up, {cn} ({lib}, {temp} C, VDD {v} V untrimmed), route RC {rcc}', models(lib),
         f'.include {POR_PEX}', f'.temp {temp}', os.environ.get('PU_OPTION', '.option method=gear reltol=1e-3 rshunt=1e12 cshunt=1e-17'),   # PEX option ladder (core_support sim): next step if ngspice aborts
         # VDD 0 -> v in 100 us (the POR evidence ramp); RESET_N held low by the board supervisor until 60 ms (B1 / B49), 1 us release edge
         f'Vdd vdd 0 PWL(0 0 100u {v})',
         f'Vrst rst_src 0 PWL(0 0 60m 0 60.001m {v})',      # supervisor release, 1 us edge (5 ns aborted ngspice on pt_wired)
         rc(nets, rcc, False),
         # POR (published PEX): ena = VDD, porb -> por_n route
         'Xpor vdd vdd por_unbuf 0 por_porb por_por gf180mcu_ocd_ip__por', 'Cpor_por por_por 0 10f',
         # RESET_N: in_s (Schmitt) pad, pull-down enabled (reference ties: DVDD DVSS PAD PD=VDD PU=VSS VDD VSS Y)
         board_in('RESET_N', 'rst_src'), 'Cpkg_RESET_N RESET_N 0 1p',
         'Xio_rst vdd 0 RESET_N vdd 0 vdd 0 io_rst_n_pad_Y gf180mcu_fd_io__in_s',
         # POR_BYPASS: in_c strap pad, floating package pin, pull-down hard-enabled (PD = VDD)
         'Cpkg_PB POR_BYPASS 0 1p',
         'Xio_pb vdd 0 POR_BYPASS vdd 0 vdd 0 io_bidir_16_Y gf180mcu_fd_io__in_c',
         macro_side('por_n', 'digital_por_n'), macro_side('reset_n_pad', 'digital_reset_n_pad'),
         macro_side('por_bypass', 'digital_por_bypass'),
         '.tran 2u 75m 0 20u']
    return '\n'.join(d) + '\n'


def spi(cn, aggr):
    lib, temp, v, rcc = CORNERS[cn]
    nets = ['spi_sclk', 'spi_cs_n', 'spi_mosi', 'spi_miso', 'spi_miso_oe', 'reset_n_pad']
    T = 200e-9; tr = 2e-9           # 5 MHz SCLK (SCLK_PERIOD 200 ns), 2 ns board edges
    # transaction: CS_N low at 100 ns, 16 SCLK cycles, MOSI pattern 1011001110001101 on falling edges, CS_N high after
    def pwl(pts): return 'PWL(' + ' '.join(f'{t:.4e} {x}' for t, x in pts) + ')'
    t0 = 100e-9; cs = [(0, v), (t0, v), (t0 + tr, 0), (t0 + 17 * T, 0), (t0 + 17 * T + tr, v), (4e-6, v)]
    sck = [(0, 0)]; mo = [(0, 0)]; bits = '1011001110001101'; lv = 0
    for i in range(16):
        tf = t0 + T / 2 + i * T; tri = tf + T / 2
        b = int(bits[i]) * v
        mo += [(tf - T / 2 + 1e-9, lv), (tf - T / 2 + 1e-9 + tr, b)]; lv = b
        sck += [(tri - tr / 2, 0), (tri + tr / 2, v), (tri + T / 2 - tr / 2, v), (tri + T / 2 + tr / 2, 0)]
    # macro MISO data: toggles every SCLK falling edge (worst activity); OE high during the transaction
    md = [(0, 0)]; lvm = 0
    for i in range(16):
        tf = t0 + (i + 1) * T + 3e-9; nv = v if i % 2 == 0 else 0
        md += [(tf, lvm), (tf + 0.3e-9, nv)]; lvm = nv
    oe = [(0, 0), (t0 + 20e-9, 0), (t0 + 20.3e-9, v), (t0 + 17 * T + 20e-9, v), (t0 + 17 * T + 20.3e-9, 0)]
    d = [f'* {CHIP} boot path, SPI pads, {cn} ({lib}, {temp} C, VDD {v} V untrimmed), route RC {rcc}, aggressors {"on" if aggr else "off"}',
         models(lib), f'.temp {temp}', os.environ.get('SPI_OPTION', '.option method=gear reltol=3e-3 trtol=7 rshunt=1e12 cshunt=1e-17'),
         f'Vdd vdd 0 {v}',
         f'Vcs cs_src 0 {pwl(cs)}', f'Vsck sck_src 0 {pwl(sck)}', f'Vmo mo_src 0 {pwl(mo)}', f'Vrs rs_src 0 {v}',
         f'Vmd d_spi_miso 0 {pwl(md)}', f'Voe d_spi_miso_oe 0 {pwl(oe)}',
         rc(nets, rcc, aggr)]
    if aggr:
        # every aggressor toggles full swing with 0.2 ns edges at 50 MHz (worst coupling, independent of the SPI edges)
        for a in AGGR:
            an = 'agg_' + re.sub(r'[^A-Za-z0-9]', '_', a)
            d.append(f'V{an} {an} 0 PULSE(0 {v} 37n 0.2n 0.2n 9.8n 20n)')
    for pad, src in (('SPI_CS_N', 'cs_src'), ('SPI_SCLK', 'sck_src'), ('SPI_MOSI', 'mo_src'), ('RESET_N', 'rs_src')):
        d += [board_in(pad, src), f'Cpkg_{pad} {pad} 0 1p']
    # bi_24t input pads, ties from the top-level reference: A CS DVDD DVSS IE OE PAD PD PU SL VDD VSS Y
    d += ['Xio_cs 0 vdd vdd 0 vdd 0 SPI_CS_N 0 vdd 0 vdd 0 io_bidir_10_Y gf180mcu_fd_io__bi_24t',
          'Xio_sck 0 vdd vdd 0 vdd 0 SPI_SCLK vdd 0 0 vdd 0 io_bidir_11_Y gf180mcu_fd_io__bi_24t',
          'Xio_mo 0 vdd vdd 0 vdd 0 SPI_MOSI vdd 0 0 vdd 0 io_bidir_12_Y gf180mcu_fd_io__bi_24t',
          'Xio_rst vdd 0 RESET_N vdd 0 vdd 0 io_rst_n_pad_Y gf180mcu_fd_io__in_s',
          # MISO: bi_t (selected_host_output), A CS DVDD DVSS IE OE PAD PD PDRV0 PDRV1 PU SL VDD VSS Y
          'Xio_miso io_bidir_13_A 0 vdd 0 0 io_bidir_13_OE SPI_MISO 0 0 vdd 0 0 vdd 0 miso_y gf180mcu_fd_io__bi_t',
          # board side of MISO: 2 nH bond, 10 pF (FPGA input + trace)
          'Lb_MISO SPI_MISO miso_b 2n', 'Cl_MISO miso_b 0 10p']
    for n in ('spi_cs_n', 'spi_sclk', 'spi_mosi', 'reset_n_pad', 'spi_miso', 'spi_miso_oe'):
        d.append(macro_side(n, f'digital_{n}'))
    d.append('.tran 0.05n 4u 0 0.2n')
    return '\n'.join(d) + '\n'


for cn in CORNERS:
    open(f'{OUT}/powerup_{cn}.spice', 'w').write(powerup(cn))
    open(f'{OUT}/spi_{cn}.spice', 'w').write(spi(cn, False))
    open(f'{OUT}/spi_{cn}_aggr.spice', 'w').write(spi(cn, True))
print('decks in', OUT)
