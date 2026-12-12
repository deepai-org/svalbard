#!/usr/bin/env python3
"""LVS-by-name gate (coordinator 2026-12-02 after v1w-9; strict since v2, INT-41): every finding in lvs/chip/lvs.json fails
the lvs stage unless it is only
  - an exact (net, member) alias from chips/<chip>/lvs_allowed_shorts.txt, or
  - a named internal wiring member on the specific net listed there.
Opens (not_connected), split nets (pieces > 1), stray layout nets, unbound reference instances, truncated lists
(lvs.json written before v2 capped them) and a non-isolated float exception all fail. No output is truncated.
  lvs_short_gate.py <run dir> <chip>          exit 1 on any finding above   (LVSJ=<rel path> overrides lvs/chip/lvs.json)
  lvs_short_gate.py --opens-ok <run dir> <chip>   shorts only (the pre-route 'preshort' stage: signal nets are open by design)
  lvs_short_gate.py --selftest <chip>         must-fail / must-pass cases"""
import json, os, sys
H = os.path.dirname(os.path.abspath(__file__))

def allowed(chip):
    """Alias entries can also be reported in internal. Wiring never excuses a short."""
    path = os.path.join(H, '..', 'chips', chip, 'lvs_allowed_shorts.txt')
    pairs = {'alias': set(), 'wiring': set()}
    with open(path) as f:
        for line in f:
            row = line.partition('#')[0].strip()
            if not row:
                continue
            kind, net, member = row.split()
            pairs[kind].add((net, member))
    return pairs

def problems(d, pats, opens_ok=False):
    """all gate findings of one lvs.json dict, as strings"""
    out = []
    for f in d.get('findings', []):
        n = f['net']
        for s in f.get('shorted_to', []):
            if (n, s) not in pats['alias']: out.append(f'short: {n} -> {s}')
        for s in f.get('internal', []):
            if ((n, s) not in pats['wiring'] and (n, s) not in pats['alias']
                    and s not in f.get('shorted_to', [])):
                out.append(f'internal: {n} -> {s}')
        if not opens_ok:
            for s in f.get('not_connected', []): out.append(f'open: {n} pin {s} not connected')
            if f.get('pieces', 1) > 1: out.append(f'split: {n} in {f["pieces"]} pieces {f.get("pieces_members", [])}')
        for k in ('shorted_to', 'internal', 'not_connected'):      # pre-v2 lvs.json capped these lists at 12
            if len(f.get(k, [])) == 12 and not f.get('untruncated'): out.append(f'truncated: {n} {k} has 12 entries (list capped)')
    if not opens_ok:
        for s in d.get('layout_nets_on_no_reference_net', []): out.append(f'stray layout net: {s}')
        for s in d.get('instances_in_ref_not_bound', []) or []: out.append(f'unbound reference instance: {s}')
        for x in d.get('float_exceptions', []):
            if not x.get('isolated'): out.append(f'float exception not isolated: {x}')
    if d.get('findings_dropped'): out.append(f'truncated: {d["findings_dropped"]} findings dropped')
    if 'by_name' not in d: out.append('no by_name section (run without a manifest?)')
    return out

if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == '--selftest':
        pats = allowed(a[1]); U = dict(untruncated=True)
        F = lambda **k: dict(findings=[dict(dict(net='VSS', status='x', pins=1, pieces=1, not_connected=[], shorted_to=[], internal=[]), **U, **k)], by_name={})
        ok = (problems(F(shorted_to=['pad_usb.TERM_VCM']), pats) != [] and problems(F(shorted_to=['digital.?VSS'], internal=['digital.?VSS', '<via_26>.?unlabelled']), pats) == []
              and problems(F(not_connected=['por.VSS']), pats) != [] and problems(F(pieces=2), pats) != [] and problems(F(internal=['por.?unlabelled']), pats) != []
              and problems(F(not_connected=['por.VSS']), pats, opens_ok=True) == [] and problems(dict(findings=[]), pats) != [])
        for kind, entries in pats.items():
            for net, member in entries:
                valid = dict(net=net, internal=[member], shorted_to=[member] if kind == 'alias' else [])
                ok &= not problems(F(**valid), pats)
                ok &= bool(problems(F(**dict(valid, net='foreign_net')), pats))
                if kind == 'wiring':
                    ok &= bool(problems(F(net=net, shorted_to=[member]), pats))
        ok &= bool(problems(F(shorted_to=['digital.?VDD']), pats))
        ok &= bool(problems(F(internal=['<foreign>.?unlabelled']), pats))
        ok &= bool(problems(F(shorted_to=['pad_wire_tx.?DNV0.SUB|DPV1.SUB']), pats))
        print('LVS SHORT GATE SELFTEST', 'PASS' if ok else 'FAIL'); sys.exit(0 if ok else 1)
    opens_ok = a[0] == '--opens-ok'
    if opens_ok: a = a[1:]
    run, chip = a[:2]
    j = os.path.join(run, os.environ.get('LVSJ', 'lvs/chip/lvs.json'))
    if not os.path.exists(j): print(f'LVS SHORT GATE FAIL: no {j}'); sys.exit(1)
    b = problems(json.load(open(j)), allowed(chip), opens_ok)
    for x in b: print('  ', x)
    print(f"LVS {'SHORT ' if opens_ok else ''}GATE {'FAIL' if b else 'PASS'}: {len(b)} finding(s)"); sys.exit(1 if b else 0)
