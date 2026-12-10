#!/usr/bin/env python3
"""Analyse the part-B boot-path decks (gen.py / run_deck.sh output).   analyze.py <decks_dir> [--partial]

spi_<c>[_aggr].txt: per input pad (SCLK, CS_N, MOSI): delay package pin -> macro pin and -> first macro receiver output
(VDD/2 crossings), 10-90 % slew at the macro pin, settled levels, and the edge count at the receiver output against the
board edge count (an extra edge = a glitch that a flop could see). RESET_N held high: minimum at the macro pin and receiver.
MISO: delay macro driver input -> pad -> board (10 pF), slew at the board.
powerup_<c>.txt: POR at the macro pin: low while VDD >= 1 V before release, exactly one release, release time after
VDD reaches 90 %, no re-assertion; RESET_N follows the board; POR_BYPASS (floating strap) stays low at the macro.
The default run requires all nine cases. Use --partial to diagnose selected waveforms.
Criteria are printed with each result; exit 1 on any FAIL.
"""
import sys, os, json, glob

D = sys.argv[1]
VDD = {'ss': 3.15, 'tt': 3.30, 'ff': 3.45}


def load(p):
    with open(p) as f:
        h = f.readline().split(); cols = {k: [] for k in h}
        for l in f:
            t = l.split()
            if len(t) == len(h):
                for k, x in zip(h, t): cols[k].append(float(x))
    return cols


def crossings(t, v, th, hyst):
    """edges with hysteresis: list of (time, 'r'|'f') at the th crossing, state change needs th +- hyst"""
    out = []; st = None
    for i in range(len(t)):
        if st != 1 and v[i] > th + hyst:
            if st == 0: out.append((interp(t, v, i, th), 'r'))
            st = 1
        elif st != 0 and v[i] < th - hyst:
            if st == 1: out.append((interp(t, v, i, th), 'f'))
            st = 0
    return out


def interp(t, v, i, th):
    j = i
    while j > 0 and (v[j - 1] - th) * (v[i] - th) > 0: j -= 1
    if j == 0: return t[i]
    a, b = v[j - 1], v[j]
    return t[j - 1] + (th - a) / (b - a) * (t[j] - t[j - 1]) if b != a else t[j]


def slew(t, v, e, vdd):
    lo, hi = 0.1 * vdd, 0.9 * vdd
    i = min(range(len(t)), key=lambda k: abs(t[k] - e[0]))
    a = b = i
    if e[1] == 'r':
        while a > 0 and v[a] > lo: a -= 1
        while b < len(t) - 1 and v[b] < hi: b += 1
    else:
        while a > 0 and v[a] < hi: a -= 1
        while b < len(t) - 1 and v[b] > lo: b += 1
    return t[b] - t[a]


fails = []
res = {}


def chk(name, ok, text):
    print(f'  {"PASS" if ok else "FAIL"} {name}: {text}')
    if not ok: fails.append(name)


for p in sorted(glob.glob(f'{D}/spi_*.txt')):
    case = os.path.basename(p)[:-4]; cn = case.split('_')[1]; vdd = VDD[cn]; c = load(p); t = c['time']
    print(f'== {case}  (VDD {vdd} V)'); r = res.setdefault(case, {})
    for pad, mp, ro in (('spi_sclk', 'digital_spi_sclk', 'i_spi_sclk_0'), ('spi_cs_n', 'digital_spi_cs_n', 'i_spi_cs_n_0'),
                        ('spi_mosi', 'digital_spi_mosi', 'i_spi_mosi_0')):
        th = vdd / 2; hy = 0.1 * vdd
        ep, em, er = (crossings(t, c[f'v({x})'], th, hy) for x in (pad, mp, ro))
        dl = [b[0] - a[0] for a, b in zip(ep, em)]; dr = [b[0] - a[0] for a, b in zip(ep, er)]
        sl = [slew(t, c[f'v({mp})'], e, vdd) for e in em]
        vm = c[f'v({mp})']
        hi = min(x for x, tt in zip(vm, t) if any(abs(tt - e[0]) > 20e-9 for e in em) and x > th) if em else None
        r[pad] = dict(board_edges=len(ep), macro_pin_edges=len(em), receiver_edges=len(er),
                      delay_pin_ns=[round(min(dl) * 1e9, 2), round(max(dl) * 1e9, 2)] if dl else None,
                      delay_receiver_ns=[round(min(dr) * 1e9, 2), round(max(dr) * 1e9, 2)] if dr else None,
                      slew_pin_ns=round(max(sl) * 1e9, 2) if sl else None,
                      min_v_pin=round(min(vm), 3), max_v_pin=round(max(vm), 3))
        chk(f'{case} {pad} edges', len(ep) == len(em) == len(er) and len(ep) > 0,
            f'board {len(ep)}, macro pin {len(em)}, receiver {len(er)} (must be equal: no lost or extra edge)')
        chk(f'{case} {pad} delay', bool(dl) and max(dr) < 20e-9,
            f'pin {r[pad]["delay_pin_ns"]} ns, receiver {r[pad]["delay_receiver_ns"]} ns (< 20 ns = 10 % of the 200 ns SCLK period)')
        chk(f'{case} {pad} slew', bool(sl) and max(sl) < 10e-9, f'10-90 % at the macro pin {r[pad]["slew_pin_ns"]} ns (< 10 ns)')
        chk(f'{case} {pad} levels', min(vm) > -0.3 and max(vm) < vdd + 0.3,
            f'macro pin {r[pad]["min_v_pin"]} .. {r[pad]["max_v_pin"]} V (within -0.3 .. VDD + 0.3)')
    vr = c['v(digital_reset_n_pad)']; vri = c['v(i_reset_n_pad_0)']; k0 = next(i for i, x in enumerate(t) if x > 50e-9)
    r['reset_n_pad'] = dict(min_v_pin=round(min(vr[k0:]), 3), min_v_receiver=round(min(vri[k0:]), 3))
    chk(f'{case} RESET_N held high', min(vri[k0:]) > 0.7 * vdd and min(vr[k0:]) > 0.6 * vdd,
        f'min at macro pin {r["reset_n_pad"]["min_v_pin"]} V (> 0.6 VDD), receiver output {r["reset_n_pad"]["min_v_receiver"]} V (> 0.7 VDD): no reset glitch')
    ed, ep, eb = (crossings(t, c[f'v({x})'], vdd / 2, 0.1 * vdd) for x in ('d_spi_miso', 'spi_miso', 'miso_b'))
    ed = [e for e in ed if e[0] > 125e-9]; ep = [e for e in ep if e[0] > 125e-9]; eb = [e for e in eb if e[0] > 125e-9]   # after OE on (120 ns): the enable itself drives the board once
    dpad = [b[0] - a[0] for a, b in zip(ed, ep[-len(ed):])] if ep else []
    dbrd = [b[0] - a[0] for a, b in zip(ed, eb[-len(ed):])] if eb else []
    sb = [slew(t, c['v(miso_b)'], e, vdd) for e in eb[-len(ed):]] if eb else []
    r['spi_miso'] = dict(driver_edges=len(ed), pad_edges=len(ep), board_edges=len(eb),
                         delay_pad_ns=[round(min(dpad) * 1e9, 2), round(max(dpad) * 1e9, 2)] if dpad else None,
                         delay_board_ns=[round(min(dbrd) * 1e9, 2), round(max(dbrd) * 1e9, 2)] if dbrd else None,
                         slew_board_ns=round(max(sb) * 1e9, 2) if sb else None)
    chk(f'{case} MISO out', bool(dbrd) and len(eb) == len(ed) and max(dbrd) < 50e-9 and max(sb) < 20e-9,
        f'driver {len(ed)} edges, board {len(eb)}; delay to the board {r["spi_miso"]["delay_board_ns"]} ns (< 50 ns: data is sampled '
        f'one half SCLK period = 100 ns after launch), board slew {r["spi_miso"]["slew_board_ns"]} ns (< 20 ns)')

for p in sorted(glob.glob(f'{D}/powerup_*.txt')):
    case = os.path.basename(p)[:-4]; cn = case.split('_')[1]; vdd = VDD[cn]; c = load(p); t = c['time']
    print(f'== {case}  (VDD {vdd} V, ramp 100 us)'); r = res.setdefault(case, {})
    v = c['v(vdd)']; t90 = next(tt for tt, x in zip(t, v) if x >= 0.9 * vdd)
    for nm, node in (('por_n macro pin', 'digital_por_n'), ('por_n receiver', 'i_por_n_0')):
        pn = c[f'v({node})']
        valid = [i for i in range(len(t)) if v[i] >= 1.0]
        st = None; rel = []; asr = []
        for i in valid:
            hi = pn[i] > 0.5 * v[i]
            if st is not None and hi != st: (rel if hi else asr).append(t[i])
            st = hi
        first = pn[valid[0]] > 0.5 * v[valid[0]]
        r[node] = dict(asserted_at_1v=not first, releases=[round(x * 1e3, 3) for x in rel],
                       reasserts=[round(x * 1e3, 3) for x in asr],
                       release_after_vdd90_ms=round((rel[0] - t90) * 1e3, 2) if rel else None)
        chk(f'{case} {nm}', (not first) and len(rel) == 1 and not asr and rel and 5e-3 <= rel[0] - t90 <= 60e-3,
            f'low at VDD = 1 V: {not first}; releases at {r[node]["releases"]} ms, re-assertions {r[node]["reasserts"]}; '
            f'{r[node]["release_after_vdd90_ms"]} ms after VDD 90 % (block evidence 32.8-48.6 ms; criterion one clean release, 5-60 ms)')
    rn = c['v(i_reset_n_pad_0)']; rp = c['v(reset_n)']
    k60 = next(i for i, x in enumerate(t) if x > 60e-3)
    vk = [i for i in range(k60) if v[i] >= 1.0]
    hi_before = max(rn[i] for i in vk); after = min(rn[i] for i in range(len(t)) if t[i] > 61e-3)
    r['reset_n'] = dict(max_receiver_before_release_v=round(hi_before, 3), min_receiver_after_release_v=round(after, 3))
    chk(f'{case} RESET_N', hi_before < 0.3 * vdd and after > 0.7 * vdd,
        f'receiver output <= {hi_before:.3f} V while the board holds RESET_N low (< 0.3 VDD), >= {after:.3f} V after release (> 0.7 VDD)')
    pb = c['v(i_por_bypass_0)']; mx = max(pb[i] for i in range(len(t)) if v[i] >= 1.0)
    r['por_bypass'] = dict(max_receiver_v=round(mx, 4))
    chk(f'{case} POR_BYPASS strap', mx < 0.3 * vdd, f'receiver output max {mx:.4f} V with the pin floating (< 0.3 VDD: bypass never seen)')

expected = {case for corner in VDD for case in
            (f'powerup_{corner}', f'spi_{corner}', f'spi_{corner}_aggr')}
if '--partial' in sys.argv[2:]:
    if not res:
        fails.append('no waveforms found')
else:
    for name in sorted(expected - res.keys()):
        fails.append(f'missing waveform {name}')
    for name in sorted(res.keys() - expected):
        fails.append(f'unexpected waveform {name}')

json.dump(res, open(f'{D}/results.json', 'w'), indent=1)
print('FAILS:', fails if fails else 'none'); sys.exit(1 if fails else 0)
