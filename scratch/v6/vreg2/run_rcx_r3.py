#!/usr/bin/env python3
"""Run qualified full R+C extraction (rcx.py --recipe diag: Magic extresist threshold/mindelay/minresist 0
+ fixcap C repair) sequentially on r3_wired, r3_rf, and v5 r2 (negative control) with strictly --cpus 1 --memory 6g.
Also measures port-to-pass-finger median DC resistance (VIN, VOUT_TX, VOUT_CDR) directly on each extracted .rc.spice.
"""
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPO = Path('/home/ubuntu/svalbard-v6b-vreg2')
PROJ = REPO / 'projects/programmable_transceiver_platform'
OUT = REPO / 'scratch/v6/vreg2'

# Enforce --cpus 1 --memory 6g on ALL docker runs
_orig_run = subprocess.run


def _guarded_run(cmd, *args, **kwargs):
    if isinstance(cmd, (list, tuple)) and len(cmd) >= 2 and cmd[0] == 'docker' and cmd[1] == 'run':
        cmd = list(cmd)
        if '--cpus' not in cmd:
            cmd[2:2] = ['--cpus', '1']
        else:
            cmd[cmd.index('--cpus') + 1] = '1'
        if '--memory' not in cmd:
            cmd[2:2] = ['--memory', '6g']
        else:
            cmd[cmd.index('--memory') + 1] = '6g'
    return _orig_run(cmd, *args, **kwargs)


subprocess.run = _guarded_run

sys.path.insert(0, str(PROJ / 'analog/converters'))
sys.path.insert(0, str(PROJ / 'analog/converters/lib'))
import convkit as ck  # noqa: E402
from rcext import fixcap, netstats, joined, base  # noqa: E402


def run_rcx(tag, gds_path: Path, ref_spice: Path, out_dir: Path, top='pt_pll_vreg2'):
    import hashlib
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    shutil.copy(gds_path, out_dir / 'in.gds')

    common = f"""crashbackups stop
drc off
gds read in.gds
load {top}
flatten {top}_flat
load {top}_flat
select top cell
extract do capacitance
extract do coupling
"""
    tail = """ext2spice lvs
ext2spice hierarchy off
ext2spice format ngspice
ext2spice cthresh 0
ext2spice subcircuit top on
"""
    (out_dir / 'conly.tcl').write_text(common + 'extract no resistance\nextract all\n' + tail + 'ext2spice -o conly.spice\nquit -noprompt\n')
    SEL = 'extresist threshold 0\nextresist mindelay 0\nextresist minresist 0\n'
    (out_dir / 'rc.tcl').write_text(common + f"""extract do resistance
extract all
ext2sim labels on
ext2sim
{SEL}extresist ignore VSUBS
extresist simplify off
extresist all
""" + tail + 'ext2spice rthresh 0\next2spice extresist on\next2spice -o full.rc.spice\nquit -noprompt\n')
    rc = '/foss/pdks/gf180mcuD/libs.tech/magic/gf180mcuD.magicrc'
    t0 = time.time()
    ck.docker(
        ck.ANALOG_IMAGE, out_dir,
        f'export PATH=/foss/tools/bin:$PATH; mkdir -p c r; cp in.gds conly.tcl c/; cp in.gds rc.tcl r/; '
        f'cd /work/c && magic -dnull -noconsole -rcfile {rc} conly.tcl > ../conly.log 2>&1; '
        f'cd /work/r && magic -dnull -noconsole -rcfile {rc} rc.tcl > ../rc.log 2>&1; '
        f'cp /work/c/conly.spice /work/r/full.rc.spice /work/ 2>/dev/null; true',
        timeout=4 * 3600
    )
    dt = time.time() - t0
    for f in ('conly.spice', 'full.rc.spice'):
        assert (out_dir / f).exists(), f'{tag}: {f} missing!'
    shorted = [l.strip() for f in ('conly.log', 'rc.log')
               for l in (out_dir / f).read_text(errors='replace').splitlines() if 'electrically shorted' in l]
    if shorted:
        raise RuntimeError(f'{tag}: shorted ports: {shorted[:5]}')

    conly = (out_dir / 'conly.spice').read_text()
    full = (out_dir / 'full.rc.spice').read_text()
    fixed, info = fixcap(conly, full)
    fixed = re.sub(rf'\b{top}_flat\b', top, fixed)
    conly = re.sub(rf'\b{top}_flat\b', top, conly)
    L = joined(fixed)
    k = next(i for i, l in enumerate(L) if l.lower().startswith('.subckt'))
    pf = L[k].split()[2:]
    pr = next(l.split()[2:] for l in joined(ref_spice.read_text()) if l.lower().startswith('.subckt '))
    if sorted(pr) == sorted(pf):
        L[k] = f'.subckt {top} ' + ' '.join(pr)
    rc_text = '\n'.join(L) + '\n'
    (out_dir / f'{top}.rc.spice').write_text(rc_text)
    (out_dir / f'{top}.conly.spice').write_text(conly)

    st, gcf = netstats(rc_text)
    _, gcr = netstats(conly)
    errs = sorted(((abs(gcf.get(n, 0) - x) / x, n) for n, x in gcr.items() if x > 1e-15), reverse=True)
    rn = set()
    for l in L:
        if l.startswith('R'):
            t = l.split()
            rn |= {base(t[1]), base(t[2])}
    routed = [n for n, c in gcr.items() if c > 2e-15 and n not in ('VSUBS',)]
    miss = sorted(((round(gcr[n] * 1e15, 1), n) for n in routed if n not in rn), reverse=True)
    rec = dict(
        tag=tag, seconds=round(dt, 1), recipe='diag',
        magic_selection=SEL.strip().split('\n'),
        gds=str(gds_path),
        gds_sha256=hashlib.sha256(gds_path.read_bytes()).hexdigest(),
        top=top,
        fixcap=info, stats=st,
        coverage_routed=dict(nets=len(routed), with_r=len(routed) - len(miss), without_r=miss[:20]),
        ground_c_check=dict(nets=len(errs), max_rel_err=round(errs[0][0], 4) if errs else None,
                            worst=[(n, round(e, 4)) for e, n in errs[:5]]),
        ports_match_ref=sorted(pr) == sorted(pf),
    )
    # Measure effective port-to-pass-finger DC resistances via ngspice 1 A test on resistor network alone
    rec['path_R_ohm'] = measure_path_r(out_dir, rc_text)
    (out_dir / 'rcx.json').write_text(json.dumps(rec, indent=2) + '\n')
    for d in ('c', 'r'):
        shutil.rmtree(out_dir / d, ignore_errors=True)
    (out_dir / 'in.gds').unlink(missing_ok=True)
    print(f'[{tag}] rcx done in {dt:.1f}s: R={st["resistors"]}, max_c_err={rec["ground_c_check"]["max_rel_err"]}, '
          f'path_R={rec["path_R_ohm"]}', flush=True)
    return rec


def measure_path_r(out_dir: Path, rc_text: str):
    """Build a pure-resistor subnetwork for each power net (VIN, VOUT_TX, VOUT_CDR) and solve
    1 A DC resistance from the port node to every nfet_06v0_nvt finger drain/source node."""
    res_lines = []
    pass_nodes = {'VIN': set(), 'VOUT_TX': set(), 'VOUT_CDR': set()}
    for line in rc_text.splitlines():
        s = line.strip()
        if s.startswith('R'):
            toks = s.split()
            if len(toks) >= 4:
                b1, b2 = base(toks[1]), base(toks[2])
                if b1 in pass_nodes and b2 in pass_nodes and b1 == b2:
                    res_lines.append((b1, toks[0], toks[1], toks[2], toks[3]))
        elif 'nfet_06v0_nvt' in s:
            toks = s.split()
            # X... d g s b nfet_06v0_nvt ...
            for nd in (toks[1], toks[3]):
                bn = base(nd)
                if bn in pass_nodes:
                    pass_nodes[bn].add(nd)
    # Use sparse linear solve in python (scipy or simple nodal analysis? No, let's check if numpy/scipy is installed,
    # or run a tiny ngspice .op with 1 A distributed across all 60 fingers = parallel effective R, plus median via scipy!)
    out = {}
    try:
        import numpy as np
        from scipy.sparse import lil_matrix
        from scipy.sparse.linalg import spsolve
        for net in ('VIN', 'VOUT_TX', 'VOUT_CDR'):
            rlist = [r for r in res_lines if r[0] == net]
            pnodes = sorted(pass_nodes[net])
            if not rlist or not pnodes:
                out[net] = None
                continue
            nodes = sorted({r[2] for r in rlist} | {r[3] for r in rlist} | set(pnodes) | {net})
            idx = {n: i for i, n in enumerate(nodes)}
            n_tot = len(nodes)
            gnd = idx[net]
            # Remove port node (reference 0 V)
            keep = [i for i in range(n_tot) if i != gnd]
            imap = {old: new for new, old in enumerate(keep)}
            G = lil_matrix((len(keep), len(keep)), dtype=float)
            for _, _, n1, n2, val in rlist:
                rval = float(val)
                if rval <= 0:
                    continue
                g = 1.0 / rval
                i1, i2 = idx[n1], idx[n2]
                if i1 != gnd:
                    G[imap[i1], imap[i1]] += g
                if i2 != gnd:
                    G[imap[i2], imap[i2]] += g
                if i1 != gnd and i2 != gnd:
                    G[imap[i1], imap[i2]] -= g
                    G[imap[i2], imap[i1]] -= g
            G = G.tocsc()
            # Uniform 1 A total injected evenly across all pass finger nodes -> effective R = mean(V_finger)
            b = np.zeros(len(keep))
            cur = 1.0 / len(pnodes)
            for pn in pnodes:
                if idx[pn] != gnd:
                    b[imap[idx[pn]]] += cur
            v = spsolve(G, b)
            vf = [float(v[imap[idx[pn]]]) if idx[pn] != gnd else 0.0 for pn in pnodes]
            out[net] = dict(
                n_pass_nodes=len(pnodes),
                eff_parallel_median_ohm=round(statistics.median(vf), 3),
                eff_parallel_min_ohm=round(min(vf), 3),
                eff_parallel_max_ohm=round(max(vf), 3),
            )
    except Exception as e:
        out['error'] = repr(e)
    return out


def main():
    targets = [
        ('r3_wired', OUT / 'gen_wired/pt_pll_vreg2.gds', OUT / 'gen_wired/pt_pll_vreg2.ext.spice', OUT / 'rcx_wired'),
        ('r3_rf', OUT / 'gen_rf/pt_pll_vreg2.gds', OUT / 'gen_rf/pt_pll_vreg2.ext.spice', OUT / 'rcx_rf'),
        ('r2_wired_ref', PROJ / 'analog/pll_vreg/generated/pt_pll_vreg2.gds',
         PROJ / 'analog/pll_vreg/generated/pt_pll_vreg2.ext.spice', OUT / 'rcx_r2'),
    ]
    summary = {}
    for tag, gds, ref, odir in targets:
        summary[tag] = run_rcx(tag, gds, ref, odir)
    (OUT / 'rcx_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print('Wrote', OUT / 'rcx_summary.json')


if __name__ == '__main__':
    main()
