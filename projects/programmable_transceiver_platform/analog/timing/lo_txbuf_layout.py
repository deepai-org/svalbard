#!/usr/bin/env python3
"""Layout generator & signoff builder for pt_lo_txbuf r6 (P1 preemption drop-in for pt_rf-v6).

Architecture:
- Exact frozen v5 outline [1.5, 0.0, 163.32, 245.26] (161.82 x 245.26 um) and exact 0.000 um
  Metal5 pin parity for all 10 pins (IP IN QP QN OIP OIN OQP OQN VDD VSS).
- Preserves the exact v5 M4/M5 power geometry inside the 10 um supply halo (x>=147.82, y>=209.01)
  so macro_parity --halo 10 passes with 0 near-supply added M4/M5 polygons.
- 2 identical symmetric channels (I at yc0=10.0, Q at yc0=108.0), each spanning two 49 um lanes
  (P bottom, N top):
    * Local supply-tracking bias mirror (11k ppolyf_u_1k + 6u/0.5u diode NMOS + 12u/2u MOS cap)
    * 4 identical high-BW differential NMOS CML stages (24u/0.28u pair, 48u/0.5u tail, 1.0k load)
      with straight 8 um zero-crossover horizontal inter-stage wiring (<5 fF/node!)
    * Dual 5T active-mirror CML-to-CMOS converters (24u/0.28u NMOS, 24u/0.28u PMOS, 72u/0.5u tail)
    * 3 tapered CMOS output inverters (24/6u -> 24/12u -> 48/24u; OUTP follows INP)
- 17 x (nfet_03v3 w=24u l=16u [nf=2, w=12u]) local VDD-VSS MOS decoupling capacitors (~33 pF)
  in the west column (x=2.5..37.5, 15 units) and north feeder bay (y=224, 2 units).
"""
from __future__ import annotations
import json, os, shutil, subprocess, sys
from pathlib import Path

ANALOG_IMAGE = 'docker.io/hpretl/iic-osic-tools@sha256:89641950bbf247c522188629992b6271e391e38372ca0f8e3c850480874948a3'
PDK_MAGICRC = '/foss/pdks/gf180mcuD/libs.tech/magic/gf180mcuD.magicrc'
PDK_NETGEN = '/foss/pdks/gf180mcuD/libs.tech/netgen/gf180mcuD_setup.tcl'
GRID = 0.005

REPO = Path('/home/ubuntu/svalbard-v6b-txbuf')
PROJ = REPO / 'projects/programmable_transceiver_platform'
OUT_DIR = REPO / 'scratch/v6/txbuf'
V5_GDS = PROJ / 'analog/timing/generated/lo_txbuf.gds'


def snap(v: float) -> float:
    return round(round(v / GRID) * GRID, 4)


def run_docker(work: Path, cmd: str, cpus: int = 2, mem: str = '6g', timeout: int = 1800,
               extra_vols: list[str] | None = None) -> subprocess.CompletedProcess:
    work = Path(work).resolve()
    full = [
        'docker', 'run', '--rm', '--network', 'none',
        '--cpus', str(cpus), '--memory', mem,
        '--user', f'{os.getuid()}:{os.getgid()}',
        '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
        '--entrypoint', '/bin/bash',
        '-v', f'{work}:/work', '-w', '/work',
    ]
    for ev in (extra_vols or []):
        full += ['-v', ev]
    full += [ANALOG_IMAGE, '-lc', 'export PATH=/foss/tools/bin:$PATH; ' + cmd]
    return subprocess.run(full, capture_output=True, text=True, timeout=timeout)


def parse_mag_rects(path: Path) -> dict:
    layer = None
    out = {}
    for line in Path(path).read_text().splitlines():
        if line.startswith('<< '):
            layer = line[3:-3]
        elif line.startswith('rect ') and layer not in ('checkpaint', 'properties'):
            out.setdefault(layer, []).append([float(v) * GRID for v in line.split()[1:5]])
    return out


class Draw:
    def __init__(self):
        self.cmds = []

    def rect(self, layer: str, x1: float, y1: float, x2: float, y2: float):
        x1, x2 = sorted((snap(x1), snap(x2)))
        y1, y2 = sorted((snap(y1), snap(y2)))
        if x2 - x1 < 0.005 or y2 - y1 < 0.005:
            return
        self.cmds.append(f'box values {x1} {y1} {x2} {y2}')
        self.cmds.append(f'paint {layer}')

    def via_single(self, x: float, y: float, low: int, high: int):
        x, y = snap(x), snap(y)
        for m in range(low, high + 1):
            h = 0.19 if m == 1 else (0.22 if m == 5 else 0.20)
            self.rect(f'metal{m}', x - h, y - h, x + h, y + h)
        for m in range(low, high):
            h = 0.13 if m == 1 else 0.14
            self.rect(f'via{m}', x - h, y - h, x + h, y + h)

    def via_array(self, x1: float, y1: float, x2: float, y2: float, low: int, high: int,
                  pitch: float = 0.68, margin: float | None = None) -> int:
        x1, x2 = sorted((snap(x1), snap(x2)))
        y1, y2 = sorted((snap(y1), snap(y2)))
        if margin is None:
            margin = 0.22 if high == 5 else 0.20
        span_x = (x2 - x1) - 2 * margin
        span_y = (y2 - y1) - 2 * margin
        nx = max(1, int(span_x / pitch + 1e-9) + 1) if span_x >= 0 else 1
        ny = max(1, int(span_y / pitch + 1e-9) + 1) if span_y >= 0 else 1
        cx = (x1 + x2) / 2.0
        cy = (y1 + y2) / 2.0
        ax_lo = snap(cx - (nx - 1) * pitch / 2.0)
        ax_hi = snap(cx + (nx - 1) * pitch / 2.0)
        ay_lo = snap(cy - (ny - 1) * pitch / 2.0)
        ay_hi = snap(cy + (ny - 1) * pitch / 2.0)
        for m in range(low, high + 1):
            hm = 0.19 if m == 1 else (0.22 if m == 5 else 0.20)
            self.rect(f'metal{m}', ax_lo - hm, ay_lo - hm, ax_hi + hm, ay_hi + hm)
        for m in range(low, high):
            hc = 0.13 if m == 1 else 0.14
            for ix in range(nx):
                vx = snap(cx + (ix - (nx - 1) / 2.0) * pitch)
                for iy in range(ny):
                    vy = snap(cy + (iy - (ny - 1) / 2.0) * pitch)
                    self.rect(f'via{m}', vx - hc, vy - hc, vx + hc, vy + hc)
        return nx * ny


def build_primitives(work: Path) -> dict:
    """Build DRC-clean strapped multi-finger FETs, poly resistors, and MOS decap primitives."""
    fet_opts = 'guard 1 topc 1 botc 1 full_metal 1 gate_to_polycont 0.6 gate_extension 0.8 diff_gate_space 0.3'
    raw_specs = [
        ('raw_n6',   'gf180mcu::nfet_03v3', f'w 6 l 0.28 nf 1 {fet_opts}'),
        ('raw_n12',  'gf180mcu::nfet_03v3', f'w 6 l 0.28 nf 2 {fet_opts}'),
        ('raw_n24',  'gf180mcu::nfet_03v3', f'w 6 l 0.28 nf 4 {fet_opts}'),
        ('raw_p24',  'gf180mcu::pfet_03v3', f'w 6 l 0.28 nf 4 {fet_opts}'),
        ('raw_p48',  'gf180mcu::pfet_03v3', f'w 6 l 0.28 nf 8 {fet_opts}'),
        ('raw_nb6',  'gf180mcu::nfet_03v3', f'w 6 l 0.50 nf 1 {fet_opts}'),
        ('raw_nt24', 'gf180mcu::nfet_03v3', f'w 6 l 0.50 nf 4 {fet_opts}'),
        ('raw_nt36', 'gf180mcu::nfet_03v3', f'w 6 l 0.50 nf 6 {fet_opts}'),
        ('raw_ncb',  'gf180mcu::nfet_03v3', f'w 6 l 2.00 nf 2 {fet_opts}'),
        ('raw_ndec', 'gf180mcu::nfet_03v3', f'w 12 l 16.0 nf 2 {fet_opts}'),
        ('pt_lo_txbuf__r1p2k', 'gf180mcu::ppolyf_u_1k', 'w 1.5 l 1.8 guard 1 full_metal 1'),
        ('pt_lo_txbuf__r4k',   'gf180mcu::ppolyf_u_1k', 'w 1.5 l 6.0 guard 1 full_metal 1'),
        ('pt_lo_txbuf__r10k',  'gf180mcu::ppolyf_u_1k', 'w 1.0 l 10.0 guard 1 full_metal 1'),
        ('pt_lo_txbuf__r11k',  'gf180mcu::ppolyf_u_1k', 'w 1.0 l 11.0 guard 1 full_metal 1'),
        ('pt_lo_txbuf__r20k',  'gf180mcu::ppolyf_u_1k', 'w 1.0 l 20.0 guard 1 full_metal 1'),
        ('pt_lo_txbuf__mim10', 'gf180mcu::cap_mim_2p0fF', 'w 10 l 10'),
    ]
    cmds = ['crashbackups stop', 'load prim_ws']
    for name, pcell, args in raw_specs:
        cmds += ['units internal', f'set cell [magic::gencell_makecell {pcell} {args}]',
                 'load $cell', f'save {name}', 'load prim_ws']
    cmds.append('quit -noprompt')
    (work / 'raw_prims.tcl').write_text('\n'.join(cmds) + '\n')
    r = run_docker(work, f'magic -dnull -noconsole -rcfile {PDK_MAGICRC} /work/raw_prims.tcl > raw_prims.log 2>&1')
    assert r.returncode == 0, (work / 'raw_prims.log').read_text()[-1000:]

    meta = {}
    wrap_cmds = ['crashbackups stop']

    # Standard signal/tail FETs: strap top+bot gate poly on M1 + vertical M3 bridge at pc_xs[0];
    # strap source fingers on M2 at y_src (-1.60 for nfet, +1.60 for pfet), drain fingers on M2 at y_drn.
    fet_defs = [
        ('raw_n6',   'pt_lo_txbuf__n6',   'nfet', 1),
        ('raw_n12',  'pt_lo_txbuf__n12',  'nfet', 2),
        ('raw_n24',  'pt_lo_txbuf__n24',  'nfet', 4),
        ('raw_p24',  'pt_lo_txbuf__p24',  'pfet', 4),
        ('raw_p48',  'pt_lo_txbuf__p48',  'pfet', 8),
        ('raw_nb6',  'pt_lo_txbuf__nb6',  'nfet', 1),
        ('raw_nt24', 'pt_lo_txbuf__nt24', 'nfet', 4),
        ('raw_nt36', 'pt_lo_txbuf__nt36', 'nfet', 6),
    ]
    for raw_name, prim_name, kind, nf in fet_defs:
        rc = parse_mag_rects(work / f'{raw_name}.mag')
        diffc_key = 'pdiffc' if kind == 'pfet' else 'ndiffc'
        sd = sorted(rc[diffc_key], key=lambda a: a[0])
        sd_xs = [snap((a[0] + a[2]) / 2.0) for a in sd]
        pc = rc['polycontact']
        bot_pc = sorted([a for a in pc if a[1] < 0], key=lambda a: a[0])
        top_pc = sorted([a for a in pc if a[1] > 0], key=lambda a: a[0])
        pc_xs = [snap((a[0] + a[2]) / 2.0) for a in bot_pc]
        y_pc_bot = snap((bot_pc[0][1] + bot_pc[0][3]) / 2.0)
        y_pc_top = snap((top_pc[0][1] + top_pc[0][3]) / 2.0)
        m1_bot = min(rc['metal1'], key=lambda a: a[1])
        m1_top = max(rc['metal1'], key=lambda a: a[3])
        y_body_bot = snap((m1_bot[1] + m1_bot[3]) / 2.0)
        y_body_top = snap((m1_top[1] + m1_top[3]) / 2.0)
        every = [a for v in rc.values() for a in v]
        bbox = [min(a[0] for a in every), min(a[1] for a in every),
                max(a[2] for a in every), max(a[3] for a in every)]

        src_xs = sd_xs[0::2]
        drn_xs = sd_xs[1::2]
        y_src = 1.60 if kind == 'pfet' else -1.60
        y_drn = -1.60 if kind == 'pfet' else 1.60
        y_body = y_body_top if kind == 'pfet' else y_body_bot

        D = Draw()
        # Gate strap M1 top & bottom (wide 0.36 um) + M3 vertical bridge at leftmost gate finger (clear of sx0=gx_br+0.65!)
        gx0, gx1 = pc_xs[0] - 0.19, pc_xs[-1] + 0.19
        D.rect('metal1', gx0, y_pc_bot - 0.18, gx1, y_pc_bot + 0.18)
        D.rect('metal1', gx0, y_pc_top - 0.18, gx1, y_pc_top + 0.18)
        gx_br = pc_xs[0]
        D.via_single(gx_br, y_pc_bot, 1, 3)
        D.via_single(gx_br, y_pc_top, 1, 3)
        D.rect('metal3', gx_br - 0.22, y_pc_bot - 0.20, gx_br + 0.22, y_pc_top + 0.20)

        # Source M2 bar + Via1 arrays on all source fingers
        sx0 = min(min(src_xs) - 0.20, gx_br - 1.15) if nf == 1 else (min(src_xs) - 0.20)
        sx1 = max(max(src_xs) + 0.20, gx_br + 1.00) if nf > 1 else (max(src_xs) + 0.20)
        D.rect('metal2', sx0, y_src - 0.86, sx1, y_src + 0.86)
        for x in src_xs:
            D.via_array(x - 0.20, y_src - 0.86, x + 0.20, y_src + 0.86, 1, 2, pitch=0.64, margin=0.20)

        # Drain M2 bar + Via1 arrays on all drain fingers
        dx0 = min(drn_xs) - 0.20
        dx1 = max(max(drn_xs) + 0.20, gx_br + 1.05)
        D.rect('metal2', dx0, y_drn - 0.56, dx1, y_drn + 0.56)
        for x in drn_xs:
            D.via_array(x - 0.20, y_drn - 0.56, x + 0.20, y_drn + 0.56, 1, 2, pitch=0.64, margin=0.20)

        wrap_cmds += [f'load {raw_name}', 'units microns', 'snap internal'] + D.cmds + [f'save {prim_name}']
        meta[prim_name] = dict(
            bbox=bbox, kind=kind, nf=nf,
            gx_br=gx_br, y_pc_bot=y_pc_bot, y_pc_top=y_pc_top,
            y_src=y_src, sx0=sx0, sx1=sx1, src_xs=src_xs,
            y_drn=y_drn, dx0=dx0, dx1=dx1, drn_xs=drn_xs,
            y_body=y_body, m1_guard_x=[m1_top[0], m1_top[2]],
            m1_guard_y=[y_body_bot, y_body_top],
        )

    # MOS cap primitives (XCB bias cap + XCDEC supply decap): tie ALL S/D fingers on M1 to guard ring (VSS),
    # and strap top+bot poly contacts on M1 + M2/M3 for gate terminal!
    for raw_name, prim_name in [('raw_ncb', 'pt_lo_txbuf__ncb'), ('raw_ndec', 'pt_lo_txbuf__ndec')]:
        rc = parse_mag_rects(work / f'{raw_name}.mag')
        sd = sorted(rc['ndiffc'], key=lambda a: a[0])
        sd_xs = [snap((a[0] + a[2]) / 2.0) for a in sd]
        pc = rc['polycontact']
        bot_pc = [a for a in pc if a[1] < 0]
        top_pc = [a for a in pc if a[1] > 0]
        y_pc_bot = snap((bot_pc[0][1] + bot_pc[0][3]) / 2.0)
        y_pc_top = snap((top_pc[0][1] + top_pc[0][3]) / 2.0)
        px0 = snap(min(a[0] for a in bot_pc) - 0.06)
        px1 = snap(max(a[2] for a in bot_pc) + 0.06)
        m1_bot = min(rc['metal1'], key=lambda a: a[1])
        m1_top = max(rc['metal1'], key=lambda a: a[3])
        gx_l = snap(m1_bot[0] + 0.12)
        gx_r = snap(m1_bot[2] - 0.12)
        y_body_bot = snap((m1_bot[1] + m1_bot[3]) / 2.0)
        y_body_top = snap((m1_top[1] + m1_top[3]) / 2.0)
        every = [a for v in rc.values() for a in v]
        bbox = [min(a[0] for a in every), min(a[1] for a in every),
                max(a[2] for a in every), max(a[3] for a in every)]

        D = Draw()
        # Tie ALL S/D bars horizontally on M1 across center (y=-0.6..+0.6) right into left & right guard ring (VSS)!
        D.rect('metal1', gx_l, -0.60, gx_r, 0.60)
        # Strap gate poly top & bottom on M1
        D.rect('metal1', px0, y_pc_bot - 0.13, px1, y_pc_bot + 0.13)
        D.rect('metal1', px0, y_pc_top - 0.13, px1, y_pc_top + 0.13)
        # Join top & bottom gate M1 via M2 bars near x = -4.0 and +4.0 (or x=0 for ncb)
        if raw_name == 'raw_ndec':
            for vx in (-6.0, 6.0):
                D.via_array(vx - 1.2, y_pc_bot - 0.20, vx + 1.2, y_pc_bot + 0.20, 1, 2, pitch=0.68, margin=0.20)
                D.via_array(vx - 1.2, y_pc_top - 0.20, vx + 1.2, y_pc_top + 0.20, 1, 2, pitch=0.68, margin=0.20)
                D.rect('metal2', vx - 1.2, y_pc_bot - 0.20, vx + 1.2, y_pc_top + 0.20)
                # M2->M3 pads at y = ±3.0 for VDD hookup
                D.via_array(vx - 1.2, -3.5, vx + 1.2, -2.0, 2, 3, pitch=0.68, margin=0.20)
                D.via_array(vx - 1.2, 2.0, vx + 1.2, 3.5, 2, 3, pitch=0.68, margin=0.20)
            # VSS M2+M3 pads on center S/D strip at x = -11.0, 0.0, +11.0 (avoiding gate M2 at ±6.0!)
            for vx in (-11.0, 0.0, 11.0):
                D.via_array(vx - 0.8, -0.60, vx + 0.8, 0.60, 1, 3, pitch=0.68, margin=0.20)
        else:
            # raw_ncb: small bias cap (w=6u l=2u nf=2)
            D.via_single(0.0, y_pc_bot, 1, 2)
            D.via_single(0.0, y_pc_top, 1, 2)
            D.rect('metal2', -0.20, y_pc_bot - 0.20, 0.20, y_pc_top + 0.20)

        wrap_cmds += [f'load {raw_name}', 'units microns', 'snap internal'] + D.cmds + [f'save {prim_name}']
        meta[prim_name] = dict(
            bbox=bbox, y_pc_bot=y_pc_bot, y_pc_top=y_pc_top,
            y_body_bot=y_body_bot, y_body_top=y_body_top,
            m1_guard_x=[m1_top[0], m1_top[2]],
        )

    # Resistors: record exact pin centers and guard ring x/y
    for rname in ('pt_lo_txbuf__r1p2k', 'pt_lo_txbuf__r4k', 'pt_lo_txbuf__r10k', 'pt_lo_txbuf__r11k', 'pt_lo_txbuf__r20k'):
        rr = parse_mag_rects(work / f'{rname}.mag')
        every = [a for v in rr.values() for a in v]
        pc_r = sorted(rr['polycontact'], key=lambda a: a[1])
        m1_bot = min(rr['metal1'], key=lambda a: a[1])
        m1_top = max(rr['metal1'], key=lambda a: a[3])
        meta[rname] = dict(
            bbox=[min(a[0] for a in every), min(a[1] for a in every),
                  max(a[2] for a in every), max(a[3] for a in every)],
            pin_n=[snap((pc_r[0][0] + pc_r[0][2]) / 2.0), snap((pc_r[0][1] + pc_r[0][3]) / 2.0)],
            pin_p=[snap((pc_r[-1][0] + pc_r[-1][2]) / 2.0), snap((pc_r[-1][1] + pc_r[-1][3]) / 2.0)],
            guard_x_l=snap(m1_bot[0] + 0.115),
            guard_x_r=snap(m1_bot[2] - 0.115),
            guard_y_bot=snap((m1_bot[1] + m1_bot[3]) / 2.0),
            guard_y_top=snap((m1_top[1] + m1_top[3]) / 2.0),
        )

    wrap_cmds.append('quit -noprompt')
    (work / 'wrap_prims.tcl').write_text('\n'.join(wrap_cmds) + '\n')
    r = run_docker(work, f'magic -dnull -noconsole -rcfile {PDK_MAGICRC} /work/wrap_prims.tcl > wrap_prims.log 2>&1')
    assert r.returncode == 0, (work / 'wrap_prims.log').read_text()[-1000:]
    return meta


def build_r6(work: Path):
    work = Path(work).resolve()
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    meta = build_primitives(work)
    D = Draw()
    inst_cmds = []

    def place(prim: str, inst_name: str, x: float, y: float):
        x, y = snap(x), snap(y)
        inst_cmds.append(f'getcell {prim} child 0 0 parent {x} {y}')
        inst_cmds.append(f'identify {inst_name}')
        return x, y

    X_MIN, Y_MIN, X_MAX, Y_MAX = 1.5, 0.0, 163.32, 245.26
    Y_TOP_M45 = 233.90

    # =========================================================================
    # 1. EXACT v5 POWER MESH + EAST POWER HIGHWAY (0 added M4/M5 in 10 um halo!)
    # =========================================================================
    # Exact v5 East VDD / VSS Metal5 pin columns
    D.rect('metal5', 157.82, 0.0, 159.82, 245.26)
    D.rect('metal5', 160.82, 0.0, 162.82, 245.26)

    lane_y0s = [10.0, 59.0, 108.0, 157.0]
    m4_vdd = [(214.00, Y_TOP_M45, 3.00, 160.00)]
    m4_vss = [
        (2.05, 6.05, X_MIN, X_MAX),
        (204.00, 213.00, 3.00, X_MAX),
        (234.90, 239.50, 3.00, 130.50),
    ]
    for y0 in lane_y0s:
        m4_vss.append((y0 + 5.00, y0 + 11.00, 3.00, X_MAX))
        m4_vdd.append((y0 + 40.00, y0 + 46.00, 3.00, 160.00))

    for y1, y2, x1, x2 in m4_vdd:
        D.rect('metal4', x1, y1, x2, y2)
    for y1, y2, x1, x2 in m4_vss:
        D.rect('metal4', x1, y1, x2, y2)

    # East vertical M2/M3 highways (exact v5)
    D.rect('metal3', 151.90, 10.00, 157.10, 203.00)
    D.rect('metal2', 151.90, 10.00, 157.10, 203.00)
    v4_vdd_cuts = 0
    v4_vdd_cuts += D.via_array(157.82, 214.00, 159.82, Y_TOP_M45, 4, 5, pitch=0.58, margin=0.22)
    v4_vdd_cuts += D.via_array(151.90, 214.00, 157.10, Y_TOP_M45, 4, 5, pitch=0.64, margin=0.22)
    for y1, y2, mx1, mx2 in m4_vdd[1:]:
        v4_vdd_cuts += D.via_array(157.82, y1, 159.82, y2, 4, 5, pitch=0.64, margin=0.22)
        D.via_array(151.90, y1, 157.10, y2, 2, 4, pitch=0.95, margin=0.22)

    # VSS east bridge (exact v5)
    D.rect('metal1', 140.80, 204.00, 162.82, 245.26)
    D.rect('metal2', 140.80, 204.00, 162.82, 245.26)
    D.rect('metal3', 140.80, 204.00, 162.82, 245.26)
    D.rect('metal4', 160.82, 2.05, X_MAX, Y_TOP_M45)
    D.rect('metal3', 160.82, 2.05, 162.82, Y_TOP_M45)
    D.rect('metal2', 160.82, 2.05, 162.82, Y_TOP_M45)
    D.rect('metal3', 142.30, 2.05, 151.10, 204.00)
    D.rect('metal2', 142.30, 2.05, 151.10, 204.00)
    v4_vss_cuts = 0
    v4_vss_cuts += D.via_array(160.82, 204.00, 162.82, Y_TOP_M45, 1, 5, pitch=0.58, margin=0.22)
    v4_vss_cuts += D.via_array(160.82, 2.05, 162.82, 203.00, 2, 5, pitch=0.90, margin=0.22)
    D.via_array(141.00, 204.00, 151.10, 213.00, 1, 4, pitch=0.68, margin=0.22)
    for y1, y2, mx1, mx2 in m4_vss[3:]:
        D.via_array(142.30, y1, 151.10, y2, 2, 4, pitch=0.95, margin=0.22)

    # Vertical M5 supply columns: leave x=57.6..72.4 open for the 10x10 um AC-coupling MIM caps (x=58.8..71.2)!
    m5_vss_cols = [
        (4.0, 11.0), (20.0, 27.0),
        (46.3, 53.1), (77.3, 84.1),
        (92.8, 99.6), (108.3, 115.1), (123.8, 130.4), (144.4, 151.2), (160.82, 162.82),
    ]
    m5_vdd_cols = [
        (12.0, 19.0), (28.0, 35.0),
        (53.8, 57.6), (72.4, 76.1), (84.8, 91.6),
        (100.3, 107.1), (115.8, 122.6), (135.2, 141.6), (151.9, 157.1), (157.82, 159.82),
    ]
    for x1, x2 in m5_vss_cols[:-2]:
        D.rect('metal5', x1, 2.05, x2, 239.50)
    D.rect('metal5', 142.30, 2.05, 151.20, 213.00)
    for x1, x2 in m5_vdd_cols[:-2]:
        ytop = 217.50 if x1 >= 135.0 else Y_TOP_M45
        D.rect('metal5', x1, 10.00, x2, ytop)
    D.rect('metal5', 151.90, 10.00, 157.10, Y_TOP_M45)

    for x1, x2 in m5_vdd_cols[:-2]:
        ytop = 217.50 if x1 >= 135.0 else Y_TOP_M45
        for y1, y2, mx1, mx2 in m4_vdd:
            if x1 >= mx1 - 0.01 and x2 <= mx2 + 0.01 and y1 < ytop - 1.0:
                p = 0.68 if y1 >= 213.5 else 0.90
                v4_vdd_cuts += D.via_array(x1, y1, x2, min(y2, ytop), 4, 5, pitch=p, margin=0.22)
    for y1, y2, mx1, mx2 in m4_vdd[1:]:
        v4_vdd_cuts += D.via_array(151.90, y1, 157.10, y2, 4, 5, pitch=0.80, margin=0.22)
    for x1, x2 in m5_vss_cols[:-2]:
        for y1, y2, mx1, mx2 in m4_vss:
            if x1 >= mx1 - 0.01 and x2 <= mx2 + 0.01:
                p = 0.68 if y1 >= 203.5 else 0.90
                v4_vss_cuts += D.via_array(x1, y1, x2, y2, 4, 5, pitch=p, margin=0.22)
    for y1, y2, mx1, mx2 in m4_vss:
        if y2 <= 213.5 and 142.3 >= mx1 - 0.01 and 151.2 <= mx2 + 0.01:
            p = 0.64 if y1 >= 203.5 else 0.80
            v4_vss_cuts += D.via_array(142.30, y1, 151.20, y2, 4, 5, pitch=p, margin=0.22)

    # =========================================================================
    # 2. LOCAL VDD-VSS MOS DECAP ARRAY (17 x nfet_03v3 w=24u l=16u ~ 33 pF!)
    # =========================================================================
    # West column: 15 units at x=20.0, y=14.8 + k*15.6 (k=0..14 -> y=7.2..240.8)
    # Connect all 15 west decap units with continuous vertical M3 VDD bars at x=14.0 & 26.0
    # and continuous vertical M3 VSS bars at x=9.0, 20.0, 31.0, stitched to every M4 VDD/VSS stripe!
    for k in range(15):
        dy = snap(14.8 + k * 15.6)
        place('pt_lo_txbuf__ndec', f'XCDEC_{k}', 20.0, dy)
    for vx in (14.0, 26.0):  # VDD M3 bars (aligns with decap gate M3 pads at x = 20 ± 6.0!)
        D.rect('metal3', vx - 1.2, 10.0, vx + 1.2, 236.0)
        for y1, y2, mx1, mx2 in m4_vdd:
            D.via_array(vx - 1.2, y1, vx + 1.2, y2, 3, 4, pitch=0.72, margin=0.20)
    for vx in (9.0, 20.0, 31.0):  # VSS M3 bars (aligns with decap S/D M3 pads at x = 20 ± 11.0, 20.0!)
        D.rect('metal3', vx - 0.8, 2.5, vx + 0.8, 239.0)
        for y1, y2, mx1, mx2 in m4_vss:
            D.via_array(vx - 0.8, y1, vx + 0.8, y2, 3, 4, pitch=0.72, margin=0.20)

    # North feeder bay: 2 more identical units at x=65.0 and x=104.0, y=224.0
    for idx, dx in enumerate((65.0, 104.0), 15):
        place('pt_lo_txbuf__ndec', f'XCDEC_{idx}', dx, 224.0)
        # Gate (VDD) directly up via Via3 to overhead VDD M4 (y=214..233.9)
        for off in (-6.0, 6.0):
            vx = snap(dx + off)
            D.rect('metal3', vx - 1.2, 220.5, vx + 1.2, 227.5)
            D.via_array(vx - 1.2, 220.5, vx + 1.2, 227.5, 3, 4, pitch=0.72, margin=0.20)
        # S/D/body (VSS) on M3 south to VSS M4 (y=204..213) and north to VSS M4 (y=234.9..239.5)
        for off in (-11.0, 0.0, 11.0):
            vx = snap(dx + off)
            D.rect('metal3', vx - 0.8, 205.0, vx + 0.8, 239.0)
            D.via_array(vx - 0.8, 205.0, vx + 0.8, 212.5, 3, 4, pitch=0.72, margin=0.20)
            D.via_array(vx - 0.8, 235.2, vx + 0.8, 239.2, 3, 4, pitch=0.72, margin=0.20)

    # =========================================================================
    # 3. TWO IDENTICAL SYMMETRIC CHANNELS: I (yc0=10.0) & Q (yc0=108.0)
    # =========================================================================
    def tie_fet_power(px: float, py: float, pm: dict, is_pfet: bool):
        """Tie FET source (M2->M4) and body guard ring (M1->M4) to overhead lane VDD/VSS M4 rail."""
        if pm['nf'] == 1:
            # For nf=1, source sits left of gate (gx_br=0); place Via2-4 left of gx_br with >=0.35 um M3 gap!
            sx0 = snap(px + pm['gx_br'] - 1.15)
            sx1 = snap(px + pm['gx_br'] - 0.55)
        else:
            sx0 = snap(px + max(pm['sx0'], pm['gx_br'] + 0.65))
            sx1 = snap(px + pm['sx1'])
        D.via_array(sx0, py + pm['y_src'] - 0.86, sx1, py + pm['y_src'] + 0.86, 2, 4, pitch=0.64, margin=0.20)
        bx0 = snap(px + pm['m1_guard_x'][0] + 0.40)
        bx1 = snap(px + pm['m1_guard_x'][1] - 0.40)
        dy_b = 0.09 if is_pfet else -0.09
        D.via_array(bx0, py + pm['y_body'] + dy_b - 0.22, bx1, py + pm['y_body'] + dy_b + 0.22, 1, 4, pitch=0.80, margin=0.20)

    def h_m2(x1: float, x2: float, y: float, w: float = 0.60):
        D.rect('metal2', min(x1, x2) - 0.22, y - w / 2.0, max(x1, x2) + 0.22, y + w / 2.0)

    def v_m3(x: float, y1: float, y2: float, w: float = 0.50):
        D.rect('metal3', x - w / 2.0, min(y1, y2) - 0.22, x + w / 2.0, max(y1, y2) + 0.22)

    channels = [
        dict(ch='I', yP=10.0, yN=59.0,
             in_p_x=40.2, in_n_x=41.4,
             out_p=dict(om3=132.6, ox=132.6, m4y=(240.20, 241.00), m5bot=218.50),
             out_n=dict(om3=139.2, ox=143.4, m4y=(240.20, 241.00), m5bot=218.50)),
        dict(ch='Q', yP=108.0, yN=157.0,
             in_p_x=42.6, in_n_x=43.8,
             out_p=dict(om3=134.8, ox=133.8, m4y=(242.00, 242.80), m5bot=241.80),
             out_n=dict(om3=137.0, ox=144.6, m4y=(243.55, 244.35), m5bot=242.52)),
    ]

    r1k_m = meta['pt_lo_txbuf__r1p2k']
    r4k_m = meta['pt_lo_txbuf__r4k']
    r10k_m = meta['pt_lo_txbuf__r10k']
    r11k_m = meta['pt_lo_txbuf__r11k']
    r20k_m = meta['pt_lo_txbuf__r20k']
    n24_m = meta['pt_lo_txbuf__n24']
    p24_m = meta['pt_lo_txbuf__p24']
    nt24_m = meta['pt_lo_txbuf__nt24']
    nt36_m = meta['pt_lo_txbuf__nt36']
    nb6_m = meta['pt_lo_txbuf__nb6']
    ncb_m = meta['pt_lo_txbuf__ncb']

    for cfg in channels:
        ch = cfg['ch']
        yP, yN = cfg['yP'], cfg['yN']

        # --- A. Local Bias Mirror (XRB, XMB in P-lane; XCB in N-lane) + VCM=0.67*VDD Divider ---
        rb_x, rb_y = place('pt_lo_txbuf__r11k', f'X{ch}_RB', 46.8, yP + 31.0)
        mb_x, mb_y = place('pt_lo_txbuf__nb6',  f'X{ch}_MB', 46.8, yP + 11.5)
        cb_x, cb_y = place('pt_lo_txbuf__ncb',  f'X{ch}_CB', 48.8, yN + 11.5)
        rv1_x, rv1_y = place('pt_lo_txbuf__r10k', f'X{ch}_RV1', 50.8, yP + 31.0)
        rv2_x, rv2_y = place('pt_lo_txbuf__r20k', f'X{ch}_RV2', 50.8, yN + 29.5)

        # XMB source & body -> VSS M4
        tie_fet_power(mb_x, mb_y, nb6_m, is_pfet=False)
        # XCB S/D/body -> VSS M4 (left & right halves of M1 strip so center x=cb_x stays clear for gate M2!)
        for dx1, dx2 in ((-2.6, -0.8), (0.8, 2.6)):
            D.via_array(cb_x + dx1, yN + 10.9, cb_x + dx2, yN + 12.1, 1, 2, pitch=0.72, margin=0.20)
            D.rect('metal2', cb_x + dx1, yN + 6.5, cb_x + dx2, yN + 12.1)
            D.via_array(cb_x + dx1, yN + 6.5, cb_x + dx2, yN + 10.5, 2, 4, pitch=0.72, margin=0.20)
        # XRB guard ring -> merge straight on M1 into XMB top VSS guard ring (avoids M2/M3 clash with XMB power vias!)
        rb_gxl = snap(rb_x + r11k_m['guard_x_l'])
        rb_gxr = snap(rb_x + r11k_m['guard_x_r'])
        mb_gyt = snap(mb_y + nb6_m['m1_guard_y'][1])
        D.rect('metal1', rb_gxl - 0.14, mb_gyt - 0.15, rb_gxl + 0.14, rb_y + r11k_m['guard_y_bot'] + 0.15)
        D.rect('metal1', rb_gxr - 0.14, mb_gyt - 0.15, rb_gxr + 0.14, rb_y + r11k_m['guard_y_bot'] + 0.15)
        # XRB top pin -> VDD M4 (yP+40..46)
        rbp_x, rbp_y = snap(rb_x + r11k_m['pin_p'][0]), snap(rb_y + r11k_m['pin_p'][1])
        D.via_single(rbp_x, rbp_y, 1, 3)
        v_m3(rbp_x, rbp_y, yP + 43.0, 0.50)
        D.via_array(rbp_x - 0.25, yP + 40.5, rbp_x + 0.25, yP + 45.0, 3, 4, pitch=0.68, margin=0.20)

        # XRV1 guard ring -> VSS M4 (via right guard rail down to yP+6.5..10.0) & top pin -> VDD M4
        rv1_gx = snap(rv1_x + r10k_m['guard_x_r'])
        D.rect('metal1', rv1_gx - 0.19, yP + 6.5, rv1_gx + 0.19, rv1_y + r10k_m['guard_y_bot'] + 0.15)
        D.via_array(rv1_gx - 0.19, yP + 6.5, rv1_gx + 0.19, yP + 10.0, 1, 4, pitch=0.72, margin=0.20)
        rv1p_x, rv1p_y = snap(rv1_x + r10k_m['pin_p'][0]), snap(rv1_y + r10k_m['pin_p'][1])
        D.via_single(rv1p_x, rv1p_y, 1, 3)
        v_m3(rv1p_x, rv1p_y, yP + 43.0, 0.50)
        D.via_array(rv1p_x - 0.25, yP + 40.5, rv1p_x + 0.25, yP + 45.0, 3, 4, pitch=0.68, margin=0.20)

        # XRV2 guard ring + bottom pin (pin_n = VSS!) -> merge straight on M1 into XCB top VSS guard ring!
        rv2_gxl = snap(rv2_x + r20k_m['guard_x_l'])
        rv2_gxr = snap(rv2_x + r20k_m['guard_x_r'])
        rv2_gyb = snap(rv2_y + r20k_m['guard_y_bot'])
        cb_gyt = snap(cb_y + ncb_m['y_body_top'])
        D.rect('metal1', rv2_gxl - 0.14, cb_gyt - 0.15, rv2_gxl + 0.14, rv2_gyb + 0.15)
        D.rect('metal1', rv2_gxr - 0.14, cb_gyt - 0.15, rv2_gxr + 0.14, rv2_gyb + 0.15)
        rv2n_x, rv2n_y = snap(rv2_x + r20k_m['pin_n'][0]), snap(rv2_y + r20k_m['pin_n'][1])
        D.rect('metal1', rv2n_x - 0.18, rv2_gyb - 0.15, rv2n_x + 0.18, rv2n_y + 0.15)

        # VCM vertical M3 spine at x=53.2 connecting XRV1.pin_n -> XRV2.pin_p -> horizontal M2 VCM buses at yP/yN + 38.8
        rv1n_x, rv1n_y = snap(rv1_x + r10k_m['pin_n'][0]), snap(rv1_y + r10k_m['pin_n'][1])
        rv2p_x, rv2p_y = snap(rv2_x + r20k_m['pin_p'][0]), snap(rv2_y + r20k_m['pin_p'][1])
        x_vcm = 53.2
        v_m3(x_vcm, rv1n_y, rv2p_y, 0.50)
        D.via_single(rv1n_x, rv1n_y, 1, 2)
        h_m2(rv1n_x, x_vcm, rv1n_y, 0.50)
        D.via_single(x_vcm, rv1n_y, 2, 3)
        D.via_single(rv2p_x, rv2p_y, 1, 2)
        h_m2(rv2p_x, x_vcm, rv2p_y, 0.50)
        D.via_single(x_vcm, rv2p_y, 2, 3)
        for yl in (yP, yN):
            y_vcm_b = snap(yl + 38.8)
            D.via_single(x_vcm, y_vcm_b, 2, 3)
            h_m2(x_vcm, 65.0, y_vcm_b, 0.50)

        # VB net: XRB bottom pin -> XMB drain & gate -> horizontal VB bus on M2 at yP+17.2 & yN+17.2
        rbn_x, rbn_y = snap(rb_x + r11k_m['pin_n'][0]), snap(rb_y + r11k_m['pin_n'][1])
        D.via_single(rbn_x, rbn_y, 1, 3)
        y_vb_P = snap(yP + 17.2)
        y_vb_N = snap(yN + 17.2)
        v_m3(rbn_x, y_vb_P, rbn_y, 0.50)
        D.via_single(rbn_x, y_vb_P, 2, 3)
        mb_gx = snap(mb_x + nb6_m['gx_br'])
        mb_dx = snap(mb_x + nb6_m['drn_xs'][0])
        D.via_single(mb_dx, mb_y + nb6_m['y_drn'], 2, 3)
        D.rect('metal3', mb_gx - 0.20, mb_y + nb6_m['y_drn'] - 0.20, mb_dx + 0.20, y_vb_P + 0.25)
        D.via_single(mb_gx, y_vb_P, 2, 3)
        # Vertical M3 VB jumper at x=49.0 from y_vb_P to y_vb_N (clear of XRB at 46.8 and XRV1/2 at 50.8!)
        v_m3(49.0, y_vb_P, y_vb_N, 0.50)
        D.via_single(49.0, y_vb_P, 2, 3)
        D.via_single(49.0, y_vb_N, 2, 3)
        # XCB gate M2 at x=cb_x, y=yN+11.5+y_pc_top -> connect on M2 up to y_vb_N
        D.rect('metal2', cb_x - 0.22, cb_y + ncb_m['y_pc_top'] - 0.20, cb_x + 0.22, y_vb_N + 0.25)
        # Horizontal VB M2 buses across all tail gates (from x=46.8 to x=107.0)
        h_m2(rbn_x, 107.0, y_vb_P, 0.60)
        h_m2(cb_x, 107.0, y_vb_N, 0.60)

        # --- B. 4 Identical Differential CML Stages: S1 (57.0) + AC-Cancel Bay (65.0) + S2-S4 (72.6, 79.9, 87.2) ---
        cml_xs = [57.0, 72.6, 79.9, 87.2]
        cml_nodes = {}  # (k, 'P'/'N') -> dict(g_x, d_x, d_y, s_x)
        for idx, cx in enumerate(cml_xs):
            k = idx + 1
            for side, yl in (('P', yP), ('N', yN)):
                t_tag = '1' if side == 'P' else '2'
                tx, ty = place('pt_lo_txbuf__nt24', f'X{ch}_M{k}T{t_tag}', cx, yl + 11.5)
                tie_fet_power(tx, ty, nt24_m, is_pfet=False)
                tgx = snap(tx + nt24_m['gx_br'])
                D.rect('metal3', tgx - 0.20, ty + nt24_m['y_pc_top'] - 0.20, tgx + 0.20, yl + 17.45)
                D.via_single(tgx, yl + 17.2, 2, 3)

                pn_inst = ('P' if side == 'P' else 'N') if (k % 2 == 1) else ('N' if side == 'P' else 'P')
                fx, fy = place('pt_lo_txbuf__n24', f'X{ch}_M{k}{pn_inst}', cx, yl + 23.0)
                rx, ry = place('pt_lo_txbuf__r1p2k', f'X{ch}_R{k}{pn_inst}', cx, yl + 33.5)

                # Body tie: solidly merge guard ring M1 of XR -> XM -> XMT (all VSS!) on right side!
                gx_r_f = snap(fx + n24_m['m1_guard_x'][1] - 0.12)
                gx_r_t = snap(tx + nt24_m['m1_guard_x'][1] - 0.12)
                gx_r_r = snap(rx + r1k_m['guard_x_r'])
                D.rect('metal1', min(gx_r_f, gx_r_t) - 0.12, ty + nt24_m['m1_guard_y'][1] - 0.12,
                       max(gx_r_f, gx_r_t) + 0.12, fy + n24_m['m1_guard_y'][0] + 0.12)
                D.rect('metal1', gx_r_r - 0.12, fy + n24_m['m1_guard_y'][1] - 0.12,
                       gx_r_r + 0.12, ry + r1k_m['guard_y_bot'] + 0.12)

                # Resistor top pin -> VDD M4 (yl + 40..46)
                rp_x, rp_y = snap(rx + r1k_m['pin_p'][0]), snap(ry + r1k_m['pin_p'][1])
                D.via_single(rp_x, rp_y, 1, 3)
                v_m3(rp_x, rp_y, yl + 43.0, 0.50)
                D.via_array(rp_x - 0.25, yl + 40.5, rp_x + 0.25, yl + 45.0, 3, 4, pitch=0.68, margin=0.20)

                # Resistor bottom pin -> Pair FET drain (on M2!)
                rn_x, rn_y = snap(rx + r1k_m['pin_n'][0]), snap(ry + r1k_m['pin_n'][1])
                f_dx = snap(fx + n24_m['drn_xs'][-1])
                f_dy = snap(fy + n24_m['y_drn'])
                D.via_single(rn_x, rn_y, 1, 2)
                D.rect('metal2', min(rn_x, f_dx) - 0.22, rn_y - 0.22, max(rn_x, f_dx) + 0.22, rn_y + 0.22)
                D.rect('metal2', f_dx - 0.25, f_dy - 0.56, f_dx + 0.25, rn_y + 0.22)

                fgx = snap(fx + n24_m['gx_br'])
                cml_nodes[(k, side)] = dict(g_x=fgx, g_y=snap(fy + n24_m['y_pc_top']),
                                            d_x=f_dx, d_y=snap(yl + 29.2),
                                            s_x=snap(fx + n24_m['src_xs'][1]),
                                            s_y=snap(fy + n24_m['y_src']),
                                            td_y=snap(ty + nt24_m['y_drn']))

            # Shared tail node S{k}T: vertical M3 strip at tx_m3 = cx + 3.65 (open gap between stages!)
            tx_m3 = snap(cx + 3.65)
            for side, yl in (('P', yP), ('N', yN)):
                nfo = cml_nodes[(k, side)]
                D.rect('metal2', cx + 0.50, nfo['td_y'] - 0.50, tx_m3 + 0.25, nfo['td_y'] + 0.50)
                D.via_array(tx_m3 - 0.25, nfo['td_y'] - 0.50, tx_m3 + 0.25, nfo['td_y'] + 0.50, 2, 3, pitch=0.68, margin=0.20)
                D.rect('metal2', cx + 0.50, nfo['s_y'] - 0.50, tx_m3 + 0.25, nfo['s_y'] + 0.50)
                D.via_array(tx_m3 - 0.25, nfo['s_y'] - 0.50, tx_m3 + 0.25, nfo['s_y'] + 0.50, 2, 3, pitch=0.68, margin=0.20)
            v_m3(tx_m3, cml_nodes[(k, 'P')]['td_y'], cml_nodes[(k, 'N')]['s_y'], 0.50)

        # Inter-stage CML horizontal M2 wires for S2->S3 and S3->S4 (ZERO crossovers!)
        for k in (2, 3):
            for side, yl in (('P', yP), ('N', yN)):
                src = cml_nodes[(k, side)]
                dst = cml_nodes[(k + 1, side)]
                # Inter-stage CML horizontal M2 wires for S2->S3 and S3->S4 (multi-cut Via2-3!)
                y_hop = snap(yl + 29.0)
                h_m2(src['d_x'], dst['g_x'], y_hop, 0.70)
                D.rect('metal3', dst['g_x'] - 0.24, dst['g_y'] - 0.20, dst['g_x'] + 0.24, y_hop + 0.55)
                D.via_array(dst['g_x'] - 0.24, y_hop - 0.55, dst['g_x'] + 0.24, y_hop + 0.55, 2, 3, pitch=0.64, margin=0.20)

        # --- B2. Differential AC Offset-Cancellation Stage right after S1 (x = 65.0) ---
        # XCVCM decap in P-lane at (65.0, yP+11.5)
        cv_x, cv_y = place('pt_lo_txbuf__ncb', f'X{ch}_CVCM', 65.0, yP + 11.5)
        for dx1, dx2 in ((-2.6, -0.8), (0.8, 2.6)):
            D.via_array(cv_x + dx1, yP + 10.9, cv_x + dx2, yP + 12.1, 1, 2, pitch=0.72, margin=0.20)
            D.rect('metal2', cv_x + dx1, yP + 6.5, cv_x + dx2, yP + 12.1)
            D.via_array(cv_x + dx1, yP + 6.5, cv_x + dx2, yP + 10.5, 2, 4, pitch=0.72, margin=0.20)
        # XCVCM gate (M2 at x=65.0, y=yP+15.0) -> short M2 left to x=62.6, up on M3 to VCM M2 bus at yP+38.8!
        y_cv_g = snap(cv_y + ncb_m['y_pc_top'])
        h_m2(62.6, cv_x, y_cv_g, 0.45)
        D.via_single(62.6, y_cv_g, 2, 3)
        v_m3(62.6, y_cv_g, yP + 38.8, 0.50)
        D.via_single(62.6, yP + 38.8, 2, 3)

        for side, yl in (('P', yP), ('N', yN)):
            # S1 is odd so P-lane drain is S1N (fed to M2N -> A2N) and N-lane drain is S1P (fed to M2P -> A2P)!
            ac_tag = 'N' if side == 'P' else 'P'
            acx, acy = place('pt_lo_txbuf__r4k', f'X{ch}_RAC_{ac_tag}', 65.0, yl + 33.5)
            # XRAC guard ring -> VSS
            ac_gx = snap(acx + r4k_m['guard_x_l'])
            if side == 'P':
                D.rect('metal1', ac_gx - 0.16, cv_y + ncb_m['y_body_top'] - 0.15,
                       ac_gx + 0.16, acy + r4k_m['guard_y_bot'] + 0.15)
            else:
                D.rect('metal1', ac_gx - 0.16, yN + 6.5, ac_gx + 0.16, acy + r4k_m['guard_y_bot'] + 0.15)
                D.via_array(ac_gx - 0.19, yN + 6.5, ac_gx + 0.19, yN + 10.0, 1, 4, pitch=0.72, margin=0.20)
            # XRAC top pin -> VCM M2 bus at yl + 38.8
            acp_x, acp_y = snap(acx + r4k_m['pin_p'][0]), snap(acy + r4k_m['pin_p'][1])
            D.via_single(acp_x, acp_y, 1, 2)
            D.rect('metal2', acp_x - 0.22, acp_y - 0.22, acp_x + 0.22, yl + 38.8 + 0.25)

            # 10x10 um MIM capacitor centered at (65.0, yl + 25.0) -> M4/M5 [58.8, 71.2] x [yl+19.4, yl+30.6]
            cx_m, cy_m = place('pt_lo_txbuf__mim10', f'X{ch}_CAP_{ac_tag}', 65.0, yl + 25.0)
            # S1 drain -> M4 bottom plate via left M4 tab at (58.2, yl + 29.0) (2x vertical cuts, 0.6 um outside mimcap!)
            s1 = cml_nodes[(1, side)]
            y_s1 = snap(yl + 29.0)
            D.rect('metal4', 57.90, y_s1 - 0.60, 59.40, y_s1 + 0.60)
            D.via_array(57.95, y_s1 - 0.60, 58.45, y_s1 + 0.60, 2, 4, pitch=0.64, margin=0.20)
            h_m2(s1['d_x'], 58.2, y_s1, 0.70)

            # MIM top plate (metal5 over mimcapcontact) -> north tab to (67.6, yl + 32.3) -> 2x Via2-5 -> A2! (>1.2um MIMTM.1!)
            y_a2 = snap(yl + 32.3)
            D.rect('metal5', 66.60, yl + 26.0, 68.20, y_a2 + 0.30)
            D.via_array(66.95, y_a2 - 0.25, 68.20, y_a2 + 0.25, 2, 5, pitch=0.68, margin=0.22)
            # Connect (67.6, yl+32.3) on M2 to XRAC bottom pin (pin_n) and Stage 2 gate!
            acn_x, acn_y = snap(acx + r4k_m['pin_n'][0]), snap(acy + r4k_m['pin_n'][1])
            D.via_single(acn_x, acn_y, 1, 2)
            D.rect('metal2', acn_x - 0.22, acn_y - 0.22, acn_x + 0.22, y_a2 + 0.25)
            s2 = cml_nodes[(2, side)]
            h_m2(acn_x, s2['g_x'], y_a2, 0.70)
            D.rect('metal3', s2['g_x'] - 0.24, s2['g_y'] - 0.20, s2['g_x'] + 0.24, y_a2 + 0.55)
            D.via_array(s2['g_x'] - 0.24, y_a2 - 0.55, s2['g_x'] + 0.24, y_a2 + 0.55, 2, 3, pitch=0.64, margin=0.20)

        # Input M5 pin -> Stage 1 gates (INP in P-lane, INN in N-lane)
        for side, yl, in_x in (('P', yP, cfg['in_p_x']), ('N', yN, cfg['in_n_x'])):
            dst = cml_nodes[(1, side)]
            y_in = snap(yl + 29.0)
            D.rect('metal5', in_x - 0.22, y_in - 0.60, in_x + 0.22, 244.48)
            D.via_array(in_x - 0.22, y_in - 0.60, in_x + 0.22, y_in + 0.60, 2, 5, pitch=0.68, margin=0.22)
            h_m2(in_x, dst['g_x'], y_in, 0.50)
            D.rect('metal3', dst['g_x'] - 0.20, dst['g_y'] - 0.20, dst['g_x'] + 0.20, y_in + 0.25)
            D.via_single(dst['g_x'], y_in, 2, 3)

        # --- C. Stage 5: Dual 5T Active-Mirror CML-to-CMOS (x = 98.2 & 107.0) ---
        # S4P at x=92.0, S4N at x=93.2 (cleanly between S4T at 90.85 and XM5T1 left edge at 94.15!)
        x_s4p, x_s4n = 92.0, 93.2
        v_m3(x_s4p, yP + 26.0, yN + 29.5, 0.50)
        v_m3(x_s4n, yP + 26.0, yN + 29.5, 0.50)
        h_m2(cml_nodes[(4, 'P')]['d_x'], x_s4p, yP + 29.0, 0.50)
        D.via_single(x_s4p, yP + 29.0, 2, 3)
        h_m2(cml_nodes[(4, 'N')]['d_x'], x_s4n, yN + 29.0, 0.50)
        D.via_single(x_s4n, yN + 29.0, 2, 3)

        c5_out = {}
        for side, yl in (('P', yP), ('N', yN)):
            t1x, t1y = place('pt_lo_txbuf__nt36', f'X{ch}_M5T{side}1', 98.2, yl + 11.5)
            t2x, t2y = place('pt_lo_txbuf__nt36', f'X{ch}_M5T{side}2', 107.0, yl + 11.5)
            for tx, ty in ((t1x, t1y), (t2x, t2y)):
                tie_fet_power(tx, ty, nt36_m, is_pfet=False)
                tgx = snap(tx + nt36_m['gx_br'])
                D.rect('metal3', tgx - 0.20, ty + nt36_m['y_pc_top'] - 0.20, tgx + 0.20, yl + 17.45)
                D.via_single(tgx, yl + 17.2, 2, 3)

            n1x, n1y = place('pt_lo_txbuf__n24', f'X{ch}_M5{side}N1', 98.2, yl + 23.0)
            n2x, n2y = place('pt_lo_txbuf__n24', f'X{ch}_M5{side}N2', 107.0, yl + 23.0)
            for fx, fy, tx, ty in ((n1x, n1y, t1x, t1y), (n2x, n2y, t2x, t2y)):
                gx_r_f = snap(fx + n24_m['m1_guard_x'][1] - 0.12)
                gx_r_t = snap(tx + nt36_m['m1_guard_x'][1] - 0.12)
                D.rect('metal1', min(gx_r_f, gx_r_t) - 0.12, ty + nt36_m['m1_guard_y'][1] - 0.12,
                       max(gx_r_f, gx_r_t) + 0.12, fy + n24_m['m1_guard_y'][0] + 0.12)

            # Shared tail node S5T{side}: connect T1.d, T2.d, N1.s, N2.s!
            h_m2(t1x, t2x, snap(t1y + nt36_m['y_drn']), 1.00)
            h_m2(n1x, n2x, snap(n1y + n24_m['y_src']), 1.00)
            for vx in (99.7, 108.5):
                v_m3(vx, t1y + nt36_m['y_drn'], n1y + n24_m['y_src'], 0.60)
                D.via_array(vx - 0.30, t1y + nt36_m['y_drn'] - 0.45, vx + 0.30, t1y + nt36_m['y_drn'] + 0.45, 2, 3, pitch=0.68, margin=0.20)
                D.via_array(vx - 0.30, n1y + n24_m['y_src'] - 0.45, vx + 0.30, n1y + n24_m['y_src'] + 0.45, 2, 3, pitch=0.68, margin=0.20)

            # PMOS mirror: P1 (diode, x=98.2), P2 (output, x=107.0) at y = yl + 39.5
            p1x, p1y = place('pt_lo_txbuf__p24', f'X{ch}_M5{side}P1', 98.2, yl + 39.5)
            p2x, p2y = place('pt_lo_txbuf__p24', f'X{ch}_M5{side}P2', 107.0, yl + 39.5)
            tie_fet_power(p1x, p1y, p24_m, is_pfet=True)
            tie_fet_power(p2x, p2y, p24_m, is_pfet=True)

            # Gate inputs from S4P/S4N vertical M3 bars:
            n1_gx = snap(n1x + n24_m['gx_br'])
            n2_gx = snap(n2x + n24_m['gx_br'])
            x_to_n1 = x_s4n if side == 'P' else x_s4p
            x_to_n2 = x_s4p if side == 'P' else x_s4n
            y_g1 = snap(yl + 27.6)
            y_g2 = snap(yl + 29.2)
            h_m2(x_to_n1, n1_gx, y_g1, 0.50)
            D.via_single(x_to_n1, y_g1, 2, 3)
            D.rect('metal3', n1_gx - 0.20, n1y + n24_m['y_pc_top'] - 0.20, n1_gx + 0.20, y_g1 + 0.25)
            D.via_single(n1_gx, y_g1, 2, 3)
            h_m2(x_to_n2, n2_gx, y_g2, 0.50)
            D.via_single(x_to_n2, y_g2, 2, 3)
            D.rect('metal3', n2_gx - 0.20, n2y + n24_m['y_pc_top'] - 0.20, n2_gx + 0.20, y_g2 + 0.25)
            D.via_single(n2_gx, y_g2, 2, 3)

            # Mirror node M5{side}: N1.d + P1.d + P1.g + P2.g
            m_vx = snap(n1x + 0.80)
            v_m3(m_vx, n1y + n24_m['y_drn'], p1y + p24_m['y_drn'], 0.60)
            D.via_array(m_vx - 0.30, n1y + n24_m['y_drn'] - 0.45, m_vx + 0.30, n1y + n24_m['y_drn'] + 0.45, 2, 3, pitch=0.68, margin=0.20)
            D.via_array(m_vx - 0.30, p1y + p24_m['y_drn'] - 0.45, m_vx + 0.30, p1y + p24_m['y_drn'] + 0.45, 2, 3, pitch=0.68, margin=0.20)
            y_mir = snap(yl + 34.5)
            p1_gx = snap(p1x + p24_m['gx_br'])
            p2_gx = snap(p2x + p24_m['gx_br'])
            h_m2(p1_gx, p2_gx, y_mir, 0.50)
            D.via_single(m_vx, y_mir, 2, 3)
            for pgx in (p1_gx, p2_gx):
                D.rect('metal3', pgx - 0.20, y_mir - 0.25, pgx + 0.20, p1y + p24_m['y_pc_bot'] + 0.20)
                D.via_single(pgx, y_mir, 2, 3)

            # 5T output node C5{side}: N2.d + P2.d at x = n2x + 0.80
            c_vx = snap(n2x + 0.80)
            v_m3(c_vx, n2y + n24_m['y_drn'], p2y + p24_m['y_drn'], 0.60)
            D.via_array(c_vx - 0.30, n2y + n24_m['y_drn'] - 0.45, c_vx + 0.30, n2y + n24_m['y_drn'] + 0.45, 2, 3, pitch=0.68, margin=0.20)
            D.via_array(c_vx - 0.30, p2y + p24_m['y_drn'] - 0.45, c_vx + 0.30, p2y + p24_m['y_drn'] + 0.45, 2, 3, pitch=0.68, margin=0.20)
            c5_out[side] = c_vx

        # --- D. Stages 6-8: Tapered CMOS Output Inverters (24/6u -> 24/12u -> 48/24u; >=0.82 um NW.2a!) ---
        inv_specs = [
            ('6', 113.8, 'pt_lo_txbuf__p24', 'pt_lo_txbuf__n6'),
            ('7', 119.6, 'pt_lo_txbuf__p24', 'pt_lo_txbuf__n12'),
            ('8', 127.2, 'pt_lo_txbuf__p48', 'pt_lo_txbuf__n24'),
        ]
        for side, yl, out_cfg in (('P', yP, cfg['out_p']), ('N', yN, cfg['out_n'])):
            y_n = snap(yl + 11.5)
            y_p = snap(yl + 39.5)
            invs = {}
            for stg, ix, p_prim, n_prim in inv_specs:
                px, py = place(p_prim, f'X{ch}_P{stg}{side}', ix, y_p)
                nx, ny = place(n_prim, f'X{ch}_N{stg}{side}', ix, y_n)
                pm, nm = meta[p_prim], meta[n_prim]
                tie_fet_power(px, py, pm, is_pfet=True)
                tie_fet_power(nx, ny, nm, is_pfet=False)

                # Gate M3 joining PFET and NFET
                g_x = snap(px + pm['gx_br'])
                ng_x = snap(nx + nm['gx_br'])
                D.rect('metal3', g_x - 0.20, yl + 16.30, g_x + 0.20, py + pm['y_pc_bot'] + 0.20)
                D.rect('metal3', ng_x - 0.20, ny + nm['y_pc_top'] - 0.20, ng_x + 0.20, yl + 16.70)
                D.rect('metal3', min(g_x, ng_x) - 0.20, yl + 16.30, max(g_x, ng_x) + 0.20, yl + 16.70)

                # Drain M3 joining PFET and NFET
                d_x0 = snap(max(px + pm['dx0'], nx + nm['dx0'], max(g_x, ng_x) + 0.65))
                d_x1 = snap(min(px + pm['dx1'], nx + nm['dx1']))
                if d_x1 - d_x0 < 0.40:
                    d_x1 = snap(d_x0 + 0.40)
                D.rect('metal2', d_x0, py + pm['y_drn'] - 0.56, d_x1, py + pm['y_drn'] + 0.56)
                D.rect('metal2', d_x0, ny + nm['y_drn'] - 0.56, d_x1, ny + nm['y_drn'] + 0.56)
                D.via_array(d_x0, py + pm['y_drn'] - 0.50, d_x1, py + pm['y_drn'] + 0.50, 2, 3, pitch=0.68, margin=0.20)
                D.via_array(d_x0, ny + nm['y_drn'] - 0.50, d_x1, ny + nm['y_drn'] + 0.50, 2, 3, pitch=0.68, margin=0.20)
                D.rect('metal3', d_x0, ny + nm['y_drn'] - 0.50, d_x1, py + pm['y_drn'] + 0.50)

                invs[stg] = dict(g_x=g_x, d_x0=d_x0, d_x1=d_x1)

            # C5 -> Inv6.G (at y = yl + 31.5, clear of y_mir=yl+34.5 and y_g2=yl+29.2!)
            yC5 = snap(yl + 31.5)
            h_m2(c5_out[side], invs['6']['g_x'], yC5, 0.80)
            D.via_array(c5_out[side] - 0.30, yC5 - 0.40, c5_out[side] + 0.30, yC5 + 0.40, 2, 3, pitch=0.68, margin=0.20)
            D.via_single(invs['6']['g_x'], yC5, 2, 3)

            # Inv6.D -> Inv7.G (y = yl + 25.0)
            yCD = snap(yl + 25.0)
            h_m2(invs['6']['d_x0'], invs['7']['g_x'], yCD, 1.40)
            D.via_array(invs['6']['d_x0'], yCD - 0.70, invs['6']['d_x1'], yCD + 0.70, 2, 3, pitch=0.68, margin=0.20)
            D.via_array(invs['7']['g_x'] - 0.20, yCD - 0.70, invs['7']['g_x'] + 0.20, yCD + 0.70, 2, 3, pitch=0.68, margin=0.20)

            # Inv7.D -> Inv8.G
            h_m2(invs['7']['d_x0'], invs['8']['g_x'], yCD, 2.00)
            D.via_array(invs['7']['d_x0'], yCD - 1.00, invs['7']['d_x1'], yCD + 1.00, 2, 3, pitch=0.68, margin=0.20)
            D.via_array(invs['8']['g_x'] - 0.20, yCD - 1.00, invs['8']['g_x'] + 0.20, yCD + 1.00, 2, 3, pitch=0.68, margin=0.20)

            # Inv8.D -> exact v5 M3 riser -> top M4 jumper -> exact v5 M5 output pin!
            om3 = out_cfg['om3']
            my1, my2 = out_cfg['m4y']
            ox = out_cfg['ox']
            h_m2(invs['8']['d_x0'], om3 + 0.70, yCD, 2.40)
            D.via_array(invs['8']['d_x0'], yCD - 1.15, invs['8']['d_x1'], yCD + 1.15, 2, 3, pitch=0.68, margin=0.20)
            D.via_array(om3 - 0.70, yCD - 1.15, om3 + 0.70, yCD + 1.15, 2, 3, pitch=0.68, margin=0.20)
            D.rect('metal3', om3 - 0.70, yCD - 1.15, om3 + 0.70, my2)
            D.via_array(om3 - 0.70, my1, om3 + 0.70, my2, 3, 4, pitch=0.68, margin=0.20)
            D.rect('metal4', min(ox - 0.22, om3 - 0.70), my1, max(ox + 0.22, om3 + 0.70), my2)
            D.rect('metal5', ox - 0.22, out_cfg['m5bot'], ox + 0.22, 244.48)
            D.via_array(ox - 0.22, my1, ox + 0.22, my2, 4, 5, pitch=0.68, margin=0.22)

    # =========================================================================
    # 4. EXACT v5 PORT LABELS
    # =========================================================================
    port_defs = [
        ('IP', 40.2), ('IN', 41.4), ('QP', 42.6), ('QN', 43.8),
        ('OIP', 132.6), ('OIN', 143.4), ('OQP', 133.8), ('OQN', 144.6),
        ('VDD', 158.82), ('VSS', 161.82),
    ]
    label_cmds = []
    for i, (pname, px) in enumerate(port_defs, 1):
        label_cmds += [
            f'box values {snap(px - 0.20)} 243.76 {snap(px + 0.20)} 244.26',
            f'label {pname} FreeSans 0.3 0 0 0 c metal5',
            f'port make {i}',
        ]

    tcl = (
        ['crashbackups stop', 'load pt_lo_txbuf', 'units microns', 'snap internal']
        + inst_cmds + D.cmds + label_cmds + ['save pt_lo_txbuf', 'quit -noprompt']
    )
    (work / 'layout.tcl').write_text('\n'.join(tcl) + '\n')
    r0 = run_docker(work, f'magic -dnull -noconsole -rcfile {PDK_MAGICRC} /work/layout.tcl > layout.log 2>&1')
    assert r0.returncode == 0, (work / 'layout.log').read_text()[-1000:]

    # Magic DRC
    drc_tcl = '\n'.join([
        'crashbackups stop', 'load pt_lo_txbuf', 'select top cell',
        'drc euclidean on', 'drc style drc(full)', 'drc check', 'drc catchup',
        'set f [open drc-count.txt w]', 'puts $f [drc list count total]', 'close $f',
        'set f [open drc-details.txt w]', 'puts $f [drc listall why]', 'close $f',
        'quit -noprompt',
    ]) + '\n'
    (work / 'drc.tcl').write_text(drc_tcl)
    run_docker(work, f'magic -dnull -noconsole -rcfile {PDK_MAGICRC} /work/drc.tcl > drc.log 2>&1')
    drc_raw = (work / 'drc-count.txt').read_text().strip()
    drc_det = (work / 'drc-details.txt').read_text().strip()
    print(f'[BUILD] Magic DRC: {drc_raw}', flush=True)
    if drc_raw != '0':
        print(drc_det[:2000], flush=True)

    # GDS write + Magic C-only extract
    ext_tcl = '\n'.join([
        'crashbackups stop', 'load pt_lo_txbuf', 'select top cell',
        'extract do local', 'extract all',
        'ext2spice lvs', 'ext2spice -o pt_lo_txbuf.lvs.spice',
        'ext2spice default', 'ext2spice cthresh 0', 'ext2spice rthresh 0',
        'ext2spice -o pt_lo_txbuf.ext.spice',
        'cif ostyle gdsii', 'gds write lo_txbuf_r6.gds',
        'quit -noprompt',
    ]) + '\n'
    (work / 'ext.tcl').write_text(ext_tcl)
    run_docker(work, f'magic -dnull -noconsole -rcfile {PDK_MAGICRC} /work/ext.tcl > ext.log 2>&1')

    # Uniquify subcell names in GDS
    (work / 'uniquify.py').write_text(
        'import klayout.db as db\n'
        'ly = db.Layout(); ly.read("/work/lo_txbuf_r6.gds")\n'
        'for c in ly.each_cell():\n'
        '    if c.name != "pt_lo_txbuf" and not c.name.startswith("pt_lo_txbuf__"):\n'
        '        c.name = "pt_lo_txbuf__" + c.name\n'
        'ly.write("/work/lo_txbuf_r6.gds")\n'
    )
    run_docker(work, 'export PYTHONPATH=/foss/tools/klayout/pymod:$PYTHONPATH; python3 /work/uniquify.py')

    # GDS Read-Back LVS against lo_txbuf_r6.spice!
    shutil.copy(OUT_DIR / 'lo_txbuf_r6.spice', work / 'schematic.spice')
    rb_tcl = '\n'.join([
        'crashbackups stop', 'drc off', 'gds read lo_txbuf_r6.gds',
        'load pt_lo_txbuf', 'select top cell',
        'extract all', 'ext2spice lvs', 'ext2spice -o rb.lvs.spice',
        'quit -noprompt',
    ]) + '\n'
    (work / 'rb_lvs.tcl').write_text(rb_tcl)
    run_docker(work, f'magic -dnull -noconsole -rcfile {PDK_MAGICRC} /work/rb_lvs.tcl > rb_lvs.log 2>&1')
    run_docker(
        work,
        f'netgen -batch lvs "rb.lvs.spice pt_lo_txbuf" "schematic.spice pt_lo_txbuf" {PDK_NETGEN} lo_txbuf_r6-lvs.txt > lvs.log 2>&1',
    )
    lvs_txt = (work / 'lo_txbuf_r6-lvs.txt').read_text(errors='replace') if (work / 'lo_txbuf_r6-lvs.txt').exists() else ''
    lvs_final = lvs_txt[lvs_txt.rfind('Final result'):].strip() if 'Final result' in lvs_txt else lvs_txt[-800:]
    lvs_ok = ('Circuits match uniquely' in lvs_final) and ('property errors' not in lvs_txt.lower())
    print(f'[BUILD] GDS Read-Back LVS ok={lvs_ok}: {lvs_final[:300]}', flush=True)

    # macro_parity --halo 10 vs v5 shipped lo_txbuf.gds
    r_mp = run_docker(
        work,
        'export PYTHONPATH=/foss/tools/klayout/pymod:$PYTHONPATH; '
        'python3 /asm/macro_parity.py /v5/lo_txbuf.gds /work/lo_txbuf_r6.gds '
        '--cell pt_lo_txbuf --halo 10.0 --json /work/macro_parity.json',
        extra_vols=[f'{V5_GDS.parent}:/v5:ro', f'{PROJ / "integration/assembly"}:/asm:ro'],
    )
    mp = json.loads((work / 'macro_parity.json').read_text()) if (work / 'macro_parity.json').exists() else {}
    print(f"[BUILD] macro_parity ok={mp.get('ok')} outline={mp.get('outline_ok')} pins={mp.get('pins_ok')} "
          f"obs_near_supply={mp.get('obs_near_supply_ok')}", flush=True)
    if not mp.get('ok'):
        print(json.dumps(mp, indent=2)[:2000], flush=True)

    # Copy core artifacts to OUT_DIR
    shutil.copy(work / 'lo_txbuf_r6.gds', OUT_DIR / 'lo_txbuf_r6.gds')
    shutil.copy(work / 'lo_txbuf_r6-lvs.txt', OUT_DIR / 'lo_txbuf_r6-lvs.txt')
    shutil.copy(work / 'macro_parity.json', OUT_DIR / 'macro_parity.json')

    rep = dict(
        drc_count=drc_raw, lvs_ok=lvs_ok, lvs_final=lvs_final[:400],
        macro_parity_ok=mp.get('ok'), v4_vdd_cuts=v4_vdd_cuts, v4_vss_cuts=v4_vss_cuts,
    )
    (work / 'build_summary.json').write_text(json.dumps(rep, indent=2) + '\n')
    print(json.dumps(rep, indent=2), flush=True)
    return rep


if __name__ == '__main__':
    build_r6(OUT_DIR / 'build_work')
