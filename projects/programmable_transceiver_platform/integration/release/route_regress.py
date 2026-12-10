#!/usr/bin/env python3
"""Protected-net routing regression check between two release bundles (v8 Item 1a).

  route_regress.py <release-dir> <baseline-release-dir> [--waivers <file>] [--json out.json]
  route_regress.py --selftest

Each bundle's source.txt names its run directory (`run <path>`) and the SHA-256 of
its routed DEF (`run:route/routed.def <sha>`). Both DEFs must exist with those
hashes. route_rc_gate.py (width-aware DEF model) measures every protected net in
both, and R, Metal1 length and single-cut vias are compared separately per net:

  - ALARM  current > 1.10 x baseline, or baseline 0 and current > 0
  - FAIL   a net or metric present in the baseline is missing now
  - report every other increase (below the alarm) as informational

A waiver line `<net> <metric> <reason> | <evidence>` (metric r_ohm, m1_um or
single_cut) excuses one alarm; a waiver without reason or evidence is invalid.
Exits 1 on any unwaived alarm, missing metric, invalid waiver or SHA mismatch.
"""
import hashlib, json, math, os, subprocess, sys, tempfile
from pathlib import Path

METRICS = ('r_ohm', 'm1_um', 'single_cut')
ALARM = 1.10
GATE = Path(__file__).resolve().parents[1] / 'assembly' / 'route_rc_gate.py'


def source_run(bundle):
    run = sha = None
    for line in (Path(bundle) / 'source.txt').read_text().splitlines():
        if line.startswith('run '):
            run = line.split(None, 1)[1].strip()
        elif line.startswith('run:route/routed.def '):
            sha = line.split()[1]
    return run, sha


def measure(bundle, chip, errs):
    run, sha = source_run(bundle)
    if not run or not sha:
        errs.append(f'{bundle}: source.txt lacks run / run:route/routed.def')
        return None
    deff = Path(run) / 'route' / 'routed.def'
    if not deff.is_file():
        errs.append(f'{bundle}: routed DEF not found at {deff}')
        return None
    got = hashlib.sha256(deff.read_bytes()).hexdigest()
    if got != sha:
        errs.append(f'{bundle}: routed DEF sha {got[:12]} != source.txt {sha[:12]}')
        return None
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'rc.json')
        subprocess.run([sys.executable, str(GATE), run, chip, '--limits', 'route_rc_ratchet_v2.txt', '--json', out],
                       cwd=GATE.parent, capture_output=True, text=True)
        if not os.path.isfile(out):
            errs.append(f'{bundle}: route_rc_gate.py wrote no JSON')
            return None
        return {r['net']: r for r in json.load(open(out))}


def load_waivers(path, errs):
    w = {}
    if not path:
        return w
    for i, line in enumerate(Path(path).read_text().splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        parts = line.split(None, 2)
        rest = parts[2] if len(parts) == 3 else ''
        reason, _, evidence = rest.partition('|')
        if len(parts) < 3 or parts[1] not in METRICS or not reason.strip() or not evidence.strip():
            errs.append(f'invalid waiver line {i}: {line!r} (need: net metric reason | evidence)')
            continue
        w[(parts[0], parts[1])] = (reason.strip(), evidence.strip())
    return w


def compare(cur, base, waivers, expected_nets=()):
    alarms, waived, missing, reported = [], [], [], []
    names = set(expected_nets) | base.keys() | cur.keys()
    if not names:
        missing.append('empty protected-net comparison')
    for net in sorted(names):
        b = base.get(net, {})
        c = cur.get(net)
        for m in METRICS:
            bv = b.get(m)
            cv = None if c is None else c.get(m)
            if type(bv) not in (int, float) or not math.isfinite(bv) or bv < 0:
                missing.append(f'baseline {net}.{m}')
                continue
            if type(cv) not in (int, float) or not math.isfinite(cv) or cv < 0:
                missing.append(f'{net}.{m}')
                continue
            if cv <= bv:
                continue
            row = f'{net}.{m} {bv} -> {cv}' + (f' (+{100 * (cv / bv - 1):.0f} %)' if bv else ' (0 -> positive)')
            if bv == 0 or cv > ALARM * bv:
                (waived if (net, m) in waivers else alarms).append(row)
            else:
                reported.append(row)
    return alarms, waived, missing, reported


def run(rel, base, chip, waiver_file=None):
    errs = []
    waivers = load_waivers(waiver_file, errs)
    cur, bas = measure(rel, chip, errs), measure(base, chip, errs)
    res = dict(errors=errs, alarms=[], waived=[], missing=[], reported=[])
    if cur is not None and bas is not None:
        limits = GATE.parent.parent/'chips'/chip/'route_rc_ratchet_v2.txt'
        # The release ratchet lists one literal protected net per data row.
        expected = [line.split()[2] for raw in limits.read_text().splitlines()
                    if (line := raw.partition('#')[0].strip())]
        res['alarms'], res['waived'], res['missing'], res['reported'] = compare(cur, bas, waivers, expected)
    res['ok'] = not (errs or res['alarms'] or res['missing'])
    return res


def selftest():
    base = {'A': {'r_ohm': 100.0, 'm1_um': 0, 'single_cut': 10}, 'B': {'r_ohm': 50.0, 'm1_um': 5.0, 'single_cut': 4}}
    ok = dict(A={'r_ohm': 105.0, 'm1_um': 0, 'single_cut': 10}, B={'r_ohm': 40.0, 'm1_um': 5.0, 'single_cut': 4})
    a, w, m, r = compare(ok, base, {})
    assert not a and not m and r == ['A.r_ohm 100.0 -> 105.0 (+5 %)'], (a, m, r)
    bad = dict(A={'r_ohm': 115.0, 'm1_um': 2.0, 'single_cut': 10}, B={'r_ohm': 50.0, 'm1_um': 5.0})
    a, w, m, r = compare(bad, base, {})
    assert len(a) == 2 and m == ['B.single_cut'], (a, m)      # injected regression + zero->positive + missing metric
    a, w, m, r = compare(bad, base, {('A', 'r_ohm'): ('x', 'y'), ('A', 'm1_um'): ('x', 'y')})
    assert not a and len(w) == 2
    assert compare({}, {}, {})[2]
    assert len(compare(ok, base, {}, ['omitted'])[2]) == len(METRICS)
    incomplete = dict(base, A={'r_ohm': 100.0, 'single_cut': 10})
    assert 'baseline A.m1_um' in compare(ok, incomplete, {})[2]
    assert 'A.r_ohm' in compare(dict(ok, A=dict(ok['A'], r_ohm=float('nan'))), base, {})[2]
    e = []
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as f:
        f.write('A r_ohm no evidence given\n')
    load_waivers(f.name, e)
    os.unlink(f.name)
    assert e, 'waiver without evidence must be rejected'
    print('route_regress selftest PASS')


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        selftest()
        sys.exit(0)
    rel, base = sys.argv[1], sys.argv[2]
    chip = Path(rel).resolve().parent.name.replace('pt_', '')
    wf = sys.argv[sys.argv.index('--waivers') + 1] if '--waivers' in sys.argv else None
    res = run(rel, base, chip, wf)
    for k in ('errors', 'missing', 'alarms', 'waived', 'reported'):
        for row in res[k]:
            print(f'{k.upper():9} {row}')
    if '--json' in sys.argv:
        json.dump(res, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)
    print(f"ROUTE REGRESS {'PASS' if res['ok'] else 'FAIL'}: {len(res['alarms'])} alarm(s), {len(res['missing'])} missing, "
          f"{len(res['waived'])} waived, {len(res['reported'])} reported ({chip}, {Path(rel).name} vs {Path(base).name})")
    sys.exit(0 if res['ok'] else 1)
