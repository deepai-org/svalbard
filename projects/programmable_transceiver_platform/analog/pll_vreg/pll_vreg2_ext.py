#!/usr/bin/env python3
"""pt_pll_vreg2 on its extracted layout, with the unchanged pll_vreg.py benches.
The benches drive a 6-port `pt_pll_vreg`; this wraps the 8-port dual cell so that VOUT = one output under test
and the other output carries a 7 mA DC load (the other ring) with both BYP pins tied to the bench BYP.
    PLL_VREG_WORK=<dir> PLL_VREG2_EXT=<ext.spice> python3 pll_vreg2_ext.py <part> [out]
part: sch (DC, PSRR 5 corners, start-up, bypass) | tt | ss | ff (ring at 78 MHz, 60 mV; ff at VCTRL 1.1 V)
out:  cdr (default: the open-loop follower, worst case) | tx (the follower inside the OTA loop)"""
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pll_vreg as pv  # noqa: E402

EXT = Path(os.environ.get('PLL_VREG2_EXT', str(HERE / 'generated/pt_pll_vreg2.ext.spice')))
OUT = sys.argv[2] if len(sys.argv) > 2 else 'cdr'


def ext_netlist(p=None, name='pt_pll_vreg'):
    a, b = ('VOUT', 'VOTHER') if OUT == 'tx' else ('VOTHER', 'VOUT')
    return EXT.read_text() + (f'.subckt {name} VIN VOUT VSS BYP ATB_OUT ATB_G\n'
                              f'XD VIN {a} {b} VSS BYP BYP ATB_OUT ATB_G pt_pll_vreg2\nIOTHER VOTHER VSS 7m\n.ends {name}\n')


pv.netlist = ext_netlist
_run = pv.run


def _run_v2(sub, n, text, outvec):
    # the shared gate sits one level down in the wrapper (x1.xd.VG)
    text, outvec = text.replace('x1.VG', 'x1.xd.VG'), outvec.replace('x1.VG', 'x1.xd.VG')
    if '.tran' in text:
        # TIM-38 (2026-11-28): a full R+C cell has ~40k nodes; ngspice keeps every node vector of the transient in
        # memory unless told otherwise (1.26 GB request failed), so save only the vectors the bench reads
        text += '.save ' + ' '.join(re.findall(r'v\([^)]*\)', outvec)) + '\n'
        text = text.replace('.option method=gear', '.option klu method=gear')   # KLU: ~20x faster on the R+C cell
    return _run(sub, n, text, outvec)


pv.run = _run_v2


def ring_tones(c, t, vin, tones, vct=1.5, T=300e-9, rser=0.0):
    """TIM-38 real-ripple bench: rail = vin + sum a_i sin(2 pi f_i t) (E12 tones at VIN, mV peak); per tone the ring's FM
    deviation and its peak phase deviation (DJ) at 625 MHz, and the worst-case sum.  Same deck and analysis as
    pll_vreg.ring_ripple otherwise."""
    import numpy as np, math
    tag = '_'.join(f'{a * 1e3:g}m{f / 1e6:g}' for a, f in tones)
    n = f'rt2_{c}_{t}_{vin}_{tag}_{vct}' + (f'_r{rser:g}' if rser else '')
    vg0 = pv.dc(c, t, vin, 7, 0)['vg']
    d = pv.hdr(c, t) + pv.netlist() + '.include /w/pll_ring.ext.spice\n' + f'.ic v(x1.VG)={vg0:.4f}\n'
    d += f'VIN0 VA 0 {vin}\n' + ''.join(f'VIN{i + 1} {"VB" + str(i) if i < len(tones) - 1 else "VIN"} {"VA" if i == 0 else "VB" + str(i - 1)} sin(0 {a} {f} 0)\n' for i, (a, f) in enumerate(tones))
    # rser: chip route from the VOUT pin to the ring's VDD (pt_rf VOUT_CDR: 5-7 ohm, af39a07); ring supply = VRR
    d += f'VB BYP 0 0\nX1 VIN VR 0 BYP AO AG pt_pll_vreg\nRAO AO 0 1g\nRAG AG 0 1g\nRSER VR VRR {max(rser, 1e-4):g}\n'
    d += f'VEN en 0 pwl(0 0 2n 0 2.1n 3.3)\nIB VR ibias 10u\nVREF ref 0 0\nVCT vctrl 0 {vct}\nVN4 n4 0 0\nVN8 n8 0 0\nVHOLD hold 0 0\n'
    d += 'VN5 n5 0 0\nVN10 n10 0 0\nVFT kp0 0 0\n'
    d += 'XR ref en n4 n8 hold ibias ph0 ph1 ph2 ph3 ph4 ph5 ph6 ph7 lock fbck refo vctrl n5 n10' + ' kp0' * 11 + ' VRR VRR 0 pt_pll_ring\n'
    d += ''.join(f'CP{k} ph{k} 0 20f\n' for k in range(8)) + 'CRO refo 0 20f\n.option method=gear reltol=1e-3\n'
    d += f'.tran 2p {T}\n'
    x = pv.run('sch', n, d, 'v(ph0) v(VRR)')
    tt, v, vr = x[:, 0], x[:, 1], x[:, 2]
    th = (v.max() + v.min()) / 2; k = np.where((v[:-1] < th) & (v[1:] >= th))[0]
    e = tt[k] + (th - v[k]) * (tt[k + 1] - tt[k]) / (v[k + 1] - v[k]); e = e[e > 60e-9]
    per = np.diff(e); tm = e[1:]; fi = 1 / per; f0 = fi.mean(); m = tt > 60e-9
    out = dict(f0_MHz=float(f0 / 1e6), vout_mean=float(vr[m].mean()), tones=[])
    for a, f in tones:
        A = 2 * abs(np.mean((fi - f0) * np.exp(-2j * np.pi * f * tm))) / np.sinc(f / f0)
        vr_rip = 2 * abs(np.mean((vr[m] - vr[m].mean()) * np.exp(-2j * np.pi * f * tt[m])))
        beta = A / f
        out['tones'].append(dict(f_MHz=f / 1e6, vin_mV=a * 1e3, vout_ripple_mV=float(vr_rip * 1e3),
                                 psrr_dB=float(20 * math.log10(max(vr_rip, 1e-9) / a)), dev_MHz=float(A / 1e6),
                                 dj_pk_ps=float(beta / (2 * math.pi * 625e6) * 1e12)))
    out['dj_pk_ps_sum'] = sum(x_['dj_pk_ps'] for x_ in out['tones'])
    return out


def main(part):
    W = pv.W
    tag = f'v2{OUT}'
    out = dict(model=str(EXT), output=OUT)
    if part == 'sch':
        out['dc'] = {f'{c}_{t}_{vin}_{il}': pv.dc(c, t, vin, il, tag=tag) for c, t in
                     (('typical', 27), ('ss', 32), ('ff', 22), ('ss', 22), ('ff', 32)) for vin in (3.05, 3.25, 3.35) for il in (3, 8)}
        out['psrr'] = {f'{c}_{t}': pv.psrr(c, t, 3.15, 6, tag=tag) for c, t in
                       (('typical', 27), ('ss', 32), ('ff', 22), ('ss', 22), ('ff', 32))}
        out['startup'] = {f'{c}_{t}': [pv.startup(c, t, r) for r in ('1u', '10u')] for c, t in (('typical', 27), ('ss', 32), ('ff', 22))}
        out['bypass'] = {f'{c}_{t}': pv.dc(c, t, 3.05, 8, byp=1, tag=tag) for c, t in (('typical', 27), ('ss', 32), ('ff', 22))}
    elif part.startswith('tones:'):      # tones:<corner>:<mV@78.125>:<mV@156.25>[:<series ohm to the ring>]
        _, cn, a1, a2, *rs = part.split(':')
        c, t, vct = {'tt': ('typical', 27, 1.5), 'ss': ('ss', 32, 1.5), 'ff': ('ff', 22, 1.1)}[cn]
        out['ring_tones'] = ring_tones(c, t, 3.25, [(float(a1) / 1e3, 78.125e6), (float(a2) / 1e3, 156.25e6)], vct=vct,
                                       rser=float(rs[0]) if rs else 0.0)
        part = f'tones_{cn}_{a1}_{a2}' + (f'_r{rs[0]}' if rs else '')
    else:
        c, t, vct = {'tt': ('typical', 27, 1.5), 'ss': ('ss', 32, 1.5), 'ff': ('ff', 22, 1.1)}[part]
        out['ring'] = pv.ring_ripple(c, t, 3.25, 0.06, 78.125e6, 0, vct=vct)
    (W / f'v2-{OUT}-{part}.json').write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k != 'dc'})[:1500])


if __name__ == '__main__':
    main(sys.argv[1])
