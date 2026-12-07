#!/usr/bin/env python3
"""Assemble full v5 pt_lc_qvco5_core and pt_lc_qvco5 GDS from verified rf_v5s + untouched v4 auxf5 + pt_spiral_ind.
Runs:
  1. top() -> Magic DRC + Netgen LVS on pt_lc_qvco5_core
  2. asm() -> Magic DRC + GDS export + fill_markers (IND_MK 151/5, PMNDMY 152/5) + diode_lvpwell_fix
  3. KLayout DRC (sak-drc.sh -k)
  4. Read-back LVS (flat pt_lc_qvco5 with documented spiral shorts + hierarchical pt_lc_qvco5_core)
  5. diode_lvpwell_check.py
  6. Strict 0.000 um Parity + M4/M5 OBS diff vs v4 pt_lc_qvco5.gds
  7. Fillcheck (synthetic fill-exclusion verification matching pt_lc_qvco5-fillcheck.json)
"""
import hashlib, json, os, re, shutil, subprocess, sys
from pathlib import Path

REPO = Path('/home/ubuntu/svalbard-v5b-qvco')
TIMING = REPO / 'projects/programmable_transceiver_platform/analog/timing'
GEN_LCVCO = TIMING / 'generated/lcvco'
sys.path.insert(0, str(TIMING))
sys.path.insert(0, str(TIMING / 'lcvco'))
sys.path.insert(0, str(REPO / 'scratch/v5/lo04'))
import timing_flow as tf
import rfstrip as R
import qvco_rf_layout as qrl
import build_v5b as bv5
import check_parity_obs as cpo

OUT = REPO / 'scratch/v5/lo04/final_build'
RFW = REPO / 'scratch/v5/lo04/work_v5/rf_v5s'
V4_AUX = Path('/home/ubuntu/svalbard/scratch/lo/r4_qvco2/auxf5')
V4_ASM = Path('/home/ubuntu/svalbard/scratch/lo/r4_qvco2/asmr9')
V4_GDS = GEN_LCVCO / 'pt_lc_qvco5.gds'

def run_magic(work, script, timeout=1800):
    return bv5.run_magic(work, script, timeout=timeout)

def run_netgen(work, c1, cell1, c2, cell2, out='lvs.txt'):
    return bv5.run_netgen(work, c1, cell1, c2, cell2, out=out)

def build_top():
    # Update bv5.D to exact v5s parameters for ref_netlist()
    bv5.D.update(json.loads((RFW / 'params.json').read_text()))
    work = OUT / 'top_v5'
    if work.exists(): shutil.rmtree(work)
    work.mkdir(parents=True)
    # Copy RF mag files + untouched v4 aux mag files (read-only copy from V4_AUX)
    for f in list(RFW.glob('*.mag')) + list(V4_AUX.glob('*.mag')):
        if 'flat' in f.name or '_fc' in f.name: continue
        shutil.copy(f, work / f.name)
    info = json.loads((RFW / 'info.json').read_text())
    ax = json.loads((V4_AUX / 'result.json').read_text())
    aw, ah = ax['size_um']
    OXQ = bv5.OXQ
    STRAPS = bv5.STRAPS
    AUX = qrl.AUX
    AUX_PORTS = qrl.AUX_PORTS
    AUX_ONLY = qrl.AUX_ONLY
    TOP = qrl.TOP
    TOP_PORTS = qrl.TOP_PORTS
    EDGE_W = qrl.EDGE_W
    TANK_GAP = 3.0
    AUX_X = round(80.0 - aw / 2, 1) if aw > 200 else 6.0

    # Build pt_lc_qvco5_core layout (identical channel/tracks/pins to v4!)
    L = bv5.XF()
    L.auto_port = False
    for core, tap in (('I', ('IP', 'IN')), ('Q', ('QP', 'QN'))):
        bus = info[core]['bus']
        for net in tap:
            x = bus[net][0]
            gxx = x if core == 'I' else OXQ - x
            L.rect('metal4', gxx - 0.8, -2.0, gxx + 0.8, info[core]['rows']['N'] + 1.0)
    pts = {}
    def add(net, x, lay, w): pts.setdefault(net, []).append((x, lay, w))
    for core in ('I', 'Q'):
        gx = (lambda x: x) if core == 'I' else (lambda x: OXQ - x)
        for k, (x, w) in STRAPS.items():
            net = {'VT': 'VTUNE', 'TS': None, 'VDDC': 'VDDC' + core, 'IBIAS': 'TAILG'}.get(k, k)
            if net: add(net, gx(x), 4, w)
        for k, b in enumerate(('B0', 'B1', 'B2', 'B3')):
            add('BAND%d' % k, gx(0.8 * (k + 1)), 3, 0.4)
    for core, tap in (('I', ('IP', 'IN')), ('Q', ('QP', 'QN'))):
        bus = info[core]['bus']
        for net in tap:
            x = bus[net][0]
            pts.setdefault(net, []).append((x if core == 'I' else OXQ - x, 4, 1.6))

    nets_aux = {n: x for n, x in ax['trunk_x'].items() if n in AUX_PORTS}
    pw = {'VDD': [x for n, x in ax['straps'] if n == 'VDD'], 'VSS': [x for n, x in ax['straps'] if n == 'VSS']}
    order = ['VSS', 'VDD', 'VTUNE', 'TAILG', 'CMLSEL', 'VDDCI', 'VDDCQ', 'IP', 'IN', 'QP', 'QN'] + list(AUX_ONLY)
    widths = {'VSS': 2.0, 'VDD': 2.0, 'VDDCI': 0.8, 'VDDCQ': 0.8}
    y = -3.0
    ytr = {}
    for n in ['BAND0', 'BAND1', 'BAND2', 'BAND3']:
        ytr[n] = y; y -= 0.9
    y -= 0.6
    for n in order:
        w = widths.get(n, 0.6)
        y -= w / 2
        ytr[n] = y
        y -= w / 2 + (TANK_GAP if n in ('VDDCQ', 'IP', 'IN', 'QP', 'QN') else 0.6)
    aux_top = y - 3.0
    ay = aux_top - ah
    L.cmds += [f'getcell pt_lc_qvco_rf child 0 0 parent 0 0', f'getcell {AUX} child 0 0 parent {AUX_X} {R.s(ay)}']
    for n in ['BAND0', 'BAND1', 'BAND2', 'BAND3']:
        xs = [x for x, lay, w in pts[n]]
        yt = ytr[n]
        L.rect('metal2', min(xs) - 0.2, yt - 0.2, max(xs) + 0.2, yt + 0.2)
        for x in xs:
            L.rect('metal3', x - 0.2, yt - 0.2, x + 0.2, -1.8)
            L.rect('via2', x - 0.14, yt - 0.14, x + 0.14, yt + 0.14)
        L.rect('metal2', EDGE_W, yt - 0.2, min(xs), yt + 0.2)
        L.rect('metal3', EDGE_W, yt - 0.2, EDGE_W + 1.0, yt + 0.2)
        L.rect('via2', EDGE_W + 0.36, yt - 0.14, EDGE_W + 0.64, yt + 0.14)
        L.label(n, 'metal3', EDGE_W + 0.5, yt, TOP_PORTS.index(n) + 1)
    for n in order:
        w = widths.get(n, 0.6)
        yt = ytr[n]
        xs = []
        for x, lay, pwid in pts.get(n, []):
            vw = 1.6 if n in ('IP', 'IN', 'QP', 'QN') else 0.8 if n in ('VDD', 'VSS') else 0.5
            L.rect('metal5', x - vw / 2, yt - w / 2, x + vw / 2, -1.6)
            L.rect('metal4', x - vw / 2, -2.6, x + vw / 2, -1.6)
            L.varea(4, x - vw / 2 + 0.07, -2.53, x + vw / 2 - 0.07, -1.67)
            L.varea(4, x - vw / 2 + 0.07, yt - w / 2 + 0.07, x + vw / 2 - 0.07, yt + w / 2 - 0.07)
            xs.append(x)
        ap = [nets_aux[n] + AUX_X] if n in nets_aux else []
        if n in pw:
            ap = [x + AUX_X for x in pw[n]]
        if n in ('VDDCI', 'VDDCQ', 'IP', 'IN', 'QP', 'QN', 'VTUNE', 'TAILG', 'CMLSEL', 'VDD', 'VSS') + AUX_ONLY:
            for x in ap:
                vw = 2.0 if n in ('VDD', 'VSS') else 0.5
                L.rect('metal5', x - vw / 2, aux_top - 1.0, x + vw / 2, yt + w / 2)
                L.varea(4, x - vw / 2 + 0.07, yt - w / 2 + 0.07, x + vw / 2 - 0.07, yt + w / 2 - 0.07)
                xs.append(x)
        if n in ('IP', 'IN', 'QP', 'QN'):
            allx = [x for m in ('IP', 'IN', 'QP', 'QN') for x, _, _ in pts.get(m, [])] + \
                   [nets_aux[m] + AUX_X for m in ('IP', 'IN', 'QP', 'QN') if m in nets_aux]
            xs = xs + [min(allx), max(allx)]
        if n in TOP_PORTS:
            L.rect('metal4', EDGE_W, yt - w / 2, max(xs) + 1.2, yt + w / 2)
            L.label(n, 'metal4', EDGE_W + 0.5, yt, TOP_PORTS.index(n) + 1)
        else:
            L.rect('metal4', min(xs) - 1.2, yt - w / 2, max(xs) + 1.2, yt + w / 2)
            L.label(n, 'metal4', min(xs), yt, None)

    (work / 'layout.tcl').write_text(R.magic_script(TOP, L.cmds))
    run_magic(work, 'layout.tcl')
    (work / 'drc.tcl').write_text(R.drc_script(TOP))
    run_magic(work, 'drc.tcl')
    drc = (work / 'drc-count.txt').read_text()
    ext = ['crashbackups stop', f'load {TOP}', 'select top cell', 'extract all', 'ext2spice lvs',
           f'ext2spice -o {TOP}.lvs.spice', 'quit -noprompt']
    (work / 'ext.tcl').write_text('\n'.join(ext) + '\n')
    run_magic(work, 'ext.tcl')

    # Generate core reference netlist
    rf = bv5.ref_netlist(split=False)
    body = [ln for ln in rf.splitlines() if ln.startswith('X')]
    ren = {'B0': 'BAND0', 'B1': 'BAND1', 'B2': 'BAND2', 'B3': 'BAND3', 'IBIAS': 'TAILG'}
    out_lines = [' '.join(ren.get(x, x) for x in ln.split()) for ln in body]
    sch = (V4_AUX / 'schematic.spice').read_text().splitlines()
    for ln in sch:
        if ln.startswith(('X', 'D')):
            tok = ln.split()
            nets = []
            for x in tok[1:]:
                if '=' in x or x.endswith(('fet_03v3', 'noshield', 'ppolyf_u_1k', 'diode_nd2ps_03v3', '_b')):
                    nets.append(x)
                elif x in AUX_PORTS:
                    nets.append(x)
                else:
                    nets.append('aux_' + x.replace('.', '_'))
            out_lines.append(tok[0] + 'A ' + ' '.join(nets))
    (work / 'ref.spice').write_text(f".subckt {TOP} {' '.join(TOP_PORTS)}\n" + '\n'.join(out_lines) + '\n.ends\n')
    lvs = run_netgen(work, f'{TOP}.lvs.spice', TOP, 'ref.spice', TOP)
    res = dict(rftag='v5s', auxtag='f5', edge='west', drc=drc[:600], lvs=lvs,
               aux_y=ay, aux_top=aux_top, tracks=ytr, height=info['I']['bank']['top'] + 6.0 - ay)
    (work / 'result.json').write_text(json.dumps(res, indent=1, default=str))
    print("=== CORE TOP ===", json.dumps(dict(drc=drc.strip()[:100], lvs=lvs, aux_y=ay, height=res['height'])))
    return work, info, ax

def build_asm(cw, info, ax):
    ASM = qrl.ASM
    TOP = qrl.TOP
    OXQ = bv5.OXQ
    SPIRAL_DOUT = 290.0
    SPIRAL_GAP = 8.0
    hd = SPIRAL_DOUT / 2
    work = OUT / 'asm_v5'
    if work.exists(): shutil.rmtree(work)
    work.mkdir(parents=True)
    for f in cw.glob('*.mag'):
        shutil.copy(f, work / f.name)
    shutil.copy(V4_ASM / 'pt_spiral_ind.mag', work / 'pt_spiral_ind.mag')

    L = bv5.XF()
    L.cmds += [f'getcell {TOP} child 0 0 parent 0 0']
    feeds = {}
    for core, (ox, sx) in (('I', (0.0, 1)), ('Q', (OXQ, -1))):
        L.ox, L.sx = ox, sx
        d = info[core]
        P, N = core + 'P', core + 'N'
        nj = d['njoin']
        sy = (nj[0] + nj[1]) / 2
        sxp = -(hd + 36.0 + SPIRAL_GAP)
        gx = ox + sx * sxp
        L.cmds += [f'getcell pt_spiral_ind {"270" if sx > 0 else "90v"} child 0 0 parent {R.s(gx)} {R.s(sy)}']
        xa, ya = sxp + hd - 12.5, sy - hd - 7.5
        xb, yb = sxp + hd + 20.0, sy
        p1 = min(d['bus'][P])
        L.rect('metal5', xa - 5.0, ya - 5.0, p1, ya + 5.0)
        L.rect('metal5', xb - 4.0, nj[0], min(d['bus'][N]), nj[1])
        feeds[core] = dict(A=[ox + sx * xa, ya], B=[ox + sx * xb, yb], A_len_um=p1 - xa, B_len_um=min(d['bus'][N]) - xb)
    L.ox, L.sx = 0.0, 1
    for net, layer, x, y, port in qrl.core_ports(cw / f'{TOP}.mag'):
        # Paint 0.2x0.2 um patch of matching layer strictly inside existing core pin metal so Magic 8.3.678
        # binds the top-level port label directly to metal3/metal4 (0.000 um^2 flattened metal XOR!)
        L.rect(layer, x - 0.1, y - 0.1, x + 0.1, y + 0.1)
        L.label(net, layer, x, y, port)
    (work / 'layout.tcl').write_text(R.magic_script(ASM, L.cmds))
    run_magic(work, 'layout.tcl')
    (work / 'drc.tcl').write_text(R.drc_script(ASM))
    run_magic(work, 'drc.tcl')
    drc = (work / 'drc-count.txt').read_text()
    print("=== ASM MAGIC DRC ===", drc.strip()[:300])

    # Export GDS using ANALOG_IMAGE Magic (preserves HRES 62/0 on ppolyf_u_1k!)
    (work / 'gdsx.tcl').write_text(f'crashbackups stop\nload {ASM}\ncif ostyle gdsii\ngds write {ASM}.a.gds\nquit -noprompt\n')
    run_magic(work, 'gdsx.tcl')

    # Add fill keep-out markers (IND_MK 151/5, PMNDMY 152/5) — exact v4 geometry!
    aux_x = round(80.0 - ax['size_um'][0] / 2, 1) if ax['size_um'][0] > 200 else 6.0
    marks = qrl.fill_markers(work, cell=ASM,
                             tankx=[ax['trunk_x'][n] + aux_x for n in ('IP', 'IN', 'QP', 'QN') if n in ax['trunk_x']],
                             stubs=[feeds[c]['A'] for c in feeds])
    print("=== FILL MARKERS ===", json.dumps(dict(bbox_um=marks['bbox_um'], area_mm2=marks['area_mm2'])))

    # Apply publish-time diode_lvpwell_fix (INT-37) — produces final pt_lc_qvco5.gds!
    sys.path.insert(0, str(REPO / 'projects/programmable_transceiver_platform/verification'))
    import diode_lvpwell_fix as dlf
    dlf_out = dlf.run(work / f'{ASM}.a.gds', work / f'{ASM}.gds', ASM)
    print("=== DIODE LVPWELL FIX ===", dlf_out.strip())
    # Copy fixed GDS back over .a.gds for KLayout DRC & Readback LVS so we verify the EXACT shippable GDS!
    shutil.copy(work / f'{ASM}.gds', work / f'{ASM}.a.gds')

    # KLayout DRC (sak-drc.sh -k)
    kl = tf.klayout_drc(work, ASM)
    print("=== KLAYOUT DRC ===", json.dumps(kl))

    # Read-back LVS (exact same flat + hierarchical checks as qvco_rf_layout.asm_lvs!)
    rb = work / 'readback'
    if rb.exists(): shutil.rmtree(rb)
    rb.mkdir()
    shutil.copy(work / f'{ASM}.gds', rb / f'{ASM}.gds')
    (rb / 'rb.tcl').write_text('\n'.join([
        'crashbackups stop', 'gds flatglob *$$*', 'gds noduplicates true', f'gds read {ASM}.gds', f'load {ASM}',
        f'flatten {ASM}_rb', f'load {ASM}_rb',
        'select top cell', 'extract do aliases', 'extract all', 'ext2spice lvs', 'ext2spice short voltage',
        f'ext2spice -o {ASM}.rb.spice', 'quit -noprompt']) + '\n')
    run_magic(rb, 'rb.tcl')
    t = (rb / f'{ASM}.rb.spice').read_text()
    shorts = re.findall(r'^V\d+ (\S+) (\S+) 0\.0$', t, re.M)
    t = re.sub(r'^V(\d+) (\S+) (\S+) 0\.0$', r'RSH\1 \2 \3 1m', t, flags=re.M)
    (rb / f'{ASM}.rbr.spice').write_text(t)
    cnt = lambda n: len(re.findall(rf'(?<=\s){n}(?=\s)', t))
    main = (max(('IP', 'IN'), key=cnt), max(('QP', 'QN'), key=cnt))
    (rb / 'ref.spice').write_text(qrl.lvs_ref(cw / 'ref.spice', main))
    lvs = run_netgen(rb, f'{ASM}.rbr.spice', ASM + '_rb', 'ref.spice', ASM)
    lvs['port_shorts_found_by_magic'] = sorted(sorted(x) for x in shorts)
    lvs['unique_match'] = bool(lvs['unique_match'] and lvs['port_shorts_found_by_magic'] == [['IN', 'IP'], ['QN', 'QP']])

    (rb / 'rbh.tcl').write_text('\n'.join([
        'crashbackups stop', 'gds flatglob *$$*', 'gds noduplicates true', f'gds read {ASM}.gds', f'load {ASM}',
        'select top cell', 'extract all', 'ext2spice lvs', f'ext2spice -o {ASM}.rbh.spice', 'quit -noprompt']) + '\n')
    run_magic(rb, 'rbh.tcl')
    (rb / 'coreref.spice').write_text((cw / 'ref.spice').read_text())
    core_lvs = run_netgen(rb, f'{ASM}.rbh.spice', TOP, 'coreref.spice', TOP, out='lvs_core.txt')
    rb_lvs = dict(lvs, core_ref=str(cw / 'ref.spice'), core_lvs=core_lvs,
                  note='reference = the core LVS netlist (ref.spice: qvco5.spice core + antenna diodes), not qvco5.spice itself')
    rb_lvs['unique_match'] = bool(lvs['unique_match'] and core_lvs['unique_match'])
    print("=== READBACK LVS ===", json.dumps(rb_lvs, indent=1))

    # Strict 0.000 um Parity + M4/M5 OBS Diff vs v4 pt_lc_qvco5.gds
    parity = cpo.check(V4_GDS, work / f'{ASM}.gds', work / 'parity_obs_diff.json')
    print("=== PARITY + M4/M5 OBS DIFF ALL_PASS ===", parity['ALL_PASS'])

    # diode_lvpwell_check.py
    dchk = subprocess.run(['python3', str(REPO / 'projects/programmable_transceiver_platform/verification/diode_lvpwell_check.py'),
                           str(work / f'{ASM}.gds')], capture_output=True, text=True)
    print("=== DIODE LVPWELL CHECK ===\n", dchk.stdout, dchk.stderr)

    # Save asm summary JSON
    out = dict(magic_drc=drc, klayout=kl, feeds=feeds, fill_markers=marks, readback_lvs=rb_lvs,
               gds_sha256=hashlib.sha256((work / f'{ASM}.gds').read_bytes()).hexdigest())
    (work / 'result.json').write_text(json.dumps(out, indent=1, default=str))
    return work, out

if __name__ == '__main__':
    cw, info, ax = build_top()
    build_asm(cw, info, ax)
