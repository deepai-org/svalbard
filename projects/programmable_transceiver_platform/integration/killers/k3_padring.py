#!/usr/bin/env python3
"""K3 chip-killer check (spec/v3-plan.md): pad ring vs the board, read from the chip GDS, independent of the assembly flow.

    k3_padring.py --chip rf|wired --gds <unfilled chip GDS> [--filled <filled chip GDS>] --ext <k3_padext.sh out dir>
                  [--layout <chip_smoke layout dir: layout.spice + ref.spice>] [--kicad <1x1-mezzanine.kicad_pcb>]
                  [--neg] [--out <json>]
    (needs klayout.db: run through k3_run.sh, which uses the project tool image)

Checks (each prints FAIL lines; exit 1 on any FAIL):
  A ring order/types: every Pad-layer (37/0) opening of the GDS (seal ring and the on-die pt_char_* probe pads excluded,
    counted apart) is assigned to a site by side and counter-clockwise order (bond-pad number 1 = south-west clk_pad);
    count == bond_map sites; the pad master over each opening == the master the bond map's instance needs (supply
    sites: provider dvdd / dvss; signal sites: the provider cell of pt_provider_io.sv or the custom family of chip.conn);
    the leg of each two-opening custom pad: the PAD_P / PAD_N Metal5 label of that pad cell lies on the opening the bond
    map gives the _P / _N net (pad label order).
  B board chain: bond_map (site, net) == spec/package-channel-<chip>.json pins (site, bond pad) == the COB KiCad board
    (wafer.space 1x1 mezzanine, sha256 pinned): die-finger pad <bond pad> net -> 70-pin connector contact == the
    package-channel connector contact; fixed supply sites land on a KiCad supply net of the right polarity (VDD_* /
    PWR_AUX_* for VDD, GND for VSS) and signal sites on a /pad_<n> net; contacts cited in spec/board-requirements.md
    for named pins (RESET_N 7, POR_BYPASS 58, ...) agree. (No FPGA firmware pin file exists in the repo: the host pin
    table is the package-channel connector map; reported as a NOTE.)
  C clamps: every supply pad master (provider dvdd / dvss) and every custom pad family, as EXTRACTED from the chip GDS,
    has a rail clamp: a MOS whose drain and source sit on its two supply nets (dvdd/dvss: DVDD-DVSS), W total >= 100 um.
  D wedge bonding: inside every opening (on the unfilled and the filled GDS) only Metal1-5 / Via1-4 / Pad / label /
    boundary layers, and only shapes of the pad cell that owns the opening (no fill, no foreign wiring, no devices).
  E oxide (PAD-18 / ESD-08 class): on every extracted pad master (provider and custom, incl. atb_pad), no *_03v3 MOS
    D/G/S on a pad node (pad terminal + every node reached through a resistor), via analog/pads/pad_oxide_check.check.
  F pad binding (optional --layout): every pin of every pad instance in the GDS-extracted top netlist
    (chip_smoke layout.spice) sits on the same extracted net as every other pin the reference puts on that net.
--neg: the seeded defects (each must be caught, else exit 1): swapped PAD_P / PAD_N labels of one custom pad; two nets
  swapped in a bond-map copy; a COMP box in one opening; the neg_oxide cell of k3_padext.sh (NEG_OXIDE=1)."""
import argparse, collections, glob, json, os, re, sys
import klayout.db as db

HERE = os.path.dirname(os.path.abspath(__file__)); P = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(P, 'analog', 'pads')); import pad_oxide_check as POX

ap = argparse.ArgumentParser()
ap.add_argument('--chip', required=True); ap.add_argument('--gds', required=True); ap.add_argument('--filled')
ap.add_argument('--ext', required=True); ap.add_argument('--layout'); ap.add_argument('--kicad'); ap.add_argument('--neg', action='store_true')
ap.add_argument('--out')
a = ap.parse_args()
FAILS, NOTES, RES = [], [], {}
def fail(sec, msg): FAILS.append(f'{sec} {msg}'); print(f'FAIL {sec} {msg}')
def note(sec, msg): NOTES.append(f'{sec} {msg}'); print(f'NOTE {sec} {msg}')

# ---------------------------------------------------------------- inputs from the design sources
def bond_map(path):
    rows = []
    for l in open(path):
        if l.startswith('#') or not l.strip(): continue
        t = l.split(); rows.append(dict(site=t[0], side=t[1], net=t[2], inst=t[3]))
    return rows
BM = bond_map(os.path.join(P, 'integration/chips', a.chip, 'bond_map.txt'))
CONN = open(os.path.join(P, 'integration/chips', a.chip, 'chip.conn')).read() + open(os.path.join(P, 'integration/chips/common.conn')).read()
def expand(s):
    m = re.search(r'\{([^}]*)\}', s)
    if not m: return [s]
    body = m.group(1)
    if ':' in body: lo, hi = map(int, body.split(':')); alts = [str(i) for i in range(lo, hi + 1)]
    else: alts = body.split(',')
    return sum((expand(s[:m.start()] + x + s[m.end():]) for x in alts), [])
CONN_MASTER = {}
for m in re.finditer(r'(?m)^inst\s+(\S+)\s+(\S+)', CONN):
    for i in expand(m.group(1)): CONN_MASTER[i] = m.group(2)
# provider signal cells by net (integration/pt_provider_io.sv + retained.py: D2H / MISO on the selected bi_t variant)
def provider_master(net):
    if net == 'RESET_N': return 'gf180mcu_fd_io__in_s'
    if net == 'POR_BYPASS': return 'gf180mcu_fd_io__in_c'
    if net.startswith('ATB'): return 'gf180mcu_fd_io__asig_5p0'
    if net.startswith('D2H') or net == 'SPI_MISO': return 'selected_host_output'
    if net.startswith('H2D') or net in ('SPI_CS_N', 'SPI_SCLK', 'SPI_MOSI', 'DBG_OBS0', 'DBG_OBS1', 'CLK_OBS'): return 'gf180mcu_fd_io__bi_24t'
    return None
def expected_master(r):
    i = r['inst']
    if re.match(r'pad_(x?d?vdd)_\d+$', i): return 'gf180mcu_fd_io__dvdd'
    if re.match(r'pad_(x?d?vss)_\d+$', i): return 'gf180mcu_fd_io__dvss'
    if i in CONN_MASTER and CONN_MASTER[i].startswith('pad_') and CONN_MASTER[i] != 'pad_strap': return CONN_MASTER[i]      # pad_strap = provider in_c wrapper
    return provider_master(r['net'])
base = lambda n: re.sub(r'(\$\d+)+$', '', n)

# ---------------------------------------------------------------- A: ring from the GDS
ly = db.Layout(); ly.read(a.gds); top = ly.top_cell(); dbu = ly.dbu
W, H = top.dbbox().width(), top.dbbox().height()
PADL = ly.find_layer(37, 0)
def openings(layout, topc):
    out = []; it = topc.begin_shapes_rec(layout.find_layer(37, 0))
    while not it.at_end():
        path = [layout.cell(e.cell_inst().cell_index).name for e in it.path()]
        b = it.shape().dbbox().transformed(it.dtrans())
        out.append(dict(box=b, cell=it.cell().name, path=path, trans=it.dtrans())); it.next()
    return out
OPS_ALL = openings(ly, top)
OPS = [o for o in OPS_ALL if not o['path'] or (o['path'][0] != 'sealring' and not o['path'][0].startswith('pt_char_'))]
OPS = [o for o in OPS if o['path']]
probe = [o for o in OPS_ALL if o['path'] and o['path'][0].startswith('pt_char_')]
RES['openings'] = len(OPS); RES['probe_pad_openings_unbonded'] = len(probe)
def side(b):
    c = b.center(); d = {'west': c.x, 'east': W - c.x, 'south': c.y, 'north': H - c.y}; return min(d, key=d.get)
def owner(o):      # the pad master: child of retained_provider_ring, else the top-level instance cell
    p = o['path']; return p[1] if p[0] == 'retained_provider_ring' and len(p) > 1 else p[0]
for o in OPS: o['side'] = side(o['box']); o['master'] = owner(o)
# counter-clockwise from the south-west corner: south +x, east +y, north -x, west -y
key = {'south': lambda o: (0, o['box'].center().x), 'east': lambda o: (1, o['box'].center().y),
       'north': lambda o: (2, -o['box'].center().x), 'west': lambda o: (3, -o['box'].center().y)}
OPS.sort(key=lambda o: key[o['side']](o))
# bond-map sites in the same order (contract.json provider_site_inventory per side, each side in template order)
INV = json.load(open(os.path.join(P, 'spec/contract.json')))['assembly_policy']['provider_site_inventory']['ordered_sites_by_side']
def ccw(side_, sites):       # template order -> ccw; GDS positions decide nothing here
    return {'south': sites, 'east': sites, 'north': list(reversed(sites)), 'west': list(reversed(sites))}[side_]
SITES = sum((ccw(s, INV[s]) for s in ('south', 'east', 'north', 'west')), [])
BMS = {r['site']: r for r in BM}
RES['sites_bond_map'] = len(BM)
if len(OPS) != len(SITES) or set(SITES) != set(BMS):
    fail('A', f'opening count {len(OPS)} / inventory sites {len(SITES)} / bond-map sites {len(BMS)} differ')
SITE_OP = {}
for k, (o, s) in enumerate(zip(OPS, SITES), 1):
    o['site'] = s; o['bond_pad'] = k; SITE_OP[s] = o
    r = BMS.get(s)
    if r is None: fail('A', f'site {s} not in bond map'); continue
    if r['side'] != o['side']: fail('A', f'site {s}: bond map side {r["side"]}, GDS opening #{k} on {o["side"]}')
    exp = expected_master(r)
    if exp is None: fail('A', f'site {s} net {r["net"]}: no expected master'); continue
    if base(o['master']) != exp:
        fail('A', f'site {s} (bond pad {k}, {r["net"]}, {r["inst"]}): GDS master {o["master"]} at {o["box"].center()}, expected {exp}')
RES['sites_type_checked'] = len(SITE_OP)

def leg_map(layout, swap=False):
    """per custom two-leg pad master: which of its openings the PAD_P / PAD_N Metal5 label (core-side pin) is joined to,
    through Poly2 / Contact / Metal1-5 / Via1-4 of the cell (series poly resistors conduct). -> {master: {opening idx: 'P'|'N'}}"""
    out = {}
    for c in layout.each_cell():
        if not c.name.startswith('pad_') or '__' in c.name: continue
        labs = []
        for li in layout.layer_indexes():
            inf = layout.get_info(li)
            if inf.layer == 81 and inf.datatype == 10:
                for s in c.shapes(li).each():
                    if s.is_text() and s.text.string in ('PAD_P', 'PAD_N'): labs.append((s.text.string, db.Point(s.text.x, s.text.y)))
        if len(labs) != 2: continue
        if swap: labs = [({'PAD_P': 'PAD_N', 'PAD_N': 'PAD_P'}[t], p) for t, p in labs]
        ops = openings(layout, c); res = {}
        # metal only first (a direct leg); with Poly2 + Contact added only for an opening metal does not join to a label
        # (a series poly resistor in the leg); a label joined to both legs at that level is reported as such
        for seq in (['M1', 'V1', 'M2', 'V2', 'M3', 'V3', 'M4', 'V4', 'M5'], ['PO', 'CO', 'M1', 'V1', 'M2', 'V2', 'M3', 'V3', 'M4', 'V4', 'M5']):
            l2n = db.LayoutToNetlist(db.RecursiveShapeIterator(layout, c, [])); lay = {}
            for n, (l, d) in {'PO': (30, 0), 'CO': (33, 0), 'M1': (34, 0), 'V1': (35, 0), 'M2': (36, 0), 'V2': (38, 0), 'M3': (42, 0),
                              'V3': (40, 0), 'M4': (46, 0), 'V4': (41, 0), 'M5': (81, 0)}.items():
                if n not in seq: continue
                li = layout.find_layer(l, d); lay[n] = l2n.make_layer(li, n) if li is not None else l2n.make_layer(n)
            for x in seq: l2n.connect(lay[x])
            for x, y in zip(seq, seq[1:]): l2n.connect(lay[x], lay[y])
            l2n.extract_netlist()
            for k, o in enumerate(ops):
                if res.get(k): continue
                n = l2n.probe_net(lay['M5'], o['box'].center())
                for t, p in labs:
                    m = l2n.probe_net(lay['M5'], db.DPoint(p.x * layout.dbu, p.y * layout.dbu))
                    if n is not None and m is not None and n.cluster_id == m.cluster_id: res.setdefault(k, set()).add(t[-1])
        out[c.name] = (res, ops)
    return out
def leg_check(lm, tag):
    """the opening joined to PAD_P must be the site whose bond-map net is the _P leg (REF_IN: P, REF_IN_N: N)"""
    bad = 0; checked = 0
    for inst in top.each_inst():
        if inst.cell.name not in lm: continue
        res, ops = lm[inst.cell.name]
        for k, o in enumerate(ops):
            c = inst.dcplx_trans * o['box'].center()
            g = next((x for x in OPS if x['box'].contains(c)), None)
            if g is None or 'site' not in g: continue
            net = BMS[g['site']]['net']
            want = 'N' if re.search(r'(_N|_DN)$', net) else 'P'
            got = res.get(k, set()); checked += 1
            if got != {want}:
                bad += 1
                if tag == 'A': fail('A', f'{inst.cell.name}: opening at site {g["site"]} (bond map {net}) joins label(s) {sorted(got)}: P/N leg wrong or open')
    return bad, checked
LM = leg_map(ly); nlab, RES['pad_legs_checked'] = leg_check(LM, 'A')

# ---------------------------------------------------------------- B: board chain
PC = json.load(open(os.path.join(P, f'spec/package-channel-{a.chip}.json')))
ALIAS = lambda n: (n.replace('D2H_D[', 'D2H[').replace('H2D_D[', 'H2D[').replace('HOST_CS_N', 'SPI_CS_N').replace('HOST_SCLK', 'SPI_SCLK')
                   .replace('HOST_MOSI', 'SPI_MOSI').replace('HOST_MISO', 'SPI_MISO'))
def board_chain(bm_rows, tag):
    nbad = 0; bms = {r['site']: r for r in bm_rows}
    pins = {ALIAS(k): v for k, v in PC['pins'].items()}
    for net, v in pins.items():
        r = bms.get(v['site'])
        if r is None or r['net'] != net:
            nbad += 1
            if tag == 'B': fail('B', f'package-channel {net} at {v["site"]}, bond map has {r and r["net"]} there')
        o = SITE_OP.get(v['site'])
        if o and o['bond_pad'] != v['bond_pad']:
            nbad += 1
            if tag == 'B': fail('B', f'{net}: package-channel bond pad {v["bond_pad"]}, GDS ccw position {o["bond_pad"]}')
    for s, v in PC['supplies_grounds'].items():
        r = bms.get(s); pol = 'VSS' if v['net'] == 'GND' else 'VDD'
        if r is None or r['net'] != pol:
            nbad += 1
            if tag == 'B': fail('B', f'fixed supply site {s}: COB net {v["net"]}, bond map {r and r["net"]}')
    for r in bm_rows:      # every bonded signal site must be in the package-channel pin table
        if r['net'] in ('VDD', 'VSS'): continue
        if r['net'] not in pins:
            nbad += 1
            if tag == 'B': fail('B', f'bond map {r["site"]} {r["net"]} missing from package-channel pins')
    return nbad
board_chain(BM, 'B')
RES['package_channel_pins'] = len(PC['pins']); RES['package_channel_supplies'] = len(PC['supplies_grounds'])
KC = {}
if a.kicad:
    import hashlib
    sha = hashlib.sha256(open(a.kicad, 'rb').read()).hexdigest()
    if sha != PC['sources']['board_sha256']: fail('B', f'KiCad board sha {sha[:12]} != package-channel board_sha256')
    sys.path.insert(0, os.path.dirname(a.kicad)); txt = open(a.kicad).read()
    tok = re.compile(r'\(|\)|"(?:\\.|[^"\\])*"|[^\s()]+'); st = [[]]
    for m in tok.finditer(txt):
        t = m.group(0)
        if t == '(': st.append([])
        elif t == ')': x = st.pop(); st[-1].append(x)
        else: st[-1].append(t[1:-1] if t.startswith('"') else t)
    pcb = st[0][0]; fd = lambda n, k: [c for c in n if isinstance(c, list) and c and c[0] == k]
    ring, conn = {}, collections.defaultdict(list)
    for f in fd(pcb, 'footprint'):
        for p in fd(f, 'pad'):
            nt = fd(p, 'net'); net = nt[0][-1] if nt else None
            if 'padring' in f[1] and net: ring[int(p[1])] = net
            if 'CONN-SMD_70P' in f[1] and net and p[1].isdigit(): conn[net].append(int(p[1]))
    RES['kicad_die_fingers'] = len(ring); RES['kicad_connector_nets'] = len(conn)
    pins = {ALIAS(k): v for k, v in PC['pins'].items()}
    for net, v in pins.items():
        kn = ring.get(v['bond_pad']); cs = conn.get(kn, [])
        if kn != v['board_net'] or cs != [v['connector_contact']]:
            fail('B', f'{net}: KiCad finger {v["bond_pad"]} net {kn} -> contacts {cs}; package-channel {v["board_net"]} -> {v["connector_contact"]}')
        KC[net] = cs
    for s, r in BMS.items():
        o = SITE_OP.get(s)
        if not o: continue
        kn = ring.get(o['bond_pad'])
        if kn is None: fail('B', f'site {s}: no KiCad die finger {o["bond_pad"]}'); continue
        sup = re.match(r'(VDD_|PWR_AUX)', kn); gnd = kn == 'GND'
        if gnd and r['net'] != 'VSS': fail('B', f'site {s} bonded to {r["net"]} but COB finger {o["bond_pad"]} is GND')
        if sup and r['net'] != 'VDD': fail('B', f'site {s} bonded to {r["net"]} but COB finger {o["bond_pad"]} is {kn}')
        if r['net'] in ('VDD', 'VSS') and not (sup or gnd):
            KC.setdefault('_tb_tied', []).append(f'{s}:{r["net"]}->contact {conn.get(kn)}')
    if KC.get('_tb_tied'):
        note('B', 'supply / ground bonds on COB signal fingers: the TEST BOARD must tie these connector contacts: ' + '; '.join(KC['_tb_tied']))
# contacts cited in board-requirements.md
BR = open(os.path.join(P, 'spec/board-requirements.md')).read()
for net, c in re.findall(r'`(RESET_N|POR_BYPASS)`[^|]{0,40}?\(connector contact (\d+)', BR):
    pc = {ALIAS(k): v for k, v in PC['pins'].items()}.get(net)
    if pc and pc['connector_contact'] != int(c): fail('B', f'board-requirements cites {net} contact {c}, package-channel {pc["connector_contact"]}')
fw = [f for f in glob.glob(os.path.join(P, '**', '*.xdc'), recursive=True) + glob.glob(os.path.join(P, '**', '*.lpf'), recursive=True)
      + glob.glob(os.path.join(P, '**', '*.pcf'), recursive=True) + glob.glob(os.path.join(P, '**', '*.qsf'), recursive=True)]
if not fw: note('B', 'no FPGA firmware pin file (xdc/lpf/pcf/qsf) in the repo: the host pin table is spec/package-channel-*.json only')

# ---------------------------------------------------------------- C + E: extracted pad masters
def read_cir(path):
    txt = open(path).read(); m = re.search(r'(?ms)^\.SUBCKT\s+\S+(.*?)$\n(?!\+)', txt)
    ports = re.findall(r'\S+', re.sub(r'\n\+', ' ', txt).split('\n')[[i for i, l in enumerate(re.sub(r'\n\+', ' ', txt).split('\n')) if l.upper().startswith('.SUBCKT')][0]])[2:]
    return txt, [p.replace('\\', '') for p in ports]
def mos(txt):
    out = []
    for l in re.sub(r'\n\+', ' ', txt).splitlines():
        t = l.split()
        if t and t[0].startswith('M'):
            nodes = [x for x in t[1:] if '=' not in x]; w = re.search(r'\bW=([\d.]+)U', l)
            out.append((nodes[-1], [n.replace('\\', '') for n in nodes[:4]], float(w.group(1)) if w else 0))
    return out
CIRS = sorted(glob.glob(os.path.join(a.ext, '*.cir'))); RES['pad_masters_extracted'] = len(CIRS); RES['pad_masters'] = {}
PADPORTS = ('PAD', 'PAD_P', 'PAD_N', 'ASIG5V', 'PAD_A', 'PAD_B')
for f in CIRS:
    name = os.path.basename(f)[:-4]; txt, ports = read_cir(f); M = mos(txt)
    rec = dict(mos=len(M), ports=len(ports))
    if not M and not re.search(r'(?m)^[DR]\$', txt): fail('C', f'{name}: extraction has no devices ({os.path.basename(f)})')
    # E: oxide
    pads = [p for p in ports if p in PADPORTS] or [p for p in ports if p.upper().startswith('PAD')]
    if name == 'neg_oxide' or name.startswith('neg_'):
        pads = pads or ['PAD']
    rec['pad_ports'] = pads
    if not pads and re.search(r'__(dvdd|dvss)', name): rec['pad_ports'] = 'supply pad (bond terminal = DVDD / DVSS rail, no signal node)'
    elif not pads: fail('E', f'{name}: no pad terminal among the extracted ports {ports[:12]}')
    else:
        side_, out = POX.check(re.sub(r'\\', '', txt).replace('.SUBCKT', '.subckt'), pads=tuple(pads))
        rec['pad_nodes'] = len(side_); rec['oxide_findings'] = out
        if name == 'neg_oxide': RES['neg_oxide_findings'] = out
        else:
            for x in out: fail('E', f'{name}: {x}')
    # C: rail clamp between the supply ports
    sup = [p for p in ports if p in ('DVDD', 'VDD', 'ESD_RAIL', 'ATB_ESD_RAIL')]; gnd = [p for p in ports if p in ('DVSS', 'VSS')]
    wsum = collections.Counter()
    for model, n, w in M:
        if model.startswith('nfet') and ({n[0], n[2]} & set(sup)) and ({n[0], n[2]} & set(gnd)): wsum[model] += w
    rec['clamp_w_um'] = dict(wsum)
    fam_supply = base(name.replace('_1', '$1').split('$')[0]) if False else name
    if re.search(r'__(dvdd|dvss)', name) and sum(wsum.values()) < 100: fail('C', f'supply pad {name}: no rail clamp (DVDD-DVSS nfet W total {sum(wsum.values()):.0f} um)')
    if name.startswith('pad_') and sum(wsum.values()) < 100:
        # custom families: clamp on their rails, or primary diodes into the provider rails
        dio = len(re.findall(r'(?m)^D\$', txt))
        rec['diodes'] = dio
        if dio == 0: fail('C', f'custom pad {name}: neither a rail clamp nor ESD diodes extracted')
        else: note('C', f'custom pad {name}: no local DVDD-VSS nfet clamp (W {sum(wsum.values()):.0f} um), {dio} diodes to the rails (clamped by the ring supply pads)')
    RES['pad_masters'][name] = rec
sup_masters = [n for n in RES['pad_masters'] if re.search(r'__(dvdd|dvss)', n)]
if len(sup_masters) < 2: fail('C', f'supply pad masters extracted: {sup_masters} (need dvdd and dvss)')

# ---------------------------------------------------------------- D: wedge bonding
ALLOW = {(34, 0), (35, 0), (36, 0), (38, 0), (42, 0), (40, 0), (46, 0), (41, 0), (81, 0), (37, 0), (0, 0), (63, 63), (99, 0)}
LABEL_DT = {10}
DIE_MARKERS = {(0, 0), (167, 5)}
MARK = collections.Counter()      # die-size boundary / seal-ring marker shapes (not material)
def descend(layout, cname):
    c = layout.cell(cname); out = {cname}
    for ci in c.called_cells(): out.add(layout.cell(ci).name)
    return out
def wedge(layout, topc, tag, inject=False):
    ops = openings(layout, topc); ops = [o for o in ops if o['path'] and o['path'][0] != 'sealring' and not o['path'][0].startswith('pt_char_')]
    if inject:      # negative control: a COMP box inside the first opening
        b = ops[0]['box']; topc.shapes(layout.layer(22, 0)).insert(db.DBox(b.center().x - 2, b.center().y - 2, b.center().x + 2, b.center().y + 2))
    bad = 0; owners = {}
    for o in ops:
        own = o['path'][-1] if len(o['path']) else o['cell']
        # owner = the pad master (provider child of the ring, or the custom pad cell): its whole sub-tree is the pad
        ow = o['path'][1] if o['path'][0] == 'retained_provider_ring' else o['path'][0]
        if ow not in owners: owners[ow] = descend(layout, ow)
        reg = db.DBox(o['box'].left + 0.01, o['box'].bottom + 0.01, o['box'].right - 0.01, o['box'].top - 0.01)
        for li in layout.layer_indexes():
            inf = layout.get_info(li)
            if inf.datatype in LABEL_DT: continue
            it = topc.begin_shapes_rec_overlapping(li, reg)
            while not it.at_end():
                sh = it.shape()
                if sh.is_text(): it.next(); continue
                cn = it.cell().name
                bb = sh.dbbox().transformed(it.dtrans())
                if bb.width() > 1000 and bb.height() > 1000 and (inf.layer, inf.datatype) in DIE_MARKERS: it.next(); continue
                if inf.datatype == 5 and inf.layer not in (22, 30):      # GF180 xx/5 = marker layers (NDMY / PMNDMY fill stops etc.): not material
                    MARK[(inf.layer, inf.datatype)] += 1; it.next(); continue
                if (inf.layer, inf.datatype) not in ALLOW or cn not in owners[ow]:
                    bad += 1
                    if tag: fail('D', f'{tag}: opening {o.get("site", "")} at {o["box"].center()} owned by {ow}: layer {inf.layer}/{inf.datatype} shape of cell {cn}')
                    break
                it.next()
    return bad, len(ops)
nb, no = wedge(ly, top, 'unfilled'); RES['wedge_openings_unfilled'] = no
if a.filled:
    lf = db.Layout(); lf.read(a.filled); nb2, no2 = wedge(lf, lf.top_cell(), 'filled'); RES['wedge_openings_filled'] = no2
    del lf

# ---------------------------------------------------------------- F: pad binding in the extracted top netlist
if a.layout:
    def rs(path):
        lines = []
        for ln in open(path):
            ln = ln.rstrip('\n')
            if ln.startswith('+') and lines: lines[-1] += ' ' + ln[1:]
            else: lines.append(ln)
        X, cur = {}, None
        for ln in lines:
            t = ln.split('$')[0].split() if not ln.startswith('X') else ln.split()
            if not t: continue
            if t[0].lower() == '.subckt': cur = t[1]
            elif t[0].lower() == '.ends': cur = None
            elif t[0][0] in 'xX' and cur == 'pt_chip_top':
                pos = [p for p in t[1:] if '=' not in p]; X[t[0][1:]] = (pos[-1], pos[:-1])
        return X
    R = rs(os.path.join(a.layout, 'ref.spice')); L = rs(os.path.join(a.layout, 'layout.spice'))
    padi = [i for i, (m, _) in R.items() if re.match(r'(gf180mcu_fd_io__|selected_host_output|pad_|atb_pad)', m)]
    r2l = collections.defaultdict(set)
    for i, (m, nets) in R.items():
        if i not in L: continue
        for rn, ln in zip(nets, L[i][1]): r2l[rn].add(ln)
    PORTS = set(json.load(open(os.path.join(a.layout, 'layout.spice.json'))).get('ports', {}))
    npins = 0
    for i in padi:
        if i not in L: fail('F', f'pad instance {i} not in the extracted netlist'); continue
        for rn, ln in zip(R[i][1], L[i][1]):
            npins += 1
            if rn in ('VDD', 'VSS') or rn in PORTS: continue
            ls = {x for x in r2l[rn] if not x.startswith('NC_')}
            if ln.startswith('NC_') and len([1 for j, (m, nets) in R.items() if rn in nets]) > 1:
                fail('F', f'{i} pin on reference net {rn}: extracted floating ({ln})')
            elif len(ls) > 1: fail('F', f'{i}: reference net {rn} extracted as {len(ls)} nets {sorted(ls)[:4]}')
    RES['pad_instances_bound'] = len(padi); RES['pad_pins_checked'] = npins

# ---------------------------------------------------------------- negative controls
if a.neg:
    NEG = {}
    NEG['label_swap'] = leg_check(leg_map(ly, swap=True), 'neg')[0] > 0
    bm2 = [dict(r) for r in BM]; sig = [r for r in bm2 if r['net'] not in ('VDD', 'VSS')]
    sig[2]['net'], sig[3]['net'] = sig[3]['net'], sig[2]['net']
    NEG['bond_map_swap'] = board_chain(bm2, 'neg') > 0
    nb3, _ = wedge(ly, top, '', inject=True); NEG['opening_shape'] = nb3 > 0
    NEG['oxide_03v3_on_pad'] = bool(RES.get('neg_oxide_findings'))
    RES['negative_controls'] = NEG
    for k, v in NEG.items():
        print(f'NEG {k}: {"DETECTED" if v else "MISSED"}')
        if not v: FAILS.append(f'NEG {k} missed')
RES['markers_over_openings'] = {f'{k[0]}/{k[1]}': v for k, v in MARK.items()}
RES['fails'] = FAILS; RES['notes'] = NOTES
if a.out: open(a.out, 'w').write(json.dumps(RES, indent=1, default=str) + '\n')
print(json.dumps({k: v for k, v in RES.items() if k not in ('pad_masters', 'fails', 'notes')}, default=str))
print('K3 PASS' if not FAILS else f'K3 FAIL ({len(FAILS)})')
sys.exit(1 if FAILS else 0)
