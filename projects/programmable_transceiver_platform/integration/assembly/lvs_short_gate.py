#!/usr/bin/env python3
"""LVS-by-name short gate (coordinator 2026-12-02, after v1w-9 reached DRC with VSS shorted to TERM_VCM / RAIL_wired_tx):
every 'shorted_to' member in lvs/chip/lvs.json (all findings; lvs.log prints only the first few) must match the chip's allow list (chips/<chip>/lvs_allowed_shorts.txt, one
regex per line, '# reason' comments); anything else fails the lvs stage.
  lvs_short_gate.py <run dir> <chip>          exit 1 on an unlisted short
  lvs_short_gate.py --selftest <chip>         must-fail (injected VSS->TERM_VCM) and must-pass (allowed entry) cases"""
import ast, os, re, sys
H = os.path.dirname(os.path.abspath(__file__))
def allowed(chip):
    f = os.path.join(H, '..', 'chips', chip, 'lvs_allowed_shorts.txt')
    return [re.compile(l.split('#')[0].strip()) for l in open(f) if l.split('#')[0].strip()] if os.path.exists(f) else []
def bad(text, pats):
    out = []
    for m in re.finditer(r"\{'net': '([^']+)', 'status': '[^']*', 'pins': \d+, 'pieces': \d+, 'not_connected': \[[^\]]*\], 'shorted_to': (\[[^\]]*\])", text):
        for s in ast.literal_eval(m.group(2)):
            if not any(p.fullmatch(s) for p in pats): out.append(f'{m.group(1)} -> {s}')
    return out
if sys.argv[1] == '--selftest':
    pats = allowed(sys.argv[2])
    ok = bad("{'net': 'VSS', 'status': 'short', 'pins': 1, 'pieces': 1, 'not_connected': [], 'shorted_to': ['pad_usb.TERM_VCM']}", pats) != [] and \
         bad("{'net': 'VSS', 'status': 'short', 'pins': 1, 'pieces': 1, 'not_connected': [], 'shorted_to': ['digital.?VSS']}", pats) == []
    print('LVS SHORT GATE SELFTEST', 'PASS' if ok else 'FAIL'); sys.exit(0 if ok else 1)
run, chip = sys.argv[1:3]
import json
j = os.path.join(run, os.environ.get('LVSJ', 'lvs/chip/lvs.json'))
if not os.path.exists(j): print('LVS SHORT GATE FAIL: no lvs/chip/lvs.json'); sys.exit(1)
F = json.load(open(j)).get('findings', [])
b = bad('\n'.join(repr({k: f.get(k) for k in ('net', 'status', 'pins', 'pieces', 'not_connected', 'shorted_to')}) for f in F), allowed(chip))
for x in b[:30]: print('  short:', x)
print(f"LVS SHORT GATE {'FAIL' if b else 'PASS'}: {len(b)} unlisted short(s)"); sys.exit(1 if b else 0)
