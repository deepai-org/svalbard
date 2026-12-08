#!/usr/bin/env python3
"""Build pt_pll_vreg2 r3 (split VG_TX / VG_CDR + bypass precharge) in BOTH frozen footprints:
  - wired: exact r2 footprint [-62.5, 0.9, 417.92, 505.05] (macro_parity vs v5rel-wired 5a6cd14d)
  - rf:    exact r1 footprint [-27.5, 0.9, 417.92, 390.25] (macro_parity vs v5rel-rf    b2af4c26)

Strictly enforces --cpus 1 --memory 6g (OMP_NUM_THREADS=1) and ONE container at a time.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

os.environ['CONV_DIGITAL_IMAGE'] = 'svalbard/librelane-gf180-guarded:2026.11'

REPO = Path('/home/ubuntu/svalbard-v6b-vreg2')
PROJ = REPO / 'projects/programmable_transceiver_platform'
PLL_DIR = PROJ / 'analog/pll_vreg'
CONV_DIR = PROJ / 'analog/converters'
sys.path.insert(0, str(PLL_DIR))
sys.path.insert(0, str(CONV_DIR / 'lib'))
sys.path.insert(0, str(CONV_DIR))
sys.path.insert(0, str(PROJ / 'analog'))
sys.path.insert(0, str(PROJ / 'verification'))

import pll_vreg_layout as pl  # noqa: E402
import pll_vreg2_pass as pp  # noqa: E402
import convkit as ck  # noqa: E402
import flow  # noqa: E402
import gds_uniquify  # noqa: E402
import kl_block_drc  # noqa: E402

# Enforce strictly --cpus 1 --memory 6g on ALL docker calls (convkit, kl_block_drc, gds_uniquify, diode check)
_orig_subproc_run = subprocess.run


def _guarded_run(cmd, *args, **kwargs):
    if isinstance(cmd, (list, tuple)) and len(cmd) >= 2 and cmd[0] == 'docker' and cmd[1] == 'run':
        cmd = list(cmd)
        if '--cpus' not in cmd:
            cmd[2:2] = ['--cpus', '1']
        else:
            idx = cmd.index('--cpus')
            cmd[idx + 1] = '1'
        if '--memory' not in cmd:
            cmd[2:2] = ['--memory', '6g']
        else:
            idx = cmd.index('--memory')
            cmd[idx + 1] = '6g'
    return _orig_subproc_run(cmd, *args, **kwargs)


subprocess.run = _guarded_run


def _docker_1cpu(image, work, command, *, timeout=3600, mounts=(), entry='/bin/sh'):
    work = Path(work).resolve()
    args = ['docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '6g',
            '--user', ck.UIDGID, '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
            '-v', f'{work}:/work', '-w', '/work']
    for src, dst in mounts:
        args += ['-v', f'{src}:{dst}:ro']
    args += ['--entrypoint', entry, image, '-c', 'export PATH=/foss/tools/bin:$PATH; ' + command]
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


ck.docker = _docker_1cpu

Mos, Res, Circuit = ck.Mos, ck.Res, ck.Circuit
N, P = 'nfet_03v3', 'pfet_03v3'
PORTS = ['VIN', 'VOUT_TX', 'VOUT_CDR', 'VSS', 'BYP_TX', 'BYP_CDR', 'ATB_OUT', 'ATB_G']


def circuit_r3(variant='wired', name='pt_pll_vreg2', macro_dir=None, mcg_extra=2, ratg_x=None):
    """Build r3 Circuit for variant='wired' (r2 footprint) or variant='rf' (r1 footprint).
    mcg_extra=2 gives 11 units (16,500 um2) per gate; mcg_extra=1 gives 10 units (15,000 um2) per gate.
    """
    m = Path(macro_dir or pp.default_dir())
    mac = lambda n, g, s: ck.Macro(  # noqa: E731
        n, 'pt_vreg_pass', m / 'pt_vreg_pass.gds', m / 'pt_vreg_pass.lef',
        m / 'pt_vreg_pass.pnl.v', dict(D='VIN', G=g, S=s, B='VSS')
    )
    d = [mac('MPA', 'VG_TX', 'VOUT_TX'), mac('MPB', 'VG_CDR', 'VOUT_CDR')]
    # Shared 0.9x VIN divider + filter cap + shared NB bias diode
    d += (pl.chain('R1', 'VIN', 'INP', 1, l=30.)
          + pl.chain('R2', 'INP', 'VSS', 9, l=30.)
          + pl.chain('RB', 'VIN', 'NB', 17, l=30.))
    d += [Mos('MCR', N, 10., 10., 'VSS', 'INP', 'VSS', 'VSS', m=4),
          Mos('MB', N, 2., 2., 'NB', 'NB', 'VSS', 'VSS')]

    # Two independent OTAs + startup + bypass-precharge (zero brownout on live BYP 1->0)
    for tag, vg, vout, byp in (('A', 'VG_TX', 'VOUT_TX', 'TX'), ('B', 'VG_CDR', 'VOUT_CDR', 'CDR')):
        d += [
            Mos(f'MN1{tag}', N, 4., 1., f'X1{tag}', 'INP', f'T{tag}', 'VSS'),
            Mos(f'MN2{tag}', N, 4., 1., vg, vout, f'T{tag}', 'VSS'),
            Mos(f'MT{tag}', N, 2., 2., f'T{tag}', 'NB', f'T{tag}_E', 'VSS'),
            Mos(f'MNEN{tag}', N, 4., 0.28, f'T{tag}_E', f'BYPN_{byp}', 'VSS', 'VSS'),
            Mos(f'MP1{tag}', P, 2., 1., f'X1{tag}', f'X1{tag}', 'VIN', 'VIN', flip=True),
            Mos(f'MP2{tag}', P, 2., 1., vg, f'X1{tag}', 'VIN', 'VIN', flip=True),
            Mos(f'MST{tag}', P, 2., 1., vg, vout, 'VIN', 'VIN', flip=True),
            Mos(f'MPPRE{tag}', P, 2., 1., vg, f'BYPN_{byp}', 'VIN', 'VIN', flip=True),
        ]

    # Gate caps: 9 + mcg_extra per independent loop (11 each = 33,000 um2 total if mcg_extra=2, or 10 each = 30,000 um2)
    d += [Mos('MCGA0', N, 38.73, 38.73, 'VSS', 'VG_TX', 'VSS', 'VSS', m=9),
          Mos('MCGA1', N, 38.73, 38.73, 'VSS', 'VG_TX', 'VSS', 'VSS', m=mcg_extra),
          Mos('MCGB0', N, 38.73, 38.73, 'VSS', 'VG_CDR', 'VSS', 'VSS', m=9),
          Mos('MCGB1', N, 38.73, 38.73, 'VSS', 'VG_CDR', 'VSS', 'VSS', m=mcg_extra)]

    # Output caps (same 3,000 um2 per output as r2)
    d += [Mos('MCOA', N, 38.73, 38.73, 'VSS', 'VOUT_TX', 'VSS', 'VSS', m=2),
          Mos('MCOB', N, 38.73, 38.73, 'VSS', 'VOUT_CDR', 'VSS', 'VSS', m=2)]

    # Bypass switches & inverters (identical to r2)
    for s, o in (('TX', 'VOUT_TX'), ('CDR', 'VOUT_CDR')):
        d += [Mos(f'MBYP{s}', P, 50., 0.28, o, f'BYPN_{s}', 'VIN', 'VIN', m=20, flip=True),
              Mos(f'MBIP{s}', P, 4., 0.28, f'BYPN_{s}', f'BYP_{s}', 'VIN', 'VIN', flip=True),
              Mos(f'MBIN{s}', N, 2., 0.28, f'BYPN_{s}', f'BYP_{s}', 'VSS', 'VSS')]

    # ATB taps (RATO on VOUT_TX, RATG on VG_TX only so VG_TX and VG_CDR remain 100% isolated!)
    d += [Res('RATO', 1.0, 20., 'VOUT_TX', 'ATB_OUT', 'VSS'),
          Res('RATG', 1.0, 20., 'VG_TX', 'ATB_G', 'VSS', x=ratg_x)]

    rows = [
        ['MCGA0'],
        ['MCGB0'],
        ['MCOA', 'MCOB', 'MCR',
         'MN1A', 'MN2A', 'MTA', 'MNENA',
         'MN1B', 'MN2B', 'MTB', 'MNENB',
         'MB', 'MBINTX', 'MBINCDR', 'R10']
        + [f'R2{k}' for k in range(9)] + [f'RB{k}' for k in range(17)] + ['RATO', 'RATG'],
        ['MCGA1', 'MCGB1', 'MP1A', 'MP2A', 'MSTA', 'MPPREA', 'MP1B', 'MP2B', 'MSTB', 'MPPREB',
         'MBIPTX', 'MBIPCDR', 'MBYPTX', 'MBYPCDR'],
        ['MPA', 'MPB'],
    ]

    if variant == 'wired':
        # Exact r2 trunk x coordinates: VG_TX (-2.75, w=1.5), VG_CDR (-5.25, w=1.5) fill r2's VG slot [-6.0, -2.0]!
        wide_nets = {'VG_TX': 1.5, 'VG_CDR': 1.5, 'VIN': 12.0, 'VOUT_CDR': 12.0, 'VOUT_TX': 12.0, 'VSS': 12.0}
        low_r = ('VIN', 'VOUT_TX', 'VOUT_CDR', 'VSS', 'VG_TX', 'VG_CDR')
        trunk_order = ['VG_TX', 'VG_CDR', 'VIN', 'VOUT_CDR', 'VOUT_TX', 'VSS',
                       'ATB_G', 'ATB_OUT', 'BYP_CDR', 'BYP_TX']
    elif variant == 'rf':
        # Exact r1 trunk x coordinates: VG_TX (-2.5, w=1.0, step 2.0 -> -4.0) fills r1's VG slot [-4.0, -2.0]!
        # VG_CDR routes as an internal M4 jumper at x > 0 (not in wide_nets), reinforced by direct M4 shunts.
        wide_nets = {'VG_TX': 1.0, 'VIN': 4.0, 'VOUT_CDR': 4.0, 'VOUT_TX': 4.0, 'VSS': 4.0}
        low_r = ('VIN', 'VOUT_TX', 'VOUT_CDR', 'VSS', 'VG_TX', 'VG_CDR')
        trunk_order = ['VG_TX', 'VIN', 'VOUT_CDR', 'VOUT_TX', 'VSS',
                       'ATB_G', 'ATB_OUT', 'BYP_CDR', 'BYP_TX']
    else:
        raise ValueError(variant)

    c = Circuit(name, PORTS, d, rows=rows, wide_nets=wide_nets, low_r=low_r)
    c.trunk_order = trunk_order
    # Keep row 2 <= 417.92 um (tighten resistor/small-NMOS gaps from 2.0 to 1.0 um; >= 0.6 um DRC clean)
    gap_of = {f'R2{k}': 1.0 for k in range(9)}
    gap_of.update({f'RB{k}': 1.0 for k in range(17)})
    gap_of.update({'R10': 1.0, 'RATO': 1.0, 'MN1A': 1.2, 'MN2A': 1.2, 'MTA': 1.2, 'MNENA': 1.2,
                   'MN1B': 1.2, 'MN2B': 1.2, 'MTB': 1.2, 'MNENB': 1.2, 'MB': 1.2, 'MBINTX': 1.2, 'MBINCDR': 1.2})
    if mcg_extra >= 2:
        gap_of.update({'MBYPTX': 1.2, 'MBYPCDR': 1.2})
    c.gap_of = gap_of
    if variant == 'rf':
        c.track_sp = 0.45
        c.row_gap = 0.55
    c.notes = [f'pt_pll_vreg2 r3 ({variant}, split VG_TX/VG_CDR + bypass precharge, MCG={9+mcg_extra}/loop)']
    return c


class PinnedLayout(ck.Layout):
    """Subclass of convkit.Layout that pins exact target top (y_max = target_top + 1.3) and right edge (417.92)
    without modifying convkit.py."""

    def __init__(self, circuit, work, target_top=None, target_right=417.92, **kw):
        super().__init__(circuit, work, **kw)
        self.target_top = target_top
        self.target_right = target_right

    def rect(self, layer, x1, y1, x2, y2):
        xa, xb = min(x1, x2), max(x1, x2)
        ya, yb = min(y1, y2), max(y1, y2)
        # Avoid GF180 MSLOT2.1 (Metal2 > 30 um in BOTH dimensions) on tall 85 um low_r risers:
        # split into 3 parallel 26 um bars with 3.5 um slots (92% width, MSLOT2.1/2.2/2.3 clean).
        if layer == 'metal2' and (xb - xa) > 29.0 and (yb - ya) > 29.0:
            w = xb - xa
            bar = ck.q((w - 7.0) / 3.0)
            for s0, s1 in ((xa, xa + bar), (xa + bar + 3.5, xb - bar - 3.5), (xb - bar, xb)):
                super().rect(layer, s0, ya, s1, yb)
            return
        if layer == 'via2' and (xb - xa) > 29.0:
            # Ensure Via2 height >= 0.28 um (V2.1 + 2*V2.3) when track width is 0.4 um (r3_rf VG_CDR)
            if (yb - ya) < 0.28:
                ym = (ya + yb) / 2.0
                ya, yb = ck.q(ym - 0.14), ck.q(ym + 0.14)
            # Match slotted metal2 bars if this via2 sits inside a slotted 85 um riser
            m2s = [s for s in self.shapes[-6:] if s[0] == 'metal2' and abs(s[2] - (ya - 0.1)) < 50 and s[1] >= xa - 0.5 and s[3] <= xb + 0.5]
            if len(m2s) >= 3:
                for _, s0, _, s1, _, _ in m2s[-3:]:
                    super().rect(layer, s0 + 0.1, ya, s1 - 0.1, yb)
                return
            super().rect(layer, xa, ya, xb, yb)
            return
        super().rect(layer, x1, y1, x2, y2)

    def place(self):
        super().place()
        if self.target_right is not None:
            # Pin rightmost device of row 2 (RATG) so row 2 right edge == target_right exactly!
            row2 = self.rows[2]
            u = row2['units'][-1]
            cur_right = u['ox'] + u['box'][2]
            if cur_right < self.target_right - 1e-4:
                shift = ck.q(self.target_right - cur_right)
                u['ox'] = ck.q(u['ox'] + shift)
                row2['x1'] = ck.q(u['ox'] + u['box'][2])

    def build(self):
        # We want exact top = target_top before ports are emitted!
        # Run a quick trick: monkeypatch nothing — override by temporarily intercepting port paint?
        # Even cleaner: let's inspect natural top by building once, or patch self.cmds!
        super().build()
        natural_top = ck.q(self.bbox[3] - 1.5)
        self.natural_top = natural_top
        if self.target_top is not None:
            delta = ck.q(self.target_top - natural_top)
            if delta < -1e-4:
                raise RuntimeError(f'Natural top {natural_top} exceeds target_top {self.target_top} (delta={delta})!')
            if delta > 1e-4:
                # Extend port trunks and move port labels from natural_top to target_top!
                old_hi = ck.q(natural_top + 1.3)
                new_hi = ck.q(self.target_top + 1.3)
                old_l0, old_l1 = ck.q(natural_top + 0.8), ck.q(natural_top + 1.3)
                new_l0, new_l1 = ck.q(self.target_top + 0.8), ck.q(self.target_top + 1.3)
                new_cmds = []
                i = 0
                while i < len(self.cmds):
                    cmd = self.cmds[i]
                    if cmd.startswith('box values '):
                        toks = cmd.split()
                        x1, y1, x2, y2 = float(toks[2]), float(toks[3]), float(toks[4]), float(toks[5])
                        nxt = self.cmds[i + 1] if i + 1 < len(self.cmds) else ''
                        # Port trunk Metal4 rect ending at old_hi
                        if nxt == 'paint metal4' and abs(y2 - old_hi) < 1e-3:
                            cmd = f'box values {toks[2]} {toks[3]} {toks[4]} {new_hi}'
                        # Port label box at [old_l0, old_l1]
                        elif nxt.startswith('label ') and 'metal4' in nxt and abs(y1 - old_l0) < 1e-3 and abs(y2 - old_l1) < 1e-3:
                            cmd = f'box values {toks[2]} {new_l0} {toks[4]} {new_l1}'
                    new_cmds.append(cmd)
                    i += 1
                self.cmds = new_cmds
                self.bbox[3] = ck.q(self.target_top + 1.5)
                self.report['bbox_um'] = self.bbox
                self.report['area_um2'] = round((self.bbox[2] - self.bbox[0]) * (self.bbox[3] - self.bbox[1]), 1)
                self.report['natural_top_um'] = natural_top
                self.report['pinned_top_um'] = self.target_top
        self._add_low_esr_m4_shunts()
        return self

    def _add_low_esr_m4_shunts(self):
        """Add wide vertical Metal4 shunt bars inside free x>0 corridors connecting VG_TX, VG_CDR, and VSS
        directly between pass gates (Ch 4) and gate/output caps (Ch 0, 1, 2, 3), slashing high-frequency
        gate-cap ESR from ~30-80 ohm down to <3 ohm without touching west trunks or near-supply OBS."""
        # Collect all existing Metal4 obstacles in x > 0 plus antenna diode keepouts
        obs = [(s[1], s[2], s[3], s[4]) for s in self.shapes if s[0] == 'metal4' and s[3] > 0]
        for ad_rec in (self.antenna_diodes or []):
            ax, ay = ad_rec['x'], ad_rec['y']
            h = ad_rec.get('side', 1.0) / 2.0 + 2.5
            obs.append((ax - h, ay - h, ax + h, ay + h))

        # Collect Metal3 tracks per target net: (y1, y2, x1, x2)
        m3_tracks = {'VG_TX': [], 'VG_CDR': [], 'VSS': []}
        for lay, x1, y1, x2, y2, net in self.shapes:
            if lay == 'metal3' and net in m3_tracks and (x2 - x1) > 20.0:
                m3_tracks[net].append((x1, y1, x2, y2))

        # Candidate shunts: (net, preferred_x_center, width)
        specs = [
            ('VSS', 26.0, 12.0),
            ('VG_TX', 55.0, 10.0),
            ('VG_CDR', 94.0, 10.0),
            ('VG_TX', 146.0, 12.0),   # directly under MPA.G (x=105..190)
            ('VSS', 176.0, 12.0),
            ('VSS', 254.0, 10.0),
            ('VG_CDR', 268.0, 12.0),  # in [247.5, 290.8] free highway
            ('VG_CDR', 325.8, 5.0),   # directly under MPB.G (x=305..390), inside [321.7, 330.0] gap!
        ]
        placed = []
        for net, xc, w in specs:
            trks = [t for t in m3_tracks[net] if t[0] <= xc - w / 2 and t[2] >= xc + w / 2]
            if len(trks) < 2:
                continue
            ylo = min(t[1] for t in trks)
            yhi = max(t[3] for t in trks)
            # Search near xc for a completely clear vertical corridor (margin >= 1.2 um from all M4/diode obs)
            chosen = None
            for step in range(0, 20):
                for dx in (0.0,) if step == 0 else (step * 0.5, -step * 0.5):
                    x0 = ck.q(xc + dx - w / 2)
                    x1 = ck.q(xc + dx + w / 2)
                    # Must remain covered by all tracks
                    if not all(t[0] <= x0 and t[2] >= x1 for t in trks):
                        continue
                    # Must not collide with any obstacle (1.2 um clearance) or previously placed shunt (2.0 um)
                    if any(not (x1 + 1.2 <= ox0 or x0 - 1.2 >= ox1 or yhi + 1.2 <= oy0 or ylo - 1.2 >= oy1)
                           for ox0, oy0, ox1, oy1 in obs):
                        continue
                    chosen = (x0, x1)
                    break
                if chosen:
                    break
            if not chosen:
                continue
            x0, x1 = chosen
            self.net = net
            self.rect('metal4', x0, ylo, x1, yhi)
            for tx0, ty0, tx1, ty1 in trks:
                th = ty1 - ty0
                if th >= 0.58:
                    vy0, vy1 = ck.q(ty0 + 0.1), ck.q(ty1 - 0.1)
                else:
                    ym = (ty0 + ty1) / 2.0
                    vy0, vy1 = ck.q(ym - 0.14), ck.q(ym + 0.14)
                self.rect('via3', ck.q(x0 + 0.1), vy0, ck.q(x1 - 0.1), vy1)
            obs.append((x0 - 0.8, ylo - 0.8, x1 + 0.8, yhi + 0.8))
            placed.append(dict(net=net, x=[x0, x1], y=[ylo, yhi], tracks=len(trks)))
        self.net = None
        self.report['low_esr_m4_shunts'] = placed


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for ch in iter(lambda: f.read(1 << 20), b''):
            h.update(ch)
    return h.hexdigest()


def run_macro_parity(ref_gds: Path, cand_gds: Path, out_json: Path):
    cmd = [
        'docker', 'run', '--rm', '--network', 'none', '--cpus', '1', '--memory', '6g',
        '--user', ck.UIDGID, '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
        '-v', f'{PROJ}:/p:ro',
        '-v', f'{cand_gds.parent}:/c:ro',
        '-v', f'{out_json.parent}:/o',
        '--entrypoint', '/bin/bash', ck.ANALOG_IMAGE, '-c',
        f'export LD_LIBRARY_PATH=/foss/tools/klayout PYTHONPATH=/foss/tools/klayout/pymod; '
        f'python3 /p/integration/assembly/macro_parity.py /p/{ref_gds.relative_to(PROJ)} /c/{cand_gds.name} --json /o/{out_json.name}'
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    data = json.loads(out_json.read_text()) if out_json.exists() else dict(error=(r.stdout + r.stderr)[-1000:])
    return r.returncode == 0, data


def run_diode_check(cand_gds: Path):
    cmd = ['python3', str(PROJ / 'verification/diode_lvpwell_check.py'), str(cand_gds)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def run_build(variant, out_root, mcg_extra=2, run_kldrc=True):
    out_root = Path(out_root)
    work = out_root / f'work_{variant}'
    gen = out_root / f'gen_{variant}'
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    gen.mkdir(parents=True, exist_ok=True)

    target_top = 503.75 if variant == 'wired' else 388.95
    ref_gds = PLL_DIR / 'generated' / ('pt_pll_vreg2.gds' if variant == 'wired' else 'pt_pll_vreg2_r1.gds')

    pass_dir = out_root / 'pt_vreg_pass'
    if not (pass_dir / 'pt_vreg_pass.gds').exists():
        print('[pass] Building pt_vreg_pass macro into', pass_dir, flush=True)
        pr = pp.build(pass_dir)
        print('[pass] Built:', pr, flush=True)

    c = circuit_r3(variant=variant, macro_dir=pass_dir, mcg_extra=mcg_extra)
    sch = c.spice(include_macros=False) + '\n' + pp.reference_spice()
    (gen / 'pt_pll_vreg2_layout.spice').write_text('* ' + c.notes[0] + '\n' + sch)

    L = PinnedLayout(c, work, target_top=target_top, target_right=417.92).build()
    print(f'[{variant}] built: natural_top={L.natural_top}, bbox={L.bbox}, channels={L.report["channels"]}, '
          f'row_x1={[round(r["x1"],2) for r in L.rows]}, trunk_x={L.trunk_x}', flush=True)
    L.write()
    print(f'[{variant}] Magic DRC={L.report["drc_count"]}', flush=True)

    lvs_ref_txt = L.lvs_reference(sch)
    (work / f'{c.name}.lvs_sch.spice').write_text(lvs_ref_txt)
    (gen / 'pt_pll_vreg2-lvs-reference.spice').write_text(lvs_ref_txt)
    res = ck.lvs(work, f'{c.name}.lvs.spice', c.name, f'{c.name}.lvs_sch.spice', c.name)
    print(f'[{variant}] LVS={res["final"]} unique={res["match_unique"]}', flush=True)

    gx = flow.export_gds(work, c)
    gx['nat_fix'] = pl.nat_fix(work, c.name)
    print(f'[{variant}] nat_fix={gx["nat_fix"]}', flush=True)

    dst_gds = gen / 'pt_pll_vreg2.gds'
    shutil.copy(work / f'{c.name}.gds', dst_gds)
    shutil.copy(work / f'{c.name}.ext.spice', gen / 'pt_pll_vreg2.ext.spice')
    shutil.copy(work / 'lvs.txt', gen / 'pt_pll_vreg2-lvs.txt')
    if (work / 'lvs-natfix-roundtrip.txt').exists():
        shutil.copy(work / 'lvs-natfix-roundtrip.txt', gen / 'pt_pll_vreg2-lvs-roundtrip.txt')

    # Uniquify subcell names (using 1 CPU)
    gds_uniquify.uniquify(dst_gds, c.name)

    # Macro parity check BEFORE/AFTER uniquify (identical geometry)
    mp_ok, mp_data = run_macro_parity(ref_gds, dst_gds, gen / 'macro_parity.json')
    print(f'[{variant}] macro_parity ok={mp_ok} outline={mp_data.get("outline_ok")} '
          f'pins={mp_data.get("pins_ok")} obs={mp_data.get("obs_near_supply_ok")} '
          f'ref={mp_data.get("ref_bbox_um")} cand={mp_data.get("cand_bbox_um")}', flush=True)

    # INT-37 diode LVPWELL check
    dio_ok, dio_msg = run_diode_check(dst_gds)
    print(f'[{variant}] INT-37 diode check ok={dio_ok}: {dio_msg}', flush=True)

    # KLayout precheck main + antenna DRC (1 thread!)
    pre = None
    if run_kldrc:
        kres = kl_block_drc.run(f'pt_pll_vreg2_r3_{variant}', dst_gds, c.name,
                                out=out_root / 'kldrc', threads=1, do_publish=False)
        pre = dict(clean=kres['clean'], **{k: v.get('total') for k, v in kres['decks'].items()},
                   rules={k: v.get('rules') for k, v in kres['decks'].items()})
        print(f'[{variant}] KLayout precheck: {pre}', flush=True)

    info = dict(
        variant=variant,
        mcg_per_loop=9 + mcg_extra,
        gds_sha256=sha256_file(dst_gds),
        report=L.report,
        lvs=res['final'],
        lvs_unique=res['match_unique'],
        gds_export=gx,
        macro_parity=mp_data,
        diode_lvpwell=dict(ok=dio_ok, msg=dio_msg),
        klayout_precheck=pre,
    )
    (gen / 'build_summary.json').write_text(json.dumps(info, indent=2, default=str) + '\n')
    return info


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('variant', choices=['wired', 'rf', 'both'])
    ap.add_argument('--out', default='/home/ubuntu/svalbard-v6b-vreg2/scratch/v6/vreg2')
    ap.add_argument('--mcg-extra', type=int, default=2)
    ap.add_argument('--no-kldrc', action='store_true')
    args = ap.parse_args()
    targets = ['wired', 'rf'] if args.variant == 'both' else [args.variant]
    for t in targets:
        run_build(t, args.out, mcg_extra=args.mcg_extra, run_kldrc=not args.no_kldrc)
