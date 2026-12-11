#!/usr/bin/env python3
"""Signoff harness of one assembled chip (called by signoff.sh; see README.md "Signoff harness").

  signoff.sh <rf|wired> <ASM_RUN dir> [--all] [--collect-only] [--update-baseline [--provisional] --reason "..."]

Runs or collects every check on the run, cheap checks first, and writes <run>/signoff/signoff.json plus a table on
stdout. Each check reads pass / fail / regressed (or info = reported only, absent = optional hook not installed,
not run = skipped after a fail). A result already in the run is collected when it is newer than chip/pt_chip_top.gds
(DRC: when its meta.txt sha256 is the GDS's); otherwise the existing script is rerun (one heavy job at a time).
--collect-only never reruns: a stale or missing result is a fail. Fail fast: stops after the first fail unless --all.

Verdict per check: a gate (must hold) that does not hold -> fail. Counted metrics (marked with a baseline) are compared
with baseline/<chip>.json: a count above the baseline -> regressed; a class (rule, finding kind) with a nonzero count
that the baseline does not carry -> fail. Exit 0 only if no check is fail or regressed and a baseline exists.
--update-baseline writes baseline/<chip>.json from this run's counts (all checks run; refused if any gate fails);
commit it by pathspec with the reason."""
import json, os, re, subprocess, sys, time, hashlib, tempfile, shutil, datetime

SO = os.path.dirname(os.path.abspath(__file__)); INTEG = os.path.dirname(SO); ASM = INTEG + '/assembly'
ROOT = os.path.abspath(INTEG + '/../../..')
args = [a for a in sys.argv[1:]]
def opt(name):
    if name in args: args.remove(name); return True
    return False
ALL = opt('--all'); COLLECT = opt('--collect-only'); UPDATE = opt('--update-baseline'); PROV = opt('--provisional')
REASON = None
if '--reason' in args:
    i = args.index('--reason'); REASON = args[i+1]; del args[i:i+2]
if len(args) != 2 or args[0].replace('pt_', '') not in ('rf', 'wired'):
    sys.exit(__doc__)
CHIP = args[0].replace('pt_', ''); RUN = os.path.abspath(args[1])
KSET = 'analog'   # release fill keep-out set, both chips (INT-40)
if UPDATE:
    ALL = True
    if not REASON: sys.exit('--update-baseline needs --reason "<why the baseline moves>"')
GDS = RUN + '/chip/pt_chip_top.gds'
if not os.path.isfile(GDS): sys.exit(f'no {GDS}')
OUT = RUN + '/signoff'; os.makedirs(OUT, exist_ok=True)
BASEF = os.environ.get('SIGNOFF_BASELINE') or f'{SO}/baseline/{CHIP}.json'      # override: selftest only
BASE = json.load(open(BASEF)) if os.path.isfile(BASEF) else None

ENV = dict(os.environ, OMP_NUM_THREADS='1', ASM_RUN=RUN, SIGNOFF_RUN=RUN, SIGNOFF_CHIP=CHIP)
ENV.setdefault('KH_CONN', '1')      # the plan runs are KH_CONN=1 (FLOORPLAN_PLAN.md); check_conn skips without it
if 'ASM_DATA' not in ENV:           # worktree: data (PDK decks, untracked inputs) from the main checkout
    wl = subprocess.run(['git', '-C', ROOT, 'worktree', 'list', '--porcelain'], capture_output=True, text=True).stdout
    main = wl.split('\n')[0].replace('worktree ', '').strip()
    if main and os.path.realpath(main) != os.path.realpath(ROOT): ENV['ASM_DATA'] = main
GMT = os.path.getmtime(GDS)
def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 22), b''): h.update(b)
    return h.hexdigest()
GSHA = sha256(GDS)
def fresh(p): return os.path.isfile(p) and os.path.getmtime(p) >= GMT
def sh(cmd, log=None, **kw):
    """run one command (one heavy job at most); stdout to log file if given; returns (rc, text)"""
    t0 = time.time(); print(f'   .. {cmd if isinstance(cmd, str) else " ".join(cmd)}', flush=True)
    r = subprocess.run(cmd, shell=isinstance(cmd, str), env=ENV, capture_output=True, text=True, **kw)
    if log: open(log, 'w').write(r.stdout + r.stderr)
    print(f'   .. rc {r.returncode}, {time.time()-t0:.0f} s', flush=True)
    return r.returncode, r.stdout + r.stderr
class Fail(Exception): pass
def need(p, rerun, what):
    """collect p if fresh, else rerun (unless --collect-only); returns 'collected' or 'rerun'"""
    if fresh(p): return 'collected'
    if COLLECT: raise Fail(f'{what}: {os.path.relpath(p, RUN)} missing or older than the GDS (--collect-only)')
    if rerun is None: raise Fail(f'{what}: {os.path.relpath(p, RUN)} missing or stale and no script in this tree to rerun it')
    rerun()
    if not fresh(p): raise Fail(f'{what}: rerun wrote no {os.path.relpath(p, RUN)}')
    return 'rerun'
TOOL = lambda *c: [ASM + '/tool.sh', CHIP, '-c', *c]

# ------------------------------------------------------------------------------------------------- checks
# each returns dict(gates={name: bool}, counts={metric: {class: n}} (baseline-compared), info={...}, src=...)
def c_check_top():
    """chip-top connectivity regression (chips/check_top.py) on a clean export of HEAD (git archive), plus --selftest"""
    head = subprocess.run(['git', '-C', ROOT, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(['git', '-C', ROOT, 'status', '--porcelain', '--', 'projects/programmable_transceiver_platform/integration/chips',
                            'projects/programmable_transceiver_platform/spec', 'projects/programmable_transceiver_platform/rtl'],
                           capture_output=True, text=True).stdout.strip()
    T = tempfile.mkdtemp(prefix='signoff_top_')
    try:
        a = subprocess.run(f'git -C {ROOT} archive HEAD projects/programmable_transceiver_platform scratch/reviews/mode-walk '
                           f'scratch/chip-assembly-v6/run/floorplan-v6.json | tar -x -C {T}', shell=True, capture_output=True, text=True)
        if a.returncode: raise Fail('check_top: git archive of HEAD failed: ' + a.stderr[-300:])
        d = T + '/projects/programmable_transceiver_platform/integration/chips'
        _, o1 = sh(['python3', 'check_top.py', CHIP], cwd=d); _, o2 = sh(['python3', 'check_top.py', CHIP, '--selftest'], cwd=d)
    finally: shutil.rmtree(T, ignore_errors=True)
    open(OUT + '/check_top.log', 'w').write(o1 + o2)
    m = re.search(r'^SUMMARY pt_\w+ (.*) -> (PASS|FAIL)$', o1, re.M)
    if not m: raise Fail('check_top: no SUMMARY line (see signoff/check_top.log)')
    cnt = {k: int(v) for k, v in re.findall(r'(\w+)=(\d+)', m.group(1))}
    mw = re.findall(r'\(mode-walk (\S+) --selftest\) (PASS|FAIL)', o1)
    return dict(gates={'findings 0': sum(cnt.values()) == 0 and m.group(2) == 'PASS', 'selftest PASS': 'SELFTEST PASS' in o2,
                       'mode-walk selftests PASS': bool(mw) and all(v == 'PASS' for _, v in mw)},
                info={'head': head, 'tree dirty (ignored, HEAD checked)': bool(dirty), 'nonzero': {k: v for k, v in cnt.items() if v}},
                src='rerun (HEAD export)')

def c_drt():
    if os.path.isfile(RUN + '/route/eco.sha256'):
        import eco_route
        try:
            return eco_route.check(RUN, CHIP)
        except (OSError, ValueError, KeyError, IndexError) as e:
            raise Fail(f'drt: {e}') from e
    log = RUN + '/route/route.log'
    if not os.path.isfile(log): raise Fail('drt: no route/route.log')
    t = open(log, errors='replace').read(); v = re.findall(r'Number of violations = (\d+)', t)
    if not v: raise Fail('drt: no "Number of violations" in route.log')
    return dict(gates={'ROUTE DONE': 'ROUTE DONE' in t, 'routed.def written': os.path.isfile(RUN + '/route/routed.def')},
                counts={'drt': {'violations': int(v[-1])}}, src='collected route/route.log')

def c_macro_supply():
    t = open(RUN + '/place.log', errors='replace').read() if os.path.isfile(RUN + '/place.log') else ''
    m = re.search(r'macro supply ([A-Z ]*OPEN|OK)', t)
    if not m: raise Fail('macro_supply: place.log has no "macro supply" verdict (rerun place)')
    return dict(gates={'macro supply OK': m.group(1) == 'OK'}, info={'verdict': m.group(0)}, src='collected place.log')

# LVS by name: one rule with the lvs stage (assembly/lvs_short_gate.py, INT-41): every open, split, stray net and every
# shorted_to / internal member not on chips/<chip>/lvs_allowed_shorts.txt fails. No blanket same-name ('*.VDD') waiver and no
# count cap: a switched-island VDD joined to core VDD is a short.
sys.path.insert(0, ASM); import lvs_short_gate as LSG

def c_lvs_name():
    """LVS by name (top_lvs.py, the lvs stage of run.sh): zero findings outside the chip's allow list"""
    p = RUN + '/lvs/chip/lvs.json'
    src = need(p, None if COLLECT else lambda: sh([ASM + '/run.sh', CHIP, 'lvs'], OUT + '/lvs_stage.log'), 'lvs_name')
    d = json.load(open(p)); bn = d.get('by_name')
    if bn is None: raise Fail('lvs_name: lvs.json has no by_name section (run without a manifest?)')
    if not fresh(p): raise Fail('lvs_name: lvs.json older than the GDS')
    probs = LSG.problems(d, LSG.allowed(CHIP))
    return dict(gates={'no open, split, stray or unlisted short (lvs_short_gate)': not probs, 'every ref instance bound': not d.get('instances_in_ref_not_bound')},
                info={'match': bn.get('match', 0), 'findings': probs, 'klayout compare (reported, INT-41)': d.get('klayout_compare')},
                src=src + ' lvs/chip/lvs.json')

def c_check_conn():
    p = RUN + '/check_conn.json'; s = ASM + '/check_conn.py'
    if os.path.isfile(s) and not COLLECT:
        rc, o = sh(['python3', s, CHIP], OUT + '/check_conn.log'); src = 'rerun'
        if 'skipped' in o: raise Fail('check_conn: skipped (KH_CONN=1 not set)')
    else: src = need(p, None, 'check_conn') + (' (check_conn.py not in this tree)' if not os.path.isfile(s) else '')
    if not fresh(p): raise Fail('check_conn: check_conn.json older than the GDS')
    d = json.load(open(p))
    return dict(gates={'pass': bool(d.get('pass_')), 'all counts 0': not any(d.get('counts', {}).values())},
                info={k: v for k, v in d.get('counts', {}).items()}, src=src + ' check_conn.json')

def c_padsup():
    p = RUN + '/lvs/padsup.log'; s = ASM + '/check_padsup.py'
    def rr(): os.makedirs(RUN + '/lvs', exist_ok=True); sh(TOOL('1', 'python3', '/asm/check_padsup.py'), p)
    src = need(p, rr if os.path.isfile(s) else None, 'padsup')
    t = open(p).read(); ok = 'PAD SUPPLY OK' in t
    return dict(gates={'PAD SUPPLY OK': ok and 'PAD SUPPLY FAIL' not in t},
                info={'pins ok': len(re.findall(r' ok$', t, re.M)), 'pins not ok': [l for l in t.split('\n') if re.match(r'^pad\S* \S+ \S+ (?!ok)', l)]},
                src=src + ' lvs/padsup.log')

def c_shortcheck():
    p = RUN + '/shortcheck.json'
    if fresh(p) and json.load(open(p)).get('dropped'): os.utime(p, (0, 0))      # a drop-cell diagnostic run is not the check
    src = need(p, lambda: sh(TOOL('1', 'python3', '/asm/kl_shortcheck.py'), OUT + '/shortcheck.log'), 'shortcheck')
    d = json.load(open(p))
    return dict(gates={'VDD and VSS not one net': not d['vdd_vss_one_net'], 'probes found both nets': d['vdd_nets'] > 0 and d['vss_nets'] > 0},
                info={'VDD probe nets': d['vdd_nets'], 'VSS probe nets': d['vss_nets']}, src=src + ' shortcheck.json')

def c_grid_conn():
    p = RUN + '/grid_conn.txt'
    if fresh(p) and 'MACRONET' not in open(p).read(): os.utime(p, (0, 0))       # a run without MACRONET=1 is not the check
    src = need(p, lambda: sh(TOOL('1', 'bash', '-c', 'MACRONET=1 python3 /repo/scratch/integration/m1-pdn/grid_conn.py'), p), 'grid_conn')
    t = open(p).read(); L = t.split('\n')
    if 'JSON' not in L: raise Fail('grid_conn: no JSON section in grid_conn.txt')
    d = json.loads(L[L.index('JSON') + 1])
    both = [x['id'] for x in d['pieces'] if len(x['stub_nets']) > 1]
    flp = [x['id'] for x in d['pieces'] if not x['n_stubs'] and x['pins']]
    unfed = list(d['unfed'])
    if any(isinstance(u, dict) and u.get('inst') == 'ISLAND_BAR' for u in unfed) and os.path.isfile(RUN + '/place.json'):
        pj = json.load(open(RUN + '/place.json'))
        pcs = {x['id']: x for x in d['pieces']}
        lvs_bad = set()
        if os.path.isfile(RUN + '/lvs/chip/lvs.json'):
            lj = json.load(open(RUN + '/lvs/chip/lvs.json'))
            lvs_bad = {f['net'] for f in lj.get('findings', []) if f.get('pieces', 1) != 1 or f.get('not_connected')}
        ok_boxes = []
        li = pj.get('lo_island') or {}
        vo = sum(b_.get('via4', 0) for b_ in pj.get('island_bars', []) if b_.get('net') == 'VDD_LO')
        if li.get('bbox') and vo > 0 and 'VDD_LO' not in lvs_bad:
            ok_boxes.append(('VDD_LO', li['bbox']))
        for ds in pj.get('drawn_straps', []):
            if ds.get('via4', 0) > 0 and ds.get('box') and ds.get('net') not in lvs_bad:
                ok_boxes.append((ds['net'], ds['box']))
        blk = dict(pj.get('blocks', {}))
        if os.path.isfile(RUN + '/pads.json'):      # v4: pad-ended routed straps (rf RF_TX_P / RF_TX_N -> pad_rf_tx)
            blk.update(json.load(open(RUN + '/pads.json')).get('pads', {}))
        for rs in pj.get('routed_straps', []):      # v4: pin-to-pin routed straps (regulator VOUT -> block VDD, driver -> pad) feed their bar pieces
            a_, b_ = rs.get('a'), rs.get('b')
            if not (isinstance(a_, list) and isinstance(b_, list)) or rs.get('via4', 0) <= 0 or rs.get('net') in lvs_bad:
                continue
            bb = [blk[i]['bbox'] for i in (a_[0], b_[0]) if i in blk and blk[i].get('bbox')]
            if len(bb) == 2:
                ok_boxes.append((rs['net'], [min(x[0] for x in bb), min(x[1] for x in bb), max(x[2] for x in bb), max(x[3] for x in bb)]))
        def _ov(a, b):
            return a[0] <= b[2] + 2 and a[2] >= b[0] - 2 and a[1] <= b[3] + 2 and a[3] >= b[1] - 2
        def _bar_fed(u):
            if not (isinstance(u, dict) and u.get('inst') == 'ISLAND_BAR' and u.get('pins')):
                return False
            return all(pid in pcs and any(_ov(pcs[pid]['bbox'], box) for _, box in ok_boxes) for pid in u['pins'])
        unfed = [u for u in unfed if not _bar_fed(u)]
    stripes = re.findall(r'^MACRO (VDD|VSS) stripes: (\d+) (.*)$', t, re.M)
    stripe_ok = bool(stripes) and all(re.fullmatch(r"\{\(\('%s',\),\): \d+\}" % n, rest) for n, k, rest in stripes)
    return dict(gates={'no VDD/VSS join': not both, 'every block fed': not unfed, 'no floating piece with a supply pin': not flp,
                       'macro stripes on their own net': stripe_ok, 'MACRONET=1 ran': 'MACRONET VDD' in t and 'MACRONET VSS' in t},
                info={'pieces': len(d['pieces']), 'floating pieces': sum(1 for x in d['pieces'] if not x['n_stubs']),
                      'unfed': len(unfed), 'joined pieces': both, 'floating with pins': flp},
                src=src + ' grid_conn.txt')

def drc(deck, tag, gds='chip/pt_chip_top.gds', gsha=None):
    gsha = gsha or GSHA; d = f'{RUN}/drc/{tag}'
    def ok():
        try: return f'sha256={gsha}' in open(d + '/meta.txt').read() and json.load(open(d + '/counts.json')).get('total') is not None
        except OSError: return False
    if ok(): return 'collected', json.load(open(d + '/counts.json'))
    if COLLECT: raise Fail(f'{tag}: drc/{tag} missing or not of this GDS (--collect-only)')
    sh([SO + '/drc/run_drc.sh', gds, 'pt_chip_top', deck, tag, 'live', '2'], OUT + f'/{tag}.log')
    if not ok(): raise Fail(f'{tag}: the deck run wrote no counts for this GDS (see signoff/{tag}.log)')
    if os.path.isfile(d + '/report.lyrdb.gz'):
        r = subprocess.run(['python3', SO + '/drc/locate.py', d + '/report.lyrdb.gz'], env=dict(ENV, N='25'), capture_output=True, text=True)
        open(d + '/by_owner.txt', 'w').write(r.stdout)
    return 'rerun', json.load(open(d + '/counts.json'))
def c_density():
    src, c = drc('density', 'chip_density')
    return dict(gates={}, info={'total (before fill, reported only)': c['total'], 'rules': c['rules']}, src=src + ' drc/chip_density', report_only=True)
def c_density_filled():
    """post-fill density gate (the shuttle precheck's density step): fill the run's GDS with the shuttle fill (keep-out set
    KSET, as release.sh and the assembly fill stage), run the PDK density deck on it: any violation fails. Negative control: the same
    deck on a copy with all fill removed in one 500 um window (fill/unfill_window.py) must report violations."""
    F = RUN + f'/fill/{KSET}_filled.gds'; stamp = RUN + f'/fill/{KSET}_filled.src_sha256'; src = 'collected'
    cur = lambda: os.path.isfile(F) and os.path.isfile(stamp) and open(stamp).read().strip() == GSHA   # fill made by this check from this GDS
    if not cur():
        if COLLECT: raise Fail(f'density_filled: fill/{KSET}_filled.gds missing or not of this GDS (--collect-only)')
        sh([SO + '/fill/run_fill.sh', KSET, '2', 'chip/pt_chip_top.gds'], OUT + '/fill.log'); src = 'rerun'
        if not os.path.isfile(F): raise Fail(f'density_filled: fill wrote no fill/{KSET}_filled.gds (see signoff/fill.log)')
        open(stamp, 'w').write(GSHA + '\n')
    fsha = sha256(F)
    s1, c = drc('density', 'chip_filled_density', f'fill/{KSET}_filled.gds', fsha)
    nd = RUN + '/drc/chip_filled_density_negctl'
    def nok():
        try: return open(nd + '/src_sha256').read().strip() == fsha and json.load(open(nd + '/counts.json')).get('total') is not None
        except OSError: return False
    s2 = 'collected'
    if not nok():
        if COLLECT: raise Fail('density_filled: negative control missing or not of this fill (--collect-only)')
        N = 'fill/negctl_unfilled.gds'
        sh([SO + '/kl.sh', 'fill/unfill_window.py', '-rd', f'inp={F.replace(RUN, "/run")}', '-rd', f'out=/run/{N}'], OUT + '/negctl_unfill.log')
        if not os.path.isfile(f'{RUN}/{N}'): raise Fail('density_filled: negative-control layout not written (see signoff/negctl_unfill.log)')
        sh([SO + '/drc/run_drc.sh', N, 'pt_chip_top', 'density', 'chip_filled_density_negctl', 'live', '2'], OUT + '/chip_filled_density_negctl.log')
        os.remove(f'{RUN}/{N}')
        open(nd + '/src_sha256', 'w').write(fsha + '\n'); s2 = 'rerun'
        if not nok(): raise Fail('density_filled: negative-control deck run wrote no counts')
    n = json.load(open(nd + '/counts.json'))
    return dict(gates={'no density violation after fill': c['total'] == 0, 'negative control detected': (n['total'] or 0) > 0},
                info={'total': c['total'], 'rules': c['rules'], 'negative control': n['rules']},
                src=f'{src} fill, {s1} drc/chip_filled_density, {s2} negctl')
def c_antenna():
    src, c = drc('antenna', 'chip_antenna')
    return dict(gates={}, counts={'antenna': c['rules']}, info={'total': c['total']}, src=src + ' drc/chip_antenna')
def c_drc_main():
    src, c = drc('all,-antenna,-density,-cup', 'chip_main')
    return dict(gates={}, counts={'drc_main': c['rules']}, info={'total': c['total']}, src=src + ' drc/chip_main')

def c_lvs_bb():
    """device-level black-box LVS: hook for signoff/lvs/run_top_lvs_bb.sh <run> <out> (summary.json {pass, gds sha256})"""
    s = SO + '/lvs/run_top_lvs_bb.sh'
    if not os.path.isfile(s): return dict(gates={}, absent=True, info={'hook': 'signoff/lvs/run_top_lvs_bb.sh not in this tree'}, src='-')
    o = OUT + '/lvs_bb'; p = o + '/summary.json'
    cur = lambda: os.path.isfile(p) and GSHA in json.dumps(json.load(open(p)))
    src = 'collected'
    if not cur():
        if COLLECT: raise Fail('lvs_bb: no summary.json of this GDS (--collect-only)')
        sh([s, RUN, o], OUT + '/lvs_bb.log'); src = 'rerun'
        if not cur(): raise Fail('lvs_bb: no summary.json of this GDS after the run (see signoff/lvs_bb.log)')
    d = json.load(open(p))
    return dict(gates={'pass': d.get('pass') is True}, counts={'lvs_bb': d.get('findings_by_kind') or {}}, src=src + ' signoff/lvs_bb/summary.json')

def c_chip_smoke():
    """chip power-up smoke test (verification/chip_smoke/signoff_hook.sh <chip> <run> <out> --layout, summary.json {pass, faults_by_check}):
    a gate. Default: layout mode (bench wired from the netlist extracted from chip/pt_chip_top.gds; current while the summary's
    gds_sha256 is this GDS). SIGNOFF_SMOKE=conn: the quick conn mode (reference netlist; current while netlist_sha256 matches)."""
    s = ROOT + '/projects/programmable_transceiver_platform/verification/chip_smoke/signoff_hook.sh'
    if not os.path.isfile(s): raise Fail('chip_smoke: verification/chip_smoke/signoff_hook.sh not in this tree')
    mode = os.environ.get('SIGNOFF_SMOKE', 'layout')
    if mode not in ('layout', 'conn'): raise Fail(f'chip_smoke: SIGNOFF_SMOKE={mode} (layout | conn)')
    o = OUT + '/chip_smoke'; p = o + '/summary.json'
    key, f = ('gds_sha256', RUN + '/chip/pt_chip_top.gds') if mode == 'layout' else ('netlist_sha256', RUN + '/lvs/pt_chip_top.ref.spice')
    want = sha256(f) if os.path.isfile(f) else None
    def cur():
        try: d = json.load(open(p)); return want is not None and d.get(key) == want and d.get('mode', 'conn') == mode
        except (OSError, ValueError): return False
    src = 'collected'
    if not cur():
        if COLLECT: raise Fail(f'chip_smoke: no {mode}-mode summary.json of this run (--collect-only)')
        sh([s, CHIP, RUN, o] + (['--layout'] if mode == 'layout' else []), OUT + '/chip_smoke.log'); src = 'rerun'
        if not os.path.isfile(p): raise Fail('chip_smoke: hook wrote no summary.json (see signoff/chip_smoke.log)')
    d = json.load(open(p))
    return dict(gates={'pass': d.get('pass') is True, 'negative control detected': d.get('selftest') is True, 'no fault': not d.get('faults_by_check')},
                info={'mode': d.get('mode', 'conn'), 'faults_by_check': d.get('faults_by_check') or {}, 'float_exceptions': (d.get('test') or {}).get('float_exceptions', [])},
                src=src + f' signoff/chip_smoke/summary.json ({mode})')

IO_REF = os.environ.get('CUP_IO_REF') or (ENV.get('ASM_DATA') or ROOT) + '/scratch/integration/signoff-run/pc/pdk/ciel/gf180mcu/versions/792ef67037d74c8c51811eab3ce23cf793491296/gf180mcuD/libs.ref/gf180mcu_fd_io/gds/gf180mcu_fd_io.gds'
def c_cup():
    """circuit under pad (wedge bonding, MANDATE 2): precheck/cup_audit.py on the chip GDS; under every Pad opening only the
    stock Bondpad_5LM stack is allowed (gate: zero other shapes). Negative control: cup_negctl.py layout (clean stock pad,
    stock pad + COMP, custom opening + Metal1, smaller custom opening on a proper stack = clean, custom opening over fine
    Metal2 wiring) must read exactly as expected."""
    if not os.path.isfile(IO_REF): raise Fail(f'cup: no stock IO library {IO_REF} (CUP_IO_REF overrides)')
    o = OUT + '/cup'; os.makedirs(o, exist_ok=True); p = o + '/cup_audit.json'; n = o + '/negctl.json'
    kl = lambda *a: sh(['env', f'KL_EXTRA=-v {os.path.dirname(IO_REF)}:/g:ro', SO + '/kl.sh', *a], o + '/kl.log')
    def cur():
        try: return json.load(open(p)).get('gds_sha256') == GSHA and json.load(open(n)).get('gds_sha256') == GSHA
        except (OSError, ValueError): return False
    src = 'collected'
    if not cur():
        if COLLECT: raise Fail('cup: signoff/cup results missing or not of this GDS (--collect-only)')
        rel = os.path.relpath(o, RUN)
        kl('precheck/cup_negctl.py', '-rd', 'ref=/g/gf180mcu_fd_io.gds', '-rd', f'out=/run/{rel}/negctl.gds')
        kl('precheck/cup_audit.py', '-rd', f'inp=/run/{rel}/negctl.gds', '-rd', 'ref=/g/gf180mcu_fd_io.gds', '-rd', f'out=/run/{rel}/negctl.json')
        m = ['-rd', 'man=/run/chip/manifest.json'] if os.path.isfile(RUN + '/chip/manifest.json') else []
        kl('precheck/cup_audit.py', '-rd', 'inp=/run/chip/pt_chip_top.gds', '-rd', 'ref=/g/gf180mcu_fd_io.gds', '-rd', f'out=/run/{rel}/cup_audit.json', *m)
        for f in (p, n):
            if not os.path.isfile(f): raise Fail(f'cup: audit wrote no {os.path.basename(f)} (see signoff/cup/kl.log)')
            d = json.load(open(f)); d['gds_sha256'] = GSHA; json.dump(d, open(f, 'w'), indent=1)
        if os.path.isfile(o + '/negctl.gds'): os.remove(o + '/negctl.gds')
        src = 'rerun'
    d = json.load(open(p)); ng = {r['cell']: sorted(r['non_stack']) for r in json.load(open(n))['pads']}
    neg_ok = ng == {'Bondpad_5LM': [], 'PADA': ['COMP'], 'PADC': ['Metal1'], 'PADD': [], 'PADE': ['Metal2']}
    by = {}
    for r in d['pads']:
        for k in r['non_stack']: by[f"{r['cell']}:{k}"] = by.get(f"{r['cell']}:{k}", 0) + 1
    return dict(gates={'openings found': d['openings'] > 0, 'no non-pad-stack shape under any opening': d['openings_with_non_stack'] == 0,
                       'negative control detected': neg_ok},
                info={'openings': d['openings'], 'with non-stack': d['openings_with_non_stack'], 'by cell:layer': by},
                src=src + ' signoff/cup/cup_audit.json')

CHECKS = [('check_top', c_check_top), ('drt', c_drt), ('macro_supply', c_macro_supply), ('check_conn', c_check_conn),
          ('lvs_name', c_lvs_name), ('padsup', c_padsup), ('cup', c_cup), ('shortcheck', c_shortcheck), ('grid_conn', c_grid_conn), ('chip_smoke', c_chip_smoke),
          ('density', c_density), ('density_filled', c_density_filled), ('antenna', c_antenna), ('drc_main', c_drc_main), ('lvs_bb', c_lvs_bb)]

# ------------------------------------------------------------------------------------------------- verdicts
def verdict(name, r):
    why = [f'gate "{g}" fails' for g, ok in r.get('gates', {}).items() if not ok]
    reg = []
    for metric, cl in r.get('counts', {}).items():
        b = (BASE or {}).get('counts', {}).get(metric)
        if b is None:
            if not UPDATE: why.append(f'{metric}: no baseline')
            continue
        fold = {}      # a baseline class may name the base rule ("ANT.6"): deck classes "ANT.16_i_ANT.6" etc. fold onto it
        for k, v in cl.items():
            kk = k if k in b else k.rsplit('_', 1)[-1] if k.rsplit('_', 1)[-1] in b else k
            fold[kk] = fold.get(kk, 0) + v
        for k, v in fold.items():
            if k not in b:
                if v > 0: why.append(f'{metric} {k}={v}: class not in baseline')
            elif v > b[k]: reg.append(f'{metric} {k}: {v} > baseline {b[k]}')
    if why: return 'fail', why + reg
    if reg: return 'regressed', reg
    if r.get('absent'): return 'absent', []
    if r.get('report_only'): return 'info', []
    return 'pass', []

rows = []; stop = False
print(f'signoff pt_{CHIP} {RUN}  gds sha256 {GSHA[:12]}  baseline {"none" if BASE is None else os.path.relpath(BASEF, ROOT) + (" (PROVISIONAL)" if BASE.get("provisional") else "")}')
for name, fn in CHECKS:
    if stop:
        rows.append(dict(check=name, status='not run', why=['stopped after the first fail (--all runs everything)'])); continue
    t0 = time.time(); print(f'-- {name}', flush=True)
    try: r = fn(); st, why = verdict(name, r)
    except Fail as e: r, st, why = {}, 'fail', [str(e)]
    rows.append(dict(check=name, status=st, why=why, counts=r.get('counts', {}), gates=r.get('gates', {}), info=r.get('info', {}),
                     src=r.get('src', ''), seconds=round(time.time() - t0)))
    if st == 'fail' and not ALL: stop = True

def short(r):
    c = r.get('counts') or {}
    if c: return '; '.join(f'{m} ' + (', '.join(f'{k} {v}' for k, v in sorted(cl.items()) if v) or '0') for m, cl in c.items())
    i = r.get('info') or {}
    return ', '.join(f'{k} {v}' for k, v in list(i.items())[:3])[:90]
bad = [r for r in rows if r['status'] in ('fail', 'regressed', 'not run')]
res = dict(chip=f'pt_{CHIP}', run=RUN, gds_sha256=GSHA, date=datetime.datetime.now().isoformat(timespec='seconds'),
           baseline=None if BASE is None else dict(file=os.path.relpath(BASEF, ROOT), provisional=BASE.get('provisional', False), source=BASE.get('source')),
           head=subprocess.run(['git', '-C', ROOT, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip(),
           all=ALL, collect_only=COLLECT, pass_=not bad and BASE is not None, checks=rows)
json.dump(res, open(OUT + '/signoff.json', 'w'), indent=1)
print(f'\n{"check":<13} {"status":<10} {"value":<70} source / why')
for r in rows:
    print(f'{r["check"]:<13} {r["status"]:<10} {short(r):<70} {"; ".join(r["why"]) if r["why"] else r.get("src", "")}')
print(f'SIGNOFF pt_{CHIP} {"PASS" if res["pass_"] else "FAIL"}  ({os.path.relpath(OUT, ROOT) if OUT.startswith(ROOT) else OUT}/signoff.json)')

if UPDATE:
    gfail = [r['check'] for r in rows if any(not ok for ok in r.get('gates', {}).values()) or (r['status'] == 'fail' and not r.get('gates'))]
    if gfail: sys.exit(f'baseline NOT updated: gates fail in {gfail}')
    nb = dict(chip=f'pt_{CHIP}', provisional=PROV, source=dict(run=os.path.relpath(RUN, ROOT) if RUN.startswith(ROOT) else RUN, gds_sha256=GSHA),
              reason=REASON, date=res['date'], counts={m: cl for r in rows for m, cl in r.get('counts', {}).items()})
    os.makedirs(os.path.dirname(BASEF), exist_ok=True); json.dump(nb, open(BASEF, 'w'), indent=1); open(BASEF, 'a').write('\n')
    print(f'baseline written: {BASEF}\n  commit it:  git commit -m "signoff baseline pt_{CHIP}: {REASON}" -- {os.path.relpath(BASEF, ROOT)}')
    sys.exit(0)
sys.exit(0 if res['pass_'] else 1)
