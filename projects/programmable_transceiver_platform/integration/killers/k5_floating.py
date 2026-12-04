#!/usr/bin/env python3
"""K5 chip-killer check: floating gates and undriven nets (v3-plan.md), independent of the flow that built the chip.
  k5_floating.py <run dir> <outdir> [--skip-blocks] [--neg-only] [--blocks-skip cell,..]
<run dir> needs chip/pt_chip_top.gds (the hash-matched unfilled GDS), chip/manifest.json (instance name <-> transform only),
lvs/pt_chip_top.ref.spice (chip.conn intent) and lef/ (pin rects, used only to place the seeded cut). Nothing is written there.
(a) top: k5_top.py extracts Metal1-5/Via1-4 of the GDS hierarchically, block cells black-boxed by their own labels:
    UNBOUND      a chip.conn instance with no GDS instance at its manifest transform
    UNKNOWN      a GDS top-level instance that no manifest entry explains (flow-added antenna diodes are listed separately)
    PIN_OPEN     a chip.conn instance pin whose GDS child net has no top-level connection (unbound pin)
    SPLIT        a chip.conn net whose ends land on > 1 extracted top net
    SINGLE       an extracted top net with exactly one instance pin and no pad / supply pin: a floating input, enable or
                 tie when the pin is a block input (chip.conn NC_* nets = intended no-connect outputs are listed apart)
(b) blocks: k5_blocks.py extracts every distinct top-level cell of the same GDS alone (PDK KLayout deck) and lists MOS gate
    nets not reaching a source/drain, diode, BJT or port through resistors (floating gates).
Negative controls (always run): (1) a seeded floating gate in one block netlist copy must be FLOAT; (2) the top-level wiring
at one chip.conn enable pin (EN of the first block that has one) is erased in a GDS copy (in memory) and that pin must be
reported (PIN_OPEN / SPLIT / SINGLE). Exit 1 if a control is missed. Result: <outdir>/k5.json + k5.txt."""
import json, os, re, subprocess, sys, collections
K = os.path.dirname(os.path.abspath(__file__))
IMG = 'svalbard/librelane-gf180-guarded:2026.11'
run, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); os.makedirs(out, exist_ok=True)
A = sys.argv[3:]
UG = f'{os.getuid()}:{os.getgid()}'
def top_extract(dst, extra=''):
    if os.path.exists(dst): return
    cmd = ['docker', 'run', '--rm', '--name', 'k5-top-%d' % os.getpid(), '--network', 'none', '--cpus', '2', '--memory', '24g', '--user', UG,
           '-e', 'HOME=/tmp', '-v', f'{run}/chip:/rd:ro', '-v', f'{K}:/k:ro', '-v', f'{out}:/o', '--entrypoint', '/bin/bash', IMG, '-c',
           f'export PATH=/foss/tools/bin:/foss/tools/klayout:$PATH; python3 /k/k5_top.py /rd/pt_chip_top.gds /o/{os.path.basename(dst)} {extra}']
    p = subprocess.run(cmd, capture_output=True, text=True); print(p.stdout.strip()[-400:], p.stderr.strip()[-800:])
man = json.load(open(f'{run}/chip/manifest.json'))['instances']
def parse_ref():
    txt = re.sub(r'\n\+', ' ', open(f'{run}/lvs/pt_chip_top.ref.spice').read()); subs = {}; inst = {}; ref = collections.defaultdict(list); cur = None
    for l in txt.splitlines():
        w = l.split()
        if not w: continue
        if w[0].lower() == '.subckt': cur = w[1]; subs[cur] = w[2:]
        elif w[0].lower() == '.ends': cur = None
        elif w[0][0] in 'Xx' and cur == 'pt_chip_top':
            i = w[0][1:]; inst[i] = w[-1]
            for p, n in zip(subs.get(w[-1], []), w[1:-1]): ref[n].append((i, p))
    return inst, ref, subs.get('pt_chip_top', [])
RINST, REF, PORTS = parse_ref(); PORTS = set(PORTS)
PINNET = {e: n for n, el in REF.items() for e in el}
SUP = re.compile(r'^(VDD\w*|VSS\w*|DVDD|DVSS|vdd\w*|vss\w*|VISL|VIN|VOUT\w*|RAIL_\w+)$')
PADP = re.compile(r'^(PAD\w*|pad\w*)$')
def base(c): return c.split('$')[0]
INFRA = {'5LM_METAL_RAIL', 'pt_pdn', 'pt_island_bar', 'pt_direct_land', 'sealring', 'retained_provider_ring'}   # grid / landing / ring cells: metal, no devices of their own
def judge(raw):
    by = {}
    for m in man:
        t = m['trans'].split(); x, y = [int(v) for v in t[1].split(',')]
        by[(base(m['cell']), t[0], x, y)] = dict(m, name=m['conn_inst'] if m.get('conn_inst') in RINST else m['name'])
    # provider pads: the manifest transform is not the GDS instance origin; the GDS origin lies on the manifest bbox outline
    pbox = [(base(m['cell']), m['bbox'], m) for m in by.values() if m.get('kind') == 'provider']
    def pfind(c, x, y):
        h = [v for b, bb, v in pbox if b == c and bb[0] - 0.01 <= x <= bb[2] + 0.01 and bb[1] - 0.01 <= y <= bb[3] + 0.01]
        return h[0] if len(h) == 1 else None
    named = {}; unknown = []; antd = 0
    gk = set((base(g['cell']), g['trans'].split()[0], round(g['disp'][0] * 1000), round(g['disp'][1] * 1000)) for g in raw['gds_instances'])
    placed = set(m['name'] for k, m in by.items() if k in gk) | set(x['name'] for x in [pfind(base(g['cell']), *g['disp']) for g in raw['gds_instances']] if x)   # placed in the GDS even when it has no top-level connection
    for s in raw['subcircuits']:
        k = (base(s['cell']), s['trans'].split()[0], round(s['disp'][0] * 1000), round(s['disp'][1] * 1000))
        m = by.get(k) or pfind(k[0], s['disp'][0], s['disp'][1])
        if m is None:
            if base(s['cell']).startswith('pt_antdiode'): antd += 1; continue
            if s['cell'].startswith('pt_top_wiring') or base(s['cell']) in INFRA or re.match(r'gf180mcu_fd_io__(fill|cor)', s['cell']): continue
            unknown.append({'cell': s['cell'], 'at_um': s['disp']}); continue
        named[m['name']] = s
    R = {'gds_subcircuits': len(raw['subcircuits']), 'gds_top_instances': len(raw['gds_instances']), 'manifest_instances': len(man),
         'ref_instances': len(RINST), 'bound': 0, 'flow_antenna_diodes': antd, 'UNBOUND': [], 'UNKNOWN': unknown, 'PIN_OPEN': [], 'SPLIT': [],
         'SINGLE': [], 'SINGLE_NC': []}
    for i in RINST:
        if i in named: R['bound'] += 1
        elif i in placed and all(n.startswith('NC_') for n, el in REF.items() for e in el if e[0] == i): R['bound'] += 1; R.setdefault('NC_ONLY', []).append(i)
        else: R['UNBOUND'].append(i)
    ends = collections.defaultdict(list)
    for i, s in named.items():
        for p, ids in s['pins'].items():
            for pn in p.split(','):
                for c in ids:
                    if c is not None: ends[c].append((i, pn))
    for i, s in list(named.items()):
        for p, ids in s['pins'].items():
            for c in ids:
                if c is None: continue
    for n, el in REF.items():
        cl = set()
        for i, p in el:
            if i not in named: continue
            ids = [c for pp, v in named[i]['pins'].items() if p in pp.split(',') for c in v if c is not None]
            if not ids and PADP.match(p) and n in PORTS: R['bond_pads'] = R.get('bond_pads', 0) + 1; continue
            if not ids:
                (R['PIN_OPEN'] if not n.startswith('NC_') else R['SINGLE_NC']).append({'net': n, 'inst': i, 'pin': p, 'cell': RINST[i], 'why': 'no top-level connection'}); continue
            cl.update(ids)
        if len(cl) > 1 and not SUP.match(n): R['SPLIT'].append({'net': n, 'pieces': len(cl), 'ends': el})
    for c, el in ends.items():
        if len(el) != 1: continue
        i, p = el[0]
        if PADP.match(p) or SUP.match(p): continue
        n = PINNET.get((i, p), '?')
        (R['SINGLE_NC'] if n.startswith('NC_') else R['SINGLE']).append({'inst': i, 'pin': p, 'cell': RINST.get(i), 'ref_net': n,
            'top_net_name': raw['top_net_names'].get(str(c))})
    R['_named'] = named; R['_ends'] = ends
    return R
def lefdir():
    D = collections.defaultdict(dict)
    for f in os.listdir(os.path.join(run, 'lef')):
        t = open(os.path.join(run, 'lef', f)).read()
        for mac in re.finditer(r'MACRO\s+(\S+)(.*?)END\s+\1', t, re.S):
            for pm in re.finditer(r'PIN\s+(\S+)(.*?)END\s+\1', mac.group(2), re.S):
                d = re.search(r'DIRECTION\s+(\w+)', pm.group(2)); u = re.search(r'USE\s+(\w+)', pm.group(2))
                D[mac.group(1)][pm.group(1)] = ((d.group(1) if d else 'INOUT'), (u.group(1) if u else 'SIGNAL'))
    return D
LD = lefdir()
def inputs(R, B):
    # a pin is an INPUT when the block scan found its port reaching only MOS gates, or (cells the scan does not split out:
    # provider pads inside the ring, the skipped macro) its LEF says DIRECTION INPUT
    def kind(cell, pin):
        b = B.get(cell) or B.get(cell.replace('$', '_D_'))
        if b and 'gate_only_ports' in b: return 'IN' if pin in b['gate_only_ports'] else 'DRV'
        d = LD.get(base(cell), {}).get(pin) or LD.get(RINST.get(cell, ''), {}).get(pin)
        return 'IN' if d and d[0] == 'INPUT' and d[1] == 'SIGNAL' else 'DRV'
    cellof = {i: s['cell'] for i, s in R['_named'].items()}
    und = []
    for c, el in R['_ends'].items():
        ks = [kind(cellof[i], p) for i, p in el]
        if ks and all(k == 'IN' for k in ks):
            und.append({'ends': el, 'ref_nets': sorted(set(PINNET.get(e, '?') for e in el))})
    fin = []
    for i, s in R['_named'].items():
        b = B.get(s['cell']) or {}
        conn = set(pp for p, v in s['pins'].items() for pp in p.split(',') if any(x is not None for x in v))
        for p in b.get('gate_only_ports', []):
            if p not in conn: fin.append({'inst': i, 'cell': s['cell'], 'pin': p, 'ref_net': PINNET.get((i, p), '(not in chip.conn)')})
        if not b:
            for p, (d, u) in LD.get(base(s['cell']), {}).items():
                if d == 'INPUT' and u == 'SIGNAL' and p not in conn:
                    fin.append({'inst': i, 'cell': s['cell'], 'pin': p, 'ref_net': PINNET.get((i, p), '(not in chip.conn)'), 'from': 'LEF'})
    return und, fin
res = {}
# ---- (a) top
rawf = os.path.join(out, 'top_raw.json'); top_extract(rawf)
TOPR = judge(json.load(open(rawf)))
# ---- negative control (2): cut the top wiring at one enable pin
def lef_pin(master, pin):
    f = os.path.join(run, 'lef', master + '.lef')
    if not os.path.exists(f): return None
    t = open(f).read(); m = re.search(r'PIN %s\b(.*?)END %s' % (re.escape(pin), re.escape(pin)), t, re.S)
    if not m: return None
    r = re.search(r'RECT\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)', m.group(1))
    return [float(v) for v in r.groups()] if r else None
negpick = None
for n, el in REF.items():
    if n.startswith('NC_') or SUP.match(n) or len(el) < 2: continue
    for i, p in el:
        mm = [m for m in man if m['name'] == i]
        if p == 'EN' and mm and mm[0]['trans'].startswith('r0') and lef_pin(RINST[i], p):
            negpick = (n, i, p, mm[0]); break
    if negpick: break
if negpick:
    n, i, p, m = negpick; r = lef_pin(RINST[i], p); x, y = [int(v) / 1000 for v in m['trans'].split()[1].split(',')]
    lf = open(os.path.join(run, 'lef', RINST[i] + '.lef')).read(); o = re.search(r'ORIGIN\s+([-\d.]+)\s+([-\d.]+)', lf); ox, oy = (float(o.group(1)), float(o.group(2))) if o else (0, 0)
    box = (x + r[0] + ox - 3, y + r[1] + oy - 3, x + r[2] + ox + 3, y + r[3] + oy + 3)
    negf = os.path.join(out, 'top_raw_neg.json'); top_extract(negf, 'NEGCUT=%.3f,%.3f,%.3f,%.3f' % box)
    J = judge(json.load(open(negf))); NEGJ = (J, n, i, p)
    hit = [k for k in ('PIN_OPEN', 'SPLIT', 'SINGLE') for e in J[k] if e.get('net', e.get('ref_net')) == n]
    res['neg_top'] = {'net': n, 'inst': i, 'pin': p, 'cut_box_um': box, 'caught': bool(hit), 'reported_as': sorted(set(hit))}
else: res['neg_top'] = {'caught': False, 'why': 'no enable pin found to cut'}
# ---- (b) blocks
bo = os.path.join(out, 'blocks'); bs = [x for x in A if x.startswith('--blocks-skip=')]
cmd = [sys.executable, os.path.join(K, 'k5_blocks.py'), os.path.join(run, 'chip/pt_chip_top.gds'), bo] + (['--skip', bs[0].split('=', 1)[1]] if bs else [])
subprocess.run(cmd); B = json.load(open(os.path.join(bo, 'k5_blocks.json')))
res['blocks'] = {'cells': len(B), 'mos': sum(v.get('mos') or 0 for v in B.values()), 'errors': sorted(c for c, v in B.items() if 'error' in v),
                 'FLOAT': {c: v['float'] for c, v in B.items() if v.get('float') and v.get('confirmed', True)},
                 'KLAYOUT_ONLY': {c: v['float'] for c, v in B.items() if v.get('float') and v.get('confirmed') is False}, 'skipped': bs[0].split('=', 1)[1].split(',') if bs else []}
U, F = inputs(TOPR, B); TOPR['UNDRIVEN'] = U; TOPR['FLOAT_INPUT'] = F
if negpick:
    J, n, i, p_ = NEGJ; U2, F2 = inputs(J, B)
    h2 = [e for e in F2 if e['inst'] == i and e['pin'] == p_] + [e for e in U2 if (i, p_) in [tuple(x) for x in e['ends']]]
    if h2: res['neg_top']['caught'] = True; res['neg_top']['reported_as'] = sorted(set(res['neg_top']['reported_as']) | {'FLOAT_INPUT/UNDRIVEN'})
res['top'] = {k: v for k, v in TOPR.items() if not k.startswith('_')}
p = subprocess.run([sys.executable, os.path.join(K, 'k5_blocks.py'), os.path.join(run, 'chip/pt_chip_top.gds'), bo, '--only', 'iso_pd', '--neg'], capture_output=True, text=True)
res['neg_block'] = {'cell': 'iso_pd', 'caught': 'NEG True' in p.stdout, 'log': p.stdout.strip()[-200:]}
json.dump(res, open(os.path.join(out, 'k5.json'), 'w'), indent=1)
T = res['top']; L = ['K5 %s' % run, 'top: GDS subckts %d, ref instances %d, bound %d, UNBOUND %d, UNKNOWN %d, PIN_OPEN %d, SPLIT %d, SINGLE %d (NC_ %d), antenna diodes %d'
     % (T['gds_subcircuits'], T['ref_instances'], T['bound'], len(T['UNBOUND']), len(T['UNKNOWN']), len(T['PIN_OPEN']), len(T['SPLIT']), len(T['SINGLE']), len(T['SINGLE_NC']), T['flow_antenna_diodes'])]
T['UNDRIVEN'] = T.get('UNDRIVEN', []); L[-1] += ', UNDRIVEN %d, FLOAT_INPUT %d' % (len(T['UNDRIVEN']), len(T['FLOAT_INPUT']))
for k in ('UNBOUND', 'UNKNOWN', 'PIN_OPEN', 'SPLIT', 'SINGLE', 'UNDRIVEN', 'FLOAT_INPUT'):
    for e in T[k]: L.append('  %s %s' % (k, json.dumps(e)))
b = res['blocks']; L.append('blocks: %d cells, %d MOS, FLOAT in %d cells, errors %s, skipped %s' % (b['cells'], b['mos'], len(b['FLOAT']), b['errors'], b['skipped']))
for c, f in b['FLOAT'].items(): L.append('  FLOAT %s %s' % (c, json.dumps(f)))
for c, f in b['KLAYOUT_ONLY'].items(): L.append('  KLAYOUT_ONLY (Magic on the same bytes: driven; not a finding) %s %s' % (c, json.dumps(f)))
L.append('neg top (cut %s %s.%s): %s' % (res['neg_top'].get('net'), res['neg_top'].get('inst'), res['neg_top'].get('pin'), 'DETECTED' if res['neg_top']['caught'] else 'MISSED'))
L.append('neg block (seeded floating gate): %s' % ('DETECTED' if res['neg_block']['caught'] else 'MISSED'))
open(os.path.join(out, 'k5.txt'), 'w').write('\n'.join(L) + '\n'); print('\n'.join(L))
sys.exit(0 if res['neg_top']['caught'] and res['neg_block']['caught'] else 1)
