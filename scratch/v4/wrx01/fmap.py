"""Open-loop f(VCTRL) of the published pt_pll_ring R+C on its regulated supply (HOLD=1, VCTRL forced), per corner.
Used only to place the FLL stand-in (VCTRL start) of the closed-loop runs.  usage: fmap.py <corner> <vctrl>"""
import sys, json, shutil
from pathlib import Path
import numpy as np
import cl4, sims, wrx_flow as f
c, vc = sys.argv[1], float(sys.argv[2])
corner, temp, vdd, vreg = cl4.CORNERS[c]
work = cl4.H / ('fmap_' + cl4.RING.name.split('.')[1]) / f'{c}_{vc:.3f}'
work.mkdir(parents=True, exist_ok=True)
shutil.copy(cl4.RING, work / cl4.RING.name)
rp = sims.subckt_ports(cl4.RING, 'pt_pll_ring')
rm = dict(REF='0', EN='enr', N4='0', N8='0', HOLD='vreg', IBIAS='ribias', LOCK='lock', FBCK='fbck', REFO='refo',
          ATB_VCTRL='vctrl', N5='0', N10='0', BAND='vreg', VDD='vreg', VSS='0', KP0='0', KP1='0', KP2='0',
          **{f'PH{i}': f'ph{i}' for i in range(8)}, **{f'FU{i}': '0' for i in range(4)}, **{f'FD{i}': '0' for i in range(4)})
T = float(__import__('os').environ.get('FT', '40e-9'))
deck = '\n'.join([f'* fmap {c} {vc}', f.sim_header(corner, temp), f'.include {cl4.RING.name}', f'VREG vreg 0 {vreg}',
                  'IRB vreg ribias 10u', f'VENR ensr 0 PWL(0 0 2n 0 2.1n {vreg})', 'RENR ensr enr 100', 'CENR enr 0 10f',
                  f'VVC vctrl 0 {vc}', *[f'CL{i} ph{i} 0 60f' for i in range(8)], 'CRO refo 0 20f', sims.OPT_CLOSED,
                  sims.inst(rp, rm, 'XPLL'), '.save v(ph0)', '.control', f'tran 5p {T} 0 4p', 'set wr_singlescale',
                  'wrdata tran.txt v(ph0)', '.endc', '.end', ''])
(work / 'tb.cir').write_text(deck)
f.ngspice(work, 'tb.cir', timeout=3600)
d = np.loadtxt(work / 'tran.txt')
ph = sims.crossings(d[:, 0], d[:, 1], vreg / 2)
fr = cl4.fit(ph, 0.45 * T, T)
r = dict(corner=c, vctrl=vc, f_hz=fr, vreg=vreg)
(work / 'result.json').write_text(json.dumps(r))
(work / 'tran.txt').unlink()
print(json.dumps(r))
