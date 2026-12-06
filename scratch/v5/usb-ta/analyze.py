#!/usr/bin/env python3
"""DIG-03 / v5 Item 7b: reduce the turnaround bench logs to result.json (verdicts parsed from the sim output text).

Digital part = measured (tb_usb_ta.sv on the RTL and on the v4 shipped post-route netlist): host EOP at the pad
(line goes idle) -> c_usb_hs_drv port rise, including the det_clk sampling, the pt_usb EOP logic, the wrx->wtx sync,
ta_delay, the pt_core gate and the output stage. Analog / board adders per corner are listed in ADDERS with their
source; the total is compared with USB 2.0 HS 7.1.18.2: response SOP within 192 bit times (400 ns) of the end of
EOP at the device connector.
"""
import glob, json, os, re, statistics, sys

H = os.path.dirname(os.path.abspath(__file__))
LIMIT_NS = 192 / 0.48            # 400.0 ns
MIN_GAP_NS = 8 / 0.48            # 16.7 ns inter-packet minimum
T_WTX = 1000 / 48.0              # WORD_CLK40 at 1.92 Gb/s line = 48 MHz

# Corner adders (ns). 'src' says where each number comes from.
ADDERS = {
    'board_in': {'tt': 0.5, 'ss': 0.6, 'src': 'ASSUMPTION: test-board USB connector -> OVP switch (B46 class, ~0.25 ns tpd) -> <= 40 mm FR4 (~0.25 ns) -> COB bond; board-dependent'},
    'line_to_squelch': {'tt': 0.3, 'ss': 0.3, 'src': 'ASSUMPTION: host EOP->idle edge (<= 0.8 ns 10-90 %) crossing below the squelch threshold (145 mV of 400 mV)'},
    'cmp_latch_extra': {'tt': 0.0, 'ss': 0.7, 'src': 'ASSUMPTION: pt_detect clocked comparator; 0.8 ns latch delay is in the bench, +0.7 ns at ss (no extracted latch delay published)'},
    'macro_clock_and_port': {'tt': 2.0, 'ss': 4.0, 'src': 'BOUND: GL is zero-delay (no SDF stored for the v4 macro); wire_tx_clk root clamp alone was 2.4 ns at ss_032C_3v15 post-CTS (pt_boundary.sv comment), + clk->q and output buffer'},
    'tx_sop': {'tt': max(2.14, 0.25 * T_WTX + 17 * 1000 / 1920 + 1.50),
               'ss': max(2.46, 0.25 * T_WTX + 17 * 1000 / 1920 + 1.56),
               'ss_pess': max(3.09, 0.25 * T_WTX + 17 * 1000 / 1920 + 1.92),
               'src': 'max(HS_DRV->line: EXTRACTED usbdrv-evidence.json hs_ext_tt 2.14 / hs_ext_ss 2.46 / ss_pess 3.09 ns; '
                      'data: WORD_CLK40 rise -> D0..D39 load 0.25 T (wired_tx README, D0..D39 row) + serializer 17 line bits '
                      '(EXTRACTED wiredtx-realring.json latency_bits 15-17, legacy pt_wiredtx core; no number for pt_wiredtx8) '
                      '+ CMD->line EXTRACTED data_delay_ns 1.50 / 1.56 / 1.92). The data path dominates; it is pessimistic if '
                      'latency_bits already counts from the load.'},
    'board_out': {'tt': 0.5, 'ss': 0.6, 'src': 'ASSUMPTION: as board_in'},
}


def adders(corner):
    tot = 0.0
    for k, v in ADDERS.items():
        tot += v.get(corner, v.get('ss') if corner == 'ss_pess' else v['tt'])
    return tot


def parse_lat(path):
    txt = open(path).read()
    tr = []
    for m in re.finditer(r'^T (\d+) eop=(\d+) hsdrv=(\d+) data=(\d+) pre=(\d)', txt, re.M):
        k, eop, hs, _, pre = (int(x) for x in m.groups())
        tr.append({'k': k, 'eop_ps': eop, 'hsdrv_ps': hs, 'pre': pre})
    cfg = dict(re.findall(r'(\w+)=([\d.]+)', ' '.join(l for l in txt.splitlines() if l.startswith('CFG'))))
    setup = re.search(r'SETUP hs_en=(\S) ser_en=(\S) det_clk_period_ns=([\d.]+)', txt)
    done = re.search(r'DONE errs=(\d+)', txt)
    ok_resp = [t for t in tr if t['pre'] == 0 and t['hsdrv_ps'] > 0]
    lat = [(t['hsdrv_ps'] - t['eop_ps']) / 1000.0 for t in ok_resp]
    return {
        'file': os.path.relpath(path, H), 'cfg': cfg,
        'setup_ok': bool(setup and setup.group(1) == '1' and setup.group(2) == '1'),
        'det_clk_period_ns': float(setup.group(3)) if setup else None,
        'sim_errs': int(done.group(1)) if done else None,
        'trials': len(tr), 'pre_eop_responses': sum(t['pre'] for t in tr),
        'no_response': sum(1 for t in tr if t['pre'] == 0 and t['hsdrv_ps'] == 0),
        'lat_min_ns': min(lat) if lat else None, 'lat_max_ns': max(lat) if lat else None,
        'lat_mean_ns': statistics.mean(lat) if lat else None, 'lat_ns': [round(x, 3) for x in lat],
        'per_trial_ns': {t['k']: round((t['hsdrv_ps'] - t['eop_ps']) / 1000.0, 3) for t in tr},
    }


def parse_storm(path):
    txt = open(path).read()
    m = re.search(r'STORM us=([\d.]+) false_eop=(\d+) hsdrv_rise=(\d)', txt)
    mi = re.search(r'MISS (\d+) of (\d+)', txt)
    return None if not m else {'us': float(m.group(1)), 'false_eop': int(m.group(2)),
                                'det_miss_frac': int(mi.group(1)) / max(1, int(mi.group(2)))}


def main():
    res = {'limit_ns': LIMIT_NS, 'min_gap_ns': MIN_GAP_NS, 'adders': ADDERS,
           'adder_totals_ns': {c: round(adders(c), 2) for c in ('tt', 'ss', 'ss_pess')}}
    lat = {}
    for f in sorted(glob.glob(os.path.join(H, 'logs/lat/*.log'))):
        lat[os.path.basename(f)[:-4]] = parse_lat(f)
    storm = {}
    for f in sorted(glob.glob(os.path.join(H, 'logs/storm/*.log'))):
        s = parse_storm(f)
        if s:
            storm[os.path.basename(f)[:-4]] = s
    rows = []
    for name, r in lat.items():
        m = re.match(r'(R\d+[CI])_deb(\d+)_tad(\d+)$', name)
        if not m or r['lat_max_ns'] is None:
            continue
        cfgn, deb, tad = m.group(1), int(m.group(2)), int(m.group(3))
        fe = {p: storm.get(f'{cfgn}_ppm{p}_deb{deb}', {}).get('false_eop') for p in (20, 200)}
        row = {'config': cfgn, 'debounce_diff': deb, 'ta_delay': tad, 'digital_max_ns': r['lat_max_ns'],
               'digital_min_ns': r['lat_min_ns'], 'det_clk_ns': r['det_clk_period_ns'],
               'pre_eop_responses': r['pre_eop_responses'], 'no_response': r['no_response'],
               'false_eop_per_ms_ppm20': None if fe[20] is None else fe[20] * 2,
               'false_eop_per_ms_ppm200': None if fe[200] is None else fe[200] * 2}
        for c in ('tt', 'ss', 'ss_pess'):
            row[f'total_max_{c}_ns'] = round(r['lat_max_ns'] + adders(c), 1)
            row[f'margin_{c}_ns'] = round(LIMIT_NS - row[f'total_max_{c}_ns'], 1)
        row['min_gap_ok'] = r['lat_min_ns'] > MIN_GAP_NS
        row['latency_pass'] = row['margin_ss_pess_ns'] > 0 and row['min_gap_ok'] and r['pre_eop_responses'] == 0 and r['no_response'] == 0
        row['robust_pass'] = row['latency_pass'] and fe[20] == 0 and fe[200] == 0
        rows.append(row)
    res['matrix'] = rows
    # extra runs: token-length packets, worst-signal storms, known answer, negative controls
    extra = {}
    for f in sorted(glob.glob(os.path.join(H, 'logs/extra/*.log'))):
        n = os.path.basename(f)[:-4]
        extra[n] = parse_storm(f) if n.startswith('storm') else parse_lat(f)
    res['extra'] = extra
    a = extra.get('ka_R48I_deb1_tad0_fixed', {}).get('per_trial_ns', {})
    b = extra.get('ka_R48I_deb1_tad7_fixed', {}).get('per_trial_ns', {})
    d = [round(b[k] - a[k], 3) for k in a if k in b]
    res['known_answer_ta_delay'] = {'expected_ns': round(7 * 2 * 10.41667, 3), 'deltas_ns': d,
        'pass': bool(d) and all(abs(x - 7 * 2 * 10.41667) < 0.01 for x in d)}
    ng = extra.get('neg_gateoff_R48I_deb1_tad0', {})
    res['negative_gate_off'] = {'trials': ng.get('trials'), 'pre_eop_responses': ng.get('pre_eop_responses'),
        'detected': bool(ng) and ng.get('pre_eop_responses') == ng.get('trials') and ng.get('trials', 0) > 0}
    # GL vs RTL lockstep (same plusargs, fixed schedule)
    gl = {}
    for f in sorted(glob.glob(os.path.join(H, 'logs/gl/*.gl.log'))):
        n = os.path.basename(f)[:-7]
        g, r = parse_lat(f), parse_lat(f.replace('.gl.log', '.rtl.log'))
        eq = g['per_trial_ns'] == r['per_trial_ns'] and g['trials'] > 0
        gl[n] = {'gl': g, 'rtl_trials_equal': eq}
        for c in ('tt', 'ss', 'ss_pess'):
            if g['lat_max_ns'] is not None:
                gl[n][f'total_max_{c}_ns'] = round(g['lat_max_ns'] + adders(c), 1)
                gl[n][f'margin_{c}_ns'] = round(LIMIT_NS - gl[n][f'total_max_{c}_ns'], 1)
    res['gl'] = gl
    # FPGA-side one-way link latencies (tb_fpga_lat.sv, RTL)
    fl = {}
    for f in sorted(glob.glob(os.path.join(H, 'logs/fpga/*.log'))):
        t = open(f).read()
        h = [float(x) for x in re.findall(r'^H ([\d.]+)', t, re.M)]
        dd = [float(x) for x in re.findall(r'^D ([\d.]+)', t, re.M)]
        fl[os.path.basename(f)[:-4]] = {'h2d_stage_min_ns': min(h) if h else None, 'h2d_stage_max_ns': max(h) if h else None,
            'd2h_min_ns': min(dd) if dd else None, 'd2h_max_ns': max(dd) if dd else None, 'n_h': len(h), 'n_d': len(dd),
            'locked': 'fpga_locked=1' in t and 'fault=0' in t}
    res['fpga_link'] = fl
    res['lat_runs'] = lat
    res['storm_runs'] = storm
    # summary: recommended setting R48I, debounce_diff 2, ta_delay 0 (worst over the matrix, token and GL runs)
    def worst(keys):
        v = [x for x in keys if x is not None]
        return max(v) if v else None
    rec = worst([lat.get('R48I_deb2_tad0', {}).get('lat_max_ns'), extra.get('tok_R48I_deb2_tad0', {}).get('lat_max_ns')])
    asis = worst([lat.get('R12C_deb1_tad2', {}).get('lat_max_ns'), gl.get('R12C_deb1_tad2_resetdefaults', {}).get('gl', {}).get('lat_max_ns')])
    fe_rec = sum(v['false_eop'] for k, v in storm.items() if k.startswith('R48I') and k.endswith(('deb2', 'deb1')))
    fe_rec += sum(v['false_eop'] for k, v in extra.items() if k.startswith('storm_R48I'))
    us_rec = sum(v['us'] for k, v in storm.items() if k.startswith('R48I') and k.endswith(('deb2', 'deb1')))
    us_rec += sum(v['us'] for k, v in extra.items() if k.startswith('storm_R48I'))
    res['summary'] = {
        'recommended': 'R48I: slicer.capture.rate_mode quarter + CDR at 1.92 Gb/s (wire_rx_clk 48 MHz), det_clk from board AUX 312.5 MHz '
                       '(debug.clk_select.wire_line=3 aux_clk, clockmux.config.host_prescale=1 (div2), det N=4 -> 39.06 MHz), usb.config.debounce_diff 2, ta_delay 0',
        'recommended_digital_max_ns': rec,
        'recommended_total_max_ns': {c: round(rec + adders(c), 1) for c in ('tt', 'ss', 'ss_pess')} if rec else None,
        'recommended_margin_ns': {c: round(LIMIT_NS - rec - adders(c), 1) for c in ('tt', 'ss', 'ss_pess')} if rec else None,
        'recommended_false_eop': {'count': fe_rec, 'host_signalling_us': us_rec, 'debounce': '1 and 2'},
        'as_documented_digital_max_ns': asis,
        'as_documented_total_max_ns': {c: round(asis + adders(c), 1) for c in ('tt', 'ss', 'ss_pess')} if asis else None,
        'fpga_full_rate_d2h_plus_h2d_min_ns': (fl.get('full', {}).get('d2h_min_ns') or 0) + (fl.get('full', {}).get('h2d_stage_min_ns') or 0),
    }
    print('SUMMARY', json.dumps(res['summary'], indent=1))
    json.dump(res, open(os.path.join(H, 'result.json'), 'w'), indent=1, sort_keys=True)
    print('KA', res['known_answer_ta_delay']['pass'], 'NEG', res['negative_gate_off'])
    for n, g in gl.items():
        print('GL', n, 'eq_rtl', g['rtl_trials_equal'], 'max', g['gl']['lat_max_ns'], 'pre', g['gl']['pre_eop_responses'], 'nores', g['gl']['no_response'], 'marg_ss_pess', g.get('margin_ss_pess_ns'))
    for n, e in extra.items():
        if e and 'false_eop' in e: print('XS', n, e['false_eop'])
        elif e: print('XL', n, e['lat_min_ns'], e['lat_max_ns'], 'pre', e['pre_eop_responses'], 'nores', e['no_response'])
    print('FPGA', fl)
    for r in sorted(rows, key=lambda x: (x['config'], x['debounce_diff'], x['ta_delay'])):
        print('%-5s deb=%d tad=%d dig=%6.1f..%6.1f tt=%6.1f ss=%6.1f marg_ss_pess=%6.1f pre=%d nores=%d fe20=%s fe200=%s %s' % (
            r['config'], r['debounce_diff'], r['ta_delay'], r['digital_min_ns'], r['digital_max_ns'], r['total_max_tt_ns'],
            r['total_max_ss_ns'], r['margin_ss_pess_ns'], r['pre_eop_responses'], r['no_response'],
            r['false_eop_per_ms_ppm20'], r['false_eop_per_ms_ppm200'], 'ROBUST' if r['robust_pass'] else ('LAT-OK' if r['latency_pass'] else 'FAIL')))


if __name__ == '__main__':
    main()
