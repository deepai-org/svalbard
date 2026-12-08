"""v5 WTX-08/WTX-12: term_buffer (R+C 4eeffd1a) loaded DC regulation + REF-step response at a given corner/VDD/REF ratio.
Method = analog/pads/transmit_loaded_dc.py (sources held, tail sense) on the lifecycle fixture with the R+C buffer swapped in.
usage: tbdc.py <fixture> <work> <corner> <temp> <vdd> <ref_ratio>"""
import sys, re, json, subprocess
from pathlib import Path
import numpy as np
sys.path.insert(0, '/home/ubuntu/svalbard-v6a-tb/projects/programmable_transceiver_platform/analog/pads')
from loading_audit import anchor_floating_conductors
fx, work, corner, temp, vdd, ratio = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4], float(sys.argv[5]), float(sys.argv[6])
work.mkdir(parents=True, exist_ok=True)
t = open(fx).read().split('.control')[0]
for k in ('', 'res_', 'diode_', 'mimcap_'):
    t = t.replace(f'sm141064.ngspice {k}typical', f'sm141064.ngspice {k}{corner}')
t = re.sub(r'^\.temp .*$', f'.temp {temp}', t, flags=re.M)
t, _ = anchor_floating_conductors(t, 1e12)
import os as _os
MM = _os.environ.get('MMSEED')   # mismatch on (sw_stat_mismatch=1, global off) with a fixed ngspice seed
if MM:
    t, nmm = re.subn(r'^(\.include .*design\.ngspice)$', r'\1\n.param sw_stat_mismatch=1\n.options seed='+MM, t, flags=re.M); assert nmm == 1
L = t.splitlines(); cnt = {'MAIN': 0, 'POST': 0}
for i, line in enumerate(L):
    f = line.split()
    if len(f) < 6 or not f[0].startswith('X') or f[5] != 'nfet_03v3': continue
    for b in cnt:
        if f[2] != b+'_BIAS' or f[4] != 'VSS': continue
        if f[1].startswith(b+'_TAIL_') and f[3] == 'VSS': g = 3
        elif f[3].startswith(b+'_TAIL_') and f[1] == 'VSS': g = 1
        else: continue
        f[g] = b+'_RETURN'; L[i] = ' '.join(f); cnt[b] += 1
s = next(i for i, l in enumerate(L) if l.startswith('.subckt combined_flat '))
e = next(i for i in range(s+1, len(L)) if L[i].startswith('.ends'))
L[e:e] = ['VSENSE_MAIN MAIN_RETURN VSS 0', 'VSENSE_POST POST_RETURN VSS 0']
t = '\n'.join(L) + '\n'
V = f'{vdd}'
t = t.replace('(3.3-V(', f'({V}-V(')
r2 = 1000*ratio/(1-ratio)
src = {'VDD': f'VDD VDD 0 {V}', 'VTERM_ENABLE': f'VTERM_ENABLE REQ_TERM_ENABLE 0 {V}', 'VEN_MAIN': 'VEN_MAIN REQ_EN_MAIN 0 1',
       'VEN_TMDS': 'VEN_TMDS REQ_EN_TMDS 0 0', 'VEN_DETECT': 'VEN_DETECT REQ_EN_DETECT 0 0', 'VTX_RESET': 'VTX_RESET TX_RESET 0 0',
       'VTX_QUALIFIED': f'VTX_QUALIFIED TX_QUALIFIED 0 {V}', 'VBUF_REQUEST': f'VBUF_REQUEST BUF_REQUEST VSS {V}',
       'VPOSTDATA': 'VPOSTDATA POSTDATA 0 0', 'RREF2': f'RREF2 BUF_REF VSS {r2}'}
res = {}
for post in (0, 1):
    d = t
    for k, n in {**src, 'VEN_POST': f'VEN_POST REQ_EN_POST 0 {post}', 'VDATA': 'VDATA DATA 0 0'}.items():
        d, c = re.subn(r'^'+k+r' .*$', n, d, flags=re.M); assert c == 1, k
    name = 'mp' if post else 'm'
    vec = 'v(TERM_VCM) v(BUF_REF) v(BUF_BIAS) v(xbuf.GAIN) v(xbuf.LOCAL_OUT) v(PAD_P) v(PAD_N) i(VDD) i(v.xpad.xphysical.vsense_main) i(v.xpad.xphysical.vsense_post)'
    if __import__('os').environ.get('OPDUMP') and post:
        (work/'op.sp').write_text(d.replace('VDATA DATA 0 0','VDATA DATA 0 0')+f'.control\nop\nset width=200\nprint all > {work}/op.txt\nquit\n.endc\n.end\n')
        subprocess.run(['ngspice','-b',f'{work}/op.sp'],capture_output=True,text=True,timeout=900); sys.exit(0)
    dc = d.replace(f'VDATA DATA 0 0', f'VDATA DATA 0 0') + f'.control\n' + (f'set rndseed={MM}\n' if MM else '') + f'set wr_singlescale\nset wr_vecnames\ndc VDATA 0 {V} {V}\nwrdata {work}/{name}.dat {vec}\nquit\n.endc\n.end\n'
    (work/f'{name}.sp').write_text(dc)
    subprocess.run(['ngspice', '-b', f'{work}/{name}.sp'], capture_output=True, text=True, timeout=900)
    x = np.loadtxt(work/f'{name}.dat', skiprows=1)[:, 1:]
    err = abs(x[:, 0]-x[:, 1]).max()
    res[name] = dict(err_mV=round(err*1e3, 2), vcm=x[:, 0].round(4).tolist(), ref=x[:, 1].round(4).tolist(), gain=x[:, 3].round(3).tolist(),
                     local_out=x[:, 4].round(3).tolist(), pmos_vsd_min=round(float((vdd-x[:, 4]).min()), 3), pad_p=x[:, 5].round(3).tolist(), pad_n=x[:, 6].round(3).tolist(),
                     tails_mA=[(x[:, 8]*1e3).round(2).tolist(), (x[:, 9]*1e3).round(2).tolist()])
    if post and not __import__("os").environ.get("NOSTEP"):  # REF step 20 mV (held data state), closed-loop overshoot -> phase margin
        st = re.sub(r'^RREF2 .*$', f'RREF2 BUF_REF VSS {r2}\nVSTEP BUF_REF BREF 0', d, flags=re.M)
        st = re.sub(r'^RREF1 VDD BUF_REF', 'RREF1 VDD BREF', st, flags=re.M)
        st = st.replace('VSTEP BUF_REF BREF 0', 'VSTEP BUF_REF BREF PULSE(0 0.02 300n 1n 1n 1u 2u)')
        st = re.sub(r'^RREF2 BUF_REF', 'RREF2 BREF', st, flags=re.M)
        st = re.sub(r'^CREF BUF_REF', 'CREF BREF', st, flags=re.M)
        st += f'.control\nset wr_singlescale\nset wr_vecnames\ntran 0.2n 1.2u\nwrdata {work}/step.dat v(TERM_VCM) v(BUF_REF)\nquit\n.endc\n.end\n'
        (work/'step.sp').write_text(st)
        subprocess.run(['ngspice', '-b', f'{work}/step.sp'], capture_output=True, text=True, timeout=1800)
        y = np.loadtxt(work/'step.dat', skiprows=1); tt = y[:, 0]; o = y[:, 1]; r = y[:, 2]
        b0 = o[(tt > 250e-9) & (tt < 300e-9)].mean(); b1 = o[(tt > 1.1e-6)].mean(); step = b1-b0
        ov = (o[tt > 300e-9].max()-b1)/step if step > 0 else float('nan')
        zeta = (-np.log(ov)/np.sqrt(np.pi**2+np.log(ov)**2)) if ov > 1e-4 else 1.0
        pm = np.degrees(np.arctan(2*zeta/np.sqrt(np.sqrt(1+4*zeta**4)-2*zeta**2)))
        i90 = np.argmax((tt > 300e-9) & (o-b0 > 0.9*step)); ok = abs(o[tt > 300e-9]-b1) > 0.02*abs(step)
        last = tt[tt > 300e-9][ok][-1] if ok.any() else 300e-9
        res['step'] = dict(step_mV=round(step*1e3, 2), overshoot_pct=round(ov*100, 2), pm_est_deg=round(float(pm), 1), settle2pct_ns=round((last-300e-9)*1e9, 1))
res.update(corner=corner, temp=temp, vdd=vdd, ref_ratio=ratio, tail_counts=cnt)
(work/'result.json').write_text(json.dumps(res, indent=1)); print(json.dumps(res))
