#!/usr/bin/env python3
"""Verify a completed wafer.space shuttle release bundle (release/pt_<chip>/v<N>/).

  verify_release.py <release-dir> [--baseline <v0-dir>] [--reg <risk-register.md>] [--allow-dirty-source]
  verify_release.py --selftest

Checks:
  1. pt_chip_top.gds matches pt_chip_top.gds.sha256
  2. exit_code == 0, precheck.log reports 'Precheck successfully completed',
     summary.json has all steps finished with 0 error/violation metrics,
     and all *.lyrdb.gz reports have 0 <item> entries
  3. ERRATA.md present, valid 5-column Markdown table, zero unescaped '|' column shifts
  4. source.txt and command.txt present with required provenance fields
  5. pt_chip_top.gds (and precheck_out.oas if present) readable by KLayout with top cell pt_chip_top
  6. With --baseline <v0-dir> (v1 no-regression gate):
     - every precheck step that finished in baseline still finishes with 0 errors
     - every baseline ERRATA.md risk ID is either carried into the new ERRATA.md
       or no longer open/demanded-mitigation/risk-accepted in spec/risk-register.md
     - no uncommitted-*.patch files in the release dir (unless --allow-dirty-source)

Prints 'READY: pt_<chip> <ver> <dir> <sha256>' on pass and exits 0; exits 1 on any failure.
"""
import argparse
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ANALOG_IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
VALID_STATUS = {'open', 'demanded-mitigation', 'risk-accepted'}
ALL_REG_STATUS = VALID_STATUS | {'mitigated', 'closed', 'superseded', 'retired', 'not-applicable'}
DEFAULT_REG = Path(__file__).resolve().parents[2] / 'spec' / 'risk-register.md'
ID_RE = re.compile(r'^[A-Z][A-Z0-9]*-\d+[a-z]?')


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def norm_id(raw: str) -> str:
    s = raw.strip()
    m = ID_RE.match(s)
    return m.group(0) if m else s.split('(')[0].strip()


def parse_errata_rows(errata_path: Path):
    """Return (rows_list, errors_list) where rows_list is [(id_norm, status, raw_id)]."""
    errs = []
    rows = []
    for ln in errata_path.read_text().splitlines():
        if re.match(r'^\| \d+ \|', ln):
            cols = [c.strip() for c in re.split(r'(?<!\\)\|', ln.strip()[1:-1])]
            if len(cols) != 5 or cols[2] not in VALID_STATUS:
                errs.append(f'malformed ERRATA.md row: {ln[:100]}')
                break
            rows.append((norm_id(cols[1]), cols[2], cols[1]))
    return rows, errs


def parse_register_statuses(reg_path: Path) -> dict:
    """Parse spec/risk-register.md into {norm_id: status}, right-anchoring status against unescaped pipes."""
    out = {}
    for ln in reg_path.read_text().splitlines():
        if not ln.startswith('|') or ln.startswith('|---') or ln.startswith('| ID '):
            continue
        raw_cols = [c.strip() for c in ln.strip()[1:-1].split('|')]
        if len(raw_cols) < 6:
            continue
        rid = norm_id(raw_cols[0])
        if not ID_RE.match(rid):
            continue
        # Right-anchor status token (handles unescaped '|' in description, e.g. LO-11)
        status = None
        for c in reversed(raw_cols[2:]):
            if c in ALL_REG_STATUS:
                status = c
                break
        if status is not None:
            out[rid] = status
    return out


def check_summary(sjson_f: Path):
    """Validate summary.json; return (steps_map, errors)."""
    errs = []
    steps_map = {}
    try:
        data = json.loads(sjson_f.read_text())
    except Exception as e:
        return steps_map, [f'invalid summary.json: {e}']
    steps = data.get('steps')
    if isinstance(steps, list):
        for st in steps:
            sid = st.get('id') or st.get('dir') or 'unknown'
            fin = st.get('finished')
            metrics = st.get('metrics') or {}
            steps_map[sid] = dict(finished=bool(fin), metrics=metrics)
            if fin is False:
                errs.append(f'summary.json step {sid} not finished')
            for mk, mv in metrics.items():
                if isinstance(mv, (int, float)) and ('error' in mk.lower() or 'violation' in mk.lower()) and mv != 0:
                    errs.append(f'summary.json step {sid} non-zero metric {mk}={mv}')
    return steps_map, errs


def check_lyrdb_gz(rel_dir: Path):
    """Verify every *.lyrdb.gz in rel_dir contains zero <item> entries."""
    errs = []
    counts = {}
    for gz in sorted(rel_dir.glob('*.lyrdb.gz')):
        n = 0
        try:
            with gzip.open(gz, 'rt', errors='replace') as fh:
                for ln in fh:
                    if '<item>' in ln:
                        n += ln.count('<item>')
        except Exception as e:
            errs.append(f'unreadable {gz.name}: {e}')
            continue
        counts[gz.name] = n
        if n != 0:
            errs.append(f'{gz.name} has {n} violation items (expected 0)')
    return counts, errs


def check_gds_readable(rel_dir: Path, skip_docker: bool = False):
    gds = rel_dir / 'pt_chip_top.gds'
    oas = rel_dir / 'precheck_out.oas'
    if skip_docker:
        return dict(top='pt_chip_top', bbox_um=[0, 0, 3880, 5070], oas_ok=oas.exists())
    uid_gid = f'{os.getuid()}:{os.getgid()}'
    code = """
import json, pathlib, klayout.db as db
ly = db.Layout()
ly.read('/r/pt_chip_top.gds')
top = ly.cell('pt_chip_top')
assert top is not None, 'missing pt_chip_top'
b = top.bbox().to_dtype(ly.dbu)
assert b.width() > 3000 and b.height() > 4000, f'unexpected die bbox {b}'
oas_ok = None
if pathlib.Path('/r/precheck_out.oas').exists():
    lo = db.Layout()
    lo.read('/r/precheck_out.oas')
    ot = lo.cell('pt_chip_top')
    assert ot is not None, 'oas missing pt_chip_top'
    oas_ok = True
print('GDSCHK ' + json.dumps({'top': top.name, 'w_um': round(b.width(), 2), 'h_um': round(b.height(), 2), 'cells': ly.cells(), 'oas_ok': oas_ok}))
"""
    res = subprocess.run(
        ['docker', 'run', '--rm', '--cpus', '1', '-e', 'OMP_NUM_THREADS=1', '--network', 'none',
         '--user', uid_gid, '-v', f'{rel_dir.resolve()}:/r:ro',
         '--entrypoint', 'python3', ANALOG_IMAGE, '-c', code],
        capture_output=True, text=True, timeout=300,
    )
    if res.returncode != 0:
        raise RuntimeError(f'GDS read check failed (rc={res.returncode}): {res.stderr.strip() or res.stdout.strip()}')
    line = next((l for l in res.stdout.splitlines() if l.startswith('GDSCHK ')), None)
    if not line:
        raise RuntimeError(f'GDS read check missing GDSCHK output: {res.stdout}')
    return json.loads(line[len('GDSCHK '):])


def verify_bundle(rel_dir: Path, *, baseline_dir: Path = None, reg_path: Path = None,
                  allow_dirty_source: bool = False, skip_docker: bool = False):
    rel_dir = rel_dir.resolve()
    errs = []
    ver = rel_dir.name
    chip_dir = rel_dir.parent.name
    if chip_dir not in ('pt_rf', 'pt_wired'):
        errs.append(f'unexpected parent chip dir {chip_dir!r} (expected pt_rf or pt_wired)')

    # 1. GDS + sha256
    gds = rel_dir / 'pt_chip_top.gds'
    sha_f = rel_dir / 'pt_chip_top.gds.sha256'
    got_sha = ''
    if not gds.is_file() or not sha_f.is_file():
        errs.append('missing pt_chip_top.gds or pt_chip_top.gds.sha256')
    else:
        want_sha = sha_f.read_text().strip().split()[0]
        got_sha = sha256_file(gds)
        if got_sha != want_sha:
            errs.append(f'sha256 mismatch: file={got_sha} vs .sha256={want_sha}')

    # 2. exit_code + precheck.log + summary.json + *.lyrdb.gz
    ec_f = rel_dir / 'exit_code'
    plog_f = rel_dir / 'precheck.log'
    sjson_f = rel_dir / 'summary.json'
    if not ec_f.is_file() or ec_f.read_text().strip() != '0':
        errs.append(f'exit_code is not 0 ({ec_f.read_text().strip() if ec_f.is_file() else "missing"})')
    if not plog_f.is_file() or 'Precheck successfully completed' not in plog_f.read_text():
        errs.append('precheck.log missing "Precheck successfully completed"')
    steps_map = {}
    if not sjson_f.is_file():
        errs.append('missing summary.json')
    else:
        steps_map, s_errs = check_summary(sjson_f)
        errs.extend(s_errs)
    lyrdb_counts, lyrdb_errs = check_lyrdb_gz(rel_dir)
    errs.extend(lyrdb_errs)

    # 3. ERRATA.md
    errata_f = rel_dir / 'ERRATA.md'
    errata_rows = []
    if not errata_f.is_file():
        errs.append('missing ERRATA.md')
    else:
        etxt = errata_f.read_text()
        if not etxt.startswith(f'# {chip_dir} {ver}:'):
            errs.append(f'ERRATA.md header does not match "# {chip_dir} {ver}:"')
        errata_rows, e_errs = parse_errata_rows(errata_f)
        errs.extend(e_errs)
        if not errata_rows and not e_errs:
            errs.append('ERRATA.md contains 0 risk-register rows')

    # 4. source.txt + command.txt
    src_f = rel_dir / 'source.txt'
    cmd_f = rel_dir / 'command.txt'
    if not src_f.is_file():
        errs.append('missing source.txt')
    else:
        stxt = src_f.read_text()
        for key in (f'chip {chip_dir}', 'tree ', 'run ', 'precheck ', 'date '):
            if key not in stxt:
                errs.append(f'source.txt missing field {key!r}')
    if not cmd_f.is_file() or not cmd_f.read_text().strip():
        errs.append('missing or empty command.txt')

    # 5. Baseline no-regression check (v1 Gate 4 + clean-main rule)
    baseline_report = None
    if baseline_dir is not None:
        bdir = baseline_dir.resolve()
        b_chip = bdir.parent.name
        if b_chip != chip_dir:
            errs.append(f'baseline chip mismatch: {b_chip!r} vs {chip_dir!r}')
        # Clean-main source check (no uncommitted-*.patch)
        patches = sorted(p.name for p in rel_dir.glob('uncommitted-*.patch'))
        if patches and not allow_dirty_source:
            errs.append(f'uncommitted patches present in release cut: {patches}')
        # Baseline summary.json steps no-regression
        b_sjson = bdir / 'summary.json'
        missing_steps = []
        if not b_sjson.is_file():
            errs.append(f'baseline missing summary.json: {b_sjson}')
        else:
            b_steps, _ = check_summary(b_sjson)
            for sid, info in b_steps.items():
                if info['finished']:
                    cur = steps_map.get(sid)
                    if not cur or not cur['finished']:
                        missing_steps.append(sid)
            if missing_steps:
                errs.append(f'baseline passing steps missing/unfinished in {ver}: {missing_steps}')
        # Baseline ERRATA.md accounting
        b_errata = bdir / 'ERRATA.md'
        dropped_ids, added_ids, unmitigated_drops = [], [], []
        if not b_errata.is_file():
            errs.append(f'baseline missing ERRATA.md: {b_errata}')
        else:
            b_rows, b_e_errs = parse_errata_rows(b_errata)
            if b_e_errs:
                errs.append(f'baseline ERRATA.md parse error: {b_e_errs[0]}')
            else:
                b_ids = {r[0] for r in b_rows}
                c_ids = {r[0] for r in errata_rows}
                dropped_ids = sorted(b_ids - c_ids)
                added_ids = sorted(c_ids - b_ids)
                rp = reg_path if reg_path is not None else (DEFAULT_REG if DEFAULT_REG.is_file() else None)
                if dropped_ids and rp is not None and rp.is_file():
                    reg_st = parse_register_statuses(rp)
                    for did in dropped_ids:
                        st = reg_st.get(did)
                        if st in VALID_STATUS:
                            unmitigated_drops.append(f'{did}({st})')
                    if unmitigated_drops:
                        errs.append(f'ERRATA.md dropped still-open register IDs: {unmitigated_drops}')
        baseline_report = dict(
            baseline=str(bdir),
            uncommitted_patches=patches,
            missing_steps=missing_steps,
            dropped_errata_ids=dropped_ids,
            added_errata_ids=added_ids,
            unmitigated_drops=unmitigated_drops,
        )

    # 6. GDS readable
    gds_info = None
    if not errs and gds.is_file():
        try:
            gds_info = check_gds_readable(rel_dir, skip_docker=skip_docker)
        except Exception as e:
            errs.append(str(e))

    out = dict(ok=not errs, errors=errs, chip=chip_dir, version=ver, path=str(rel_dir),
               sha256=got_sha, errata_rows=len(errata_rows), lyrdb_items=lyrdb_counts, gds_info=gds_info)
    if baseline_report is not None:
        out['baseline_check'] = baseline_report
    return out


def _make_dummy_bundle(d: Path, chip: str, ver: str, errata_lines: list, steps: list = None):
    d.mkdir(parents=True, exist_ok=True)
    (d / 'pt_chip_top.gds').write_bytes(b'dummy-gds-bytes')
    sha = sha256_file(d / 'pt_chip_top.gds')
    (d / 'pt_chip_top.gds.sha256').write_text(f'{sha}  pt_chip_top.gds\n')
    (d / 'exit_code').write_text('0\n')
    (d / 'precheck.log').write_text('... Precheck successfully completed ...\n')
    if steps is None:
        steps = [
            {'id': 'KLayout.Density', 'finished': True, 'metrics': {'klayout__density_error__count': 0}},
            {'id': 'KLayout.DRC', 'finished': True, 'metrics': {'klayout__drc_error__count': 0}},
        ]
    (d / 'summary.json').write_text(json.dumps({'steps': steps}) + '\n')
    with gzip.open(d / '15-klayout-drc-drc.klayout.lyrdb.gz', 'wt') as fh:
        fh.write('<report-database><items></items></report-database>\n')
    (d / 'ERRATA.md').write_text(f'# {chip} {ver}: known errata\n' + '\n'.join(errata_lines) + '\n')
    (d / 'source.txt').write_text(f'chip {chip}\ntree /a commit abc\nrun /b\nprecheck 1.8.1\ndate 2026-11-29T20:00:00Z\n')
    (d / 'command.txt').write_text('release.sh rf /b\n')


def selftest():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        v0 = root / 'pt_rf' / 'v0'
        v1 = root / 'pt_rf' / 'v1'
        reg = root / 'risk-register.md'
        reg.write_text(
            '| ID | Score | Chip | Description | Owner | Status | Mitigation |\n'
            '|---|---|---|---|---|---|---|\n'
            '| LO-11 | 16 | rf | ripple |156.25 - 3 f_ref| | LO | demanded-mitigation | x |\n'
            '| RFR-17 | 12 | rf | filter rework | rf_rx | mitigated | reworked |\n'
        )
        _make_dummy_bundle(v0, 'pt_rf', 'v0', [
            '| 16 | LO-11 | demanded-mitigation | x | y |',
            '| 12 | RFR-17 | open | x | y |',
        ])
        _make_dummy_bundle(v1, 'pt_rf', 'v1', [
            '| 16 | LO-11 | demanded-mitigation | x | y |',
        ])
        # Positive 1: standalone v0
        r_ok = verify_bundle(v0, skip_docker=True)
        assert r_ok['ok'], f'positive v0 failed: {r_ok}'
        # Positive 2: v1 against v0 baseline (RFR-17 mitigated in reg -> cleanly dropped)
        r_v1 = verify_bundle(v1, baseline_dir=v0, reg_path=reg, skip_docker=True)
        assert r_v1['ok'] and r_v1['baseline_check']['dropped_errata_ids'] == ['RFR-17'], f'positive v1 failed: {r_v1}'

        # Neg 1: corrupt GDS byte -> sha256 mismatch
        (v0 / 'pt_chip_top.gds').write_bytes(b'corrupt')
        r = verify_bundle(v0, skip_docker=True)
        assert not r['ok'] and any('sha256' in e for e in r['errors']), r
        (v0 / 'pt_chip_top.gds').write_bytes(b'dummy-gds-bytes')

        # Neg 2: non-zero exit_code
        (v0 / 'exit_code').write_text('1\n')
        r = verify_bundle(v0, skip_docker=True)
        assert not r['ok'] and any('exit_code' in e for e in r['errors']), r
        (v0 / 'exit_code').write_text('0\n')

        # Neg 3: malformed ERRATA row
        (v0 / 'ERRATA.md').write_text('# pt_rf v0: known errata\n| 16 | LO-11 | bad | x | y | z |\n')
        r = verify_bundle(v0, skip_docker=True)
        assert not r['ok'] and any('malformed ERRATA.md' in e for e in r['errors']), r
        (v0 / 'ERRATA.md').write_text(
            '# pt_rf v0: known errata\n| 16 | LO-11 | demanded-mitigation | x | y |\n| 12 | RFR-17 | open | x | y |\n'
        )

        # Neg 4: non-zero summary.json metric
        (v1 / 'summary.json').write_text(json.dumps({'steps': [
            {'id': 'KLayout.Density', 'finished': True, 'metrics': {'klayout__density_error__count': 0}},
            {'id': 'KLayout.DRC', 'finished': True, 'metrics': {'klayout__drc_error__count': 3}},
        ]}))
        r = verify_bundle(v1, baseline_dir=v0, reg_path=reg, skip_docker=True)
        assert not r['ok'] and any('non-zero metric' in e for e in r['errors']), r

        # Neg 5: missing baseline step
        (v1 / 'summary.json').write_text(json.dumps({'steps': [
            {'id': 'KLayout.Density', 'finished': True, 'metrics': {'klayout__density_error__count': 0}},
        ]}))
        r = verify_bundle(v1, baseline_dir=v0, reg_path=reg, skip_docker=True)
        assert not r['ok'] and any('missing/unfinished' in e for e in r['errors']), r
        (v1 / 'summary.json').write_text(json.dumps({'steps': [
            {'id': 'KLayout.Density', 'finished': True, 'metrics': {'klayout__density_error__count': 0}},
            {'id': 'KLayout.DRC', 'finished': True, 'metrics': {'klayout__drc_error__count': 0}},
        ]}))

        # Neg 6: non-empty .lyrdb.gz violation item
        with gzip.open(v1 / '15-klayout-drc-drc.klayout.lyrdb.gz', 'wt') as fh:
            fh.write('<report-database><items><item></item></items></report-database>\n')
        r = verify_bundle(v1, baseline_dir=v0, reg_path=reg, skip_docker=True)
        assert not r['ok'] and any('violation items' in e for e in r['errors']), r
        with gzip.open(v1 / '15-klayout-drc-drc.klayout.lyrdb.gz', 'wt') as fh:
            fh.write('<report-database><items></items></report-database>\n')

        # Neg 7: dropped ERRATA ID still open in register
        (v1 / 'ERRATA.md').write_text('# pt_rf v1: known errata\n| 12 | RFR-17 | open | x | y |\n')
        r = verify_bundle(v1, baseline_dir=v0, reg_path=reg, skip_docker=True)
        assert not r['ok'] and any('still-open' in e and 'LO-11' in e for e in r['errors']), r
        (v1 / 'ERRATA.md').write_text('# pt_rf v1: known errata\n| 16 | LO-11 | demanded-mitigation | x | y |\n')

        # Neg 8: uncommitted patch in v1 bundle
        (v1 / 'uncommitted-svalbard.patch').write_text('diff --git a/x b/x\n')
        r = verify_bundle(v1, baseline_dir=v0, reg_path=reg, skip_docker=True)
        assert not r['ok'] and any('uncommitted patches' in e for e in r['errors']), r

    print('SELFTEST PASS (2 positive + 8 negative controls: sha256, exit_code, ERRATA, metric, step-regression, lyrdb, unmitigated-drop, dirty-patch)')


def main():
    ap = argparse.ArgumentParser(description='Verify a wafer.space shuttle release bundle.')
    ap.add_argument('release_dir', nargs='?', help='Path to release/pt_<chip>/v<N>')
    ap.add_argument('--baseline', help='Baseline release dir (e.g. v0) for no-regression check')
    ap.add_argument('--reg', help='Risk register path (default: spec/risk-register.md)')
    ap.add_argument('--allow-dirty-source', action='store_true', help='Allow uncommitted-*.patch with --baseline')
    ap.add_argument('--selftest', action='store_true', help='Run built-in positive and negative controls')
    args = ap.parse_args()
    if args.selftest:
        selftest()
        sys.exit(0)
    if not args.release_dir:
        ap.error('release_dir is required unless --selftest is given')
    res = verify_bundle(
        Path(args.release_dir),
        baseline_dir=Path(args.baseline) if args.baseline else None,
        reg_path=Path(args.reg) if args.reg else None,
        allow_dirty_source=args.allow_dirty_source,
    )
    print(json.dumps(res, indent=1))
    if res['ok']:
        print(f"READY: {res['chip']} {res['version']} {res['path']} {res['sha256']}")
        sys.exit(0)
    sys.exit(1)


if __name__ == '__main__':
    main()
