#!/usr/bin/env python3
"""Chip-Killer Check K1 (VER-KL2): Full-Binding Top LVS directly from GDS + chip.conn.

Usage:
  run_k1.py <rf|wired> <run_dir> [--repo <repo_dir>] [--out <result.json>]
            [--threads 2] [--seed-defect none|disconnect_c_pin|unbind_provider_pad|non_bond_single_pin]
            [--dump-conn <extracted_conn.json>]

Independently regenerates the full-binding reference netlist (KH_CONN=1) from
integration/chips/<chip>/chip.conn + provider_io.py + lvs_decap.py, verifies it
against <run_dir>/lvs/pt_chip_top.ref.spice and <run_dir>/lef/pt_digital_macro.lef,
then runs KLayout hierarchical metal/via extraction directly on <run_dir>/chip/pt_chip_top.gds
(inside Docker with <=2 CPUs, zero GDS copies) to verify:
  - 100% physical & netlist binding of every placed instance (provider pads, custom pads,
    pad_por_bypass, pad_tlp, digital macro, decaps, analog blocks),
  - digital macro c_* control pins, s_* status pins, and VDD/VSS supply pins,
  - zero unbound instances, zero opens/splits/shorts/internal shorts, zero NC pin shorts,
  - zero non-bond single-pin nets.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

DEFAULT_REPO = '/home/ubuntu/svalbard-v3b/projects/programmable_transceiver_platform'
KL_IMAGE = os.environ.get(
    'KL_IMAGE',
    'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305',
)
HERE = os.path.dirname(os.path.abspath(__file__))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def parse_spice_subckt_pins(path, subckt):
    lines = []
    with open(path) as f:
        for ln in f:
            ln = ln.rstrip('\n')
            if ln.startswith('+') and lines:
                lines[-1] += ' ' + ln[1:]
            else:
                lines.append(ln)
    for ln in lines:
        s = ln.split('$')[0].strip()
        if not s or s[0] == '*':
            continue
        t = s.split()
        if t[0].lower() == '.subckt' and t[1] == subckt:
            return [p for p in t[2:] if '=' not in p]
    return None


def check_digital_lef_vs_ref(lef_path, ref_path):
    """Independently verify every non-PG pin of pt_digital_macro.lef is in ref.spice."""
    lef = open(lef_path).read()
    ref_pins = set(parse_spice_subckt_pins(ref_path, 'pt_digital_macro') or [])
    lef_sig = {}
    lef_pg = set()
    for name, body in re.findall(r'\n\s*PIN (\S+)(.*?)\n\s*END \1', lef, re.S):
        if re.search(r'USE (POWER|GROUND)', body):
            lef_pg.add(name)
        else:
            d = 'INPUT' if 'DIRECTION INPUT' in body else ('OUTPUT' if 'DIRECTION OUTPUT' in body else 'INOUT')
            lef_sig[name] = d
    missing_in_ref = sorted(set(lef_sig) - ref_pins)
    extra_in_ref = sorted(ref_pins - set(lef_sig))
    return dict(
        lef_signal_pins=len(lef_sig),
        lef_pg_pins=sorted(lef_pg),
        ref_signal_pins=len(ref_pins),
        lef_c_pins=sum(1 for p in lef_sig if p.startswith('c_')),
        lef_s_pins=sum(1 for p in lef_sig if p.startswith('s_')),
        missing_in_ref=missing_in_ref,
        extra_in_ref=extra_in_ref,
        ok=(not missing_in_ref and not extra_in_ref and {'VDD', 'VSS'} <= lef_pg),
    )


def main():
    ap = argparse.ArgumentParser(description='Chip-Killer Check K1: Full-Binding Top LVS')
    ap.add_argument('chip', choices=['rf', 'wired'])
    ap.add_argument('run_dir')
    ap.add_argument('--repo', default=DEFAULT_REPO)
    ap.add_argument('--out', help='Output JSON path (default: stdout + temp dir)')
    ap.add_argument('--threads', type=int, default=2)
    ap.add_argument('--seed-defect', default='none',
                    choices=['none', 'disconnect_c_pin', 'unbind_provider_pad', 'non_bond_single_pin'])
    ap.add_argument('--dump-conn', help='Optional path to write GDS-extracted connectivity JSON (for K9)')
    args = ap.parse_args()

    if args.threads < 1 or args.threads > 2:
        print('ERROR: --threads must be 1 or 2 (resource rule: <= 2 threads)', file=sys.stderr)
        sys.exit(2)

    run_dir = os.path.abspath(args.run_dir)
    repo = os.path.abspath(args.repo)
    gds_path = os.path.join(run_dir, 'chip', 'pt_chip_top.gds')
    man_path = os.path.join(run_dir, 'chip', 'manifest.json')
    run_ref_path = os.path.join(run_dir, 'lvs', 'pt_chip_top.ref.spice')
    lef_path = os.path.join(run_dir, 'lef', 'pt_digital_macro.lef')

    for p in (gds_path, man_path, lef_path):
        if not os.path.exists(p):
            print(f'ERROR: missing required file: {p}', file=sys.stderr)
            sys.exit(2)

    work = tempfile.mkdtemp(prefix=f'k1_{args.chip}_{args.seed_defect}_')
    try:
        # 1. Independently regenerate full-binding reference netlist from chip.conn
        regen_ref = os.path.join(work, 'regen.ref.spice')
        env = dict(os.environ, KH_CONN='1')
        subprocess.run(
            ['python3', os.path.join(repo, 'integration/signoff/lvs/gen_netlist.py'),
             regen_ref, '--chip', args.chip],
            env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        subprocess.run(
            ['python3', os.path.join(repo, 'integration/assembly/lvs_decap.py'),
             regen_ref, man_path],
            env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

        # Verify regenerated netlist matches run's pt_chip_top.ref.spice (if present)
        ref_matches_run = None
        if os.path.exists(run_ref_path):
            ref_matches_run = (open(regen_ref).read() == open(run_ref_path).read())

        # Extract chip bond ports independently from chip.conn
        sys.path.insert(0, os.path.join(repo, 'integration/chips'))
        import check_top as ct
        _inst, ports, _w, err = ct.parse(ct.read_conn(os.path.join(repo, f'integration/chips/{args.chip}/chip.conn')))
        assert not err, f'chip.conn parse error: {err}'
        ports_path = os.path.join(work, 'ports.json')
        with open(ports_path, 'w') as f:
            json.dump(sorted(ports), f)

        # Verify digital macro LEF pins vs reference netlist
        lef_check = check_digital_lef_vs_ref(lef_path, regen_ref)

        # Hash shipped GDS
        gds_sha = sha256_file(gds_path)

        # 2. Run KLayout hierarchical L2N + full-binding LVS inside Docker (--cpus <= 2)
        out_dir = os.path.join(work, 'out')
        os.makedirs(out_dir, exist_ok=True)
        cmd = [
            'docker', 'run', '--rm', '--network', 'none',
            '--cpus', str(args.threads), '--memory', '24g',
            '--user', f'{os.getuid()}:{os.getgid()}',
            '-e', 'HOME=/tmp', '-e', 'OMP_NUM_THREADS=1',
            '-v', f'{run_dir}:/run:ro',
            '-v', f'{work}:/work',
            '-v', f'{HERE}:/k1:ro',
            '--entrypoint', '/bin/bash', KL_IMAGE, '-c',
            'export PATH=$PATH:/foss/tools/klayout LD_LIBRARY_PATH=/foss/tools/klayout; '
            'exec klayout -b -zz -r /k1/k1_extract.py '
            '-rd gds=/run/chip/pt_chip_top.gds '
            '-rd ref=/work/regen.ref.spice '
            '-rd manifest=/run/chip/manifest.json '
            '-rd ports=/work/ports.json '
            f'-rd chip={args.chip} '
            '-rd out=/work/out '
            f'-rd threads={args.threads} '
            f'-rd seed_defect={args.seed_defect} '
            f'-rd dump_conn={"1" if args.dump_conn else "0"}'
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        print(proc.stdout.rstrip())

        res_path = os.path.join(out_dir, 'k1_extract.json')
        if not os.path.exists(res_path):
            print('ERROR: k1_extract.py did not produce k1_extract.json', file=sys.stderr)
            sys.exit(2)
        res = json.load(open(res_path))

        # Merge independent pre-extraction checks
        res['run_dir'] = run_dir
        res['gds_sha256'] = gds_sha
        res['ref_matches_run_ref_spice'] = ref_matches_run
        res['digital_lef_check'] = lef_check
        if ref_matches_run is False:
            res['p0_findings'].append(dict(kind='ref_spice_mismatch_vs_chip_conn'))
        if not lef_check['ok']:
            res['p0_findings'].append(dict(kind='digital_lef_ref_mismatch', detail=lef_check))
        res['counts']['p0_findings'] = len(res['p0_findings'])
        res['pass_'] = len(res['p0_findings']) == 0

        if args.dump_conn:
            src_conn = os.path.join(out_dir, 'extracted_conn.json')
            if os.path.exists(src_conn):
                os.makedirs(os.path.dirname(os.path.abspath(args.dump_conn)), exist_ok=True)
                shutil.copyfile(src_conn, args.dump_conn)

        if args.out:
            os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
            with open(args.out, 'w') as f:
                json.dump(res, f, indent=2)

        sys.exit(0 if res['pass_'] else 1)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    main()
