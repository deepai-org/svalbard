"""Schematic (Magic-style X devices) -> CDL for the KLayout GF180 LVS deck; antenna diodes dropped (no DIODE marker,
so the deck does not extract them; reported separately)."""
import sys, re
out = []
for l in open(sys.argv[1]).read().replace('\n+', ' ').splitlines():
    t = l.split()
    if t and t[0][0] in 'Xx' and len(t) > 4 and t[-1].startswith(('w=', 'l=', 'm=', 'r_')) or (t and t[0][:1] in 'Xx' and any(x.startswith(('nfet', 'pfet', 'ppolyf')) for x in t)):
        p = dict(x.split('=') for x in t if '=' in x); pos = [x for x in t[1:] if '=' not in x]; mdl = pos[-1]; nd = pos[:-1]
        L_ = lambda v: f"{round(float(v.rstrip('u')), 2):g}u"     # layout grid: 4.833u is drawn as 4.83u
        for i in range(int(p.get('m', 1))):
            sfx = f'_m{i}' if 'm' in p else ''
            if mdl.startswith(('nfet', 'pfet')):
                out.append(f"M{t[0][1:]}{sfx} {' '.join(nd)} {mdl} W={p['w']} L={L_(p['l'])}")
            else:
                out.append(f"R{t[0][1:]}{sfx} {' '.join(nd)} {mdl} W={p['r_width']} L={L_(p['r_length'])}")
    elif t and t[0].upper().startswith('DANT'):
        continue
    else:
        out.append(l)
open(sys.argv[2], 'w').write('\n'.join(out) + '\n')
