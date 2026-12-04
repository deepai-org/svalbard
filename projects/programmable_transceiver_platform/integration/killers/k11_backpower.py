#!/usr/bin/env python3
"""K11 back-powering and power-sequence check (v3 chip-killer, spec/v3-plan.md).

Independent of the assembly flow: it reads only the bond map, the shipped pad netlists (custom families: the published
analog/pads/generated/.../physical-r-typ.spice; provider sites: the PDK gf180mcu_fd_io.spice transistor netlist), the board
rules (spec/board-requirements.md) and spec/bring-up.md.

For every pad the board or host can drive while the die is unpowered it runs ngspice (.op) of the pad netlist with the die
supply floating (every DVDD/VDD pin on one rail node VR, VR to ground only through a core-load resistor) and the pad driven
by a host-level source through its source impedance. Cases per family:
  float   : VR to 0 through R_CORE_FLOAT (1 Mohm: board regulator off and high-Z, core asleep) -> how high VDD rises
  core    : VR to 0 through R_CORE (22 kohm = 0.15 mA at 3.3 V, bring-up T1)                     -> realistic plateau
  held    : VR to 0 through 0.5 ohm (board supply off but sinking)                                   -> injection current
  hv      : 5 V-capable drive (USB VBUS short 5.25 V / 5.0 V on provider pads), VR floating          -> oxide stress
For each op point: V(VR), I(pad source), and the max |V(g)-V(s/d/b)| of every MOSFET vs its rating (03v3 3.63 V,
06v0 6.6 V; the DC screens of spec/design-assumptions.md).
Judgement:
  * V(VR) >= V_HALFBOOT (1.0 V: POR dips to >= 1.0 V may not re-issue reset, core_support README) or I_pad >= I_LU
    (100 mA, JESD78 I-test level) -> the pad needs a board sequencing rule: its net must be named in a board rule that
    covers unpowered drive (B6, B7, B9, B17, B26, B46, B49, B50, B53). Named -> SURVIVABLE (erratum LU-03 class);
    not named -> FINDING (board fix, posted).
  * any oxide overstress at VDD = 0 under the hv case on a pad whose partner can reach that level -> P0 candidate.
  * spec/bring-up.md section 0 must contain: RESET_N low before the ramp, partners gated on power-good, POR_BYPASS not
    fitted, back-fed supply discharged.
Negative controls (NEG, always run; each must be detected or the check fails):
  neg_diode  : a 'dead' custom pad (wired-transmit with its up-diodes to DVDD removed... see below) is the baseline; the
               seeded copy adds one diode_pd2nw_06v0 straight from PAD_P to VR: VR must rise above V_HALFBOOT.
  neg_oxide  : a nfet_03v3 with its gate on the pad node is seeded into the in_c deck: the hv case must flag it.
  neg_board  : USB_DP is removed from the board-rule text: the coverage check must report it uncovered.
Usage: k11_backpower.py [--pdk DIR] [--chip rf|wired|both] [--out DIR]   (exit 1 on a missed NEG or a P0)
"""
import argparse, collections, json, os, re, subprocess, sys, tempfile, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
PT = os.path.abspath(os.path.join(HERE, '..', '..'))
FAM = os.path.join(PT, 'analog/pads/generated/stress-safe-families')
DEF_PDK = '/home/ubuntu/svalbard/scratch/integration/signoff-run/pc182/pdk/ciel/gf180mcu/versions/90e033ba34bd5ee3091c8ea0d61c04c5f038fd74/gf180mcuD'
V_HALFBOOT, I_LU = 1.0, 0.100
RATING = {'03v3': 3.63, '06v0': 6.6}
# custom family per instance master: (netlist, top subckt)
CUSTOM = {'pad_refpad': ('reference/physical-r-typ.spice', 'tx_protected_pad'),
          'pad_rf_pair': ('rf-pair/physical-r-typ.spice', 'rf_pad'),
          'pad_rftxpad': ('rf-tx/physical-r-typ.spice', 'rf_pad'),
          'pad_single_leg': ('single-leg/physical-r-typ.spice', 'rf_pad'),
          'pad_hspad': ('wired-receive-hs/physical-r-typ.spice', 'hs_protected_pad'),
          'pad_wirepad': ('wired-receive-usb/physical-r-typ.spice', 'tx_protected_pad'),
          'pad_txpad': ('wired-transmit/physical-r-typ.spice', 'pad_txpad'),
          'pad_tlp': ('../tlp-site/pad_tlp_flat.spice', 'pad_tlp_flat')}
PROVIDER = {'gf180mcu_fd_io__bi_24t', 'gf180mcu_fd_io__bi_t', 'gf180mcu_fd_io__in_c', 'gf180mcu_fd_io__in_s',
            'gf180mcu_fd_io__asig_5p0'}
# instance name in the bond map -> master (custom) ; provider sites: cell from the site name pattern below
INST_MASTER = {'pad_aux_clk': 'pad_refpad', 'pad_ref': 'pad_refpad', 'pad_bb_i': 'pad_rf_pair', 'pad_bb_q': 'pad_rf_pair',
               'pad_rf_rx': 'pad_rf_pair', 'pad_rf_tx': 'pad_rftxpad', 'pad_hs_rx': 'pad_hspad', 'pad_usb': 'pad_wirepad',
               'pad_wire_tx': 'pad_txpad', 'pad_wmon': 'pad_single_leg', 'pad_wtx_ext': 'pad_rf_pair', 'pad_tlp': 'pad_tlp',
               'pad_por_bypass': 'gf180mcu_fd_io__in_c', 'atb0_io': 'gf180mcu_fd_io__asig_5p0', 'atb1_io': 'gf180mcu_fd_io__asig_5p0'}
SUPPLY_PINS = {'DVDD', 'VDD', 'DVDD_P', 'DVDD_N'}
GND_PINS = {'VSS', 'DVSS'}
FLOAT_PINS = {'ESD_RAIL', 'ATB_ESD_RAIL'}   # internal protection rails: left to the netlist (1 Gohm to 0)
# drive per net class: (volts, source ohms, partner, hv volts or None)
def drive_for(net):
    if net.startswith('USB_'): return 3.6, 45.0, 'USB FS driver 3.6 V / 45 ohm', 5.25
    if net in ('SPI_CS_N', 'SPI_SCLK', 'SPI_MOSI', 'SPI_MISO', 'RESET_N', 'H2D_CLK', 'CLK_OBS', 'DBG_OBS0', 'DBG_OBS1') or \
       net.startswith('H2D') or net.startswith('D2H'):
        return 3.3, 25.0, 'FPGA LVCMOS33 3.3 V / 25 ohm', 5.0
    if net == 'POR_BYPASS': return 3.3, 25.0, 'jumper to the die rail (cannot drive an unpowered die); 25 ohm host-pin case for margin', 5.0
    if net.startswith('ATB'): return 3.3, 50.0, 'ATB force 50 ohm (B7)', 5.0
    return 3.3, 50.0, 'logic-level partner / DC-coupled 3.3 V clock 50 ohm', None


def join(lines):
    out = []
    for l in lines:
        if l.startswith('+') and out: out[-1] += ' ' + l[1:].strip()
        else: out.append(l.rstrip('\n'))
    return out


def parse(path):
    subs = {}; cur = None; other = []
    for l in join(open(path).readlines()):
        s = l.strip(); low = s.lower()
        if not s or s.startswith('*'): continue
        if low.startswith('.subckt'):
            t = s.split(); ports = [p for p in t[2:] if '=' not in p]; cur = (t[1], ports, []); continue
        if low.startswith('.ends'):
            subs[cur[0].lower()] = cur; cur = None; continue
        if low.startswith('.lib') or low.startswith('.include') or low.startswith('.end'): continue
        if cur: cur[2].append(s)
        else: other.append(s)
    return subs, other


def split_inst(s, subs):
    t = s.split(); k = t[0][0].upper()
    if k in 'RCDL': return t[1:3], t[3:]
    if k == 'M': return t[1:5], t[5:]
    cand = [x for x in t[1:] if '=' not in x]; rest = [x for x in t[1:] if '=' in x]
    model = cand[-1]
    return cand[:-1], [model] + rest


def flatten(subs, top, conn, prefix, out, fets):
    name, ports, body = subs[top.lower()]
    m = dict(zip(ports, conn))
    loc = lambda n: m.get(n, n if n == '0' else f'{prefix}{n}')
    for s in body:
        nodes, rest = split_inst(s, subs)
        k = s.split()[0]
        if k[0].upper() == 'X' and rest[0].lower() in subs:
            flatten(subs, rest[0], [loc(n) for n in nodes], f'{prefix}{k}.', out, fets); continue
        nn = [loc(n) for n in nodes]; nm = f'{k[0]}{prefix.replace(".", "_")}{k}'
        out.append(' '.join([nm] + nn + rest))
        mm = re.match(r'([np])fet_(03v3|06v0)', rest[0].lower()) if rest else None
        if mm and len(nn) == 4: fets.append((nm, rest[0].lower(), nn))


def build(cell_file, top, pinmap, extra=''):
    subs, _ = parse(cell_file)
    ports = subs[top.lower()][1]
    out, fets = [], []
    flatten(subs, top, [pinmap(p) for p in ports], 'x.', out, fets)
    return out, fets, ports


def run_deck(work, tag, flat, src_node_v, rs, rload, pdk, extra=''):
    deck = os.path.join(work, tag + '.cir'); res = os.path.join(work, tag + '.out')
    with open(deck, 'w') as f:
        f.write(f'* K11 {tag}\n.include {pdk}/libs.tech/ngspice/design.ngspice\n'
                f'.lib {pdk}/libs.tech/ngspice/sm141064.ngspice typical\n'
                f'.lib {pdk}/libs.tech/ngspice/sm141064.ngspice diode_typical\n'
                f'.lib {pdk}/libs.tech/ngspice/sm141064.ngspice res_typical\n'
                f'.lib {pdk}/libs.tech/ngspice/sm141064.ngspice moscap_typical\n'
                f'.lib {pdk}/libs.tech/ngspice/sm141064.ngspice mimcap_typical\n'
                '.temp 27\n.option gmin=1e-12 rshunt=1e9 itl1=500\n')
        f.write('\n'.join(flat) + '\n')
        f.write(f'VSRC srcn 0 {src_node_v}\nRSRC srcn padn {max(rs, 1e-3)}\n')
        f.write(f'RLOAD vr 0 {rload}\nCRAIL vr 0 5n\n' + extra + '\n')
        f.write('.control\nop\nprint all > ' + res + '\nprint i(VSRC) >> ' + res + '\n.endc\n.end\n')
    open(os.path.join(work, '.spiceinit'), 'w').write('set ngbehavior=hsa\nset ng_nomodcheck\nset num_threads=1\n')
    p = subprocess.run(['ngspice', '-b', deck], capture_output=True, text=True, timeout=900, cwd=work)
    v = {}
    if os.path.exists(res):
        for l in open(res):
            mm = re.match(r'\s*(\S+)\s*=\s*(\S+)', l)
            if mm:
                try: v[mm.group(1).lower()] = float(mm.group(2))
                except ValueError: pass
    if 'vr' not in v:
        return None, (p.stdout + p.stderr)[-1500:]
    return v, None


def oxide(v, fets):
    worst = []
    for nm, model, (d, g, s, b) in fets:
        V = lambda n: 0.0 if n == '0' else v.get(n.lower(), 0.0)
        st = max(abs(V(g) - V(d)), abs(V(g) - V(s)), abs(V(g) - V(b)))
        r = RATING['03v3' if '03v3' in model else '06v0']
        if st > r: worst.append((round(st, 3), r, nm, model))
    return sorted(worst, reverse=True)


def bond(chip):
    rows = []
    for l in open(os.path.join(PT, f'integration/chips/{chip}/bond_map.txt')):
        if l.startswith('#') or not l.strip(): continue
        t = l.split()
        rows.append({'site': t[0], 'side': t[1], 'net': t[2], 'inst': t[3] if len(t) > 3 else ''})
    return rows


def cell_of(row, io):
    if row['inst'] in INST_MASTER: return INST_MASTER[row['inst']]
    if row['inst'] in ('host', 'debug_pads'):
        c = io.get(row['site'], {}).get('cell', 'gf180mcu_fd_io__bi_24t')
        return 'gf180mcu_fd_io__bi_t' if c == 'selected_host_output' else c
    return None


BOARD_RULES = ('B6', 'B7', 'B9', 'B17', 'B26', 'B46', 'B49', 'B50', 'B53', 'B55')


def board_cover(text):
    rules = {}
    for l in text.splitlines():
        mm = re.match(r'\|\s*(B\d+)\s*\|', l)
        if mm and mm.group(1) in BOARD_RULES: rules[mm.group(1)] = l
    def toks(l):
        t = set(re.findall(r'[A-Z][A-Z0-9_]*(?:\[[0-9:]+\])?', l))
        for a, b in re.findall(r'([A-Z][A-Z0-9_]*)/([A-Z0-9_]+)', l):      # DBG_OBS0/1, BB_I/Q, USB_DP/DN, RF_RX_P/N
            t.add(a); t.add(a[:-len(b)] + b if len(b) < len(a) else b)
        for a, lo, hi in re.findall(r'([A-Z][A-Z0-9_]*)\[(\d+):(\d+)\]', l):
            t |= {f'{a}[{i}]' for i in range(int(hi), int(lo) + 1)}
        if re.search(r'\b11 D2H\b', l): t |= {f'D2H[{i}]' for i in range(10)} | {'D2H_CLK'}
        return t
    T = {r: toks(l) for r, l in rules.items()}
    def covered(net):
        keys = {net, re.sub(r'_[PN]$', '', net)}
        return [r for r in rules if keys & T[r]]
    return covered


def bringup_order(text):
    sec = text.split('## 0.')[1].split('## 1.')[0] if '## 0.' in text else ''
    req = {'RESET_N low before ramp': r'RESET_N`?\s+low', 'partners gated before supply valid': r'before the supply is valid',
           'FPGA pins isolated (B6)': r'B6', 'POR_BYPASS jumper not fitted': r'POR_BYPASS`?\s+jumper not fitted',
           'back-fed supply discharged': r'discharge below 0\.5 V', 'supply slew / no hot-plug': r'no hot-plug'}
    return {k: bool(re.search(p, sec)) for k, p in req.items()}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--pdk', default=DEF_PDK); ap.add_argument('--chip', default='both')
    ap.add_argument('--out', default=os.path.join(PT, 'integration/killers/generated'))
    ap.add_argument('--run', default='/home/ubuntu/svalbard/scratch/integration/v2-{chip}-b1',
                    help='run dir with pads.json (only the provider-site cell names are read)')
    a = ap.parse_args()
    iofile = os.path.join(a.pdk, 'libs.ref/gf180mcu_fd_io/spice/gf180mcu_fd_io.spice')
    work = tempfile.mkdtemp(prefix='k11_'); os.makedirs(a.out, exist_ok=True)
    board = open(os.path.join(PT, 'spec/board-requirements.md')).read()
    bring = open(os.path.join(PT, 'spec/bring-up.md')).read()
    chips = ['rf', 'wired'] if a.chip == 'both' else [a.chip]
    report = {'chips': {}, 'neg': {}, 'bringup_section0': bringup_order(bring), 'p0': [], 'findings': []}
    cache = {}

    def family_cases(cell, net, seed=None):
        key = (cell, drive_for(net)[:2] + (drive_for(net)[3],), seed)
        if key in cache: return cache[key]
        vdrv, rs, partner, hv = drive_for(net)
        if cell in PROVIDER:
            path, top = iofile, cell
            def pm(p):
                if p == 'PAD': return 'padn'
                if p in SUPPLY_PINS: return 'vr'
                if p in GND_PINS: return '0'
                if p == 'ASIG5V': return 'padn'
                return f'tie_{p}'          # core-side controls (A, OE, IE, PU, PD, CS, SL, PDRV*): core off -> 0 V via 1 Mohm
        else:
            path, top = CUSTOM[cell]; path = os.path.join(FAM, path)
            def pm(p):
                if p == ('PAD_P' if 'PAD_P' in ports0 else 'PAD'): return 'padn'
                if p in SUPPLY_PINS: return 'vr'
                if p in GND_PINS: return '0'
                if p in FLOAT_PINS: return f'fl_{p}'
                if p == 'PAD_N': return 'padm'   # other leg of the pair: undriven (1 Mohm to 0)
                return f'tie_{p}'
        ports0 = parse(path)[0][top.lower()][1]
        flat, fets, ports = build(path, top, pm)
        extra = ''.join(f'RT_{p} tie_{p} 0 1meg\n' for p in ports if pm(p) == f'tie_{p}')
        extra += ''.join(f'RF_{p} fl_{p} 0 1g\n' for p in ports if pm(p) == f'fl_{p}')
        if 'padm' in [pm(p) for p in ports]: extra += 'RPM padm 0 1meg\n'
        if seed == 'diode': extra += 'DSEED padn vr diode_pd2nw_06v0 pj=51.8u area=22.5p\n'
        if seed == 'oxide':
            extra += 'XSEED tie_seed padn 0 0 nfet_03v3 w=1u l=0.28u\nRSEEDT tie_seed 0 1meg\n'
            fets = fets + [('XSEED', 'nfet_03v3', ['tie_seed', 'padn', '0', '0'])]
        res = {'cell': cell, 'netlist': os.path.relpath(path, PT) if path.startswith(PT) else path, 'partner': partner,
               'mosfets': len(fets)}
        cases = [('float', vdrv, rs, 1e6), ('core', vdrv, rs, 22e3), ('held', vdrv, rs, 0.5)]
        if hv: cases += [('hv', hv, 1.0 if net.startswith('USB') else rs, 1e6), ('hv0', hv, 1.0 if net.startswith('USB') else rs, 0.5)]
        for nm, vv, r, rl in cases:
            v, err = run_deck(work, f'{cell}_{nm}_{seed}_{vv}'.replace('.', 'p'), flat, vv, r, rl, a.pdk, extra)
            if v is None: res[nm] = {'error': err}; continue
            ipad = -v.get('i(vsrc)', v.get('vsrc#branch', 0.0))
            ox = oxide(v, fets)
            res[nm] = {'v_drive': vv, 'r_src': r, 'r_load': rl, 'v_vdd': round(v['vr'], 3), 'i_pad_mA': round(ipad * 1e3, 3),
                       'v_pad': round(v.get('padn', 0), 3), 'oxide_over': ox[:5], 'oxide_over_n': len(ox)}
        cache[key] = res
        return res

    for chip in chips:
        P = json.load(open(a.run.format(chip=chip) + '/pads.json')); io = P['io']
        cov = board_cover(board); rows = []
        for r in bond(chip):
            if r['net'] in ('VDD', 'VSS'): continue
            cell = cell_of(r, io)
            if cell is None: rows.append({**r, 'skip': 'no family'}); continue
            if r['net'].endswith('_N') and r['inst'] not in ('host', 'debug_pads'):   # pairs: the P leg is simulated
                continue
            fam = family_cases(cell, r['net'])
            fl, hv = fam.get('float', {}), fam.get('hv')
            lifts = fl.get('v_vdd', 0) >= V_HALFBOOT or fam.get('held', {}).get('i_pad_mA', 0) >= I_LU * 1e3
            rules = cov(r['net'])
            cls = 'ok'
            if lifts: cls = 'survivable (LU-03 class: board rule ' + ','.join(rules) + ')' if rules else 'FINDING: lifts VDD, no board rule'
            if any('error' in fam.get(c, {}) for c in ('float', 'core', 'held')): cls = 'FINDING: sim error'
            h0 = fam.get('hv0') or {}
            if h0.get('oxide_over_n'):
                cls += f"; {h0['v_drive']} V with VDD held 0: {h0['oxide_over_n']} MOSFET(s) over rating"
                (report['p0'] if not rules else report['findings']).append(f"{chip} {r['net']} ({cell}) {h0['v_drive']} V at VDD=0 oxide over: {h0['oxide_over'][:3]}")
            if hv and hv.get('oxide_over_n'):
                cls += f"; {hv['v_drive']} V with VDD floating -> {hv['v_vdd']} V: {hv['oxide_over_n']} MOSFET(s) over rating (rail-wide)"
                report['findings'].append(f"{chip} {r['net']} ({cell}) {hv['v_drive']} V, VDD floating back-fed to {hv['v_vdd']} V: {hv['oxide_over_n']} pad MOSFETs over rating (every 03v3 core device sees the rail too); board rules {rules}")
            if cls.startswith('FINDING'): report['findings'].append(f"{chip} {r['net']} ({cell}): {cls}")
            rows.append({**r, 'cell': cell, 'float_vdd': fl.get('v_vdd'), 'core_vdd': fam.get('core', {}).get('v_vdd'),
                         'held_mA': fam.get('held', {}).get('i_pad_mA'), 'hv': hv and {k: hv.get(k) for k in ('v_drive', 'v_vdd', 'i_pad_mA', 'oxide_over_n', 'oxide_over')}, 'hv0': fam.get('hv0') and {k: fam['hv0'].get(k) for k in ('v_drive', 'i_pad_mA', 'oxide_over_n', 'oxide_over')},
                         'board_rules': rules, 'class': cls})
        report['chips'][chip] = rows
    report['families'] = {f'{k[0]} {k[1]}': v for k, v in cache.items() if k[2] is None}
    # negative controls
    base = family_cases('pad_rftxpad', 'RF_TX_P')
    sd = family_cases('pad_rftxpad', 'RF_TX_P', seed='diode')
    report['neg']['neg_diode'] = {'base_float_vdd': base['float'].get('v_vdd'), 'seeded_float_vdd': sd['float'].get('v_vdd'),
                                  'detected': (sd['float'].get('v_vdd') or 0) >= V_HALFBOOT > (base['float'].get('v_vdd') or 0)}
    so = family_cases('gf180mcu_fd_io__in_c', 'POR_BYPASS', seed='oxide')
    report['neg']['neg_oxide'] = {'seeded_hv_over': so.get('hv', {}).get('oxide_over', [])[:2],
                                  'detected': any(x[2] == 'XSEED' for x in so.get('hv', {}).get('oxide_over', []))}
    nb = board_cover(board.replace('USB_DP', 'USB_XX'))('USB_DP')
    report['neg']['neg_board'] = {'rules_after_seed': nb, 'detected': not nb}
    for k, v in report['bringup_section0'].items():
        if not v: report['findings'].append(f'bring-up.md section 0 lacks: {k}')
    ok = all(v['detected'] for v in report['neg'].values())
    report['verdict'] = 'PASS' if ok and not report['p0'] else 'FAIL'
    json.dump(report, open(os.path.join(a.out, 'k11_backpower.json'), 'w'), indent=1, default=str)
    for chip in chips:
        print(f'== {chip}')
        for r in report['chips'][chip]:
            if 'cell' in r:
                hv = r['hv'] or {}
                print(f"{r['net']:11s} {r['cell']:24s} float {r['float_vdd']} V core {r['core_vdd']} V held {r['held_mA']} mA "
                      f"hv {hv.get('v_drive')}->{hv.get('v_vdd')} V ox {hv.get('oxide_over_n')} hv0 {(r['hv0'] or {}).get('i_pad_mA')} mA ox {(r['hv0'] or {}).get('oxide_over_n')} | {r['class']}")
    print('NEG', json.dumps(report['neg'], default=str)); print('BRINGUP', report['bringup_section0'])
    print('P0', report['p0']); print('FINDINGS', report['findings']); print('K11', report['verdict'])
    shutil.rmtree(work, ignore_errors=True)
    sys.exit(0 if report['verdict'] == 'PASS' else 1)


if __name__ == '__main__':
    main()
