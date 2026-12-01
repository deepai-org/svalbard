"""Schematic (Magic-style X devices) -> CDL for the KLayout GF180 LVS deck (m expanded, L on the 0.01 um drawn grid).
Diode lines (antenna diodes, diode_nd2ps_03v3) pass unchanged and are compared.  MIM caps become C devices; extracted
parasitic C lines (C<name> a b <value>) in a reference netlist are dropped (not devices)."""
import sys
out = []
for l in open(sys.argv[1]).read().replace('\n+', ' ').splitlines():
    t = l.split()
    if t and t[0][0] in 'Xx' and len(t) > 4 and (t[-1].startswith(('w=', 'l=', 'm=', 'r_', 'c_'))
                                                 or any(x.startswith(('nfet', 'pfet', 'ppolyf', 'cap_mim')) for x in t)):
        p = dict(x.split('=') for x in t if '=' in x); pos = [x for x in t[1:] if '=' not in x]; mdl = pos[-1]; nd = pos[:-1]
        L_ = lambda v: f"{round(float(v.rstrip('u')), 2):g}u"     # layout grid: 4.833u is drawn as 4.83u
        for i in range(int(p.get('m', 1))):
            sfx = f'_m{i}' if 'm' in p else ''
            if mdl.startswith('cap_mim'):
                # the KLayout deck names the 2 fF/um2 MIM cap_mim_2f0fF (Magic: cap_mim_2f0_m4m5_noshield)
                out.append(f"C{t[0][1:]}{sfx} {' '.join(nd)} cap_mim_2f0fF W={p['c_width']} L={p['c_length']}")
            elif mdl.startswith(('nfet', 'pfet')):
                out.append(f"M{t[0][1:]}{sfx} {' '.join(nd)} {mdl} W={p['w']} L={L_(p['l'])}")
            else:
                out.append(f"R{t[0][1:]}{sfx} {' '.join(nd)} {mdl} W={p['r_width']} L={L_(p['r_length'])}")
    elif t and t[0][0] in 'Cc' and len(t) == 4 and t[3][:1].isdigit():
        continue
    else:
        out.append(l)
# duplicate .subckt definitions (netgen keeps the first; KLayout refuses): keep the first of each name
seen, res, skip = set(), [], False
for l in out:
    t = l.split()
    if t and t[0].lower() == '.subckt':
        skip = t[1].lower() in seen; seen.add(t[1].lower())
    if not skip:
        res.append(l)
    if t and t[0].lower() == '.ends':
        skip = False
open(sys.argv[2], 'w').write('\n'.join(res) + '\n')
