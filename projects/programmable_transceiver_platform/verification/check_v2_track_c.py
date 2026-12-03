#!/usr/bin/env python3
"""Track C regression & v1-must-fail checker (spec/v2-plan.md):
  1. Runs sim/tb_v2_track_c.sv (USB-04, ISL-05, RFT-08, DIG-11, BRD-03 RTL, DIG-12, CDC-03, DBG-04).
  2. Verifies DIG-13 fixes in integration/pt_digital_macro.sdc and rtl/pt_host_link.sv.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

P = Path(__file__).resolve().parents[1]


def check_sdc_and_host_link():
    errs = []
    sdc = (P / 'integration/pt_digital_macro.sdc').read_text()
    hl = (P / 'rtl/pt_host_link.sv').read_text()

    # 1. pt_host_link.sv synchronizes en_d -> en_sdr via pt_sync_bit instead of raw crossing
    if not re.search(r'pt_sync_bit\s+\w*en_sdr\w*\s*\(.*word_clk', hl):
        errs.append('DIG-13: pt_host_link.sv missing pt_sync_bit on en_d -> en_sdr (word_clk)')

    # 2. SDC removes blanket false path from $end_ to $ensdr
    if re.search(r'set_false_path\s+-from\s+\$end_\s+-to\s+\$ensdr', sdc):
        errs.append('DIG-13: sdc still has blanket set_false_path -from $end_ -to $ensdr')

    # 3. SDC scopes $wc_regs multicycle path with -to (does not relax wc_lo/hi -> wc_lo_g/hi_g)
    if re.search(r'set_multicycle_path\s+-setup\s+2\s+-from\s+\$wc_regs\s*$', sdc, re.M):
        errs.append('DIG-13: sdc $wc_regs multicycle path is unscoped (missing -to)')

    # 4. SDC includes *det.den_f\[0\]* in sync_first and wstb in rf pt_absent_clks
    if 'det.den_f' not in sdc:
        errs.append('DIG-13: sdc sync_first omits *det.den_f[0]*')
    m_abs = re.search(r'pt_absent_clks\s+\[dict get\s+\{rf\s+\{([^}]*)\}', sdc)
    if not m_abs or 'wstb' not in m_abs.group(1).split():
        errs.append('DIG-13: sdc pt_absent_clks for rf omits wstb')

    # 5. SDC constrains c_cdr_fup/c_cdr_fdn as static SCLK outputs on pt_rf (PT_CHIP_NAME ne "rf" guards ref timing & static skip)
    if not re.search(r'if\s*\{\$PT_CHIP_NAME\s+ne\s+"rf"\}\s*\{\s*pt_io\s+ref[^\n]*c_cdr_fup\s+c_cdr_fdn', sdc, re.S):
        errs.append('DIG-13: sdc does not guard pt_io ref c_cdr_fup/c_cdr_fdn with PT_CHIP_NAME ne "rf"')
    if not re.search(r'\$PT_CHIP_NAME\s+ne\s+"rf"\s*&&\s*\[regexp\s*\{\^\(c_cdr_fup\|c_cdr_fdn\)\$\}', sdc):
        errs.append('DIG-13: sdc does not include c_cdr_fup/c_cdr_fdn in pt_ctl_static on pt_rf')

    return errs


def run_sv_bench():
    sv_files = sorted(str(p) for p in (P / 'rtl').glob('*.sv'))
    with tempfile.TemporaryDirectory() as td:
        vvp = Path(td) / 'tb_v2_track_c.vvp'
        cmd = ['iverilog', '-g2012', '-I', str(P / 'rtl'), '-s', 'tb_v2_track_c',
               '-o', str(vvp), str(P / 'sim/tb_v2_track_c.sv')] + sv_files
        c = subprocess.run(cmd, capture_output=True, text=True)
        if c.returncode != 0:
            print(c.stdout, c.stderr)
            return ['iverilog compile failed']
        r = subprocess.run(['vvp', str(vvp)], capture_output=True, text=True)
        print(r.stdout, end='')
        if r.returncode != 0 or 'TRACK_C_PASS' not in r.stdout:
            return ['sim/tb_v2_track_c.sv failed']
    return []


def main():
    errs = run_sv_bench()
    sdc_errs = check_sdc_and_host_link()
    for e in sdc_errs:
        print('FAIL', e)
    errs.extend(sdc_errs)
    if errs:
        print(f'CHECK_V2_TRACK_C FAIL ({len(errs)} issues)')
        sys.exit(1)
    print('CHECK_V2_TRACK_C PASS')


if __name__ == '__main__':
    main()
