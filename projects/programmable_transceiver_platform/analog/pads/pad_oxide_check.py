#!/usr/bin/env python3
"""PAD-18 check: no thin-oxide 3.3 V MOS terminal on a 5 V-tolerant pad node.

  pad_oxide_check.py <lvs-reference.spice> [--pads PAD_P,PAD_N] [--allow REGEX]    exit 1 on any finding
  pad_oxide_check.py --selftest

Pad-side nodes: the pad ports plus every node reached from them through a resistor device (series poly resistors are
not isolation against a 5 V fault: they carry it at DC). Every MOS (model *_03v3) with a drain, gate or source on a pad-side
node is a finding (bulk excluded: a floating well follows the pad through its junction by design). `--allow` names
devices accepted by review (regex on the instance name), none by default."""
import re, sys

def parse(text):
    devs = []      # (name, model, nodes)
    for raw in re.sub(r'\n\+', ' ', text).splitlines():
        t = raw.split()
        if not t or t[0][0] not in 'XxMmRr': continue
        nodes = [x for x in t[1:] if '=' not in x]
        if len(nodes) < 2: continue
        devs.append((t[0], nodes[-1], nodes[:-1]))
    return devs

def check(text, pads=('PAD_P', 'PAD_N'), allow=None):
    devs = parse(text); side = set(pads)
    while True:
        n0 = len(side)
        for name, model, nodes in devs:
            if 'ppoly' in model or 'npoly' in model or model.startswith(('rm', 'res')) or name[0] in 'Rr':
                if side & set(nodes[:2]): side |= set(nodes[:2])
        if len(side) == n0: break
    side -= {'VSS', 'VDD', '0'}
    out = []
    for name, model, nodes in devs:
        if not model.endswith('03v3') or 'fet' not in model: continue
        hit = [n for n in nodes[:3] if n in side]
        if hit and not (allow and re.fullmatch(allow, name)): out.append(f'{name} {model} terminal on pad node {hit}')
    return side, out

if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == '--selftest':
        bad = 'X1 PAD_P_OUT G W W pfet_03v3 w=1u l=0.28u\nX2 PAD_P_OUT PAD_P VSS ppolyf_u_1k r_width=1u r_length=1u\n'
        good = bad.replace('pfet_03v3 w=1u l=0.28u', 'pfet_06v0 w=1u l=0.55u')
        ok = check(bad)[1] != [] and check(good)[1] == []
        print('PAD OXIDE CHECK SELFTEST', 'PASS' if ok else 'FAIL'); sys.exit(0 if ok else 1)
    pads = ('PAD_P', 'PAD_N'); allow = None
    if '--pads' in a: pads = tuple(a[a.index('--pads') + 1].split(','))
    if '--allow' in a: allow = a[a.index('--allow') + 1]
    side, out = check(open(a[0]).read(), pads, allow)
    for x in out: print('  ', x)
    print(f'PAD OXIDE CHECK {"FAIL" if out else "PASS"}: {len(out)} thin-oxide terminal(s) on {len(side)} pad-side node(s)')
    sys.exit(1 if out else 0)
