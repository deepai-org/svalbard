"""Post-route gate (coordinator 2026-11-29, hookup.py --gate rule): any DRT Short involving inst:pdn fails the route stage.
A router wire through the grid's own metal joins it to the grid net (plan-rf25e: VSS__HK276 / HK221, VDD__HK84 hook shorts
into pdn put VDD = VSS in LVS). python3 route_gate.py <run dir> [drt report, default route/drt.rpt; route/drt2.rpt if present]"""
import os, re, sys
run = sys.argv[1]
rpt = sys.argv[2] if len(sys.argv) > 2 else next((f for f in (f'{run}/route/drt2.rpt', f'{run}/route/drt.rpt') if os.path.isfile(f)), None)
if not rpt: print('ROUTE GATE FAIL: no DRT report'); sys.exit(1)
bad = []
for b in open(rpt).read().split('violation type: ')[1:]:
    head = b.split('\n')[0].strip(); src = re.search(r'srcs: ([^\n]*)', b); bb = re.search(r'bbox = \(([^)]*)\)', b)
    if head.startswith('Short') and src and 'inst:pdn' in src.group(1).split(): bad.append((src.group(1).strip(), bb.group(1) if bb else ''))
for s, b in bad[:20]: print('  pdn short:', s, '@', b)
print(f'ROUTE GATE {"FAIL" if bad else "PASS"}: {len(bad)} DRT Short(s) involving inst:pdn ({os.path.basename(rpt)})')
sys.exit(1 if bad else 0)
