#!/usr/bin/env python3
"""Placement lint (run.sh, between place and route; host python, seconds):   place_lint.py <run dir>

Fails the run before routing on faults that are visible right after placement (coordinator 2026-11-27, after fpw-5 / fpw-6
were lost to diode placement):
  diode_in_pad      antenna diode overlapping a custom pad-family footprint (pads.json)
  diode_under_grid  antenna diode under grid Metal4 / Metal5 (pt_pdn.lef OBS, its 0.5 um wide-metal halo taken off)
  diode_in_slot     antenna diode under a hook slot (pt_pdn.lef PIN HK*)
  diode_in_reserve  antenna diode in a blocking floorplan reserve (the Metal1-3 DEF blockages); open plan channels are legal
                    (coordinator 2026-11-27: a diode costs channel routing almost nothing)
  grid_touch        place.json grid_touch (VDD / VSS grid metal touching) not empty
  dead_piece_pins   a block VDD / VSS pin on final grid metal joined to no ring (place.json, kl_place final liveness)
  drawn_straps      a common.DRAWN_STRAPS strap not drawn, or its estimated resistance above its r_max (WRX-24 TERM_VCM <= 0.2 ohm);
                    a common.ROUTED_STRAPS strap (v2 PDN-18 / INT-39) with no path or a < 2-cut Via4 landing
  plate_fail        v3 PDN-13 (K2 P0): a supply pin of >= 5 mA (place.json heavy_pins) with neither an EM-clean plate nor a
                    drawn grid strap (b='grid') carrying it: strap width x 20.9 mA/um and every Via4 landing x 5.6 mA/cut
                    >= the pin current (a plate that failed 'no path' without such a strap fails here)
  decap_unhooked    a decap array with < 4 Via3 onto live grid Metal4 for VDD or VSS (kl_place decap hookup)
  decap_abut        two decap cells abutting with different-net rails at the contact (final-LVS gate, rule-3 review)
  decap_cells       a 'decap' master drawn as an empty placeholder instead of a decap_blk array
  fp_overlaps       floorplan.json overlaps not empty
  unplaced          a cell the floorplan could not place that is not in place.json either, or a chip.conn block without a
                    placement (floorplan conn_not_placed), unless the plan file (fp_plan/<chip>_place.json "unused") names it
                    with a reason (v1w-c1: decap_tile_41 went to the packer, found no room and vanished, -33.5 pF)
  rail_diodes       an island rail (RAIL_*) with more than one diode
  macro_supply      place.log lacks 'macro supply OK'
  unconnectable     place.json unconnectable pins (must be 0)
  coverage          nets on the diode list with at least one placed diode, below ANT_COVER_MIN (default 0.95)
Prints one line per check and 'PLACE LINT PASS' / 'PLACE LINT FAIL'; writes place_lint.json; exit 1 on a fail.
Negative control: place_lint.py --selftest <run dir> injects one fault per check into a copy of the data and requires
each to fail."""
import json, os, re, sys, collections

DW, DH = 9.42, 7.8        # pt_antdiode outline (kl_place, INT-42)


def load(run):
    man = json.load(open(f'{run}/place.json'))
    pads = json.load(open(f'{run}/pads.json'))['pads']
    fp = json.load(open(f'{run}/floorplan.json'))
    lef = open(f'{run}/lef/pt_pdn.lef').read()
    log = open(f'{run}/place.log').read() if os.path.exists(f'{run}/place.log') else ''
    obs = collections.defaultdict(list); slots = []
    body = lef[lef.rindex('  OBS'):]; lay = None
    for l in body.splitlines():
        m = re.match(r'\s*LAYER (\S+)', l)
        if m: lay = m[1]; continue
        m = re.match(r'\s*RECT (\S+) (\S+) (\S+) (\S+)', l)
        if m and lay in ('Metal4', 'Metal5'): obs[lay].append(tuple(map(float, m.groups())))
    bars = {pn: [tuple(map(float, r.split())) for r in re.findall(r'RECT (\S+ \S+ \S+ \S+)', b)] for pn, b in re.findall(r'PIN (BAR\d+)(.*?)END \1', lef, re.S)}
    for hn, b in re.findall(r'PIN (HK\d+)(.*?)END \1', lef, re.S):
        for r in re.findall(r'RECT (\S+ \S+ \S+ \S+)', b): slots.append(tuple(map(float, r.split())))
    pf = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fp_plan', f"{man.get('chip', '')}_place.json")
    unused = json.load(open(pf)).get('unused', {}) if os.path.exists(pf) else {}
    return dict(unused=unused, man=man, pads=[tuple(f) for v in pads.values() for f in v['footprint']], reserves=[tuple(r) for n, r in fp.get('reserves', {}).items() if n != 'd2h_strip' and not n.startswith(('chan_', 'corridor', 'pocket'))],
                fp=fp,
                obs=obs, slots=slots, log=log, bars=bars)


def ov(a, b, g=0.0):
    return min(a[2], b[2]) - max(a[0], b[0]) > g and min(a[3], b[3]) - max(a[1], b[1]) > g


def lint(D, cover_min):
    man = D['man']; res = {}
    dio = [d for d in man.get('antenna_diodes', []) if d.get('placed')]
    box = {i: (d['at'][0], d['at'][1], d['at'][0] + d.get('size', (DW, DH))[0], d['at'][1] + d.get('size', (DW, DH))[1]) for i, d in enumerate(dio)}
    def hits(rects, g=0.0):
        return [f"{dio[i]['net']}@{dio[i]['at']}" for i, b in box.items() if any(ov(b, r, g) for r in rects)]
    res['diode_in_pad'] = hits(D['pads'])
    res['diode_under_grid'] = hits(D['obs']['Metal4'] + D['obs']['Metal5'], 0.6)     # the OBS carries a 0.5 um halo
    res['diode_in_slot'] = hits(D['slots'])
    res['diode_in_reserve'] = hits(D['reserves'])
    rc = collections.Counter(d['net'] for d in dio if d['net'].startswith('RAIL_'))
    res['rail_diodes'] = [f'{n} x{c}' for n, c in rc.items() if c > 1]
    res['macro_supply'] = [] if 'macro supply OK' in D['log'] else ['place.log: no "macro supply OK"']
    res['unconnectable'] = [f"{u.get('inst')}.{u.get('pin')} ({u.get('why')})" for u in man.get('unconnectable', [])]
    res['grid_touch'] = [str(t) for t in man.get('grid_touch', [])]
    # island bars (exposed BARk pins of pt_pdn): each must be one connected Metal5 polygon set (fp-wired 2026-11-28: a
    # 0.05 um gap split RAIL_wired_tx's bar from fpw-2 to fpw-11, seen only in LVS by name)
    res['bar_split'] = []
    li_ = man.get('lo_island', {}); ib_ = man.get('island_bars', [])
    for pn, rs in D.get('bars', {}).items():
        k_ = int(pn[3:]) if pn[3:].isdigit() else -1
        if 0 <= k_ < len(ib_) and li_ and ib_[k_]['net'] == li_.get('net'):      # VDD_LO island rows: joined by straps, not one polygon
            if li_.get('rows_unjoined'): res['bar_split'].append(f"{pn} (island {li_['net']}): {len(li_['rows_unjoined'])} row pieces joined to no strap {li_['rows_unjoined'][:3]}")
            continue
        par = list(range(len(rs)))
        def f_(i):
            while par[i] != i: par[i] = par[par[i]]; i = par[i]
            return i
        for i in range(len(rs)):
            for j in range(i + 1, len(rs)):
                a, b = rs[i], rs[j]
                if min(a[2], b[2]) - max(a[0], b[0]) >= 0 and min(a[3], b[3]) - max(a[1], b[1]) >= 0 and (min(a[2], b[2]) - max(a[0], b[0]) > 0 or min(a[3], b[3]) - max(a[1], b[1]) > 0):
                    par[f_(i)] = f_(j)
        groups = collections.Counter(f_(i) for i in range(len(rs)))
        if len(groups) > 1: res['bar_split'].append(f'{pn}: {len(groups)} pieces ({sorted(groups.values(), reverse=True)[:4]} rects)')
    res['dead_piece_pins'] = [str(t) for t in man.get('dead_piece_pins', [])]
    # drawn straps (common.DRAWN_STRAPS): every strap drawn, and its estimated resistance within its limit (r_max, ohm)
    # (v1w-8: the TERM_VCM strap was not drawn, pins not overlapping in y, and the router's minimum-width TERM_VCM measured
    # pad_usb -> usb_gndsw ~66 ohm vs WRX-24's 0.2 ohm)
    res['drawn_straps'] = [f"{s_.get('net')}: {s_['error']}" for s_ in man.get('drawn_straps', []) if s_.get('error')] + \
        [f"{s_['net']}: {s_['r_ohm']} ohm > {s_['r_max']}" for s_ in man.get('drawn_straps', []) if s_.get('r_max') is not None and s_.get('r_ohm', 0) > s_['r_max']] + \
        [f"routed {s_['net']} {s_['a']}: {s_['error']}" for s_ in man.get('routed_straps', []) if s_.get('error')]
    _gs = {tuple(x['a']): x for x in man.get('routed_straps', []) if x.get('b') == 'grid'}
    res['plate_fail'] = []
    for k_, hp_ in sorted(man.get('heavy_pins', {}).items()):
        if hp_['plate_ok']: continue
        x_ = _gs.get(tuple(k_.split('.', 1)))
        nmc_ = sum(1 for h_ in man.get('hooks', []) if h_.get('mc') and f"{h_['inst']}.{h_['pin']}" == k_)
        if (x_ is None or 'skipped' in x_ or 'error' in x_) and nmc_ and hp_['mA'] <= nmc_*min(4*5.6, 1.2*20.9): continue      # HOOKMC hooks (1.2 um, 2 x 2 cuts) carry it; checked routed by hook_em / k2_hookir
        if x_ is None or 'skipped' in x_ or 'error' in x_: res['plate_fail'].append(f"{k_} {hp_['mA']} mA: plate failed, grid strap {'missing' if x_ is None else x_.get('skipped') or x_.get('error')}"); continue
        cap_ = min([x_['w_min']*20.9] + [5.6*c_ for c_ in x_.get('land_cuts', [])]) + nmc_*min(4*5.6, 1.2*20.9)      # + its HOOKMC hooks in parallel
        if cap_ < hp_['mA']: res['plate_fail'].append(f"{k_} {hp_['mA']} mA > grid strap capacity {cap_:.1f} mA (w {x_['w_min']} um, cuts {x_.get('land_cuts')})")
    res['decap_unhooked'] = [str(t) for t in man.get('decap_unhooked', [])]
    res['decap_abut'] = [str(t) for t in man.get('decap_abut_bad', [])]
    res['decap_cells'] = [] if not any(b.get('master') == 'decap' for b in man.get('blocks', {}).values()) or all(b.get('kind') == 'decap_array' for b in man['blocks'].values() if b.get('master') == 'decap') else ['decap master drawn as an empty placeholder']
    res['fp_overlaps'] = [str(t) for t in D['fp'].get('overlaps', [])]
    res['unplaced'] = sorted({str(u[0]) for u in D['fp'].get('unplaced', []) if u[0] not in man['blocks'] and u[0] not in D.get('unused', {})}
                             | {str(u if isinstance(u, str) else u[0]) for u in D['fp'].get('conn_not_placed', [])})
    nets = collections.defaultdict(bool)
    for d in man.get('antenna_diodes', []): nets[d['net']] |= bool(d.get('placed'))
    need = len(nets); got = sum(nets.values()); cov = got / need if need else 1.0
    res['coverage'] = [] if cov >= cover_min else [f'{got} / {need} nets = {cov:.2f} < {cover_min:.2f}'] + [n for n, v in nets.items() if not v][:10]
    return res, cov, got, need


def main(run):
    cover_min = float(os.environ.get('ANT_COVER_MIN', '0.95'))
    res, cov, n, need = lint(load(run), cover_min)
    for k, v in res.items():
        print(f"{k:<18} {'ok' if not v else 'FAIL ' + str(len(v))} {'; '.join(v[:5])}")
    print(f'diode coverage {n} / {need} nets = {cov:.3f} (min {cover_min})')
    ok = not any(res.values())
    json.dump(dict(checks={k: v for k, v in res.items()}, coverage=round(cov, 4), placed=n, needed=need, cover_min=cover_min, pass_=ok),
              open(f'{run}/place_lint.json', 'w'), indent=1)
    print('PLACE LINT', 'PASS' if ok else 'FAIL'); return 0 if ok else 1


def selftest(run):
    import copy
    D0 = load(run); good = True
    pad = D0['pads'][0]; strap = (D0['obs']['Metal4'] or D0['obs']['Metal5'])[0]; slot = D0['slots'][0]
    res_ = D0['reserves'][0] if D0['reserves'] else None
    def put(D, at, net='X_TEST'):
        D['man'].setdefault('antenna_diodes', []).append(dict(net=net, pin='t.A', placed=True, at=list(at)))
    cases = {
        'diode_in_pad': lambda D: put(D, (pad[0] + 1, pad[1] + 1)),
        'diode_under_grid': lambda D: put(D, ((strap[0] + strap[2]) / 2 - 1, (strap[1] + strap[3]) / 2 - 1)),
        'diode_in_slot': lambda D: put(D, ((slot[0] + slot[2]) / 2 - 1, (slot[1] + slot[3]) / 2 - 1)),
        'rail_diodes': lambda D: (put(D, (1, 1), 'RAIL_TEST'), put(D, (1, 1), 'RAIL_TEST')),
        'macro_supply': lambda D: D.update(log=D['log'].replace('macro supply OK', 'macro supply VDD OPEN')),
        'unconnectable': lambda D: D['man'].setdefault('unconnectable', []).append(dict(inst='t', pin='p', why='test')),
        'coverage': lambda D: D['man']['antenna_diodes'].extend(dict(net=f'X{i}', pin='t.A', placed=False) for i in range(len(D['man']['antenna_diodes']) + 10)),
        'grid_touch': lambda D: D['man'].setdefault('grid_touch', []).append(['Metal5', 'VDD', 'VSS', 0, 0, 1, 1]),
        'dead_piece_pins': lambda D: D['man'].setdefault('dead_piece_pins', []).append(['blk', 'VSS', 'VSS', 'Metal5', 0, 0]),
        'decap_unhooked': lambda D: D['man'].setdefault('decap_unhooked', []).append(['decap_t', {'VDD': 0, 'VSS': 12}]),
        'decap_abut': lambda D: D['man'].setdefault('decap_abut_bad', []).append(['decap_a', 'decap_b', 'stack']),
        'decap_cells': lambda D: D['man']['blocks'].update(decap_neg=dict(master='decap', kind='placeholder')),
        'fp_overlaps': lambda D: D['fp'].setdefault('overlaps', []).append(['a', 'b']),
        'unplaced': lambda D: D['fp'].setdefault('unplaced', []).append(['decap_neg_unplaced', 'test', 0]),
        'drawn_straps': lambda D: D['man'].setdefault('drawn_straps', []).append(dict(net='TERM_VCM', error='pins do not overlap in y')),
        'plate_fail': lambda D: D['man'].setdefault('heavy_pins', {}).update({'neg_blk.VSS': dict(net='VSS', mA=60.0, plate_ok=False)}),
        'bar_split': lambda D: D.setdefault('bars', {}).setdefault('BAR_TEST', []).extend([(0, 0, 10, 10), (10.05, 0, 20, 10)]),
    }
    if res_: cases['diode_in_reserve'] = lambda D: put(D, (res_[0] + 0.5, res_[1] + 0.5))
    for k, f in cases.items():
        D = copy.deepcopy(D0); f(D); r, *_ = lint(D, 0.95)
        hit = bool(r[k]); good &= hit; print(f"{'PASS' if hit else 'FAIL'} negative {k}")
    print('PLACE LINT SELFTEST', 'PASS' if good else 'FAIL'); return 0 if good else 1


if __name__ == '__main__':
    if sys.argv[1] == '--selftest': sys.exit(selftest(sys.argv[2]))
    sys.exit(main(sys.argv[1]))
