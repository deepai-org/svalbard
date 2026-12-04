#!/usr/bin/env python3
"""K5(b) floating transistor gates in every block / pad cell placed in the chip GDS.
  k5_blocks.py <chip.gds> <outdir> [--only cell,..] [--skip cell,..] [--neg]
Each distinct cell instantiated at the top of the chip GDS (router wiring excluded) is written out of THAT GDS (the shipped
bytes, not the block's own publish directory) and extracted alone with the PDK KLayout LVS deck (run_lvs.py switches,
--net_only, deep, top_lvl_pins) in the tool image: no full-chip flat extraction. The extracted netlist is flattened per
block and every MOS gate net is classed:
  driven   the gate net, joined through resistors, reaches a MOS source/drain, a diode/BJT terminal or a block port (label)
  FLOAT    otherwise (connected only to gates and/or capacitor plates) -> the gate floats
A port-driven gate is judged by k5_top.py (is that port driven at the chip top).
--neg: seeded defect: one extracted netlist copy gets a new MOS whose gate is a fresh internal net; it must be FLOAT.
Result: <outdir>/<cell>.k5.json and <outdir>/k5_blocks.json. Work files are deleted."""
import json, os, re, shutil, subprocess, sys, collections
IMG = 'svalbard/librelane-gf180-guarded:2026.11'
LVSD = '/foss/pdks/ciel/gf180mcu/versions/f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7/gf180mcuD/libs.tech/klayout/tech/lvs'
args = sys.argv[1:]; gds = os.path.abspath(args[0]); out = os.path.abspath(args[1]); os.makedirs(out, exist_ok=True)
only = set(args[args.index('--only') + 1].split(',')) if '--only' in args else None
skip = set(args[args.index('--skip') + 1].split(',')) if '--skip' in args else set()
NEG = '--neg' in args
UG = f'{os.getuid()}:{os.getgid()}'
def dock(mounts, cmd, name):
    v = sum((['-v', m] for m in mounts), [])
    return subprocess.run(['docker', 'run', '--rm', '--name', name, '--network', 'none', '--cpus', '2', '--memory', '16g', '--user', UG,
                           '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1'] + v + ['--entrypoint', '/bin/bash', IMG, '-c',
                           'export PATH=/foss/tools/bin:/foss/tools/klayout:$PATH; ' + cmd], capture_output=True, text=True)
# 1. split: one GDS per distinct top-level child cell (KLayout python in the image)
split = os.path.join(out, 'split'); os.makedirs(split, exist_ok=True)
open(os.path.join(out, '_split.py'), 'w').write(r'''
import klayout.db as db, sys, json
ly = db.Layout(); ly.read(sys.argv[1]); top = ly.cell('pt_chip_top'); seen = {}
for i in top.each_inst():
    c = i.cell
    if c.name in seen or c.name.startswith('pt_top_wiring') or c.is_proxy() and False: continue
    seen[c.name] = 1
    o = db.SaveLayoutOptions(); o.add_cell(c.cell_index())
    ly.write('/o/split/%s.gds' % c.name.replace('$', '_D_'), o)
# shapes drawn directly in the top cell are not a block: listed
json.dump(sorted(seen), open('/o/cells.json', 'w'))
''')
if not os.path.exists(os.path.join(out, 'cells.json')):
    r = dock([f'{os.path.dirname(gds)}:/g0:ro', f'{out}:/o'], f'python3 /o/_split.py /g0/{os.path.basename(gds)}', 'k5-split-%d' % os.getpid())
    if r.returncode: print(r.stdout[-2000:], r.stderr[-2000:]); sys.exit(2)
cells = json.load(open(os.path.join(out, 'cells.json')))
MOS = re.compile(r'^(nfet|pfet)_', re.I)
def parse(txt):
    txt = re.sub(r'\n\+', ' ', txt); subs = {}; cur = None
    for l in txt.splitlines():
        w = l.split()
        if not w or w[0].startswith('*'): continue
        if w[0].lower() == '.subckt': cur = w[1]; subs[cur] = {'pins': w[2:], 'el': []}
        elif w[0].lower() == '.ends': cur = None
        elif cur: subs[cur]['el'].append(w)
    return subs
def flatten(subs, top):
    E = []  # (kind, model, nodes)
    def rec(c, pref, mp):
        for w in subs[c]['el']:
            k = w[0][0].upper(); nodes = [x for x in w[1:] if '=' not in x]
            if k == 'X':
                m = nodes[-1]; nn = nodes[:-1]
                if m in subs:
                    rec(m, pref + w[0] + '/', {p: (mp.get(n, pref + n)) for p, n in zip(subs[m]['pins'], nn)}); continue
                E.append(('X', m, [mp.get(n, pref + n) for n in nn]))
            else:
                if k == 'M': model = nodes[4]; nn = nodes[:4]
                elif k in 'RC': model = nodes[2] if len(nodes) > 2 else k; nn = nodes[:2]
                elif k == 'D': model = nodes[2] if len(nodes) > 2 else 'D'; nn = nodes[:2]
                elif k == 'Q': model = nodes[-1]; nn = nodes[:-1]
                else: model = k; nn = nodes
                E.append((k, model, [mp.get(n, pref + n) for n in nn]))
    rec(top, '', {p: p for p in subs[top]['pins']})
    return E
def analyse(subs, top):
    E = flatten(subs, top); ports = set(subs[top]['pins'])
    par = {}
    def f(x):
        while par.get(x, x) != x: par[x] = par.get(par[x], par[x]); x = par[x]
        return x
    def u(a, b): par[f(a)] = f(b)
    gates = collections.defaultdict(list); drv = set(); nmos = 0
    for k, m, nn in E:
        km = k if k != 'X' else ('M' if MOS.match(m) else ('R' if re.search(r'res|ppoly|npoly|rm\d|rpoly', m, re.I) else ('C' if re.search(r'cap|mim', m, re.I) else ('D' if re.search(r'diode|^d', m, re.I) else 'Q'))))
        if km == 'M':
            nmos += 1; d, g, s, b = nn[:4]; gates[g].append(m); drv.update([d, s])
        elif km == 'R': u(nn[0], nn[1]); drv.update(nn[2:])     # 3rd terminal (well) of a poly R
        elif km == 'C': pass
        else: drv.update(nn)
    dc = set(f(x) for x in drv | ports)
    fl = [{'net': g, 'gates': len(v), 'models': sorted(set(v))} for g, v in gates.items() if f(g) not in dc]
    # ports that reach only MOS gates (and caps), not a source/drain, diode or BJT: block inputs (must be driven at the top)
    dn = set(f(x) for x in drv); gn = set(f(g) for g in gates)
    gate_only = sorted(p for p in ports if f(p) not in dn and f(p) in gn and sum(1 for q in ports if f(q) == f(p)) == 1)
    analyse.gate_only = gate_only
    return nmos, fl
res = {}
for c in cells:
    if only and c not in only or c in skip: continue
    fn = c.replace('$', '_D_'); jf = os.path.join(out, fn + '.k5.json')
    if os.path.exists(jf) and not NEG: res[c] = json.load(open(jf)); continue
    w = os.path.join(out, 'w_' + fn); os.makedirs(w, exist_ok=True)
    open(os.path.join(w, 'dummy.spice'), 'w').write(f'.subckt {c}\n.ends\n')
    sw = ('thr=2 run_mode=deep metal_top=11K mim_option=B metal_level=5LM poly_res=1k mim_cap=2 lvs_sub=gf180mcu_gnd verbose=false spice_net_names=true '
          'spice_comments=false scale=false schematic_simplify=false net_only=true top_lvl_pins=true combine=false purge=false purge_nets=false '
          f"topcell='{c}' input=/s/{fn}.gds schematic=/w/dummy.spice report=/w/out.lvsdb target_netlist=/w/out.cir")
    cir = os.path.join(w, 'out.cir')
    if not os.path.exists(cir):
        r = dock([f'{split}:/s:ro', f'{w}:/w'], f'cd /w; klayout -b -r {LVSD}/gf180mcu.lvs ' + ' '.join('-rd ' + x for x in sw.split()) + ' > /w/log 2>&1', 'k5-blk-%d' % os.getpid())
    if not os.path.exists(cir):
        res[c] = {'cell': c, 'error': 'no extracted netlist', 'log': open(os.path.join(w, 'log')).read()[-600:] if os.path.exists(os.path.join(w, 'log')) else ''}
    else:
        txt = open(cir).read()
        if NEG:
            txt = re.sub(r'(\.subckt\s+%s\b[^\n]*\n)' % re.escape(c), r'\1M_K5NEG k5neg_d k5neg_floatgate k5neg_d k5neg_d nfet_03v3 L=0.28u W=1u\n', txt, count=1, flags=re.I)
        subs = parse(txt); top = c if c in subs else [k for k in subs][-1]
        nmos, fl = analyse(subs, top)
        res[c] = {'cell': c, 'mos': nmos, 'float': fl, 'ports': len(subs[top]['pins']), 'gate_only_ports': analyse.gate_only}
        if fl and not NEG:      # second, independent extractor (Magic, from the same split GDS): a KLayout-only FLOAT is an extractor disagreement
            open(os.path.join(w, 'mg.tcl'), 'w').write(f'crashbackups stop\ngds read /s/{fn}.gds\nload {c}\nselect top cell\nextract do local\nextract all\next2spice lvs\next2spice -o /w/mg.spice\nquit -noprompt\n')
            dock([f'{split}:/s:ro', f'{w}:/w'], 'cd /w; magic -dnull -noconsole -rcfile /foss/pdks/gf180mcuD/libs.tech/magic/gf180mcuD.magicrc /w/mg.tcl < /dev/null > /w/mg.log 2>&1', 'k5-mg-%d' % os.getpid())
            mf = os.path.join(w, 'mg.spice')
            if os.path.exists(mf):
                ms = parse(open(mf).read()); mt = [k for k in ms if k == c] or [k for k in ms if k.lower() == c.lower()] or list(ms)[-1:]
                mm, mfl = analyse(ms, mt[0]); res[c]['magic'] = {'mos': mm, 'float': mfl}
                res[c]['confirmed'] = bool(mfl)
            else: res[c]['magic'] = {'error': 'no magic netlist'}
        if NEG: res[c]['neg_caught'] = any(x['net'] == 'k5neg_floatgate' for x in fl)
    if not NEG: json.dump(res[c], open(jf, 'w'), indent=1)
    if not NEG and os.environ.get('K5_KEEP') != '1': shutil.rmtree(w, ignore_errors=True)
    print('K5BLK %-32s mos %5s float %s %s' % (c, res[c].get('mos'), len(res[c].get('float', [])) if 'float' in res[c] else 'ERR', ('NEG ' + str(res[c].get('neg_caught'))) if NEG else ''), flush=True)
if not NEG: json.dump(res, open(os.path.join(out, 'k5_blocks.json'), 'w'), indent=1)
