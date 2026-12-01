#!/usr/bin/env python3
"""term_buffer disabled (ENABLE = 0, i.e. wired island off): DC current at each pin with VDD 3.63 V and REF / BIAS / OUT
held at 0 V (the powered-off txpad_bias side), tt 27 C / ff 32 C / ss 32 C. Evidence for integration/chips/wired/iso_waivers.txt
(term_buffer.BIAS / REF / OUT). MIM caps are dropped (open at DC).   python3 term_buffer_off.py [work dir]"""
import os, re, sys, tempfile
P = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..'))
sys.path.insert(0, P+'/analog/timing'); import timing_flow as tf
sub = re.search(r'^\.subckt buffer_compensated_flat .*?^\.ends', open(P+'/analog/pads/generated/wired-transmit-lifecycle.spice').read(), re.M | re.S).group(0)
sub = '\n'.join(l for l in sub.split('\n') if 'cap_mim' not in l)
W = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix='tb_off_')
worst = {}
for c, t in (('typical', 27), ('ff', 32), ('ss', 32)):
    deck = tf.header(c, t) + sub + '''
VDD VDD 0 3.63
VEN EN 0 0
VREF REF 0 0
VBIAS BIAS 0 0
VOUT OUT 0 0
X1 VDD 0 REF BIAS OUT EN buffer_compensated_flat
.control
op
print i(VREF) i(VOUT) i(VBIAS) i(VDD)
.endc
.end
'''
    tf.ngspice(f'{W}/{c}', 'tb', deck, timeout=600)
    got = {k: abs(float(v)) for k, v in re.findall(r'i\((v\w+)\)\s*=\s*(\S+)', open(f'{W}/{c}/tb.log').read())}
    assert len(got) == 4, f'{c}: no operating point, see {W}/{c}/tb.log'
    print(c, {k: f'{v*1e9:.3f} nA' for k, v in got.items()})
    for k, v in got.items(): worst[k] = max(worst.get(k, 0), v)
ok = worst['vref'] < 1e-6 and worst['vout'] < 1e-6 and worst['vbias'] < 1e-6
print('TERM_BUFFER OFF', 'PASS' if ok else 'FAIL', '(limit 1 uA per pin)', {k: f'{v*1e9:.3f} nA' for k, v in worst.items()})
sys.exit(0 if ok else 1)
