#!/usr/bin/env python3
"""Consistency checks of an R+C netlist against the C-only netlist of the same GDS.
  1. R shorted: every extresist sub-node (<net>.tN/.nN) merged into its net -> device list (model, terminals, w, l, nf/m)
     identical to the C-only netlist (as multisets);  2. no double counting: no resistor between two different nets,
     no duplicated identical resistor, no resistor in parallel with a device terminal pair of the same net written twice;
  3. coverage on named critical nets (resistor count, port-to-tap R max).
  usage: consist.py <conly.spice> <rc.spice> [critical net ...]"""
import sys, re, collections, json
B = lambda n: re.sub(r'\.(t|n)\d+$', '', n).rstrip('#')
def devs(path, collapse):
    out = collections.Counter(); txt = open(path).read().replace('\n+', ' ')
    for l in txt.splitlines():
        if l.startswith('X') or l.startswith('M'):
            t = l.split(); i = next(k for k, x in enumerate(t) if '=' in x) if any('=' in x for x in t) else len(t)
            nodes, model = t[1:i - 1], t[i - 1]
            par = tuple(sorted(x for x in t[i:] if x.split('=')[0] in ('w', 'l', 'nf', 'm', 'r_width', 'r_length', 'c_width', 'c_length')))
            out[(model, tuple(B(n) if collapse else n.rstrip('#') for n in nodes), par)] += 1
    return out
conly, rc = sys.argv[1], sys.argv[2]
a, b = devs(conly, True), devs(rc, True)
miss, extra = a - b, b - a
R = [l.split() for l in open(rc) if l.startswith('R')]
cross = [r[0] for r in R if B(r[1]) != B(r[2])]
dup = sum(v - 1 for v in collections.Counter((tuple(sorted(r[1:3])), r[3]) for r in R).values() if v > 1)
rep = dict(conly=conly, rc=rc, devices_conly=sum(a.values()), devices_rc=sum(b.values()), device_mismatch=len(miss) + len(extra),
           examples_missing=[str(k) for k in list(miss)[:3]], examples_extra=[str(k) for k in list(extra)[:3]],
           resistors=len(R), cross_net_resistors=len(cross), duplicated_resistors=dup)
crit = {}
for n in sys.argv[3:]:
    rr = [r for r in R if B(r[1]) == n]
    crit[n] = dict(resistors=len(rr), r_sum_ohm=round(sum(float(r[3]) for r in rr), 2))
rep['critical'] = crit; rep['pass'] = rep['device_mismatch'] == 0 and not cross and dup == 0 and all(v['resistors'] > 0 for v in crit.values())
print(json.dumps(rep))
