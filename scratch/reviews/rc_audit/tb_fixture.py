"""term_buffer loaded-DC fixture: the Oct-16 fixture with its buffer_compensated_flat subckt replaced by a given
netlist (ports reordered by name to the fixture order VDD VSS REF BIAS OUT ENABLE).  Same method as the audit
(a88679c9, x/term_buffer/fx).  usage: tb_fixture.py <base fixture> <netlist> <out>"""
import sys, re
base, net, out = sys.argv[1:]
b = open(base).read().split('\n'); n = open(net).read().replace('\n+', ' ').split('\n')
i = next(k for k, l in enumerate(b) if l.lower().startswith('.subckt buffer_compensated_flat'))
j = next(k for k in range(i, len(b)) if b[k].lower().startswith('.ends buffer_compensated_flat'))
# drop a preceding NGSPICE header comment if any
k0 = i - 1 if b[i - 1].startswith('* NGSPICE') else i
s = next(k for k, l in enumerate(n) if l.lower().startswith('.subckt'))
e = next(k for k in range(s, len(n)) if n[k].lower().startswith('.ends'))
body = n[s + 1:e]
name = n[s].split()[1]
body = [re.sub(rf'\b{name}\b', 'buffer_compensated_flat', l) for l in body]
new = ['.subckt buffer_compensated_flat VDD VSS REF BIAS OUT ENABLE'] + body + ['.ends buffer_compensated_flat']
open(out, 'w').write('\n'.join(b[:k0] + new + b[j + 1:]))
print('ports in netlist:', n[s].split()[2:])
