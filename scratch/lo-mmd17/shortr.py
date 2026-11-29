"""shortr.py <rc.spice> <out.spice> <mode> : keep R only on chosen nets, merge the rest to the root node.
mode: sup (keep VDD/VSS R), sig (keep all but VDD/VSS), none, or keep=NET1,NET2 (keep only those roots), drop=... (short those)."""
import sys, re
src, out, mode = sys.argv[1:4]
SUP = {'VDD', 'VSS'}
def root(n):
    return re.sub(r'\.[tn]\d+$', '', n)
def keep(r):
    if mode == 'sup': return r in SUP
    if mode == 'sig': return r not in SUP
    if mode == 'none': return False
    k, v = mode.split('='); s = set(v.split(','))
    return (r in s) if k == 'keep' else (r not in s)
lines = open(src).read().splitlines()
tok = re.compile(r'\S+')
outl = []; nd = 0
for l in lines:
    if l and l[0] in 'RCXD' and not l.startswith('.'):
        p = l.split()
        if l[0] == 'R' and len(p) >= 4 and root(p[1]) == root(p[2]):
            if not keep(root(p[1])): nd += 1; continue
        if l[0] == 'X':
            # nodes are all fields until first '=' field minus model name
            i = next((j for j, x in enumerate(p) if '=' in x), len(p)); nn = i - 1
        else:
            nn = 3
        for j in range(1, nn):
            r = root(p[j])
            if r != p[j] and not keep(r): p[j] = r
        l = ' '.join(p)
    outl.append(l)
open(out, 'w').write('\n'.join(outl) + '\n')
print('dropped R', nd)
