#!/usr/bin/env python3
"""Build dropin_ap4 pt_lo_obs: exact 4-row ap4 RF/digital stack embedded inside the
exact frozen shipped outline [1.5, 0.0, 201.84, 86.99] with exact 6/6 pin parity,
0 added M4/M5 in 10 um supply halo, and ZERO schematic changes (67/67 devices,
unique read-back LVS vs published lo_obs.lvs.spice).

Floorplan:
  - Bias block (EI, BS, BD, BC, RB; h=39.6 um) at lower-left x=2..40, y=2..42 (below 50.74 halo)
  - Exact 4-row ap4 stack at x=75..170 (completely outside x<=19 supply halo, y=2..70 < 75.15!):
      Row 0 (y=2.0..16.0):  out + tspc  (D1, D2, O1, O2, O3)   [x=74..170]
      Row 1 (y=19.0..32.2): c2c         (CT..C2)                [x=82..165]
      Row 2 (y=36.0..49.2): slave       (ST..SR)                [x=90..155]
      Row 3 (y=53.0..66.2): master      (MT..MR)                [x=90..155, right under LN=118.2, LP=123.0]"""
import json, os, shutil, subprocess, sys
from pathlib import Path

BASE = Path('/home/ubuntu/svalbard-v6b-item7')
TIMING = BASE / 'projects/programmable_transceiver_platform/analog/timing'
GEN = TIMING / 'generated'
ASM = BASE / 'projects/programmable_transceiver_platform/integration/assembly'
WORK = BASE / 'scratch/v6/item7/lo14/dropin_ap4'
ANALOG_IMAGE = 'docker.io/hpretl/iic-osic-tools@sha256:89641950bbf247c522188629992b6271e391e38372ca0f8e3c850480874948a3'
UIDGID = f'{os.getuid()}:{os.getgid()}'

sys.path.insert(0, str(TIMING))
sys.path.insert(0, str(TIMING.parent))
import layout_engine as le
import netlist
import antenna_diodes as ad

le.DIGITAL_IMAGE = ANALOG_IMAGE
le.PDK = '/foss/pdks/gf180mcuD'
snap = le.snap

def docker_magic_4g(work, script, image=ANALOG_IMAGE, timeout=1800):
    work = Path(work).resolve()
    cmd = [
        'docker', 'run', '--rm', '--network', 'none', '--memory', '4g', '--cpus', '2',
        '--user', UIDGID, '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
        '--entrypoint', '/bin/sh', '-v', f'{work}:/work', '-w', '/work', ANALOG_IMAGE,
        '-c', f'export PATH=/foss/tools/bin:$PATH; magic -dnull -noconsole -rcfile /foss/pdks/gf180mcuD/libs.tech/magic/gf180mcuD.magicrc /work/{script}'
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    (work / (script + '.log')).write_text(r.stdout + r.stderr)
    return r

le.docker_magic = docker_magic_4g

def build_dropin_ap4(work):
    work = Path(work)
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    fast_dir = work / 'fast_macros'
    fast_dir.mkdir()
    le.FAST = fast_dir

    shutil.copy(GEN / 'lo_obs.gds', fast_dir / 'shipped_lo_obs.gds')
    (fast_dir / 'get_tspc.tcl').write_text(
        "crashbackups stop\ndrc off\ngds read shipped_lo_obs.gds\nload pt_lo_obs__ct_tspc2\nsave ct_tspc2\nquit -noprompt\n"
    )
    docker_magic_4g(fast_dir, 'get_tspc.tcl')
    (fast_dir / 'shipped_lo_obs.gds').unlink()
    shutil.copy(GEN / 'fast/ct_tspc2.pins.json', fast_dir / 'ct_tspc2.pins.json')
    shutil.copy(GEN / 'fast/ct_tspc2.spice', fast_dir / 'ct_tspc2.spice')

    ports, devices = netlist.load(TIMING / 'lo_obs.spice', 'pt_lo_obs')
    by_name = {d.name: d for d in devices}
    keys = sorted({d.key for d in devices})
    prims = le.build_primitives(work, keys, ANALOG_IMAGE)

    names = [d.name for d in devices]
    g = lambda *pre: [n for n in names if n.startswith(pre)]
    bias   = g('EI_', 'BS', 'BD', 'BC', 'RB')                     # w=37.7, h=39.6 -> x=2..40, y=2..41.6
    out    = g('D1', 'D2', 'O1_', 'O2_', 'O3_')                   # w=95.4, h=14.0 -> x=74..170, y=2..16
    c2c    = g('C2_', 'C1_', 'CP2', 'CY', 'CP1', 'CX', 'CT_')     # w=82.3, h=13.2 -> x=82..165, y=20..33.2
    slave  = g('ST_', 'SA', 'SH', 'S1', 'S2', 'S3', 'S4', 'SR')   # w=64.8, h=13.2 -> x=96..161, y=37..50.2
    master = g('MT_', 'MA', 'MH', 'M1', 'M2', 'M3', 'M4', 'MR')   # w=64.8, h=13.2 -> x=96..161, y=54..67.2

    row_defs = [
        (2.0,  2.0,  bias + ['GAP:34.0'] + out),   # Row 0: bias x=2..40, out x=74..170
        (20.0, 82.0, c2c),                         # Row 1: c2c x=82..165
        (37.0, 96.0, slave),                       # Row 2: slave x=96..161 (SA/SH near x=112..126!)
        (54.0, 96.0, master),                      # Row 3: master x=96..161 (MA/MH near x=112..126, right under LN=118.2, LP=123.0!)
    ]
    clean_rows = [[n for n in r[2] if not n.startswith('GAP:')] for r in row_defs]
    flat_placed = [n for r in clean_rows for n in r]
    assert sorted(flat_placed) == sorted(names)

    def slot(dev):
        p = prims[dev.key]
        x0, _, x1, _ = p.bbox
        nl, nr = len(p.left), len(p.right)
        left = x0 - le.COL_INNER - le.PITCH_COL * (nl - 1) - le.SLOT_GAP / 2
        right = x1 + le.COL_INNER + le.PITCH_COL * (nr - 1) + le.SLOT_GAP / 2
        return left, right

    origin_x = 2.0
    width = 202.34
    top = 86.49
    straps = [
        ('VDD', 5.0), ('VSS', 8.0),
        ('VDD', 45.0), ('VSS', 48.0),
        ('VDD', 85.0), ('VSS', 88.0),
        ('VDD', 125.0), ('VSS', 128.0),
        ('VDD', 165.0), ('VSS', 168.0),
    ]
    FIXED_PIN_X = {'EN': 10.2, 'LN': 118.2, 'LP': 123.0, 'OBS': 133.8}

    L = le.Layout()
    placements = {}
    pin_routes = []
    terminals = []
    pin_info = {d.model: ad.macro_pin_info(le.FAST / f'{d.model}.spice', d.model)
                for d in devices if (le.FAST / f'{d.model}.pins.json').exists()}
    pin_diff = {m: ad.macro_pin_diff(le.FAST / f'{m}.spice', m) for m in pin_info}

    row_nets = []
    for r in clean_rows:
        nets = []
        for n in r:
            for t in by_name[n].nodes:
                if t not in nets:
                    nets.append(t)
        row_nets.append(nets)

    # Compact over-cell tracks on every row!
    # Row 0 (y=2..16):  tracks 3.4..17.5, EN at 46.0 (below 50.74 halo -> 0 antenna diodes!)
    # Row 1 (y=20..33): tracks 21.0..34.5
    # Row 2 (y=37..50): tracks 38.0..51.5 (LP/LN inside Row 2 at ~48..50 -> M5 to pin starts <= 50 < 60.74!)
    # Row 3 (y=54..67): tracks 55.0..68.5 (all x >= 60, completely outside x<=19 supply halo!)
    tracks = {}
    for ri, (y_row, x_start, raw_row) in enumerate(row_defs):
        x_cursor = x_start
        max_top_y = y_row
        for item in raw_row:
            if item.startswith('GAP:'):
                x_cursor += float(item[4:])
                continue
            d = by_name[item]
            p = prims[d.key]
            l, r_ = slot(d)
            cx = snap(x_cursor - l)
            cy = snap(y_row - p.bbox[1])
            placements[item] = (cx, cy)
            max_top_y = max(max_top_y, cy + p.bbox[3])
            x_cursor += r_ - l
        assert x_cursor <= width - 1.0, f"Row {ri} overflow: {x_cursor}"
        print(f"Row {ri}: x=[{x_start:.1f}, {x_cursor:.2f}], y=[{y_row:.1f}, {max_top_y:.2f}]")

        nets = row_nets[ri]
        sig_nets = [n for n in nets if n not in ('VDD', 'VSS')]
        if ri == 0:
            tracks[(0, 'VDD')] = 3.40
            tracks[(0, 'VSS')] = 5.40
            y = 7.00
            for n in sig_nets:
                if n == 'EN': continue
                tracks[(0, n)] = snap(y)
                y += 0.72
            assert y < 19.0, f"Row 0 tracks overflow: {y}"
            tracks[(0, 'EN')] = 46.00
        elif ri == 1:
            tracks[(1, 'VDD')] = 21.00
            tracks[(1, 'VSS')] = 22.80
            y = 24.30
            for n in sig_nets:
                tracks[(1, n)] = snap(y)
                y += 0.72
            assert y < 36.2, f"Row 1 tracks overflow: {y}"
        elif ri == 2:
            tracks[(2, 'VDD')] = 38.00
            tracks[(2, 'VSS')] = 39.80
            y = 41.30
            for n in sig_nets:
                if n in ('LP', 'LN'): continue
                tracks[(2, n)] = snap(y)
                y += 0.72
            tracks[(2, 'LP')] = snap(y + 0.8)
            tracks[(2, 'LN')] = snap(y + 2.4)
            assert tracks[(2, 'LN')] < 53.0, f"Row 2 tracks overflow: {tracks[(2, 'LN')]}"
        else:
            tracks[(3, 'VDD')] = 55.00
            tracks[(3, 'VSS')] = 56.80
            y = 58.30
            for n in sig_nets:
                if n in ('LP', 'LN'): continue
                tracks[(3, n)] = snap(y)
                y += 0.72
            tracks[(3, 'LP')] = snap(y + 0.8)
            tracks[(3, 'LN')] = snap(y + 2.4)
            assert tracks[(3, 'LN')] < 73.5, f"Row 3 tracks overflow: {tracks[(3, 'LN')]}"

        for n in clean_rows[ri]:
            d = by_name[n]
            p = prims[d.key]
            cx, cy = placements[n]
            L.cmds += [f'getcell {p.name} child 0 0 parent {cx} {cy}', f'identify X{n}']
            terms = dict(zip(le.pin_order(d.model), d.nodes))
            for side, pnames in (('L', p.left), ('R', p.right)):
                for k, t in enumerate(pnames):
                    px, py = cx + p.pins[t][0], cy + p.pins[t][1]
                    col = snap(cx + p.bbox[0] - le.COL_INNER - le.PITCH_COL * k if side == 'L'
                               else cx + p.bbox[2] + le.COL_INNER + le.PITCH_COL * k)
                    L.net = terms[t]
                    if d.model in pin_info:
                        pr, ga = pin_info[d.model].get(t, (True, 0.))
                        kind = 'sd' if pr else 'g'
                        dif = pin_diff.get(d.model, {}).get(t, 0.)
                        if pr and dif > 0:
                            if ga > 0:
                                terminals.append((px, py, terms[t], 'g', ga))
                            kind, ga = 'sdA', dif
                    elif d.model.startswith(('nfet', 'pfet')):
                        kind, ga = ('g', d.w * d.l) if t == 'g' else ('sdA', d.w * 0.44 * getattr(d, 'm', 1)) if t in ('d', 's') else ('x', 0.)
                    else:
                        kind, ga = 'x', 0.
                    terminals.append((px, py, terms[t], kind, ga))
                    L.via(px, py, 1, 2)
                    L.hwire('metal2', px, col, py, 0.4)
                    L.via(col, py, 2, 3)
                    pin_routes.append((ri, terms[t], col, py))

    net_rows = {}
    for ri, nets in enumerate(row_nets):
        for n in nets:
            if n not in ('VDD', 'VSS'):
                net_rows.setdefault(n, []).append(ri)
    sig_trunks = sorted({n for n, rs in net_rows.items() if len(rs) > 1 or n in ('EN', 'LN', 'LP')})

    pins_x = {}
    for ri, net, col, py in pin_routes:
        pins_x.setdefault(net, []).append(col)

    want = {}
    for n in sig_trunks:
        ys = [tracks[(ri, n)] for ri in net_rows[n]]
        lo, hi = min(ys), max(ys)
        if n in ('EN', 'LN', 'LP'):
            hi = top - 0.5
        want[n] = (lo, hi)

    trunk_x = {'EN': 10.2, 'LN': 118.2, 'LP': 123.0}
    used_x = list(trunk_x.values()) + [133.8]
    cand_cols = []
    x = 22.0
    while x < width - 2.0:
        if all(abs(x - sx) > le.STRAP_W / 2 + 1.0 for _, sx in straps) and all(abs(x - ux) > 1.2 for ux in used_x):
            cand_cols.append(snap(x))
        x += 1.2

    obs_pref = sum(pins_x['OBS']) / len(pins_x['OBS'])
    obs_jump_x = min(cand_cols, key=lambda c: abs(c - max(22.0, obs_pref)))
    cand_cols = [c for c in cand_cols if abs(c - obs_jump_x) >= 1.2]

    for n in sorted(set(sig_trunks) - set(trunk_x)):
        pref = sum(pins_x[n]) / len(pins_x[n])
        best = min(cand_cols, key=lambda c: abs(c - max(22.0, pref)))
        trunk_x[n] = best
        cand_cols = [c for c in cand_cols if abs(c - best) >= 1.2]
    print("Trunk x:", trunk_x, "obs_jump_x:", obs_jump_x)

    span = {}
    for ri, net, col, py in pin_routes:
        ty = tracks[(ri, net)]
        L.net = net
        L.vwire('metal3', col, py, ty, 0.4)
        L.via(col, ty, 3, 4)
        lo, hi = span.get((ri, net), (col, col))
        span[(ri, net)] = (min(lo, col), max(hi, col))

    for (ri, net), (lo, hi) in span.items():
        ty = tracks[(ri, net)]
        L.net = net
        if net in ('VDD', 'VSS'):
            if ri == 0:
                pw = 1.6
                L.rect('metal4', 1.5, snap(ty - pw / 2), 201.84, snap(ty + pw / 2))
                for sn, sx in straps:
                    if sn != net: continue
                    ky = max(1, int((pw - 0.44) / 0.56 + 1e-9) + 1)
                    for ix in (-0.56, 0.0, 0.56):
                        for iy in range(ky):
                            L.via(snap(sx + ix), snap(ty + (iy - (ky - 1) / 2) * 0.56), 4, 5)
            else:
                pw = 1.2
                L.rect('metal4', 42.0, snap(ty - pw / 2), 201.84, snap(ty + pw / 2))
                for sn, sx in straps:
                    if sn != net or sx < 42.0: continue
                    ky = max(1, int((pw - 0.44) / 0.56 + 1e-9) + 1)
                    for ix in (-0.56, 0.0, 0.56):
                        for iy in range(ky):
                            L.via(snap(sx + ix), snap(ty + (iy - (ky - 1) / 2) * 0.56), 4, 5)
            continue
        if net == 'OBS':
            lo, hi = min(lo, obs_jump_x), max(hi, obs_jump_x)
            L.via(obs_jump_x, ty, 4, 5)
        elif net in trunk_x:
            lo, hi = min(lo, trunk_x[net]), max(hi, trunk_x[net])
            L.via(trunk_x[net], ty, 4, 5)
        if ty >= 50.0:
            assert lo >= 20.0, f"Track {net} at y={ty} enters halo! lo={lo}"
        L.hwire('metal4', lo, hi, ty, le.TRACK_SIG_W)

    # OBS top route -> exact shipped OBS pin stub [133.58, 84.25, 134.02, 86.21]
    L.net = 'OBS'
    L.vwire('metal5', obs_jump_x, tracks[(0, 'OBS')], 84.47, le.TRUNK_SIG_W)
    L.via(obs_jump_x, 84.47, 4, 5)
    L.hwire('metal4', min(obs_jump_x, 133.8), max(obs_jump_x, 133.8), 84.47, le.TRACK_SIG_W)
    L.via(133.8, 84.47, 4, 5)
    L.vwire('metal5', 133.8, 84.47, top - 0.5, le.TRUNK_SIG_W)

    for net, ty_top in (('VDD', 75.65), ('VSS', 76.97)):
        L.net = net
        L.rect('metal4', 1.5, snap(ty_top - 0.5), 201.84, snap(ty_top + 0.5))
        for sn, sx in straps:
            if sn != net: continue
            if sx <= 19.0:
                L.via(sx, ty_top, 4, 5)
            else:
                for ix in (-0.56, 0.0, 0.56):
                    L.via(snap(sx + ix), ty_top, 4, 5)

    for n, sx in straps:
        L.net = n
        L.vwire('metal5', sx, 1.0, top - 0.5, le.STRAP_W)

    for n, xx in trunk_x.items():
        lo, hi = want[n]
        L.net = n
        L.vwire('metal5', xx, lo, hi, le.TRUNK_SIG_W)

    L.net = None

    keepouts, taps = [], []
    for n, (cx, cy) in placements.items():
        b = prims[by_name[n].key].bbox
        keepouts.append((cx + b[0], cy + b[1], cx + b[2], cy + b[3]))
        if by_name[n].model.startswith('nfet'):
            taps.append(keepouts[-1])
    req = ad.requests_from_shapes(L.shapes, terminals)
    dcmds, diodes = ad.plan(req, [s[:5] for s in L.shapes], keepouts, taps=taps)
    print("Antenna diodes needed:", len(diodes))
    L.cmds += dcmds

    for i, prt in enumerate(ports, 1):
        xx = next(sx for n, sx in straps if n == prt) if prt in ('VDD', 'VSS') else FIXED_PIN_X[prt]
        L.cmds += [
            f'box values {snap(xx - 0.2)} {snap(top - 1.0)} {snap(xx + 0.2)} {snap(top - 0.5)}',
            f'label {prt} FreeSans 0.3 0 0 0 c metal5',
            f'port make {i}'
        ]

    cell = 'pt_lo_obs'
    script = ['crashbackups stop', f'load {cell}', 'units microns', 'snap internal'] + L.cmds + ['save', 'quit -noprompt']
    (work / 'layout.tcl').write_text('\n'.join(script) + '\n')
    docker_magic_4g(work, 'layout.tcl')

    (work / 'drc.tcl').write_text('\n'.join([
        'crashbackups stop', f'load {cell}', 'select top cell',
        'drc euclidean on', 'drc style drc(full)', 'drc check', 'drc catchup',
        'set f [open drc-count.txt w]', 'puts $f [drc list count total]', 'close $f',
        'set f [open drc-details.txt w]', 'puts $f [drc listall why]', 'close $f', 'quit -noprompt'
    ]) + '\n')
    docker_magic_4g(work, 'drc.tcl')
    drc_count = (work / 'drc-count.txt').read_text().strip()
    print("Magic DRC:", drc_count)

    (work / 'gdsx.tcl').write_text(f'crashbackups stop\nload {cell}\ncif ostyle gdsii\ngds write lo_obs_dropin.gds\nquit -noprompt\n')
    docker_magic_4g(work, 'gdsx.tcl')

    (work / 'prefix_gds.py').write_text(
        'import klayout.db as db\n'
        'ly = db.Layout()\n'
        'ly.read("/work/lo_obs_dropin.gds")\n'
        'for c in ly.each_cell():\n'
        '    if c.name != "pt_lo_obs" and not c.name.startswith("pt_lo_obs__"):\n'
        '        c.name = "pt_lo_obs__" + c.name\n'
        'ly.write("/work/lo_obs_v6.gds")\n'
    )
    subprocess.run([
        'docker', 'run', '--rm', '--network', 'none', '--memory', '4g', '--cpus', '2',
        '--user', UIDGID, '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
        '-v', f'{work}:/work', '--entrypoint', 'bash', ANALOG_IMAGE, '-c',
        'export PYTHONPATH=/foss/tools/klayout/pymod:$PYTHONPATH; python3 /work/prefix_gds.py'
    ], check=True)

    subprocess.run([
        'docker', 'run', '--rm', '--network', 'none', '--memory', '4g', '--cpus', '2',
        '--user', UIDGID, '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
        '-v', f'{GEN}:/gen:ro', '-v', f'{ASM}:/asm:ro', '-v', f'{work}:/work',
        '--entrypoint', 'bash', ANALOG_IMAGE, '-c',
        'export PYTHONPATH=/foss/tools/klayout/pymod:$PYTHONPATH; python3 /asm/macro_parity.py /gen/lo_obs.gds /work/lo_obs_v6.gds --cell pt_lo_obs --halo 10.0 --json /work/macro_parity.json'
    ], capture_output=True, text=True)
    mp_res = json.loads((work / 'macro_parity.json').read_text())
    print("macro_parity ok:", mp_res['ok'], "outline_ok:", mp_res['outline_ok'], "pins_ok:", mp_res['pins_ok'], "obs_near_supply_ok:", mp_res['obs_near_supply_ok'])

    # Read-back LVS vs exact published lo_obs.lvs.spice!
    shutil.copy(GEN / 'lo_obs.lvs.spice', work / 'ref.lvs.spice')
    (work / 'rb_lvs.tcl').write_text(f"crashbackups stop\ndrc off\ngds read lo_obs_v6.gds\nload {cell}\nselect top cell\nextract all\next2spice lvs\next2spice -o rb.lvs.spice\nquit -noprompt\n")
    docker_magic_4g(work, 'rb_lvs.tcl')
    subprocess.run([
        'docker', 'run', '--rm', '--network', 'none', '--memory', '4g', '--cpus', '2',
        '--user', UIDGID, '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
        '-v', f'{work}:/work', '-w', '/work',
        '--entrypoint', '/bin/sh', ANALOG_IMAGE, '-c',
        'export PATH=/foss/tools/bin:$PATH; netgen -batch lvs "rb.lvs.spice pt_lo_obs" "ref.lvs.spice pt_lo_obs" /foss/pdks/gf180mcuD/libs.tech/netgen/gf180mcuD_setup.tcl rb_lvs.txt > netgen.log 2>&1'
    ], capture_output=True, text=True)
    lvs_txt = (work / 'rb_lvs.txt').read_text(errors='replace')
    print("Read-back LVS:", [l.strip() for l in lvs_txt.splitlines() if 'Final result' in l])

if __name__ == '__main__':
    build_dropin_ap4(WORK)
