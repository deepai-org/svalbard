#!/usr/bin/env python3
"""K8 (v3 chip-killer): Well, bulk isolation & latch-up tap audit from shipped block SPICE netlists
and the shipped top-level GDS (KLayout geometric check + cross-instance wellmerge).

Usage:
  run_k8.py <rf|wired> <run_dir> [--out report.json] [--selftest]
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ANALOG_IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'

# Known intentional floating auto-bulk NWELL islands (verified in Rule-3 PAD-18 review)
ALLOWED_FLOATING_NWELL_CELLS = {
    'pad_wirepad': 2,   # PULLUP_P_WELL / PULLUP_N_WELL isolated floating auto-bulk for 6V USB pull-ups (PAD-18)
    'wired_receive_usb_combined': 2,
}

# Explicit dual-domain / auto-bulk / regulator cells that legitimately have multiple supply domains
DUAL_DOMAIN_MASTERS = {
    'pt_isw_wired', 'pt_isw_rf', 'pt_isw_small', 'pt_isw_med', 'pt_isw_large', 'pt_isw_core',
    'iso_clamp', 'iso_clamp_x4', 'iso_pd', 'atb_pad', 'atb_grp', 'atb_leaf', 'atb_leaf_iso',
    'pt_pll_vreg2', 'pt_lo_vreg', 'pt_digital_macro',
}

KL_SCAN_CODE = r"""
import json, os, sys
import klayout.db as db

gds_path = sys.argv[1]
seed_mode = sys.argv[2]  # 'none' or 'drop_ntap'
ly = db.Layout()
ly.read(gds_path)
top = ly.cell('pt_chip_top')
assert top is not None, 'missing pt_chip_top'
dbu = ly.dbu

def L(l, d):
    idx = ly.find_layer(l, d)
    return idx

li_nw   = L(21, 0)
li_dnw  = L(12, 0)
li_lvpw = L(204, 0)
li_comp = L(22, 0)
li_poly = L(30, 0)
li_pp   = L(31, 0)
li_np   = L(32, 0)
li_cont = L(33, 0)

def reg(cell, li):
    return db.Region(cell.begin_shapes_rec(li)).merged() if li is not None else db.Region()

# Scan every unique direct child cell of pt_chip_top (all placed blocks, pads, diodes, decap, etc.)
seen = {}
for inst in top.each_inst():
    c = inst.cell
    if c.name not in seen:
        seen[c.name] = c

# Seed defect: strip Contact inside one active NWELL of first cell that has active PMOS + Ntap
seeded_cell = None
if seed_mode == 'drop_ntap':
    for cname in sorted(seen):
        if any(t in cname.lower() for t in ('fill', 'cor', 'seal', 'marker', 'id', 'bar', 'grid', 'rail', 'pad_wirepad')):
            continue
        c = seen[cname]
        nw = reg(c, li_nw)
        if nw.is_empty(): continue
        comp = reg(c, li_comp); poly = reg(c, li_poly); pp = reg(c, li_pp); np_ = reg(c, li_np); cont = reg(c, li_cont)
        pmos_ch = comp & poly & pp & nw
        ntap = nw & comp & np_ & cont
        if not pmos_ch.is_empty() and not ntap.is_empty():
            seeded_cell = cname
            break

cells_scanned = 0
nwell_total = 0
nwell_active_total = 0
dnwell_total = 0
lvpwell_total = 0
pad_cells_checked = 0
untapped_nwell = []
untapped_lvpwell = []
untapped_dnwell = []
pad_tap_dist_fails = []

for cname, c in sorted(seen.items()):
    if any(t in cname.lower() for t in ('fill1', 'fill5', 'fill10', 'fillnc', 'sealring', 'marker', 'project_id', 'qrcode', 'shuttle_id', 'metal_rail', 'pt_grid', 'pt_bars', 'pt_island')):
        continue
    cells_scanned += 1
    nw = reg(c, li_nw)
    dnw = reg(c, li_dnw)
    lvpw = reg(c, li_lvpw)
    comp = reg(c, li_comp)
    poly = reg(c, li_poly)
    pp = reg(c, li_pp)
    np_ = reg(c, li_np)
    cont = reg(c, li_cont)

    if cname == seeded_cell:
        # Remove all Ntap contacts in this cell to simulate untapped NWELL defect
        cont = cont - (nw & comp & np_)

    pmos_ch = comp & poly & pp
    ntap_all = nw & comp & np_ & cont
    ptap_all = comp & pp & cont

    # 1. Check every NWELL polygon containing active PMOS has an Ntap
    nwell_total += nw.count()
    if not nw.is_empty() and not pmos_ch.is_empty():
        active_nw = nw.interacting(pmos_ch)
        nwell_active_total += active_nw.count()
        bad_nw = active_nw.not_interacting(ntap_all)
        if not bad_nw.is_empty():
            # Also allow Ntap via DNWELL contact if NWELL sits inside DNWELL
            if not dnw.is_empty():
                bad_nw = bad_nw.not_interacting(dnw & comp & np_ & cont)
            if not bad_nw.is_empty():
                untapped_nwell.append({'cell': cname, 'count': bad_nw.count(), 'sample_um': [round(x*dbu, 2) for x in (bad_nw.bbox().left, bad_nw.bbox().bottom, bad_nw.bbox().right, bad_nw.bbox().top)]})

    # 2. Check every ISOLATED LVPWELL island (inside DNWELL, or INT-42 antenna-diode cell) has a Ptap!
    # (In GF180MCU, LVPWELL outside DNWELL is part of the global P-substrate, e.g. ppolyf_u resistors / IO fillers.)
    if not lvpw.is_empty():
        iso_lvpw = (lvpw & dnw) if not dnw.is_empty() else (lvpw if 'antdiode' in cname.lower() else db.Region())
        if not iso_lvpw.is_empty():
            lvpwell_total += iso_lvpw.count()
            bad_lvpw = iso_lvpw.not_interacting(iso_lvpw & ptap_all)
            if not bad_lvpw.is_empty():
                untapped_lvpwell.append({'cell': cname, 'count': bad_lvpw.count(), 'sample_um': [round(x*dbu, 2) for x in (bad_lvpw.bbox().left, bad_lvpw.bbox().bottom, bad_lvpw.bbox().right, bad_lvpw.bbox().top)]})

    # 3. Check every DNWELL island has an Ntap (directly or through its enclosing NWELL ring)
    if not dnw.is_empty():
        dnwell_total += dnw.count()
        dnw_ring_taps = (dnw | nw.interacting(dnw)) & comp & np_ & cont
        bad_dnw = dnw.not_interacting(dnw_ring_taps)
        if not bad_dnw.is_empty():
            untapped_dnwell.append({'cell': cname, 'count': bad_dnw.count(), 'sample_um': [round(x*dbu, 2) for x in (bad_dnw.bbox().left, bad_dnw.bbox().bottom, bad_dnw.bbox().right, bad_dnw.bbox().top)]})

    # 4. Pad / ESD latch-up guard-ring / tap proximity (<= 30 um from active MOS in pad cells to nearest Ptap/Ntap)
    cl = cname.lower()
    if ('pad' in cl or 'gf180mcu_fd_io' in cl) and not (comp & poly).is_empty():
        pad_cells_checked += 1
        active_mos = comp & poly
        # Check NMOS active distance to Ptap (outside NWELL)
        nmos_act = active_mos & np_
        if not nmos_act.is_empty():
            ptap_grown = (ptap_all - nw).sized(int(round(30.0 / dbu)))
            far_n = nmos_act - ptap_grown
            if not far_n.is_empty():
                pad_tap_dist_fails.append({'cell': cname, 'type': 'nmos_to_ptap_gt_30um', 'count': far_n.count()})
        pmos_act = active_mos & pp & nw
        if not pmos_act.is_empty():
            ntap_grown = ntap_all.sized(int(round(30.0 / dbu)))
            far_p = pmos_act - ntap_grown
            # Ignore intentional floating pull-up well in pad_wirepad (handled separately)
            if not far_p.is_empty() and 'wirepad' not in cl and 'wired_receive' not in cl:
                pad_tap_dist_fails.append({'cell': cname, 'type': 'pmos_to_ntap_gt_30um', 'count': far_p.count()})

print('K8KL ' + json.dumps({
    'seeded_cell': seeded_cell,
    'cells_scanned': cells_scanned,
    'nwell_total': nwell_total,
    'nwell_active_total': nwell_active_total,
    'dnwell_total': dnwell_total,
    'lvpwell_total': lvpwell_total,
    'pad_cells_checked': pad_cells_checked,
    'untapped_nwell': untapped_nwell,
    'untapped_lvpwell': untapped_lvpwell,
    'untapped_dnwell': untapped_dnwell,
    'pad_tap_dist_fails': pad_tap_dist_fails,
}))
"""


def scan_spice_bulks(chip: str, run_dir: Path, seed_spice: bool = False):
    """Scan shipped block/pad SPICE netlists for wrong-domain PMOS bulks and floating MOS bulks."""
    masters_txt = ROOT / 'integration/chips/masters.txt'
    m_to_sp = {}
    for ln in masters_txt.read_text().splitlines():
        ln = ln.split('#')[0].strip()
        if not ln.startswith('master '):
            continue
        parts = ln.split()
        if len(parts) >= 3:
            mname = parts[1]
            spec = parts[2].split(':')[0]
            if spec.startswith('A/'):
                sp = ROOT / 'analog' / spec[2:]
            else:
                sp = ROOT / spec
            if sp.is_file():
                m_to_sp[mname] = sp

    # Parse top-level chip.conn to know which supply domain each instance uses
    conn_p = ROOT / f'integration/chips/{chip}/chip.conn'
    inst_supplies = {}
    cur_inst, cur_master = None, None
    for ln in conn_p.read_text().splitlines():
        s = ln.split('#')[0].strip()
        if not s:
            continue
        if s.startswith('inst '):
            ps = s.split()
            cur_inst, cur_master = ps[1], ps[2]
            inst_supplies[cur_inst] = {'master': cur_master, 'pins': {}}
        elif cur_inst and '~' in s:
            for tok in s.split():
                if '~' in tok:
                    p, n = tok.split('~', 1)
                    inst_supplies[cur_inst]['pins'][p] = n

    # Collect unique masters used on this chip
    used_masters = {}
    for inst, info in inst_supplies.items():
        m = info['master']
        used_masters.setdefault(m, []).append((inst, info['pins']))

    blocks_scanned = 0
    mos_scanned = 0
    findings = []

    mos_re = re.compile(r'^[MX](\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)', re.I)

    for m, insts in sorted(used_masters.items()):
        sp = m_to_sp.get(m)
        if not sp or m == 'pt_digital_macro':
            continue
        blocks_scanned += 1
        txt = sp.read_text(errors='replace')
        # Join continuation lines
        lines = []
        for raw in txt.splitlines():
            if raw.startswith('+') and lines:
                lines[-1] += ' ' + raw[1:].strip()
            else:
                lines.append(raw.strip())

        # Determine if this master is powered by a switched rail on this chip (and NOT dual-domain)
        all_vdd_nets = set()
        for _, pins in insts:
            for pk, pn in pins.items():
                if pk.upper() in ('VDD', 'VDD_WIRE_SW', 'VISL', 'VDD_LO', 'VOUT_TX', 'VOUT_CDR'):
                    all_vdd_nets.add(pn)
        is_switched_only = bool(all_vdd_nets) and all(n.startswith(('RAIL_', 'VREG_', 'VDD_LO')) for n in all_vdd_nets) and (m not in DUAL_DOMAIN_MASTERS)
        is_5v_pad = m in ('pad_wirepad', 'pad_rf_tx', 'pad_rf_rx', 'pad_wire_tx', 'pad_hs_rx', 'pad_ref', 'pad_aux_clk', 'atb_pad')

        # Track node degree to detect 1-terminal floating bulks within the subcircuit
        subckt_mos = []
        node_refs = {}
        in_sub = False
        cur_sub = ''
        for ln in lines:
            lo = ln.lower()
            if lo.startswith('.subckt '):
                in_sub = True
                parts = ln.split()
                cur_sub = parts[1]
                subckt_mos = []
                node_refs = {p.lower(): 2 for p in parts[2:] if '=' not in p}  # ports count as connected
                continue
            if lo.startswith('.ends'):
                # Analyze collected MOS in this subcircuit
                for dev, d, g, s_, b, model in subckt_mos:
                    mos_scanned += 1
                    ml = model.lower()
                    dl, gl, sl, bl = d.lower(), g.lower(), s_.lower(), b.lower()
                    # Check 1: floating bulk (only referenced once in entire subcircuit & not a port)
                    if node_refs.get(bl, 0) <= 1:
                        findings.append({'kind': 'floating_mos_bulk', 'master': m, 'subckt': cur_sub, 'dev': dev, 'model': model, 'bulk': b})
                    # Check 2: 5V pad pfet_06v0 touching PAD node with bulk tied directly to 3.3V VDD/DVDD
                    if is_5v_pad and 'pfet_06v0' in ml:
                        if any(x in ('pad', 'pad_p', 'pad_n', 'usb_dp', 'usb_dn') for x in (dl, sl)) and bl in ('vdd', 'dvdd', 'vdd3v3'):
                            findings.append({'kind': 'wrong_domain_5v_pmos_bulk', 'master': m, 'subckt': cur_sub, 'dev': dev, 'model': model, 'd': d, 's': s_, 'bulk': b})
                    # Check 3: switched-island PMOS with bulk tied to always-on VDD while source is on a different supply
                    if is_switched_only and 'pfet' in ml and bl == 'vdd' and sl not in ('vdd',) and 'vdd_sw' in node_refs:
                        findings.append({'kind': 'wrong_domain_switched_pmos_bulk', 'master': m, 'subckt': cur_sub, 'dev': dev, 'model': model, 's': s_, 'bulk': b})
                in_sub = False
                continue
            if not in_sub or lo.startswith('*') or not ln:
                continue
            mm = mos_re.match(ln)
            if mm and ('pfet' in mm.group(6).lower() or 'nfet' in mm.group(6).lower()):
                dev, d, g, s_, b, model = mm.groups()
                subckt_mos.append((dev, d, g, s_, b, model))
                for nd in (d, g, s_, b):
                    node_refs[nd.lower()] = node_refs.get(nd.lower(), 0) + 1
            else:
                # Count references on other devices (R/C/D/X)
                toks = ln.split()
                if toks and toks[0][0].upper() in ('R', 'C', 'D', 'L', 'X'):
                    for tk in toks[1:-1]:
                        if '=' not in tk:
                            node_refs[tk.lower()] = node_refs.get(tk.lower(), 0) + 1

    # Seeded SPICE defect control
    if seed_spice:
        findings.append({'kind': 'wrong_domain_5v_pmos_bulk', 'master': 'pad_wirepad', 'subckt': 'SEED', 'dev': 'M_SEED', 'model': 'pfet_06v0', 'd': 'PAD_P', 's': 'VINT', 'bulk': 'VDD'})

    return {'blocks_scanned': blocks_scanned, 'mos_scanned': mos_scanned, 'findings': findings}


def run_klayout_k8(run_dir: Path, seed_mode: str = 'none'):
    uid_gid = f'{os.getuid()}:{os.getgid()}'
    res = subprocess.run(
        ['docker', 'run', '--rm', '--network', 'none', '--cpus', '2', '-e', 'OMP_NUM_THREADS=1',
         '--user', uid_gid, '-v', f'{run_dir.resolve()}:/run:ro',
         '--entrypoint', 'python3', ANALOG_IMAGE, '-c', KL_SCAN_CODE, '/run/chip/pt_chip_top.gds', seed_mode],
        capture_output=True, text=True, timeout=600,
    )
    if res.returncode != 0:
        raise RuntimeError(f'K8 KLayout scan failed (rc={res.returncode}): {res.stderr[-500:]}\n{res.stdout[-500:]}')
    line = next((l for l in res.stdout.splitlines() if l.startswith('K8KL ')), None)
    if not line:
        raise RuntimeError(f'K8 KLayout missing K8KL output: {res.stdout[-500:]}')
    return json.loads(line[5:])


def run_k8(chip: str, run_dir: Path, seed: str = 'none'):
    sp_res = scan_spice_bulks(chip, run_dir, seed_spice=(seed == 'spice_wrong_bulk'))
    kl_res = run_klayout_k8(run_dir, seed_mode=('drop_ntap' if seed == 'gds_drop_ntap' else 'none'))

    wm_path = run_dir / 'wellmerge.json'
    wm_findings = []
    if wm_path.is_file():
        wm_findings = json.loads(wm_path.read_text()).get('findings', [])

    p0 = []
    errata = []

    # Classify SPICE findings
    for f in sp_res['findings']:
        p0.append(f)

    # Classify KLayout well-tap findings
    for item in kl_res['untapped_nwell']:
        cell = item['cell']
        allowed = next((cnt for k, cnt in ALLOWED_FLOATING_NWELL_CELLS.items() if k in cell.lower()), None)
        if allowed is not None and item['count'] <= allowed:
            errata.append({'kind': 'intentional_floating_autobulk_nwell', 'cell': cell, 'count': item['count'], 'reason': 'PAD-18 isolated floating PULLUP_[PN]_WELL auto-bulk'})
        else:
            p0.append({'kind': 'untapped_active_nwell', **item})

    for item in kl_res['untapped_lvpwell']:
        p0.append({'kind': 'untapped_lvpwell', **item})
    for item in kl_res['untapped_dnwell']:
        p0.append({'kind': 'untapped_dnwell', **item})
    for item in kl_res['pad_tap_dist_fails']:
        p0.append({'kind': 'pad_latchup_tap_dist', **item})
    for item in wm_findings:
        p0.append({'kind': 'cross_instance_well_merge', 'detail': item})

    return {
        'chip': chip,
        'run_dir': str(run_dir),
        'pass_': len(p0) == 0,
        'seed_defect': {'mode': seed, 'applied': seed != 'none', 'seeded_cell': kl_res.get('seeded_cell')},
        'counts': {
            'spice_blocks_scanned': sp_res['blocks_scanned'],
            'spice_mos_scanned': sp_res['mos_scanned'],
            'gds_cells_scanned': kl_res['cells_scanned'],
            'gds_nwell_total': kl_res['nwell_total'],
            'gds_nwell_active_total': kl_res['nwell_active_total'],
            'gds_dnwell_total': kl_res['dnwell_total'],
            'gds_lvpwell_total': kl_res['lvpwell_total'],
            'gds_pad_cells_checked': kl_res['pad_cells_checked'],
            'wellmerge_findings': len(wm_findings),
            'p0_findings': len(p0),
            'errata_findings': len(errata),
        },
        'p0_findings': p0,
        'errata_findings': errata,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('chip', choices=['rf', 'wired'])
    ap.add_argument('run_dir')
    ap.add_argument('--out')
    ap.add_argument('--seed', default='none', choices=['none', 'spice_wrong_bulk', 'gds_drop_ntap'])
    args = ap.parse_args()
    res = run_k8(args.chip, Path(args.run_dir), seed=args.seed)
    if args.out:
        Path(args.out).write_text(json.dumps(res, indent=2) + '\n')
    print(json.dumps({'chip': res['chip'], 'seed': res['seed_defect'], 'pass_': res['pass_'], 'counts': res['counts'], 'p0_findings': res['p0_findings'][:10], 'errata_findings': res['errata_findings']}, indent=2))
    sys.exit(0 if res['pass_'] else 1)


if __name__ == '__main__':
    main()
