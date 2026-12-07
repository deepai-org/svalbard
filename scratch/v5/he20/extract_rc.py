#!/usr/bin/env python3
"""Extract full-coverage R+C netlists for TX and RX blocks from worktree GDS files."""
import subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path('/home/ubuntu/svalbard-v5b-he20')
RCX = REPO / 'scratch/reviews/rc_audit/rcx.py'
GATEFIX = REPO / 'projects/programmable_transceiver_platform/analog/rf_tx/gatefix.py'
RFTX = REPO / 'projects/programmable_transceiver_platform/analog/rf_tx/generated'
RFRX = REPO / 'projects/programmable_transceiver_platform/analog/rf_rx/generated'
TIM = REPO / 'projects/programmable_transceiver_platform/analog/timing/generated'
OUT = REPO / 'scratch/v5/he20/rc'

JOBS = [
    ('txmix_i', RFTX / 'txmix_i.gds', 'pt_txmix_i', RFTX / 'txmix_i.ext.spice', False),
    ('txmix_q', RFTX / 'txmix_q.gds', 'pt_txmix_q', RFTX / 'txmix_q.ext.spice', False),
    ('txsum',   RFTX / 'txsum.gds',   'pt_txsum',   RFTX / 'txsum.ext.spice',   False),
    ('rfdriver', RFTX / 'rfdriver.gds', 'pt_rfdriver', RFTX / 'rfdriver.ext.spice', True),
    ('lo_txbuf', TIM / 'lo_txbuf.gds', 'pt_lo_txbuf', TIM / 'lo_txbuf.ext.spice', False),
    ('rxmix_i', RFRX / 'rxmix_i.gds', 'pt_rxmix_i', RFRX / 'rxmix_i.ext.spice', False),
    ('rxmix_q', RFRX / 'rxmix_q.gds', 'pt_rxmix_q', RFRX / 'rxmix_q.ext.spice', False),
]

def run_one(item):
    name, gds, top, ref, do_gf = item
    d = OUT / name
    rc_file = d / f'{top}.rc.spice'
    gf_file = d / f'{top}.rc_gf.spice'
    t0 = time.time()
    if not rc_file.exists():
        cmd = ['nice', '-n', '10', 'python3', str(RCX), str(gds), top, str(d), '--ref', str(ref), '--recipe', 'diag']
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            return name, False, f'rcx failed: {r.stderr[-400:]} {r.stdout[-400:]}'
    if do_gf and not gf_file.exists():
        r2 = subprocess.run(['nice', '-n', '10', 'python3', str(GATEFIX), str(rc_file), str(gf_file)], capture_output=True, text=True)
        if r2.returncode != 0:
            return name, False, f'gatefix failed: {r2.stderr[-400:]}'
    dt = round(time.time() - t0, 1)
    return name, True, f'ok in {dt}s ({rc_file.stat().st_size} B)'

with ThreadPoolExecutor(max_workers=4) as ex:
    for res in ex.map(run_one, JOBS):
        print(res, flush=True)
