"""v6 Item 6 swing gate: the v5 WTX-08 stress bench (scratch/v5/wtx08/stress/tt.sp: R-aware a16 pad a16_rtyp.spice, board
channel, MAIN code state DC op, ideal TERM_VCM source VTV) with VTV set to the TERM_VCM the R+C term_buffer actually delivers
(tbdc.py MAIN-only 'm' state) at that corner. Prints far-end DC differential and the device-stress verdict (parse.py rules).
usage: swing.py <tag> <corner typical|ss|ff> <temp> <vdd> <vcm>"""
import sys, re, subprocess, os
tag, corner, temp, vdd, vcm = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
S = '/home/ubuntu/svalbard-v5a-wtx/scratch/v5/wtx08/stress'
t = open(f'{S}/tt.sp').read()
for k in ('', 'res_', 'diode_', 'mimcap_'):
    t = t.replace(f'sm141064.ngspice {k}typical', f'sm141064.ngspice {k}{corner}')
t = re.sub(r'^\.temp .*$', f'.temp {temp}', t, flags=re.M)
t = t.replace('.include pad.spice', f'.include {S}/pad.spice')
for n in ('VCAS CAS_SRC 0', 'VDP DETECT_PBIAS 0', 'VTE TERM_ENABLE 0', 'VDD VDD 0', 'VMN MAIN_N 0'):
    t, c = re.subn(r'^' + n + r' 3\.3$', f'{n} {vdd}', t, flags=re.M); assert c == 1, n
t, c = re.subn(r'^VTV TERM_VCM 0 .*$', f'VTV TERM_VCM 0 {vcm}', t, flags=re.M); assert c == 1
t = t.replace('> tt.show', f'> {tag}.show')
open(f'{tag}.sp', 'w').write(t)
p = subprocess.run(['ngspice', '-b', f'{tag}.sp'], capture_output=True, text=True, timeout=1800)
open(f'{tag}.log', 'w').write(p.stdout + p.stderr)
m = re.search(r'v\(far_p\)-v\(far_n\)\s*=\s*(\S+)', p.stdout, re.I)
print(tag, corner, temp, vdd, 'VCM', vcm, 'far_diff_V', m.group(1) if m else 'NONE')
