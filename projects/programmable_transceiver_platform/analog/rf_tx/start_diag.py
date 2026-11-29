#!/usr/bin/env python3
"""Start-up diagnosis of the dead schematic run (cascode, ss/32 C/3.50 V, -159 dBm): DC-op start vs a 0 V -> VDD supply ramp
(all supply-derived sources ramp together, tran uic), and the supply / corner boundary. Prints pad fundamental, rfdriver current,
bias ATB voltage at the end of the run."""
import json, os, re
import numpy as np
import simulate as S
os.environ['RFTX_VIEWFILES'] = json.dumps({'rfdriver': 'generated/cand/sch_cas.spice'})
zw = S.run_decks({'zout': S.zout_deck('sch', out='zout.txt')}, 'sd_z'); zd = np.loadtxt(zw / 'zout.txt'); m = S.design_match(complex(zd[1], zd[3]))
def clamp(d):
    # the reference current has a real source's compliance: a diode clamp to the rail (core_bias mirror cannot push its
    # output above VDD; the ideal source drove ib_d to 4.1 V in the dead DC solution)
    return d.replace('IBD 0 ib_d', 'DCLB ib_d vdd_d dclamp\n.model dclamp D(IS=1e-14)\nIBD 0 ib_d')


def ramp(d, vdd, tr, en_delay=None):
    out = []
    for l in d.split('\n'):
        p = l.split()
        if p and p[0][0] == 'V' and len(p) == 4 and p[2] == '0':
            try: val = float(p[3])
            except ValueError: out.append(l); continue
            if val > 0:
                if en_delay and p[0].upper().startswith(('VEN', 'VG')):
                    l = f'{p[0]} {p[1]} 0 PWL(0 0 {en_delay} 0 {float(en_delay.rstrip('n')) + 1:g}n {val})'      # enables after the supply is up
                else:
                    l = f'{p[0]} {p[1]} 0 PWL(0 0 {tr} {val})'
        elif p and p[0].upper().startswith('IB') and len(p) == 4:
            l = f'{p[0]} {p[1]} {p[2]} PWL(0 0 {tr} {p[3]})'
        out.append(l)
    d = '\n'.join(out)
    return re.sub(r'tran 1p (\S+) 0 2p', lambda mm: 'tran 5p 400n 0 5p uic', d)
def main():
    decks = {}
    for lab, kw in {'ss350': dict(corner='ss', temp=32, vdd=3.50), 'ss330': dict(corner='ss', temp=32, vdd=3.30), 'tt330': dict(vdd=3.30), 'ff350': dict(corner='ff', temp=22, vdd=3.50)}.items():
        d = S.chain_deck('sch', match=m, vin_i=1.0, sat=1, out=f'{lab}_op.txt', **kw)
        # (op runs kept from the previous round: only the ramps change)
        decks[f'{lab}_opclamp'] = clamp(d.replace(f'{lab}_op.txt', f'{lab}_opclamp.txt'))
        decks[f'{lab}_ramp'] = ramp(clamp(d.replace(f'{lab}_op.txt', f'{lab}_ramp.txt')), kw['vdd'], '10n')
        decks[f'{lab}_rampseq'] = ramp(clamp(d.replace(f'{lab}_op.txt', f'{lab}_rampseq.txt')), kw['vdd'], '10n', en_delay='15n')
    w = S.run_decks(decks, 'start_diag')
    res = {}
    for n in decks:
        try:
            t, y = S.load(w, n)
        except Exception as e:
            res[n] = 'no waveform'; print(n, 'no waveform'); continue
        t1 = t[-1]; t0 = t1 - 8 / S.F_LO; mm = t >= t0
        f1 = S.tone(t, y[:, 0], S.F_LO, t0, t1)
        res[n] = dict(fund_dBm=round(S.dbm(f1), 2), rfdriver_mA=round(-1e3 * float(np.mean(y[mm, 6])), 2), atb_bias_V=round(float(np.mean(y[mm, 7])), 3),
                      pad_p_mean_V=round(float(np.mean(y[mm, 13])), 3))
        print(n, res[n])
    json.dump(res, open('generated/rf_tx-start-diag.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
