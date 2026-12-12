#!/usr/bin/env python3
"""Known-answer + negative controls of the signoff harness (cheap, no tool runs):   signoff_selftest.py <checked run dir>

Builds throw-away copies of a fully checked run (GDS symlinked, small result files copied), with the chip's stored
baseline set to that run's own counts, and requires: the unchanged copy passes; each injected fault reads as expected
(gate fail, count above baseline -> regressed, new rule class -> fail, stale result -> fail). Runs signoff.py
--collect-only --all on each copy. The chip comes from the run's check_conn.json (or SIGNOFF_CHIP)."""
import json, os, shutil, subprocess, sys, tempfile
SO = os.path.dirname(os.path.abspath(__file__)); SRC = os.path.abspath(sys.argv[1])
CHIP = os.environ.get('SIGNOFF_CHIP') or json.load(open(SRC + '/check_conn.json'))['chip']
KSET = 'analog'
FILES = ['place.log', 'place.json', 'route/route.log', 'route/routed.def', 'check_conn.json', 'lvs/chip/lvs.json', 'lvs/padsup.log',
         'shortcheck.json', 'grid_conn.txt', 'lvs/pt_chip_top.ref.spice', 'signoff/chip_smoke/summary.json'] + [f'drc/chip_{d}/{f}' for d in ('main', 'antenna', 'density', 'filled_density') for f in ('counts.json', 'meta.txt')] + \
        [f'fill/{KSET}_filled.src_sha256', 'signoff/cup/cup_audit.json', 'signoff/cup/negctl.json', 'drc/chip_filled_density_negctl/counts.json', 'drc/chip_filled_density_negctl/src_sha256']
# Pad-ended routed straps need the same endpoint boxes as the original grid check.
if os.path.isfile(SRC + '/pads.json'):
    FILES.append('pads.json')
if os.path.isfile(SO + '/lvs/run_top_lvs_bb.sh') and os.path.isfile(SRC + '/signoff/lvs_bb/summary.json'):
    FILES.append('signoff/lvs_bb/summary.json')
ECO = os.path.isfile(SRC + '/route/eco.sha256')
if ECO:
    import eco_route
    FILES.remove('route/route.log')
    FILES.append('route/eco.sha256')
    FILES.extend(f for f in eco_route.inputs(CHIP) if f not in FILES and not f.endswith('.gds'))
TMP = tempfile.mkdtemp(prefix='signoff_selftest_')
def make(name):
    r = f'{TMP}/{name}'; os.makedirs(r + '/chip')
    os.symlink(SRC + '/chip/pt_chip_top.gds', r + '/chip/pt_chip_top.gds')
    os.makedirs(r + '/fill'); os.symlink(SRC + f'/fill/{KSET}_filled.gds', r + f'/fill/{KSET}_filled.gds')
    if ECO:
        os.symlink(SRC + '/placed.gds', r + '/placed.gds')
    for f in FILES:
        os.makedirs(os.path.dirname(f'{r}/{f}'), exist_ok=True); shutil.copy(f'{SRC}/{f}', f'{r}/{f}')   # copies are newer than the GDS
    # gate-only checks the harness logic is tested on, set to their passing state (the selftest tests the harness, not the chip)
    p = f'{r}/drc/chip_filled_density/counts.json'; json.dump({'total': 0, 'rules': {}}, open(p, 'w'))
    p = f'{r}/signoff/cup/cup_audit.json'; d = json.load(open(p)); d['openings_with_non_stack'] = 0
    for x in d['pads']: x['non_stack'] = {}
    json.dump(d, open(p, 'w'))
    return r
def run(r, base):
    bf = f'{r}/base.json'; json.dump(base, open(bf, 'w'))
    env = dict(os.environ, SIGNOFF_BASELINE=bf)
    p = subprocess.run(['python3', SO + '/signoff.py', CHIP, r, '--collect-only', '--all'], env=env, capture_output=True, text=True)
    return p.returncode, {c['check']: c['status'] for c in json.load(open(r + '/signoff/signoff.json'))['checks']}
def edit(r, f, fn):
    p = f'{r}/{f}'; t = open(p).read(); n = fn(t); assert n != t, f'mutation of {f} did not apply'; open(p, 'w').write(n)

r0 = make('ref'); _, _ = run(r0, {'counts': {}})
base = {'counts': {m: cl for c in json.load(open(r0 + '/signoff/signoff.json'))['checks'] for m, cl in c.get('counts', {}).items()}}
ok = True
def expect(name, mut, want):
    global ok
    r = make(name); mut(r); rc, st = run(r, base)
    bad = {k: (st.get(k), v) for k, v in want.items() if st.get(k) != v}
    if name == 'clean': bad.update({k: v for k, v in st.items() if v not in ('pass', 'info', 'absent')})
    good = not bad and (rc == 0) == (name == 'clean')
    print(f'{"PASS" if good else "FAIL"} {name:<22} rc {rc} {bad if bad else ""}'); ok &= good

def lvs_short(r):
    d = json.load(open(r + '/lvs/chip/lvs.json'))
    d['findings'].append(dict(net='CLK_REF', status='short', pins=2, pieces=1, not_connected=[], shorted_to=['por.VDD'], internal=[]))
    d['by_name']['short'] = d['by_name'].get('short', 0) + 1; json.dump(d, open(r + '/lvs/chip/lvs.json', 'w'))
def drc_up(r, tag, rule, n):
    p = f'{r}/drc/chip_{tag}/counts.json'; d = json.load(open(p)); d['rules'][rule] = d['rules'].get(rule, 0) + n; d['total'] += n
    json.dump(d, open(p, 'w'))
def gc_join(r):
    edit(r, 'grid_conn.txt', lambda t: t.replace('"stub_nets": ["VDD"]', '"stub_nets": ["VDD", "VSS"]', 1))
def gc_json(r, fn):
    p = r + '/grid_conn.txt'; L = open(p).read().split('\n'); i = L.index('JSON') + 1
    d = json.loads(L[i]); fn(d); L[i] = json.dumps(d); open(p, 'w').write('\n'.join(L))
def lvs_bb_fail(r):
    p = f'{r}/signoff/lvs_bb/summary.json'; d = json.load(open(p)); d['pass'] = False; json.dump(d, open(p, 'w'))
def stale(r):
    os.utime(r + '/lvs/chip/lvs.json', (1, 1))
expect('clean', lambda r: None, {})
if ECO:
    for label, path in [('patch', 'obs/route.patch'), ('report', 'obs/final-def-drc.rpt'),
                        ('DEF', 'route/routed.def'), ('manifest', 'route/eco.sha256')]:
        expect('drt changed ' + label, lambda r: edit(r, path, lambda t: t + '\n'), {'drt': 'fail'})
else:
    expect('drt up', lambda r: edit(r, 'route/route.log', lambda t: t + '\n[INFO DRT-0199]   Number of violations = 999.\n'), {'drt': 'regressed'})
expect('macro supply open', lambda r: edit(r, 'place.log', lambda t: t.replace('macro supply OK', 'macro supply VDD OPEN')), {'macro_supply': 'fail'})
expect('lvs real short', lvs_short, {'lvs_name': 'fail'})
expect('lvs stale', stale, {'lvs_name': 'fail'})
expect('padsup fail', lambda r: edit(r, 'lvs/padsup.log', lambda t: t.replace('PAD SUPPLY OK', 'PAD SUPPLY FAIL')), {'padsup': 'fail'})
expect('check_conn fail', lambda r: edit(r, 'check_conn.json', lambda t: t.replace('"pass_": true', '"pass_": false')), {'check_conn': 'fail'})
expect('shortcheck join', lambda r: edit(r, 'shortcheck.json', lambda t: t.replace('"vdd_vss_one_net": false', '"vdd_vss_one_net": true')), {'shortcheck': 'fail'})
expect('grid VDD/VSS join', gc_join, {'grid_conn': 'fail'})
expect('chip_smoke fail', lambda r: edit(r, 'signoff/chip_smoke/summary.json', lambda t: t.replace('"pass": true', '"pass": false')), {'chip_smoke': 'fail'})
expect('chip_smoke conn-only', lambda r: edit(r, 'signoff/chip_smoke/summary.json', lambda t: t.replace('"mode": "layout"', '"mode": "conn"')), {'chip_smoke': 'fail'})
if base['counts']['antenna']:
    expect('antenna up', lambda r: drc_up(r, 'antenna', sorted(base['counts']['antenna'])[0], 1), {'antenna': 'regressed'})
else:
    expect('antenna up', lambda r: drc_up(r, 'antenna', 'ANT.6', 1), {'antenna': 'fail'})
expect('drc new class', lambda r: drc_up(r, 'main', 'V1.1', 1), {'drc_main': 'fail'})
expect('drc other gds', lambda r: edit(r, 'drc/chip_main/meta.txt', lambda t: t.replace('sha256=', 'sha256=0')), {'drc_main': 'fail'})
if 'pads.json' in FILES and CHIP == 'rf' and ECO:
    expect('grid missing pad boxes', lambda r: os.remove(r + '/pads.json'), {'grid_conn': 'fail'})
expect('grid block unfed', lambda r: gc_json(r, lambda d: d['unfed'].append('selftest_block VDD')), {'grid_conn': 'fail'})
expect('grid floating pin', lambda r: gc_json(r, lambda d: d['pieces'].append(dict(id=99999, stub_nets=[], n_stubs=0, pins=['selftest.VDD']))), {'grid_conn': 'fail'})
if os.path.isfile(SO + '/lvs/run_top_lvs_bb.sh') and os.path.isfile(SRC + '/signoff/lvs_bb/summary.json'):
    FILES.append('signoff/lvs_bb/summary.json'); expect('lvs_bb fail', lvs_bb_fail, {'lvs_bb': 'fail'})
else: print('SKIP lvs_bb fail           (hook or summary not in this tree / run)')
expect('density after fill', lambda r: drc_up(r, 'filled_density', 'DCF.1a', 1), {'density_filled': 'fail'})
def negctl_blind(r):
    p = f'{r}/drc/chip_filled_density_negctl/counts.json'; json.dump({'total': 0, 'rules': {}}, open(p, 'w'))
expect('density negctl blind', negctl_blind, {'density_filled': 'fail'})
expect('fill of other gds', lambda r: edit(r, f'fill/{KSET}_filled.src_sha256', lambda t: '0' + t), {'density_filled': 'fail'})
def cup_hit(r):
    p = r + '/signoff/cup/cup_audit.json'; d = json.load(open(p)); d['openings_with_non_stack'] += 1
    d['pads'][0]['non_stack']['COMP'] = dict(area_um2=1.0); json.dump(d, open(p, 'w'))
expect('cup shape under pad', cup_hit, {'cup': 'fail'})
expect('cup negctl blind', lambda r: edit(r, 'signoff/cup/negctl.json', lambda t: t.replace('"COMP"', '"XCOMP"')), {'cup': 'fail'})
# every signoff check must have a must-fail case here, or a stated reason why not
import re as _re
EXEMPT = {'check_top': 'reruns from a HEAD export; its own --selftest is a gate of the check',
          'density': 'report-only before fill, no gate',
          'lvs_bb': 'covered when the hook is in the tree (case above)'}
COVERED = set(_re.findall(r"expect\('[^']+', .*?\{'(\w+)': '(?:fail|regressed)'\}\)", open(__file__).read()))
names = _re.findall(r"\('(\w+)', c_\w+\)", open(SO + '/signoff.py').read())
miss = [n for n in names if n not in COVERED and n not in EXEMPT]
print('COVERAGE', 'PASS' if not miss else f'FAIL: no must-fail case for {miss}'); ok &= not miss
shutil.rmtree(TMP, ignore_errors=True)
print('SIGNOFF SELFTEST', 'PASS' if ok else 'FAIL'); sys.exit(0 if ok else 1)
