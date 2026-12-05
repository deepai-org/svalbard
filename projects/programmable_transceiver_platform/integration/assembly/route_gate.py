"""Post-route gate (coordinator 2026-11-29, v4 Item 0): any DRT Short (inst:pdn OR non-PDN signal/block) fails the route stage.
A router wire through the grid's own metal joins it to the grid net (plan-rf25e: VSS__HK276 / HK221, VDD__HK84 hook shorts
into pdn put VDD = VSS in LVS); any non-PDN Short shorts two signal/block nets.
    python3 route_gate.py <run dir> [drt report, default route/drt2.rpt if present else route/drt.rpt]"""
import os, re, sys
run = sys.argv[1]
rpt = sys.argv[2] if len(sys.argv) > 2 else next((f for f in (f'{run}/route/drt2.rpt', f'{run}/route/drt.rpt') if os.path.isfile(f)), None)
if not rpt: print('ROUTE GATE FAIL: no DRT report'); sys.exit(1)
pdn_bad, sig_bad = [], []
for b in open(rpt).read().split('violation type: ')[1:]:
    head = b.split('\n')[0].strip(); src = re.search(r'srcs: ([^\n]*)', b); bb = re.search(r'bbox = \(([^)]*)\)', b)
    if head.startswith('Short'):
        s = src.group(1).strip() if src else ''
        box = bb.group(1) if bb else ''
        if 'inst:pdn' in s.split(): pdn_bad.append((s, box))
        else: sig_bad.append((s, box))
for s, b in pdn_bad[:20]: print('  pdn short:', s, '@', b)
for s, b in sig_bad[:20]: print('  non-pdn short:', s, '@', b)
bad = len(pdn_bad) + len(sig_bad)
print(f'ROUTE GATE {"FAIL" if bad else "PASS"}: {len(pdn_bad)} pdn + {len(sig_bad)} non-pdn DRT Short(s) ({os.path.basename(rpt)})')
sys.exit(1 if bad else 0)
