"""v6 Item 1-W wired first-light (A-sim, 2026-12-08): pt_wired TX -> 10 cm FR4 -> RX front end -> CDR loop, staged.

Stage 1 (TX, transistor level, its own run): v5 WTX bench (scratch/wired_tx/s16 chain16 via tx/w6tx.py): R+C pt_wiredtx8
  (shipped GDS d5005e37 = v4s wtx08/net, fullfix16.rc), R+C pll_ring_core open loop, R-aware pad_txpad model a16_rtyp,
  MAIN 255, COB bond 2 nH, connector, 50 mm line, 100 nF, 50 ohm per leg (FAR_P/N saved). TERM_VCM: ideal 1.65 V (VTV)
  = the shipped v4/v5 bias point; the shipped pt_term_buffer is NOT in the TX deck (stated).
Stage 2 (python, this file): FAR_P/N -> decode (TX known answer: PRBS7 relation must hold on the TX output itself) ->
  one 3 x 127-bit period cut at bit centres from the steady part -> channel = 10 cm FR4 stripline-ish, loss per leg
  L(f) = 10 cm x (0.040 dB/cm/sqrt(GHz) sqrt(f) + 0.050 dB/cm/GHz f) (1.04 dB at 1.2 GHz, 3.2 dB at 5 GHz), minimum phase,
  applied circularly on the periodic segment -> time-scaled to the line rate 2.4 Gb/s +300 ppm -> 50 ohm Thevenin per leg
  (EMF = 2 x the matched-load voltage), repeated (PWL r=0).
Stage 3 (ngspice, one deck): EMF -> 50 ohm -> 100 nF -> COB P2 (pkg_channel) -> pad_hspad (published R-aware
  physical-r-typ, term code per corner, HS_TERM_VCM 0.45 V, HS_VBIAS 0.98 V ideal) -> 20 fF route -> pt_ctle R+C
  (fresh rcx.py of shipped ctle.gds 8bddf16d, code 1) + follower well diodes -> SL (+30 fF route, pt_rxselect C-only off,
  50 fF sampler input stand-in) -> the WRX-01 v6 loop bench (../wrx01/cl6.py: behavioural samplers PDFIX=1, R+C pt_cdr,
  C-only pt_pll_ring, C-only pt_ptrim) with the start VCTRL from its C6_* calibration, residual 0 aim.
Gate: 0 errors over >= 2000 bits after the loop settles, ring tracks the line (+300 ppm), phase pk-pk < 0.35 UI.
usage: fl6.py prep <tt|ss350> | fl6.py run <case>"""
import sys, json, shutil, time, os, re
import importlib.util as iu
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent
_sp = iu.spec_from_file_location('cl6', H.parent / 'wrx01' / 'cl6.py'); C = iu.module_from_spec(_sp); _sp.loader.exec_module(C)
sys.path.insert(0, '/home/ubuntu/svalbard-v5rel/projects/programmable_transceiver_platform/analog/wired_rx')
import pkg_channel as pc
f = C.f
V5 = Path('/home/ubuntu/svalbard-v5rel/projects/programmable_transceiver_platform')
PAD = V5 / 'analog/pads/generated/stress-safe-families/wired-receive-hs/physical-r-typ.spice'
CTLE = H / 'rcx/ctle/pt_ctle.rc.spice'
RXSEL = V5 / 'analog/wired_rx/generated/rxselect.ext.spice'
TXW = {'tt': Path('/home/ubuntu/svalbard-v5a-wtx/scratch/v5/wtx08/runs/A_tt25_c255_l2/data/wave.txt'),
       'ss350': H / 'tx/runs/FL_ss350_24_l2/data/wave.txt'}
TXJ = {'tt': Path('/home/ubuntu/svalbard-v5a-wtx/scratch/v5/wtx08/results/A_tt25_c255_l2.json'),
       'ss350': H / 'tx/results/FL_ss350_24_l2.json'}
COLS = ['time', 'PH0', 'WORD_CLK40', 'MAIN_P', 'MAIN_N', 'PAD_P', 'PAD_N', 'FAR_P', 'FAR_N', 'TX_RUN']
TCODE = dict(tt=5, ss350=7)
VBIAS, VCM_T = 0.98, 0.45
OS = 64                       # samples per UI in the replayed EMF
NPER = 3 * 127


def prbs_ok(b):
    return int(sum(1 for i in range(7, len(b)) if b[i] != (b[i - 7] ^ b[i - 6])))


def chan_mag(fr, cm=10.0):
    g = np.abs(fr) / 1e9
    return 10 ** (-cm * (0.040 * np.sqrt(g) + 0.050 * g) / 20)


def minphase(mag):
    n = len(mag); c = np.fft.ifft(np.log(np.maximum(mag, 1e-12))).real
    w = np.zeros(n); w[0] = 1; w[1:n // 2] = 2; w[n // 2] = 1
    return np.exp(np.fft.fft(c * w))


def prep(ck, cm=10.0):
    d = np.loadtxt(TXW[ck], usecols=range(10))
    t, vp, vn, run = d[:, 0], d[:, 7], d[:, 8], d[:, 9]
    v = vp - vn
    vdd = json.loads(TXJ[ck].read_text())['vdd']
    t_run = t[np.argmax(run > vdd / 2)]
    m = t > t_run + 25e-9
    vv = v - np.mean(v[m])
    s = np.sign(vv); idx = np.where((s[:-1] != s[1:]) & m[:-1])[0]
    tc = t[idx] - vv[idx] * (t[idx + 1] - t[idx]) / (vv[idx + 1] - vv[idx])
    ui0 = json.loads(TXJ[ck].read_text())['far']['ui_ps'] * 1e-12     # the TX bench's own line UI (word-clock period / 40)
    n = np.concatenate([[0], np.cumsum(np.round(np.diff(tc) / ui0))]); A = np.vstack([n, np.ones_like(n)]).T
    ui, t0 = np.linalg.lstsq(A, tc, rcond=None)[0]
    r0 = tc - (t0 + n * ui)
    # TX open-loop ring wander: smoothed edge-time error over 31 edges (~50 UI) = the slow clock the receiver's CDR tracks;
    # removed by the resampling below (bits taken on the TX's own slow clock), the faster DJ/RJ of the TX stays in.
    kw = 31; rs = np.convolve(np.pad(r0, kw // 2, mode='edge'), np.ones(kw) / kw, mode='valid')
    res = r0 - rs
    tclk = lambda ph: np.interp(ph, n, t0 + n * ui + rs)          # continuous bit index -> time on the TX's slow clock
    nb = int(n[-1]) - 1
    centres = tclk(np.arange(nb) + 0.5)
    bits = (np.interp(centres, t, vv) > 0).astype(int)
    errs = prbs_ok(list(bits))
    inv = False
    if errs > len(bits) / 4:
        bits = 1 - bits; errs = prbs_ok(list(bits)); inv = True
    # period segment: NPER bits ending 2 bits before the last edge, cut at bit centres, uniform in bit index
    _e = [i for i in range(7, len(bits)) if bits[i] != (bits[i - 7] ^ bits[i - 6])]
    k1 = nb - 2 if not _e else min(nb - 2, _e[0] - 8)       # the TX stimulus words end before the run does
    k0 = k1 - NPER
    assert k0 >= 0, 'TX run too short for one clean period'
    assert not [i for i in _e if k0 - 7 <= i < k1], 'TX error inside the period segment'
    tg = tclk(k0 + 0.5 + np.arange(NPER * OS) / OS)
    seg = {leg: np.interp(tg, t, x) for leg, x in (('p', vp), ('n', vn))}
    seam_mV = float(abs((np.interp(centres[k1], t, v)) - np.interp(centres[k0], t, v)) * 1e3)
    fr = np.fft.fftfreq(NPER * OS, d=ui / OS)
    Hc = minphase(chan_mag(fr, cm))
    out = {leg: np.fft.ifft(np.fft.fft(x) * Hc).real for leg, x in seg.items()}
    sbits = bits[k0:k1]
    rec = dict(ck=ck, tx_wave=str(TXW[ck]), tx_vdd=vdd, tx_ui_ps=ui * 1e12, tx_rate_gbps=1e-9 / ui, tx_edge_rms_ps=float(np.std(res)) * 1e12, tx_wander_pkpk_ps=float(np.ptp(rs)) * 1e12,
               tx_edge_pkpk_ps=float(np.ptp(res)) * 1e12, tx_bits_decoded=int(len(bits)), tx_prbs_errors=errs, tx_inverted=inv,
               seg_prbs_errors=prbs_ok(list(sbits) * 2), nb=nb, k0=k0,
               tx_err_idx=[i for i in range(7, len(bits)) if bits[i] != (bits[i - 7] ^ bits[i - 6])][:20],
               seg_err_idx=[i for i in range(7, 2 * NPER) if (list(sbits) * 2)[i] != ((list(sbits) * 2)[i - 7] ^ (list(sbits) * 2)[i - 6])][:20], seam_mV=seam_mV, channel_cm=cm,
               channel_loss_db_1g2=float(-20 * np.log10(chan_mag(np.array([1.2e9]), cm)[0])),
               far_pp_mV=float(np.ptp(seg['p'] - seg['n']) * 1e3),
               rx_in_pp_mV_after_channel=float(np.ptp(out['p'] - out['n']) * 1e3))
    np.savez(H / f'emf_{ck}_{int(cm)}cm.npz', p=2 * out['p'], n=2 * out['n'], inv=inv)
    (H / f'prep_{ck}_{int(cm)}cm.json').write_text(json.dumps(rec, indent=1))
    print(json.dumps(rec, indent=1))
    return rec


def pwl_r(node, vals, ui, os_=OS):
    tt = np.arange(len(vals) + 1) * ui / os_
    vv = np.append(vals, vals[0])
    pts = ' '.join(f'{a:.5e} {b:.5f}' for a, b in zip(tt, vv))
    return f'V{node.upper()} {node} 0 PWL({pts}) r=0'


FE = {'FE_tt': dict(ck='tt', key='tt_2g4', cm=10.0), 'FE_ss350': dict(ck='ss350', key='ss350_2g4', cm=10.0),
      'FE_ctleoff_tt': dict(ck='tt', key='tt_2g4', cm=10.0, neg='ctleoff'),
      'FE_ss350_txtt': dict(ck='ss350', key='ss350_2g4', cm=10.0, emf='tt')}    # RX at ss 3.50 V fed by the tt TX waveform (stage fallback)       # negative control: CTLE IBIAS open
CASES = {'FL_tt': dict(fe='FE_tt', key='tt_2g4'), 'FL_ss350': dict(fe='FE_ss350', key='ss350_2g4'),
         'FL_tt_slrc': dict(fe='FE_tt', key='tt_2g4', samp='rc'),        # published R+C pt_slicer bank instead of behavioural samplers
         'NEG_ctleoff_tt': dict(fe='FE_ctleoff_tt', key='tt_2g4'),        # must fail
         'NEG_swap_tt': dict(fe='FE_tt', key='tt_2g4', neg='swap'),
         'FL_ss350_txtt': dict(fe='FE_ss350_txtt', key='ss350_2g4')}       # SL P/N swapped (= board P/N swap, FE is differential): must fail
NFE = 2.2       # FE run length in EMF periods; steady-state check: [1.2, 2.2) P vs [0.2, 1.2) P


def fe_lines(ck, corner, vdd, p, n, ui, neg=None):
    m = dict(DVDD='vdd', VSS='0', VDD='vdd', TERM_VCM='tvcm', TERM_ENABLE='vdd', VBIAS='hvb', RX_P='rxp', RX_N='rxn', PAD_P='pdp', PAD_N='pdn')
    for b in range(4): m[f'TERM_TRIM{b}'] = 'vdd' if (TCODE[ck] >> b) & 1 else '0'
    cm_ = dict(VDD_WIRE_SW='vdd', VSS='0', IBIAS='ibc', ctle_en='vdd', wire_ctle_bypass='0', RX_P='rxp', RX_N='rxn',
               CTLE_P='inp', CTLE_N='inn', atb_ctle_pbias='cpb', atb_ctle_src='csrc')
    for b in range(3):
        cm_[f'ctle_peak{b}'] = 'vdd' if (CTLE_CODE >> b) & 1 else '0'; cm_[f'lf_zero{b}'] = '0'
    rs = dict(VDD_WIRE_SW='vdd', VSS='0', rxselect_en='0', rxselect_direct='0', RX_P='0', RX_N='0', SL_P='inp', SL_N='inn')
    a, pj = 360e-12, 84e-6
    return [pwl_r('tpi', p, ui), pwl_r('tni', n, ui), 'RTP tpi tp 50', 'RTN tni tn 50', 'CACP tp bp 100n', 'CACN tn bn 100n',
            'RBP bp 0 1G', 'RBN bn 0 1G', pc.subckt('cobp', 'WIRE_RX_P', pc.PLACES['P2'], 0.0),
            pc.subckt('cobn', 'WIRE_RX_N', pc.PLACES['P2'], 0.0), 'XCP pdp bp cobp', 'XCN pdn bn cobn',
            f'VTVCM tvcm 0 {VCM_T}', f'VHVB hvb 0 {VBIAS}', f'.include {PAD.name}',
            C.sims.inst(C.ports(PAD, 'hs_protected_pad'), m, 'XPAD'), 'CHRP rxp 0 20f', 'CHRN rxn 0 20f',
            f'.include {CTLE.name}', C.sims.inst(C.ports(CTLE, 'pt_ctle'), cm_, 'XCTLE'),
            ('RIBC ibc 0 1G' if neg == 'ctleoff' else 'RIBC vdd ibc 260k'), 'CCPB cpb 0 10f', 'CCSR csrc 0 10f',
            f'DWP inp vdd diode_pw2dw area={a:.4g} pj={pj:.4g}', f'DWN inn vdd diode_pw2dw area={a:.4g} pj={pj:.4g}',
            f'.include {RXSEL.name}', C.sims.inst(C.ports(RXSEL, 'pt_rxselect'), rs, 'XRXS'),
            'CSP inp 0 80f', 'CSN inn 0 80f',      # 30 fF SL route + 50 fF sampler-bank input stand-in
            f'.lib {f.ANALOG_PDK}/libs.tech/ngspice/sm141064.ngspice mimcap_{corner}']


CTLE_CODE = 1
REANALYSE = os.environ.get('REANALYSE') == '1'


def run_fe(name):
    """Stage 3a: TX EMF -> channel -> pad -> CTLE -> SL alone, 2.2 EMF periods; saves the last steady period of SL."""
    cfg = FE[name]; ck, key = cfg['ck'], cfg['key']
    base = C.CASES[f'G6_{key}_rp0']
    corner, temp, vdd, vreg = C.CORNERS[base['c']]
    ui = 1 / (base['rate'] * (1 + base['ppm'] * 1e-6))
    work = H / 'runs' / name
    if work.exists() and not REANALYSE: shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)
    emf = np.load(H / f"emf_{cfg.get('emf', ck)}_{int(cfg['cm'])}cm.npz")
    p, n = emf['p'] - np.mean(emf['p']), emf['n'] - np.mean(emf['n'])     # board AC coupling: no DC in the replayed EMF
    if bool(emf['inv']): p, n = n, p
    P = len(p) / OS * ui
    fe = fe_lines(ck, corner, vdd, p, n, ui, cfg.get('neg'))
    for src in (PAD, CTLE, RXSEL): shutil.copy(src, work / src.name)
    hdr = f.sim_header(corner, temp)
    fe_op = [l.split(' PWL')[0] + ' 0' if l.startswith(('VTPI', 'VTNI')) else l for l in fe]
    (work / 'op.cir').write_text('\n'.join(['* fe op', hdr, f'VDD vdd 0 {vdd}', *fe_op, '.option rshunt=1e10',
                                          '.control', 'op', 'set width=2000', 'print all > op.txt', '.endc', '.end', '']))
    if not REANALYSE: f.ngspice(work, 'op.cir', timeout=1800)
    ic = []
    for l in (work / 'op.txt').read_text().splitlines() if (work / 'op.txt').exists() else []:
        q = l.split('=')
        if len(q) == 2 and q[0].strip() and not q[0].strip().startswith(('i(', '@')) and '#' not in q[0] and q[0].strip() not in ('vdd', 'tpi', 'tni', '0'):
            try: ic.append(f'v({q[0].strip()})={float(q[1]):.5f}')
            except ValueError: pass
    T = NFE * P
    (work / 'tb.cir').write_text('\n'.join([f'* {name}', hdr, f'VDD vdd 0 {vdd}', *fe, '.ic ' + ' '.join(ic), '.option rshunt=1e10',
                                          '.options klu', C.sims.OPT_CLOSED, '.save v(pdp) v(pdn) v(rxp) v(rxn) v(inp) v(inn)',
                                          '.control', f'tran 5p {T:.5e} 0 8p uic', 'set wr_singlescale',
                                          'wrdata fe.txt v(pdp) v(pdn) v(rxp) v(rxn) v(inp) v(inn)', '.endc', '.end', '']))
    t0 = time.time()
    log = f.ngspice(work, 'tb.cir', timeout=10 * 3600) if not REANALYSE else (work / 'tb.cir.log').read_text()
    r = dict(case=name, fe=cfg, ui_ps=ui * 1e12, period_ns=P * 1e9, T_ns=T * 1e9, n_ic=len(ic), runtime_s=round(time.time() - t0),
             corner=corner, temp=temp, vdd=vdd, tcode=TCODE[ck], ctle_code=CTLE_CODE, hs_vbias=VBIAS, hs_term_vcm=VCM_T,
             prep=json.loads((H / f"prep_{cfg.get('emf', ck)}_{int(cfg['cm'])}cm.json").read_text()),
             sha256={s.name: f.sha256(s) for s in (PAD, CTLE, RXSEL)})
    try:
        d = np.loadtxt(work / 'fe.txt'); t = d[:, 0]
        g = lambda c, tt: np.interp(tt, t, d[:, c])
        tg2 = 1.2 * P + np.arange(len(p)) * ui / OS; tg1 = tg2 - P
        sl2 = g(5, tg2) - g(6, tg2); sl1 = g(5, tg1) - g(6, tg1)
        pad2 = g(1, tg2) - g(2, tg2); rx2 = g(3, tg2) - g(4, tg2)
        r.update(steady_maxdiff_mV=float(np.max(np.abs(sl2 - sl1)) * 1e3), sl_diff_pp_mV=float(np.ptp(sl2) * 1e3),
                 pad_diff_pp_mV=float(np.ptp(pad2) * 1e3), rx_diff_pp_mV=float(np.ptp(rx2) * 1e3),
                 sl_cm_V=float(np.mean(g(5, tg2) + g(6, tg2)) / 2), rx_cm_V=float(np.mean(g(3, tg2) + g(4, tg2)) / 2),
                 pad_cm_V=float(np.mean(g(1, tg2) + g(2, tg2)) / 2), sl_offset_mV=float(np.mean(sl2) * 1e3))
        # ideal-clock eye on SL over the steady period (known answer for the front end): best phase, decode, PRBS7 relation
        v = sl2.reshape(-1, OS)          # [bit, phase]
        best = None
        for ph in range(OS):
            col = v[:, ph]; bits = list((col > 0).astype(int))
            e = prbs_ok(bits * 2)
            h = float(np.min(np.abs(col))) * 2 * 1e3
            if best is None or (e, -h) < (best[0], -best[1]): best = (e, h, ph)
        okph = [ph for ph in range(OS) if prbs_ok(list((v[:, ph] > 0).astype(int)) * 2) == 0]
        r.update(sl_ideal_errors_best=best[0], sl_eye_h_mVppd_best=best[1], sl_best_phase_ui=best[2] / OS,
                 sl_open_phases_ui=len(okph) / OS)
        np.savez(work.parent / f'sl_{name}.npz', p=g(5, tg2), n=g(6, tg2), ui=ui)
    except Exception as exc:
        r['error'] = repr(exc)[:300]; r['log_tail'] = log[-600:]
    (work / 'result.json').write_text(json.dumps(r, indent=1, default=float))
    print(json.dumps({k: r.get(k) for k in ('case', 'steady_maxdiff_mV', 'pad_diff_pp_mV', 'sl_diff_pp_mV', 'sl_cm_V', 'sl_ideal_errors_best',
                                            'sl_eye_h_mVppd_best', 'sl_open_phases_ui', 'error', 'runtime_s')}, default=float), flush=True)
    return r


def run(name):
    """Stage 3b: steady SL waveform (PWL, repeated) -> WRX-01 v6 loop (cl6) at residual 0 aim, line 2.4 Gb/s +300 ppm."""
    cfg = CASES[name]
    base = dict(C.CASES[f"G7_{cfg['key']}_rp0"])        # votes on at 450 ns on a settled ring (see cl6 G7)
    T = 0.675e-6 + 2050 / base['rate'] + 20e-9          # >= 2000 checked bits after thold + settle
    base.update(T=T, settle=0.65e-6)
    work = H / 'runs' / name
    if work.exists(): shutil.rmtree(work)
    work.mkdir(parents=True)
    (C.H / 'runs' / name).mkdir(parents=True, exist_ok=True)     # cl6.build saves its (unused) edges.npy there
    if cfg.get('samp'):
        C.SAMP = cfg['samp']; C.SLICER = C.P / f"analog/wired_rx/generated/slicer.{cfg['samp']}.spice"
    deck, meta = C.build(name, base)
    ui = meta['ui']
    sl = np.load(H / 'runs' / f"sl_{cfg['fe']}.npz")
    assert abs(float(sl['ui']) - ui) < 1e-18, 'FE run at a different line UI'
    sp_, sn_ = sl['p'], sl['n']
    if cfg.get('neg') == 'swap': sp_, sn_ = sn_, sp_
    np.save(work / 'edges.npy', np.arange(int(T / ui) + 2) * ui)     # phase grid (pk-pk only is meaningful: absolute delay unknown)
    # 16 points per UI in the loop deck (ngspice's repeated PWL lookup cost grows with the point count; SL is band-limited)
    src = [pwl_r('inp', sp_[::OS // 16], ui, 16), pwl_r('inn', sn_[::OS // 16], ui, 16)]
    if C.SAMP != 'beh':
        src.append('VCM vcm 0 0.4')     # slicer threshold pins VTA/VTB P = N (zero offset)
    drop = ('VCM ', 'VIP ', 'VIN ', 'RSP ', 'RSN ', 'CSP ', 'CSN ')
    lines = [l for l in deck.split('\n') if not l.startswith(drop)]
    i = next(j for j, l in enumerate(lines) if l.startswith('.save'))
    lines = lines[:i] + src + lines[i:]
    (work / 'tb.cir').write_text('\n'.join(lines))
    for s_ in (C.RING, C.CDR, C.PTRIM, C.SLICER):
        shutil.copy(s_, work / s_.name)
    t0 = time.time()
    log = f.ngspice(work, 'tb.cir', timeout=10 * 3600)
    try:
        r = C.analyse(name, base, meta, work)
    except Exception as exc:
        r = dict(case=name, error=repr(exc)[:300], log_tail=log[-800:], **{'pass': False})
    r['min_bits'] = 2000
    r['pass'] = bool(r.get('pass')) and r.get('bits_checked', 0) >= 2000
    r.update(fl=cfg, runtime_s=round(time.time() - t0), samplers=C.SAMP,
             fe_result=json.loads((H / 'runs' / cfg['fe'] / 'result.json').read_text()))
    r['sha256'] = {s_.name: f.sha256(s_) for s_ in (C.RING, C.CDR, C.PTRIM) + ((C.SLICER,) if C.SAMP != 'beh' else ())}
    (work / 'result.json').write_text(json.dumps(r, indent=1, default=float))
    print(json.dumps({k: r.get(k) for k in ('case', 'pass', 'bit_errors', 'bits_checked', 'f_prevote_err_ppm', 'f_end_err_ppm',
                                            'sample_phase_pkpk_ui', 'up_activity', 'dn_activity', 'error', 'runtime_s')}, default=float), flush=True)
    return r


if __name__ == '__main__':
    if sys.argv[1] == 'prep':
        prep(sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 10.0)
    elif sys.argv[1] == 'fe':
        for nm in sys.argv[2:]:
            run_fe(nm)
    else:
        for nm in sys.argv[2:]:
            run(nm)
