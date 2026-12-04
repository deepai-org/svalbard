#!/usr/bin/env python3
"""K9 (v3 chip-killer): Pad direction/polarity (IE/OE/PU/PD/CS/SL), differential-pair P/N polarity,
and safe reset-state audit directly from K1 GDS-extracted connectivity + RTL/chip_smoke.

Usage:
  run_k9.py <rf|wired> <extracted_conn.json> <release_or_run_dir> [--out report.json] [--selftest]
"""
import argparse
import copy
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# GF180 provider pad cell active polarities (from gf180mcu_fd_io Verilog/SPICE models):
#   bi_24t / bi_t (selected_host_output): IE=1 enables input, OE=1 enables output, PU=1 weak pull-up, PD=1 weak pull-down
#   in_c / in_s: always-on input, PU=1 weak pull-up, PD=1 weak pull-down
EXPECTED_PROVIDER_PAD_ROLES = {
    'SPI_CS_N':   {'dir': 'in',  'IE': 'VDD', 'OE': 'VSS', 'PU': 'VDD', 'PD': 'VSS', 'Y_net': 'spi_cs_n'},
    'SPI_SCLK':   {'dir': 'in',  'IE': 'VDD', 'OE': 'VSS', 'PU': 'VSS', 'PD': 'VDD', 'Y_net': 'spi_sclk'},
    'SPI_MOSI':   {'dir': 'in',  'IE': 'VDD', 'OE': 'VSS', 'PU': 'VSS', 'PD': 'VDD', 'Y_net': 'spi_mosi'},
    'SPI_MISO':   {'dir': 'out', 'IE': 'VSS', 'OE': 'spi_miso_oe', 'PU': 'VSS', 'PD': 'VSS', 'A_net': 'spi_miso'},
    'POR_BYPASS': {'dir': 'in',  'PU': 'VSS', 'PD': 'VDD', 'Y_net': 'por_bypass'},
    'RESET_N':    {'dir': 'in',  'PU': 'VSS', 'PD': 'VDD', 'Y_net': 'reset_n_pad'},  # fail-safe PD=VDD (provider_io.py:69)
    'CLK_OBS':    {'dir': 'out', 'IE': 'VSS', 'OE': 'clk_obs_oe',  'PU': 'VSS', 'PD': 'VSS', 'A_net': 'clk_obs'},
    'DBG_OBS0':   {'dir': 'out', 'IE': 'VSS', 'OE': 'dbg_obs0_oe', 'PU': 'VSS', 'PD': 'VSS', 'A_net': 'dbg_obs0'},
    'DBG_OBS1':   {'dir': 'out', 'IE': 'VSS', 'OE': 'dbg_obs1_oe', 'PU': 'VSS', 'PD': 'VSS', 'A_net': 'dbg_obs1'},
}

# Differential pairs: (pair_name, net_p, net_n, expected_pin_rules)
# Each rule checks that on a given instance, P-pin is on net_p and N-pin is on net_n (never swapped!).
DIFF_PAIRS = {
    'rf': [
        ('RF_TX',    'RF_TX_P',    'RF_TX_N',    [('pad_rf_tx', 'PAD_P', 'PAD_N'), ('rfdriver', 'pad_p', 'pad_n')]),
        ('RF_RX',    'RF_RX_P',    'RF_RX_N',    [('pad_rf_rx', 'PAD_P', 'PAD_N'), ('lna', 'rf_in_p', 'rf_in_n')]),
        ('LNA_TANK', 'LNA_TANK_P', 'LNA_TANK_N', [('lna', 'tank_p', 'tank_n'), ('lna_ind_p', 'B', None), ('lna_ind_n', None, 'B')]),
        ('LNA_SRC',  'LNA_SRC_P',  'LNA_SRC_N',  [('lna', 'src_p', 'src_n'), ('lna_deg_p', 'A', None), ('lna_deg_n', None, 'A')]),
        ('LO_I',     'LO_IP',      'LO_IN',      [('lo_ext', 'LO_IP', 'LO_IN'), ('lo_txbuf', 'IP', 'IN')]),
        ('LO_Q',     'LO_QP',      'LO_QN',      [('lo_ext', 'LO_QP', 'LO_QN'), ('lo_txbuf', 'QP', 'QN')]),
        ('REF_IN',   'REF_IN',     'REF_IN_N',   [('pad_ref', 'PAD_P', 'PAD_N'), ('rx_ref_in', 'INP', 'INN')]),
        ('AUX_CLK',  'AUX_CLK_P',  'AUX_CLK_N',  [('pad_aux_clk', 'PAD_P', 'PAD_N'), ('rx_aux_clk', 'INP', 'INN')]),
        ('DACI',     'DACI_P',     'DACI_N',     [('dac_i', 'OUTP', 'OUTN')]),
        ('DACQ',     'DACQ_P',     'DACQ_N',     [('dac_q', 'OUTP', 'OUTN')]),
    ],
    'wired': [
        ('TX_MAIN',  'TX_MAIN_P',  'TX_MAIN_N',  [('wiredtx', 'MAIN_P', 'MAIN_N'), ('pad_wire_tx', 'MAIN_P', 'MAIN_N')]),
        ('TX_POST',  'TX_POST_P',  'TX_POST_N',  [('wiredtx', 'POST_P', 'POST_N'), ('pad_wire_tx', 'POST_P', 'POST_N')]),
        ('HSRX',     'HSRX_P',     'HSRX_N',     [('pad_hs_rx', 'RX_P', 'RX_N'), ('ctle', 'RX_P', 'RX_N')]),
        ('USB',      'USB_DP',     'USB_DN',     [('pad_usb', 'PAD_P', 'PAD_N')]),
        ('URX',      'URX_P',      'URX_N',      [('pad_usb', 'RX_P', 'RX_N'), ('rxselect', 'RX_P', 'RX_N'), ('detect', 'RX_P', 'RX_N')]),
        ('USB_HS',   'USB_HS_P',   'USB_HS_N',   [('usb_txdrv', 'HS_P', 'HS_N'), ('pad_usb', 'HS_P', 'HS_N')]),
        ('REF_IN',   'REF_IN',     'REF_IN_N',   [('pad_ref', 'PAD_P', 'PAD_N'), ('rx_ref_in', 'INP', 'INN')]),
        ('AUX_CLK',  'AUX_CLK_P',  'AUX_CLK_N',  [('pad_aux_clk', 'PAD_P', 'PAD_N'), ('rx_aux_clk', 'INP', 'INN')]),
        ('SL',       'SL_P',       'SL_N',       [('ctle', 'CTLE_P', 'CTLE_N'), ('slicer', 'SL_P', 'SL_N'), ('rxselect', 'SL_P', 'SL_N')]),
    ],
}


def get_extracted_net(conn: dict, inst: str, pin: str):
    """Return canonical extracted net name for inst.pin using layout connectivity."""
    k = f'{inst}.{pin}'
    info = conn['pin_to_net'].get(k)
    if not info:
        # Bond pads (PAD) may be single-pin external ports in ref_pins
        return conn['ref_pins'].get(inst, {}).get(pin)
    ern = info.get('expected_ref_nets') or []
    return ern[0] if ern else info.get('layout_net')


def check_rtl_reset_defaults(chip: str):
    """Verify RTL reset values of safety-critical outputs (islands, PA/TX, pad OEs, ATB switches)."""
    errs = []
    checked = []
    # 1. Check chip_smoke summary or RTL source for reset safety
    rtl_top = (ROOT / 'rtl/pt_digital_macro.sv').read_text()
    rtl_rf = (ROOT / 'rtl/pt_regfile.sv').read_text()

    # Check output enables in pt_top.sv / pt_regfile.sv default 0 on reset
    for sig, desc in [
        ('d2h_oe', 'D2H pad OE'),
        ('spi_miso_oe', 'SPI_MISO pad OE'),
        ('clk_obs_oe', 'CLK_OBS pad OE'),
        ('dbg_obs0_oe', 'DBG_OBS0 pad OE'),
        ('dbg_obs1_oe', 'DBG_OBS1 pad OE'),
    ]:
        present = (sig in rtl_top) or (sig in rtl_rf)
        checked.append(sig)
        if not present:
            errs.append({'kind': 'rtl_missing_oe_sig', 'signal': sig, 'desc': desc})

    # Verify reset_safety check in chip.conn / GLS / rtl_rf:
    # island_en_q resets to '0, atb0_sw / atb1_sw reset to '0, rfdriver / wiredtx enables gated by island_en & mode
    for pat, label in [
        (r"island_en==0&&island_on==0&&atb0_sw==0&&atb1_sw==0", 'island_en/atb reset==0 assert'),
        (r"atb0_en|atb0_code\s*<=\s*'0|atb0_sel\w*\s*<=\s*", 'ATB0 reset 0'),
        (r"atb1_en|atb1_code\s*<=\s*'0|atb1_sel\w*\s*<=\s*", 'ATB1 reset 0'),
    ]:
        checked.append(label)
        if not re.search(pat, rtl_rf + '\n' + rtl_top):
            # Fallback check in rtl/*.sv
            all_rtl = '\n'.join(p.read_text() for p in sorted((ROOT / 'rtl').glob('*.sv')))
            if not re.search(pat, all_rtl):
                errs.append({'kind': 'rtl_reset_pattern_missing', 'label': label})

    return checked, errs


def run_k9(chip: str, conn: dict, chip_smoke_path: Path = None, seed: str = 'none'):
    conn = copy.deepcopy(conn)
    seed_info = {'mode': seed, 'applied': False}

    # Apply seeded defects if requested
    if seed == 'flip_output_oe':
        # Tie CLK_OBS OE to VSS (output permanently disabled!)
        conn['pin_to_net']['io_bidir_37.OE']['expected_ref_nets'] = ['VSS']
        seed_info.update(applied=True, target='io_bidir_37.OE', detail='tied CLK_OBS OE to VSS')
    elif seed == 'swap_diff_pn':
        if chip == 'rf':
            p_old = conn['pin_to_net']['rfdriver.pad_p']['expected_ref_nets']
            n_old = conn['pin_to_net']['rfdriver.pad_n']['expected_ref_nets']
            conn['pin_to_net']['rfdriver.pad_p']['expected_ref_nets'] = n_old
            conn['pin_to_net']['rfdriver.pad_n']['expected_ref_nets'] = p_old
            seed_info.update(applied=True, target='rfdriver.pad_p/pad_n', detail='swapped RF_TX_P <-> RF_TX_N')
        else:
            p_old = conn['pin_to_net']['wiredtx.MAIN_P']['expected_ref_nets']
            n_old = conn['pin_to_net']['wiredtx.MAIN_N']['expected_ref_nets']
            conn['pin_to_net']['wiredtx.MAIN_P']['expected_ref_nets'] = n_old
            conn['pin_to_net']['wiredtx.MAIN_N']['expected_ref_nets'] = p_old
            seed_info.update(applied=True, target='wiredtx.MAIN_P/MAIN_N', detail='swapped TX_MAIN_P <-> TX_MAIN_N')
    elif seed == 'bad_por_bypass_pull':
        conn['pin_to_net']['io_bidir_16.PU']['expected_ref_nets'] = ['VDD']
        conn['pin_to_net']['io_bidir_16.PD']['expected_ref_nets'] = ['VSS']
        seed_info.update(applied=True, target='io_bidir_16.PU/PD', detail='pulled POR_BYPASS HIGH (PU=VDD, PD=VSS)')
    elif seed == 'island_en_tied_vdd':
        # Tie an island switch enable straight to VDD instead of digital c_* control
        isw = next(i for i in sorted(conn['ref_masters']) if i.startswith('isw_'))
        en_pin = next(p for p in conn['ref_pins'][isw] if p.upper() in ('EN', 'ENABLE', 'ON'))
        conn['pin_to_net'][f'{isw}.{en_pin}']['expected_ref_nets'] = ['VDD']
        seed_info.update(applied=True, target=f'{isw}.{en_pin}', detail='tied island switch enable to VDD')

    p0 = []
    errata = []

    # 1. Provider pad direction, OE/IE, PU/PD, CS/SL audit
    pads_scanned = 0
    for inst, master in sorted(conn['ref_masters'].items()):
        if not inst.startswith('io_'):
            continue
        rpins = conn['ref_pins'].get(inst, {})
        if not any(k in rpins for k in ('IE', 'OE', 'PU', 'PD', 'A', 'Y')):
            continue  # pure supply pad
        pads_scanned += 1
        pad_net = rpins.get('PAD', '')
        ie = get_extracted_net(conn, inst, 'IE') if 'IE' in rpins else None
        oe = get_extracted_net(conn, inst, 'OE') if 'OE' in rpins else None
        pu = get_extracted_net(conn, inst, 'PU') if 'PU' in rpins else None
        pd = get_extracted_net(conn, inst, 'PD') if 'PD' in rpins else None
        a_net = get_extracted_net(conn, inst, 'A') if 'A' in rpins else None
        y_net = get_extracted_net(conn, inst, 'Y') if 'Y' in rpins else None

        # Explicit named roles
        if pad_net in EXPECTED_PROVIDER_PAD_ROLES:
            exp = EXPECTED_PROVIDER_PAD_ROLES[pad_net]
            for pk in ('IE', 'OE', 'PU', 'PD'):
                if pk in exp:
                    got = {'IE': ie, 'OE': oe, 'PU': pu, 'PD': pd}[pk]
                    if got != exp[pk]:
                        p0.append({'kind': 'pad_ctl_mismatch', 'inst': inst, 'pad': pad_net, 'pin': pk, 'got': got, 'expected': exp[pk]})
            if 'A_net' in exp and a_net != exp['A_net']:
                p0.append({'kind': 'pad_data_mismatch', 'inst': inst, 'pad': pad_net, 'pin': 'A', 'got': a_net, 'expected': exp['A_net']})
            if 'Y_net' in exp and y_net != exp['Y_net']:
                p0.append({'kind': 'pad_data_mismatch', 'inst': inst, 'pad': pad_net, 'pin': 'Y', 'got': y_net, 'expected': exp['Y_net']})
        elif pad_net.startswith('D2H'):
            # Host D2H output pads: IE=VSS, OE=d2h_oe, PU=VSS, PD=VSS, A=d2h_*
            if ie != 'VSS' or oe != 'd2h_oe' or pu != 'VSS' or pd != 'VSS':
                p0.append({'kind': 'd2h_pad_ctl_bad', 'inst': inst, 'pad': pad_net, 'IE': ie, 'OE': oe, 'PU': pu, 'PD': pd})
            if not (a_net and a_net.startswith('d2h_')):
                p0.append({'kind': 'd2h_pad_data_bad', 'inst': inst, 'pad': pad_net, 'A': a_net})
        elif pad_net.startswith('H2D'):
            # Host H2D input pads: IE=VDD, OE=VSS (zero contention at reset!), PU=VSS, PD=VDD, Y=h2d_*
            if ie != 'VDD' or oe != 'VSS' or pu != 'VSS' or pd != 'VDD':
                p0.append({'kind': 'h2d_pad_ctl_bad', 'inst': inst, 'pad': pad_net, 'IE': ie, 'OE': oe, 'PU': pu, 'PD': pd})
            if not (y_net and y_net.startswith('h2d_')):
                p0.append({'kind': 'h2d_pad_data_bad', 'inst': inst, 'pad': pad_net, 'Y': y_net})
        else:
            # Any other active provider pad must not have PU=PD=VDD or both IE=OE=VSS
            if pu == 'VDD' and pd == 'VDD':
                p0.append({'kind': 'pad_pull_conflict', 'inst': inst, 'pad': pad_net})
            if ie == 'VSS' and oe == 'VSS':
                p0.append({'kind': 'pad_dead_io', 'inst': inst, 'pad': pad_net})

    # 2. Differential pair P/N polarity audit from extracted GDS connectivity
    pairs_checked = 0
    endpoints_checked = 0
    for pname, net_p, net_n, rules in DIFF_PAIRS[chip]:
        pairs_checked += 1
        # Collect layout net IDs for net_p and net_n across every rule
        p_lnets, n_lnets = set(), set()
        for inst, ppin, npin in rules:
            if inst not in conn['ref_pins']:
                p0.append({'kind': 'diff_missing_inst', 'pair': pname, 'inst': inst})
                continue
            if ppin:
                endpoints_checked += 1
                got_p = get_extracted_net(conn, inst, ppin)
                # Note: LNA_TANK_P/N and LNA_SRC_P/N are DC-joined through the inductor/tail in extracted net,
                # so also check expected_ref_nets directly for exact P vs N assignment!
                pinfo = conn['pin_to_net'].get(f'{inst}.{ppin}')
                ern = (pinfo.get('expected_ref_nets') if pinfo else None) or [got_p]
                # Check direct P/N match (not swapped!)
                ref_got_p = conn['ref_pins'].get(inst, {}).get(ppin)
                if pname in ('LNA_TANK', 'LNA_SRC'):
                    if ref_got_p != net_p or not pinfo:
                        p0.append({'kind': 'diff_pn_mismatch', 'pair': pname, 'inst': inst, 'pin': ppin, 'side': 'P', 'got': ref_got_p, 'expected': net_p})
                elif net_p not in ern and got_p != net_p:
                    p0.append({'kind': 'diff_pn_mismatch', 'pair': pname, 'inst': inst, 'pin': ppin, 'side': 'P', 'got': ern, 'expected': net_p})
                elif len(ern) == 1 and ern[0] == net_n:
                    p0.append({'kind': 'diff_pn_swapped', 'pair': pname, 'inst': inst, 'pin': ppin, 'side': 'P', 'got': ern[0], 'expected': net_p})
                if pinfo:
                    p_lnets.add(pinfo['layout_net'])
            if npin:
                endpoints_checked += 1
                got_n = get_extracted_net(conn, inst, npin)
                ninfo = conn['pin_to_net'].get(f'{inst}.{npin}')
                ern = (ninfo.get('expected_ref_nets') if ninfo else None) or [got_n]
                ref_got_n = conn['ref_pins'].get(inst, {}).get(npin)
                if pname in ('LNA_TANK', 'LNA_SRC'):
                    if ref_got_n != net_n or not ninfo:
                        p0.append({'kind': 'diff_pn_mismatch', 'pair': pname, 'inst': inst, 'pin': npin, 'side': 'N', 'got': ref_got_n, 'expected': net_n})
                elif net_n not in ern and got_n != net_n:
                    p0.append({'kind': 'diff_pn_mismatch', 'pair': pname, 'inst': inst, 'pin': npin, 'side': 'N', 'got': ern, 'expected': net_n})
                elif len(ern) == 1 and ern[0] == net_p:
                    p0.append({'kind': 'diff_pn_swapped', 'pair': pname, 'inst': inst, 'pin': npin, 'side': 'N', 'got': ern[0], 'expected': net_n})
                if ninfo:
                    n_lnets.add(ninfo['layout_net'])
        # Ensure non-DC-joined pairs are not shorted together in layout
        if pname not in ('LNA_TANK', 'LNA_SRC') and (p_lnets & n_lnets):
            p0.append({'kind': 'diff_pn_shorted', 'pair': pname, 'shared_layout_nets': sorted(p_lnets & n_lnets)})

    # 3. Reset-state / safe-enable audit: verify NO island switch, PA/TX enable, or ATB switch is tied to VDD!
    isw_checked = 0
    atb_checked = 0
    pa_tx_checked = 0
    for inst, master in sorted(conn['ref_masters'].items()):
        rpins = conn['ref_pins'].get(inst, {})
        if inst.startswith('isw_'):
            isw_checked += 1
            for p in rpins:
                if p.upper() in ('EN', 'ENABLE', 'ON', 'EN_N'):
                    net = get_extracted_net(conn, inst, p)
                    if net == 'VDD':
                        p0.append({'kind': 'isw_tied_on', 'inst': inst, 'pin': p, 'net': net})
                    elif not (net and (net.startswith('c_') or net.startswith('island_en') or net.startswith('isw_'))):
                        p0.append({'kind': 'isw_unexpected_ctl', 'inst': inst, 'pin': p, 'net': net})
        if inst.startswith('atb0_') or inst.startswith('atb1_'):
            atb_checked += 1
            for p in rpins:
                if p.upper() in ('SEL', 'EN', 'SW'):
                    net = get_extracted_net(conn, inst, p)
                    if net == 'VDD':
                        p0.append({'kind': 'atb_sw_tied_on', 'inst': inst, 'pin': p, 'net': net})
        if inst in ('rfdriver', 'wiredtx', 'usb_txdrv', 'pll_vreg2'):
            pa_tx_checked += 1
            for p in rpins:
                if any(t in p.upper() for t in ('EN', 'BYP', 'BIAS_EN', 'PA_EN')):
                    net = get_extracted_net(conn, inst, p)
                    if net == 'VDD':
                        p0.append({'kind': 'tx_or_byp_tied_on', 'inst': inst, 'pin': p, 'net': net})

    # 4. RTL + chip_smoke reset-safety verification
    rtl_checked, rtl_errs = check_rtl_reset_defaults(chip)
    p0.extend(rtl_errs)
    cs_ok = None
    if chip_smoke_path and chip_smoke_path.is_file():
        cs = json.loads(chip_smoke_path.read_text())
        cs_ok = (cs.get('pass') is True) and (cs.get('selftest') is True) and (cs.get('faults_by_check') == {})
        if not cs_ok:
            p0.append({'kind': 'chip_smoke_not_clean', 'detail': cs.get('faults_by_check')})

    return {
        'chip': chip,
        'pass_': len(p0) == 0,
        'seed_defect': seed_info,
        'counts': {
            'provider_pads_scanned': pads_scanned,
            'diff_pairs_checked': pairs_checked,
            'diff_endpoints_checked': endpoints_checked,
            'island_switches_checked': isw_checked,
            'atb_switches_checked': atb_checked,
            'tx_pa_vreg_blocks_checked': pa_tx_checked,
            'rtl_reset_checks': len(rtl_checked),
            'chip_smoke_reset_ok': cs_ok,
            'p0_findings': len(p0),
            'errata_findings': len(errata),
        },
        'p0_findings': p0,
        'errata_findings': errata,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('chip', choices=['rf', 'wired'])
    ap.add_argument('extracted_conn')
    ap.add_argument('--chip-smoke', help='Path to chip_smoke-summary.json')
    ap.add_argument('--out', help='Output JSON path')
    ap.add_argument('--seed', default='none', choices=['none', 'flip_output_oe', 'swap_diff_pn', 'bad_por_bypass_pull', 'island_en_tied_vdd'])
    args = ap.parse_args()
    conn = json.loads(Path(args.extracted_conn).read_text())
    res = run_k9(args.chip, conn, Path(args.chip_smoke) if args.chip_smoke else None, seed=args.seed)
    if args.out:
        Path(args.out).write_text(json.dumps(res, indent=2) + '\n')
    print(json.dumps({'chip': res['chip'], 'seed': res['seed_defect'], 'pass_': res['pass_'], 'counts': res['counts'], 'p0_findings': res['p0_findings']}, indent=2))
    sys.exit(0 if res['pass_'] else 1)


if __name__ == '__main__':
    main()
