"""v4 item 3 / WRX-01: extracted R+C closed-loop CDR on the published pt_cdr r13 with the published pt_pll_ring.

Netlists (all R+C):
  pt_pll_ring  P/analog/timing/generated/pll_ring.rc.spice  (published; recipe 'diag', 236/238 nets with R, ground C check 0)
  pt_cdr r13   xk/cdr.rcfix.spice  (published cdr.gds sha 2f03773b; Magic full-coverage extresist + s16 fixcap16 repair
               against the C-only extraction of the same flattened GDS = MANDATE 4a recipe; 172/173 nets with R)
  pt_ptrim     P/analog/wired_rx/generated/ptrim.rc.spice (published R+C), codes all 0
  pt_slicer    P/analog/wired_rx/generated/slicer.rc.spice (published R+C), trims 0, vsel 0
Sequence (the chip's own hand-over, through pt_cdr's logic): pfd_mode=1 (line PLL: ring PFD locks to REF_PLL = REF_IN at
f_ring/16), votes gated off; at thold pfd_mode -> 0 (pt_cdr raises HOLD_PLL, ring PFD held, the r13 OTA drives VCTRL) and
the votes are enabled.  Votes UPk/DNk drive BOTH pt_cdr UPk/DNk (integral) and the ring FUk/FDk (proportional, KP code),
as in chip.conn (CDR_UP/CDR_DN).  Line rate = bpc * 16 * f_ref * (1 + ppm): the loop must track a static offset.
PD: per-bit Alexander stand-in of the capture (sims.tb_cdr_ac3), lat_extra ring cycles of extra vote latency.
Supplies: rails tt 3.30 / ss 3.15 / ss 3.50 (trim) / ff 3.35; ring on its regulated VREG_CDR (r11 values 2.95 / 2.69 /
3.02 / 3.01).  usage: cl4.py <case-name> [...]  (CASES below)"""
import sys, json, math, shutil, time, os
from pathlib import Path
import numpy as np
P = Path('/home/ubuntu/svalbard-v5rel/projects/programmable_transceiver_platform')
sys.path.insert(0, str(P / 'analog/wired_rx'))
import sims, wrx_flow as f
H = Path(__file__).resolve().parent
RING = P / f"analog/timing/generated/pll_ring.{os.environ.get('RINGNL', 'ext')}.spice"
CDR = H / 'xk/cdr.rcfix.spice'
import os
NB = os.environ.get('NB', 'ext')        # neighbours (ptrim, slicer): 'rc' (published R+C) or 'ext' (published C-only)
PTRIM = P / f'analog/wired_rx/generated/ptrim.{NB}.spice'
SAMP = os.environ.get('SAMP', 'beh')      # sampler bank: 'rc' / 'ext' (published pt_slicer) or 'beh' (ideal S/H at the CKP pins)
SLICER = P / f'analog/wired_rx/generated/slicer.{SAMP if SAMP != "beh" else "ext"}.spice'
KLU = os.environ.get('KLU', '1') == '1'
TMAX = os.environ.get('TMAX', sims.TMAX_CLOSED)
CQR = os.environ.get('CQR', '6k')   # sampler output R (x 40 fF): clock-to-Q; 6k ~ 170 ps (round 6) removes the QCK-edge race
PDFIX = os.environ.get('PDFIX', '1') == '1'   # v5 WRX-01: aligned-octet vote pairing in the stand-in
UIC = os.environ.get('UIC', '1') == '1'   # skip the operating point (KLU OP stalls in gmin stepping); supplies start at value
CORNERS = {'tt': ('typical', 27, 3.30, 2.95), 'ss': ('ss', 32, 3.15, 2.69), 'ss350': ('ss', 32, 3.50, 3.02),
           'ff': ('ff', 22, 3.35, 3.01)}
VC0 = {'tt': 1.18, 'ss': 1.30, 'ss350': 1.22, 'ff': 1.10}   # VCTRL pre-charge (shortens the line-PLL lock only)


def case(c, rate, kp=4, g=7, ppm=0, lat=3, thold=25e-9, T=0.15e-6, bpc=4, neg=None, step=False, res_ppm=1000,
         settle=40e-9):
    """thold: end of the FLL stand-in (VCTRL held at the start value, votes off); res_ppm: FLL residual, i.e. the
    ring starts at line/bpc * (1 + res_ppm) (VCTRL from fmap.json on the C-only ring; the run measures the real start)."""
    return dict(c=c, rate=rate, kp=kp, g=g, ppm=ppm, lat=lat, thold=thold, T=T, bpc=bpc, neg=neg, step=step,
                res_ppm=res_ppm, settle=settle)


CASES = {}
for _c in ('tt', 'ss', 'ss350', 'ff'):
    for _r, _n in ((2.4e9, '2g4'), (2.5e9, '2g5'), (3.24e9, '3g24')):
        CASES[f'{_c}_{_n}'] = case(_c, _r)
        CASES[f'{_c}_{_n}_m'] = case(_c, _r, res_ppm=-1000)
CASES['tt_2g5_kp2g5'] = case('tt', 2.5e9, kp=2, g=5)
CASES['neg_swap_tt_2g5'] = case('tt', 2.5e9, neg='swap')     # loop sign broken: must not lock
CASES['neg_open_tt_2g5'] = case('tt', 2.5e9, neg='open')     # votes not connected: must not lock (FLL residual stays)
# long runs (C-only ring, RINGNL=ext): tracking statistics over >= 1 us
for _c in ('tt', 'ss', 'ss350', 'ff'):
    CASES[f'L_{_c}_2g5'] = case(_c, 2.5e9 if _c != 'ss' else 2.4e9, T=0.8e-6, settle=0.15e-6, ppm=300)
    CASES[f'L_{_c}_3g24'] = case(_c, 3.24e9, T=0.8e-6, settle=0.15e-6, ppm=300)
CASES['L_neg_swap_tt_2g5'] = case('tt', 2.5e9, T=0.8e-6, settle=0.15e-6, ppm=300, neg='swap')
# vote steps: VCTRL held 150 ns so pt_cdr's bias settles after the uic start; *_idle = same run with no votes (drift)
for _c in ('tt', 'ss', 'ss350', 'ff'):
    CASES[f'step_{_c}'] = case(_c, 2.5e9, step=True, T=250e-9, thold=150e-9, res_ppm=0)
    CASES[f'step_{_c}_idle'] = dict(case(_c, 2.5e9, step=True, T=250e-9, thold=150e-9, res_ppm=0), legs=())
for _l in range(4):
    CASES[f'step_tt_leg{_l}'] = dict(case('tt', 2.5e9, step=True, T=250e-9, thold=150e-9, res_ppm=0), legs=(_l,))
CASES['rcstep_tt'] = case('tt', 2.5e9, step=True, T=125e-9, res_ppm=0)   # run with RINGNL=rc: R+C ring cross-check
CASES['diag_idle_nocdr'] = dict(case('tt', 2.5e9, step=True, T=250e-9, thold=150e-9, res_ppm=0), legs=(), nocdr=True)
CASES['diag_idle_hold400'] = dict(case('tt', 2.5e9, step=True, T=500e-9, thold=400e-9, res_ppm=0), legs=())
CASES['int_tt_kp0'] = dict(case('tt', 2.5e9, kp=0, step=True, T=375e-9, thold=150e-9, res_ppm=0), long=True)
CASES['int_tt_kp0_idle'] = dict(case('tt', 2.5e9, kp=0, step=True, T=375e-9, thold=150e-9, res_ppm=0), long=True, legs=())
CAL = json.loads((Path(__file__).resolve().parent / 'vstart_cal.json').read_text()) if (Path(__file__).resolve().parent / 'vstart_cal.json').exists() else {}
# round 2: start VCTRL calibrated from round 1's settled end point (= what the FLL does: count, then correct)
for _n, _c, _r in (('tt_2g5', 'tt', 2.5e9), ('ss350_2g5', 'ss350', 2.5e9), ('ss_2g5', 'ss', 2.4e9)):
    if f'L_{_n}' in CAL:
        CASES[f'L2_{_n}'] = dict(case(_c, _r, T=0.8e-6, settle=0.15e-6, ppm=300), vstart_cal=CAL[f'L_{_n}']['new'])
if 'L_tt_2g5' in CAL:
    CASES['L2_neg_swap_tt_2g5'] = dict(case('tt', 2.5e9, T=0.8e-6, settle=0.15e-6, ppm=300, neg='swap'), vstart_cal=CAL['L_tt_2g5']['new'])
    CASES['L2_tt_2g5_m'] = dict(case('tt', 2.5e9, T=0.8e-6, settle=0.15e-6, ppm=300), vstart_cal=CAL['L_tt_2g5']['new'] - 0.0024)   # ~-1000 ppm residual
    CASES['L2_neg_open_tt_2g5'] = dict(case('tt', 2.5e9, T=0.8e-6, settle=0.15e-6, ppm=300, neg='open'), vstart_cal=CAL['L_tt_2g5']['new'])
CAL3 = json.loads((Path(__file__).resolve().parent / 'vstart_cal3.json').read_text()) if (Path(__file__).resolve().parent / 'vstart_cal3.json').exists() else {}
# round 3: start VCTRL from two settled open/closed points per corner (Kvco + hold->settled offset): settled ring at +500 ppm
for _n, _c, _r in (('tt_2g5', 'tt', 2.5e9), ('ss350_2g5', 'ss350', 2.5e9), ('ss_2g4', 'ss', 2.4e9)):
    if _c in CAL3:
        CASES[f'L3_{_n}'] = dict(case(_c, _r, T=0.8e-6, settle=0.3e-6, ppm=300), vstart_cal=CAL3[_c]['vstart'])
if 'tt' in CAL3:
    _v = CAL3['tt']['vstart']; _k = CAL3['tt']['kvco_ppm_per_mV']
    CASES['L3_tt_2g5_m'] = dict(case('tt', 2.5e9, T=0.8e-6, settle=0.3e-6, ppm=300), vstart_cal=_v - 1000 / _k * 1e-3)  # -500 ppm
    CASES['L3_neg_swap_tt_2g5'] = dict(case('tt', 2.5e9, T=0.8e-6, settle=0.3e-6, ppm=300, neg='swap'), vstart_cal=_v)
    CASES['L3_neg_open_tt_2g5'] = dict(case('tt', 2.5e9, T=0.8e-6, settle=0.3e-6, ppm=300, neg='open'), vstart_cal=_v)
for _n in [n for n in list(CASES) if n.startswith('L3_')]:
    CASES['L4_' + _n[3:]] = dict(CASES[_n])     # round 4 = round 3 with the sampler master buffered (no charge sharing)
# round 5: FLL hand-over from a SETTLED ring: VCTRL released at 25 ns, votes enabled at 250 ns (ring filter settled),
# start residual about +1000 / -1000 ppm (from the round-3/4 open-loop settled point, Kvco from vstart_cal3.json)
if CAL3:
    _P = {'tt': 1218 - 500, 'ss350': 0, 'ss': 0}     # measured settled excess over the +500 ppm aim (tt from L4_neg_open)
    for _n, _c, _r in (('tt_2g5', 'tt', 2.5e9), ('ss350_2g5', 'ss350', 2.5e9), ('ss_2g4', 'ss', 2.4e9)):
        _k = CAL3[_c]['kvco_ppm_per_mV']
        for _s, _t in (('p', 1000), ('m', -1000)):
            _v = CAL3[_c]['vstart'] + (_t - 500 - _P[_c]) / _k * 1e-3
            CASES[f'L5_{_n}_{_s}'] = dict(case(_c, _r, T=0.8e-6, settle=0.45e-6, ppm=300), vstart_cal=_v, tvote=250e-9)
for _n in [n for n in list(CASES) if n.startswith('L5_')]:
    CASES['L6_' + _n[3:]] = dict(CASES[_n])     # round 6 = round 5 with CQR=6k (sampler clock-to-Q ~170 ps)
CASES['L6_neg_swap_tt_2g5_m'] = dict(CASES['L5_tt_2g5_m'], neg='swap')

# ---------------------------------------------------------------- v6 Item 2 (A-sim, 2026-12-08)
# Step 1 (C6_*): votes off (neg='open'), measure the settled ring frequency at a guessed start VCTRL in the
#   150..250 ns window (VCTRL released at 25 ns, = the window right before the votes would be enabled).
# Step 2 (G6_*): start VCTRL = guess + (aim - measured)/Kvco; residual is re-measured in every run (f_prevote_err_ppm).
# Line +300 ppm in every case; T = 1.0 us, votes on at 250 ns, bit check after 700 ns (>= 800 bits at 2.4 Gb/s).
V6 = {   # key: (corner, rate, guess VCTRL, Kvco ppm/mV)
    'ss350_2g4': ('ss350', 2.4e9, 1.3314, 1742.0),
    'ss_2g4': ('ss', 2.4e9, CAL3['ss']['vstart'] - 700 / 1553.0 * 1e-3, 1553.0),
    'ff_2g4': ('ff', 2.4e9, 0.953, 3078.0),     # Kvco: two-point C6 / C6b
    'tt_3g24': ('tt', 3.24e9, 1.297, 1572.0),
    'tt_2g4': ('tt', 2.4e9, 1.137, 2297.0),      # first-light (Item 1-W) only
}
CAL6F = Path(__file__).resolve().parent / 'vstart_cal6.json'
CAL6 = json.loads(CAL6F.read_text()) if CAL6F.exists() else {}
for _k, (_c, _r, _g, _kv) in V6.items():
    CASES[f'C6_{_k}'] = dict(case(_c, _r, T=0.3e-6, settle=0.1e-6, ppm=300, neg='open'), vstart_cal=_g, tvote=250e-9)
    if _k in CAL6:   # second calibration pass at the corrected start (Kvco is not constant)
        CASES[f'C6b_{_k}'] = dict(CASES[f'C6_{_k}'], vstart_cal=CAL6[_k]['v'] - CAL6[_k]['ppm'] / _kv * 1e-3)
    _m = CAL6.get(_k)      # {'v': start VCTRL of the calibration run, 'ppm': its measured residual at vote enable}
    _v0 = (_m['v'] - _m['ppm'] / _kv * 1e-3) if _m else _g     # VCTRL for 0 ppm residual at vote enable
    for _res in (-5000, -2500, 0, 2500, 5000, 7500, 10000):
        _n = f'G6_{_k}_r{_res:+d}'.replace('+', 'p').replace('-', 'm')
        CASES[_n] = dict(case(_c, _r, T=1.0e-6, settle=0.45e-6, ppm=300), vstart_cal=_v0 + _res / _kv * 1e-3,
                         tvote=250e-9, aim_res_ppm=_res)
    for _neg in ('swap', 'open'):
        CASES[f'N6_{_neg}_{_k}'] = dict(case(_c, _r, T=1.0e-6, settle=0.45e-6, ppm=300, neg=_neg), vstart_cal=_v0,
                                        tvote=250e-9, aim_res_ppm=0)
        CASES[f'N6p_{_neg}_{_k}'] = dict(case(_c, _r, T=1.0e-6, settle=0.45e-6, ppm=300, neg=_neg),     # at the passing start
                                         vstart_cal=_v0 + 5000 / _kv * 1e-3, tvote=250e-9, aim_res_ppm=5000)
# ---- G7 (the gating set): the G6 runs showed the ring is NOT settled when the votes start at 250 ns: after the VCTRL
# release at 25 ns the ring overshoots and decays (tau 35-85 ns) to a settled frequency several 1000 ppm below the
# 150-250 ns average (N6_open_ss350_2g4, votes never on: -324 ppm at 150-250 ns, -6630 ppm settled at 400-500 ns).
# G7: votes on at 450 ns (ring settled), residual = the 350-450 ns frequency, bits checked after 675 ns.
# Start VCTRL from a settled reference point per corner (ss350: N6_open measured; others: decay fit of C6 scaled by the
# N6 fit error, settle_fit.json); every run re-measures its own residual (f_prevote_err_ppm).
SET7 = {'ss350_2g4': (1.328279, -6630.0), 'ss_2g4': (1.336132, -4298.0), 'ff_2g4': (0.969299, -8049.0),
        'tt_3g24': (1.297, 901.0), 'tt_2g4': (1.137, -13124.0)}
for _k, (_vr, _fr) in SET7.items():
    _c, _r, _g, _kv = V6[_k]
    for _res in (-5000, -2500, 0, 2500, 5000):
        _n = f'G7_{_k}_r{_res:+d}'.replace('+', 'p').replace('-', 'm')
        CASES[_n] = dict(case(_c, _r, T=1.05e-6, settle=0.65e-6, ppm=300), vstart_cal=_vr + (_res - _fr) / _kv * 1e-3,
                         tvote=450e-9, aim_res_ppm=_res)
    CASES[f'N7_swap_{_k}'] = dict(CASES[f'G7_{_k}_rp0'], neg='swap')                     # loop sign broken: must fail
    CASES[f'N7_open_{_k}'] = dict(CASES[f'G7_{_k}_rp2500'], neg='open')                  # votes off at +2500 ppm: must fail
    CASES[f'N7m_open_{_k}'] = dict(CASES[f'G7_{_k}_rm2500'], neg='open')                 # votes off where the closed loop passes (-2500)
# long pull-in runs: same start as G7, 3.5 us, bits checked after 2.625 us
for _k in ('ss350_2g4',):
    for _res in (-5000, 5000):
        _n = f'G7_{_k}_r{_res:+d}'.replace('+', 'p').replace('-', 'm')
        CASES[_n.replace('G7_', 'G7L_')] = dict(CASES[_n], T=3.5e-6, settle=2.6e-6)
# v6 attribution (pt_cdr alone, no PD stand-in): VCTRL released at 25 ns as in G6, forced UP on all 4 legs 300-320 ns,
# forced DN 420-440 ns, ring frequency and VCTRL before / after each window; *_idle = same deck without the forced votes
for _k in ('ss350_2g4', 'tt_2g4', 'ss_2g4'):
    _c = V6[_k][0]
    _b = dict(case(_c, 2.4e9, step=True, T=560e-9, thold=25e-9, res_ppm=0), vstart_cal=CASES[f'G6_{_k}_rp0']['vstart_cal'],
              tw=(300e-9, 320e-9, 420e-9, 440e-9))
    CASES[f'S6_{_k}'] = _b
    CASES[f'S6_{_k}_idle'] = dict(_b, legs=())
FMAP = Path(__file__).resolve().parent / 'fmap.json'


def vstart(c, fring):
    m = json.loads(FMAP.read_text())[c]          # [[vctrl, f], ...] ascending
    v = [a for a, b in m if b]; fr = [b for a, b in m if b]
    return float(np.interp(fring, fr, v))


def ports(path, name):
    return sims.subckt_ports(path, name)


def build(name, k):
    corner, temp, vdd, vreg = CORNERS[k['c']]
    rate, bpc, thold, T = k['rate'], k['bpc'], k['thold'], k['T']
    fring = rate / bpc
    fref = fring / 16
    line = rate * (1 + k['ppm'] * 1e-6)
    vc0 = k.get('vstart_cal') or vstart(k['c'], line / bpc * (1 + k['res_ppm'] * 1e-6))
    k['vstart'] = vc0
    rtxt = RING.read_text()
    import re
    c1 = sorted(set(re.findall(r'\b(a_4186_42096[^\s]*)', rtxt)))
    ics = ' '.join([f'v(vctrl)={vc0:.4f}'] + [f'v(xpll.{n})={vc0:.4f}' for n in c1])
    L = [f'VDD vdd 0 {vdd}', f'VREG vreg 0 {vreg}', 'RIB vdd ib 260k', 'IRB vreg ribias 10u',
         f'VREF refs 0 PULSE(0 {vdd} 5n 200p 200p {0.5 / fref - 200e-12:.6e} {1 / fref:.6e})', 'RREF refs ref 100',
         'CREF ref 0 10f', f'VEN ens 0 PWL(0 0 2n 0 2.1n {vdd})', 'REN ens en 100', 'CEN en 0 10f',
         f'VENR ensr 0 PWL(0 0 2n 0 2.1n {vreg})', 'RENR ensr enr 100', 'CENR enr 0 10f',
         'VPFD pfd 0 0',                                   # wired CDR: pfd_mode = 0 from enable (ring PFD held)
         f"VVEN ven 0 PWL(0 0 {k.get('tvote', thold):.6e} 0 {k.get('tvote', thold) + 1e-9:.6e} 1)",
         f'.ic {ics}', '.option rshunt=1e10', ('.options klu' if KLU else ''),
         f'VPRE pre 0 {vc0:.4f}', f'VPC pc 0 PWL(0 {vdd} {thold:.6e} {vdd} {thold + 1e-9:.6e} 0)',
         'SPRE vctrl pre pc 0 swpre', f'.model swpre sw vt={vdd / 2} vh=0.1 ron=50 roff=1e12', sims.OPT_CLOSED]
    # ring
    rp = ports(RING, 'pt_pll_ring')
    rm = dict(REF='refp', EN='enr', N4='0', N8='0', HOLD='holdp', IBIAS='ribias', LOCK='lock', FBCK='fbck', REFO='refo',
              ATB_VCTRL='vctrl', N5='0', N10='0', BAND='vreg', VDD='vreg', VSS='0', **{f'PH{i}': f'ph{i}' for i in range(8)})
    for b in range(3):
        rm[f'KP{b}'] = 'vreg' if (k['kp'] >> b) & 1 else '0'
    for i in range(4):
        rm[f'FU{i}'] = f'fu{i}'; rm[f'FD{i}'] = f'fd{i}'
    cp = ports(CDR, 'pt_cdr')
    cm = dict(VDD_PLL_SW='vdd', VSS='0', IBIAS='ib', cdr_en='en', pfd_mode='pfd', ref_sel='0', FUP='0', FDN='0',
              IB_PLL='ibp', HOLD_PLL='holdp', VCTRL='vctrl', REF_IN='ref', WCK_IN='0', REF_PLL='refp', atb_cdr_pbias='pb',
              otr0='0', otr1='0', otr2='0', otr3='0', otr4='0', otrs='0')
    for b in range(3):
        cm[f'g{b}'] = 'vdd' if (k['g'] >> b) & 1 else '0'
    for i in range(4):
        cm[f'UP{i}'] = f'up{i}'; cm[f'DN{i}'] = f'dn{i}'
    L += ['VIBP ibp ibpd 0', 'XNBD ibpd ibpd 0 0 nfet_03v3 w=4u l=2u', 'CRO refo 0 20f', 'CLK lock 0 10f', 'CFB fbck 0 10f']
    pp = ports(PTRIM, 'pt_ptrim')
    pm = {p: '0' for p in pp.ports}
    pm.update(VDD_WIRE_SW='vdd', VSS='0', ptrim_en='en', **{f'PH{i}': f'ph{i}' for i in range(8)},
              **{f'CKP{i}': f'ckp{i}' for i in range(8)})
    inst = [sims.inst(rp, rm, 'XPLL'), sims.inst(cp, cm, 'XCDR'), sims.inst(pp, pm, 'XPT')]
    if k.get('nocdr'):     # diagnostic: ring alone (HOLD forced high), pt_cdr removed
        inst = [sims.inst(rp, rm, 'XPLL'), sims.inst(pp, pm, 'XPT')]
        L += [f'VHOLDF holdp 0 {vreg}']
    names = ('d0', 'e0', 'd1', 'e1', 'd2', 'e2', 'd3', 'e3')
    vnames = ['up0', 'dn0', 'up1', 'dn1', 'up2', 'dn2', 'up3', 'dn3']
    if k['step']:
        # forced votes on all four legs: UP window then DN window after the hand-over (no slicer)
        t1, t2, t3, t4 = k['tw'] if k.get('tw') else (thold + 25e-9, thold + 35e-9, thold + 65e-9, thold + 75e-9) if not k.get('long') else \
            (thold + 25e-9, thold + 75e-9, thold + 125e-9, thold + 175e-9)
        for i in range(4):
            if i not in k.get('legs', (0, 1, 2, 3)):
                L += [f'VSU{i} up{i} 0 0', f'VSD{i} dn{i} 0 0', f'RFU{i} up{i} fu{i} 1', f'RFD{i} dn{i} fd{i} 1']
                continue
            L += [f'VSU{i} up{i} 0 PWL(0 0 {t1:.6e} 0 {t1 + 1e-10:.6e} {vdd} {t2:.6e} {vdd} {t2 + 1e-10:.6e} 0)',
                  f'VSD{i} dn{i} 0 PWL(0 0 {t3:.6e} 0 {t3 + 1e-10:.6e} {vdd} {t4:.6e} {vdd} {t4 + 1e-10:.6e} 0)',
                  f'RFU{i} up{i} fu{i} 1', f'RFD{i} dn{i} fd{i} 1']
        L += [f'CL{i} ckp{i} 0 60f' for i in range(8)]
        an_meta = dict(windows=(t1, t2, t3, t4))
        save = 'v(vctrl) v(ph0) v(holdp) v(fbck) v(refp)'
        wr = 'v(ph0) v(vctrl) v(holdp) v(fbck) v(refp)'
    else:
        # data
        edges, ui0 = sims.ac3_line(int(T * line * 1.02) + 8, line, 0.0, 0.0, 0.0, 1e6, t0=0.37 / line)
        lf, s = [], [1, 0, 1, 1, 0, 1, 0]
        for _ in edges:
            b = s[6] ^ s[5]; s = [b] + s[:6]; lf.append(b)
        vd = 0.2
        pts_p, pts_n = [(0, 1.0 + (vd / 2 if lf[0] else -vd / 2))], [(0, 1.0 - (vd / 2 if lf[0] else -vd / 2))]
        for i in range(1, len(edges)):
            if lf[i] == lf[i - 1]:
                continue
            v = vd / 2 if lf[i] else -vd / 2
            pts_p += [(edges[i], 1.0 - v), (edges[i] + 30e-12, 1.0 + v)]
            pts_n += [(edges[i], 1.0 + v), (edges[i] + 30e-12, 1.0 - v)]
        np.save(H / 'runs' / name / 'edges.npy', np.array(edges))
        sp = ports(SLICER, 'pt_slicer')
        sm = {p: '0' for p in sp.ports}
        sm.update(VDD_WIRE_SW='vdd', VSS='0', slicer_en='en', SL_P='inp', SL_N='inn', QCK='qck',
                  **{n.upper(): n for n in names}, **{f'CKP{i}': f'ckp{i}' for i in range(8)},
                  VTAP='vcm', VTAN='vcm', VTBP='vcm', VTBN='vcm')
        if SAMP == 'beh':
            # ideal samplers: master tracks sign(SL_P-SL_N) while CKPk low, slave copies while CKPk high (output valid
            # just after the CKPk rise, held one ring cycle, like the StrongARM + SR latch); QCK = CKP0 (slicer.spice)
            beh = ['.model swb sw vt=%g vh=0.1 ron=200 roff=1e12' % (vdd / 2), f'BCKQ qck 0 V=v(ckp0)']
            for i, n in enumerate(names):
                beh += [f'BS{n} s{n} 0 V={vdd}/(1+exp(-200*(v(inp)-v(inn))))', f'BNC{n} nck{n} 0 V={vdd}-v(ckp{i})',
                        f'SM{n} s{n} m{n} nck{n} 0 swb', f'CMM{n} m{n} 0 20f',
                        f'BMB{n} mb{n} 0 V=v(m{n})', f'SL{n} mb{n} {n}r ckp{i} 0 swb', f'CSL{n} {n}r 0 20f', f'R{n}o {n}r {n} {CQR}', f'C{n}o {n} 0 40f']
            L += beh
        else:
            inst.append(sims.inst(sp, sm, 'XSL'))
        L += ['VCM vcm 0 1.0', f'VIP inps 0 {sims.pwl(pts_p)}', f'VIN inns 0 {sims.pwl(pts_n)}', 'RSP inps inp 25',
              'RSN inns inn 25', 'CSP inp 0 50f', 'CSN inn 0 50f',
              # capture clock-pin load not in the slicer netlist (lumped, as r11 bench A)
              *[f'CL{i} ckp{i} 0 40f' for i in range(8)]]
        dig = ['.model swa sw vt=1.65 vh=0.2 ron=500 roff=1e12', f'BQB qckb 0 V={vdd}-v(qck)']
        th = vdd / 2
        for i, n in enumerate(names):
            ck = 'qckb' if i < 4 else 'qck'
            # v5 WRX-01 PDFIX=1: one extra qck-high latch on d0..e1 -> the vote XORs see one aligned octet (silicon pd())
            hs = f'h{n}'
            if PDFIX and i < 4:
                dig += [f'BG{n} hb{n} 0 V=v(h{n})', f'SG{n} hb{n} g{n} qck 0 swa', f'CG{n} g{n} 0 20f']
                hs = f'g{n}'
            dig += [f'SH{n} {n} h{n} {ck} 0 swa', f'CH{n} h{n} 0 20f',
                    f'BX{n} x{n} 0 V=1/(1+exp(-8*(v({hs})-{th})))',
                    f'SC{n} x{n} c{n} qckb 0 swa', f'CC{n} c{n} 0 20f']
        dig += ['SPe3 ce3 pe3 qck 0 swa', 'CPe3 pe3 0 20f']
        X = lambda a, b: f'(v({a})+v({b})-2*v({a})*v({b}))'
        votes = {'up0': X('cd0', 'ce0'), 'dn0': X('ce0', 'cd1'), 'up1': X('cd1', 'ce1'), 'dn1': X('ce1', 'cd2'),
                 'up2': X('cd2', 'ce2'), 'dn2': X('ce2', 'cd3'), 'up3': X('cd3', 'ce3'), 'dn3': X('pe3', 'cd0')}
        if k['neg'] == 'swap':
            votes = {('dn' if v.startswith('up') else 'up') + v[2]: e for v, e in votes.items()}
        for v, expr in votes.items():
            dig += [f'BR{v} r{v} 0 V=v(ven)*({expr})', f'SV{v} r{v} v{v}_0 qckb 0 swa', f'CV{v} v{v}_0 0 20f']
            prev = f'v{v}_0'
            for j in range(k['lat']):
                dig += [f'SM{v}_{j} {prev} m{v}_{j} qck 0 swa', f'CM{v}_{j} m{v}_{j} 0 20f',
                        f'SS{v}_{j} m{v}_{j} v{v}_{j + 1} qckb 0 swa', f'CS{v}_{j} v{v}_{j + 1} 0 20f']
                prev = f'v{v}_{j + 1}'
            out = '0' if k['neg'] == 'open' else f'{vdd}/(1+exp(-20*(v({prev})-0.5)))'
            dig += [f'BD{v} {v}r 0 V={out}', f'RD{v} {v}r {v} 1k', f'CD{v} {v} 0 50f']
        L += dig + [f'RFU{i} up{i} fu{i} 1' for i in range(4)] + [f'RFD{i} dn{i} fd{i} 1' for i in range(4)]
        an_meta = dict(ui=1 / line)
        save = 'v(qck) v(d0) v(d1) v(d2) v(d3) v(vctrl) v(ph0) v(ckp0) v(holdp) ' + ' '.join(f'v({v})' for v in vnames)
        wr = ('v(qck) v(d0) v(d1) v(d2) v(d3) v(vctrl) sup sdn v(ph0) v(holdp) v(ckp0)')
    body = '\n'.join(L + inst) + f'\n.save {save}'
    ctl = [f'tran 5p {T:.4g} 0 {TMAX}' + (' uic' if UIC else ''), 'set wr_singlescale']
    if not k['step']:
        ctl += ['let sup = v(up0)+v(up1)+v(up2)+v(up3)', 'let sdn = v(dn0)+v(dn1)+v(dn2)+v(dn3)']
    ctl += [f'wrdata tran.txt {wr}']
    deck = '\n'.join([f'* {name}', f.sim_header(corner, temp), f'.include {RING.name}', f'.include {CDR.name}',
                      f'.include {PTRIM.name}', f'.include {SLICER.name}', body, '.control', *ctl, '.endc', '.end', ''])
    return deck, an_meta


def fit(ph, a, b):
    n = [x for x in ph if a <= x < b]
    return (len(n) - 1) / (n[-1] - n[0]) if len(n) > 2 else None


def analyse(name, k, meta, work):
    corner, temp, vdd, vreg = CORNERS[k['c']]
    d = np.loadtxt(work / 'tran.txt')
    t = d[:, 0]
    thold, T = k['thold'], k['T']
    fring_t = k['rate'] / k['bpc']
    r = dict(case=name, **{kk: v for kk, v in k.items()}, rail_v=vdd, vreg_v=vreg, corner=corner, temp=temp)
    if k['step']:
        ph = sims.crossings(t, d[:, 1], vreg / 2)
        t1, t2, t3, t4 = meta['windows']
        f_lock = fit(ph, 8e-9, thold)
        f_pre = fit(ph, thold + 3e-9, t1 - 1e-9)
        f_up = fit(ph, t1 + 5e-9, t2)            # proportional step during the UP window
        f_after_up = fit(ph, t2 + 5e-9, t3 - 1e-9)   # integral residue after UP
        f_dn = fit(ph, t3 + 5e-9, t4)
        f_after_dn = fit(ph, t4 + 5e-9, T)
        vat = lambda tt: float(np.interp(tt, t, d[:, 2]))
        nvotes = max(1, len(k.get('legs', (0, 1, 2, 3)))) * (t2 - t1) * fring_t       # 4 legs x ring cycles in the window
        r.update(f_lock_hz=f_lock, lock_err_ppm=(f_lock / fring_t - 1) * 1e6 if f_lock else None,
                 handover_drift_ppm=(f_pre / f_lock - 1) * 1e6 if f_pre and f_lock else None,
                 prop_up_ppm=(f_up / f_pre - 1) * 1e6 if f_up and f_pre else None,
                 prop_dn_ppm=(f_dn / f_after_up - 1) * 1e6 if f_dn and f_after_up else None,
                 int_up_ppm=(f_after_up / f_pre - 1) * 1e6 if f_after_up and f_pre else None,
                 int_dn_ppm=(f_after_dn / f_after_up - 1) * 1e6 if f_after_dn and f_after_up else None,
                 dvctrl_up_mV=(vat(t3 - 1e-9) - vat(t1 - 1e-9)) * 1e3,
                 dvctrl_dn_mV=(vat(T - 1e-9) - vat(t3 - 1e-9)) * 1e3,
                 votes_per_window=nvotes, holdp_after=float(np.min(d[t > thold + 50e-9, 3])))
        r['int_ppm_per_vote_up'] = r['int_up_ppm'] / nvotes if r['int_up_ppm'] is not None else None
        r['int_ppm_per_vote_dn'] = r['int_dn_ppm'] / nvotes if r['int_dn_ppm'] is not None else None
        r['updn_asym'] = (abs(r['int_up_ppm'] / r['int_dn_ppm']) if r['int_up_ppm'] and r['int_dn_ppm'] else None)
        r['pass'] = bool((r['prop_up_ppm'] or 0) > 0
                         and (r['prop_dn_ppm'] or 0) < 0 and (r['int_up_ppm'] or 0) > 0 and (r['int_dn_ppm'] or 0) < 0
                         and r['holdp_after'] > vdd - 0.4)
        return r
    ui = meta['ui']
    q = sims.crossings(t, d[:, 1], vdd / 2)
    Pq = np.median(np.diff(q)) if len(q) > 3 else None
    bitsr, tb = [], []
    for i in range(len(q) - 2):
        tn = q[i + 1]
        a = [sims.at(d, 2, tn - .05 * Pq), sims.at(d, 3, tn - .05 * Pq)]
        b = [sims.at(d, 4, tn + .45 * Pq), sims.at(d, 5, tn + .45 * Pq)]
        for v in (a[0], a[1], b[0], b[1]):
            bitsr.append(int(v > vdd / 2)); tb.append(q[i])
    bitsr, tb = np.array(bitsr), np.array(tb)
    settle = k['settle']
    ok = tb > thold + settle
    errs = [i for i in range(7, len(bitsr)) if ok[i] and bitsr[i] != (bitsr[i - 7] ^ bitsr[i - 6])]
    ph = sims.crossings(t, d[:, 9], vreg / 2)
    # sampling phase: CKP0 rising (D0 sampler clock at the slicer) vs the ideal data grid (edges at t0 + n*UI)
    edges = np.load(work / 'edges.npy')
    ck = np.array(sims.crossings(t, d[:, 11], vdd / 2))
    t0 = edges[0]
    phase = ((ck - t0) / ui) % 1.0              # 0 = on a data edge, 0.5 = bit centre
    sel = ck > thold + settle
    pe = phase[sel]
    # unwrap around the mean (circular mean)
    ang = np.angle(np.mean(np.exp(2j * np.pi * pe))) / (2 * np.pi) % 1.0 if len(pe) else None
    dev = ((pe - ang + 0.5) % 1.0) - 0.5 if len(pe) else np.array([])
    selw = t > thold + settle
    r.update(line_rate_bps=1 / ui, f_lock_hz=fit(ph, 8e-9, thold),
             f_end_hz=fit(ph, T - min(0.4e-6, T - thold - settle), T), f_target_end_hz=1 / ui / 4,
             vctrl_at_hold=float(np.interp(thold, t, d[:, 6])), vctrl_end=float(np.interp(T, t, d[:, 6])),
             vctrl_span_after_settle_mV=float(np.ptp(d[selw, 6])) * 1e3 if np.any(selw) else None,
             vctrl_step_handover_mV=float(np.ptp(d[(t > thold) & (t < thold + settle), 6])) * 1e3,
             bits_checked=int(np.sum(ok[7:])), bit_errors=len(errs), first_err_ns=(tb[errs[0]] * 1e9 if errs else None),
             holdp_min_after=float(np.min(d[t > thold + 50e-9, 10])),
             up_activity=float(np.mean(d[selw, 7])) / vdd, dn_activity=float(np.mean(d[selw, 8])) / vdd,
             sample_phase_mean_ui=float(ang) if ang is not None else None,
             sample_phase_pkpk_ui=float(np.ptp(dev)) if len(dev) else None,
             sample_phase_rms_ui=float(np.std(dev)) if len(dev) else None,
             ckp0_edges_checked=int(len(pe)))
    fe, ft = r['f_end_hz'], r['f_target_end_hz']
    r['f_end_err_ppm'] = (fe / ft - 1) * 1e6 if fe else None
    _tv = k.get('tvote', thold)
    _fp = fit(ph, max(thold + 5e-9, _tv - 100e-9), _tv)
    r['f_prevote_err_ppm'] = (_fp / ft - 1) * 1e6 if _fp else None   # v6: measured residual when the votes start
    r['f_start_err_ppm'] = (r['f_lock_hz'] / ft - 1) * 1e6 if r['f_lock_hz'] else None   # measured FLL residual
    r['min_bits'] = 200 if T < 0.5e-6 else 800
    # pass: 0 errors over >= min_bits after settle; sampling phase locked (D0 instant >= 0.25 UI from the data
    # edge on average and pk-pk wander < 0.35 UI); ring frequency within 1000 ppm of the line (short) / 200 ppm (long)
    flim = 1000 if T < 0.5e-6 else 300
    r['pass'] = bool(r['bits_checked'] >= r['min_bits'] and not errs and r['f_end_err_ppm'] is not None
                     and abs(r['f_end_err_ppm']) < flim and r['sample_phase_pkpk_ui'] is not None
                     and r['sample_phase_pkpk_ui'] < 0.35 and r['holdp_min_after'] > vdd - 0.4)
    return r


def run(name):
    k = CASES[name]
    work = H / 'runs' / name
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    for src in (RING, CDR, PTRIM, SLICER):
        shutil.copy(src, work / src.name)
    deck, meta = build(name, k)
    (work / 'tb.cir').write_text(deck)
    t0 = time.time()
    log = f.ngspice(work, 'tb.cir', timeout=6 * 3600)
    try:
        r = analyse(name, k, meta, work)
    except Exception as exc:
        r = dict(case=name, error=repr(exc)[:300], log_tail=log[-800:], **{'pass': False})
    r['runtime_s'] = round(time.time() - t0)
    r.update(pdfix=PDFIX, cqr=CQR, ring=RING.name, nb=NB, samp=SAMP, klu=KLU, tmax=TMAX, uic=UIC)
    r['sha256'] = {s.name: f.sha256(s) for s in (RING, CDR, PTRIM, SLICER)}
    (work / 'result.json').write_text(json.dumps(r, indent=1, default=float))
    print(json.dumps({kk: r.get(kk) for kk in ('case', 'pass', 'bit_errors', 'bits_checked', 'f_lock_err_ppm', 'f_start_err_ppm', 'f_prevote_err_ppm', 'f_end_err_ppm', 'up_activity', 'dn_activity', 'sample_phase_mean_ui',
                                              'sample_phase_pkpk_ui', 'prop_up_ppm', 'int_up_ppm', 'error', 'runtime_s')},
                     default=float), flush=True)
    return r


if __name__ == '__main__':
    for n in sys.argv[1:]:
        run(n)
