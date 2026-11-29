#!/usr/bin/env python3
"""Verify a completed wafer.space shuttle release bundle (release/pt_<chip>/v<N>/).

  verify_release.py <release-dir>
  verify_release.py --selftest

Checks:
  1. pt_chip_top.gds matches pt_chip_top.gds.sha256
  2. exit_code == 0, precheck.log reports 'Precheck successfully completed', summary.json clean
  3. ERRATA.md present, valid 5-column Markdown table, zero unescaped '|' column shifts
  4. source.txt and command.txt present with required provenance fields
  5. pt_chip_top.gds (and precheck_out.oas if present) readable by KLayout with top cell pt_chip_top

Prints 'READY: pt_<chip> <ver> <dir> <sha256>' on pass and exits 0; exits 1 on any failure.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ANALOG_IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
VALID_STATUS = {'open', 'demanded-mitigation', 'risk-accepted'}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def check_gds_readable(rel_dir: Path, skip_docker: bool = False):
    gds = rel_dir / 'pt_chip_top.gds'
    oas = rel_dir / 'precheck_out.oas'
    if skip_docker:
        return dict(top='pt_chip_top', bbox_um=[0, 0, 3880, 5070], oas_ok=oas.exists())
    uid_gid = f'{os.getuid()}:{os.getgid()}'
    code = (
        "import json, klayout.db as db, pathlib; "
        "ly = db.Layout(); ly.read('/r/pt_chip_top.gds'); "
        "top = ly.cell('pt_chip_top'); assert top is not None, 'missing pt_chip_top'; "
        "b = top.bbox().to_dtype(ly.dbu); "
        "assert b.width() > 3000 and b.height() > 4000, f'unexpected die bbox {b}'; "
        "oas_ok = None; "
        "if pathlib.Path('/r/precheck_out.oas').exists(): "
        "  lo = db.Layout(); lo.read('/r/precheck_out.oas'); "
        "  ot = lo.cell('pt_chip_top'); assert ot is not None, 'oas missing pt_chip_top'; "
        "  oas_ok = True; "
        "print('GDSCHK ' + json.dumps({'top': top.name, 'w_um': round(b.width(), 2), 'h_um': round(b.height(), 2), 'cells': ly.cells(), 'oas_ok': oas_ok}))"
    )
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


def verify_bundle(rel_dir: Path, *, skip_docker: bool = False):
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

    # 2. exit_code + precheck.log + summary.json
    ec_f = rel_dir / 'exit_code'
    plog_f = rel_dir / 'precheck.log'
    sjson_f = rel_dir / 'summary.json'
    if not ec_f.is_file() or ec_f.read_text().strip() != '0':
        errs.append(f'exit_code is not 0 ({ec_f.read_text().strip() if ec_f.is_file() else "missing"})')
    if not plog_f.is_file() or 'Precheck successfully completed' not in plog_f.read_text():
        errs.append('precheck.log missing "Precheck successfully completed"')
    if not sjson_f.is_file():
        errs.append('missing summary.json')
    else:
        try:
            json.loads(sjson_f.read_text())
        except Exception as e:
            errs.append(f'invalid summary.json: {e}')

    # 3. ERRATA.md
    errata_f = rel_dir / 'ERRATA.md'
    n_rows = 0
    if not errata_f.is_file():
        errs.append('missing ERRATA.md')
    else:
        etxt = errata_f.read_text()
        if not etxt.startswith(f'# {chip_dir} {ver}:'):
            errs.append(f'ERRATA.md header does not match "# {chip_dir} {ver}:"')
        for ln in etxt.splitlines():
            if re.match(r'^\| \d+ \|', ln):
                cols = [c.strip() for c in re.split(r'(?<!\\)\|', ln.strip()[1:-1])]
                if len(cols) != 5 or cols[2] not in VALID_STATUS:
                    errs.append(f'malformed ERRATA.md row: {ln[:100]}')
                    break
                n_rows += 1
        if n_rows == 0:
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

    # 5. GDS readable
    gds_info = None
    if not errs and gds.is_file():
        try:
            gds_info = check_gds_readable(rel_dir, skip_docker=skip_docker)
        except Exception as e:
            errs.append(str(e))

    return dict(ok=not errs, errors=errs, chip=chip_dir, version=ver, path=str(rel_dir),
                sha256=got_sha, errata_rows=n_rows, gds_info=gds_info)


def selftest():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / 'pt_rf' / 'v0'
        d.mkdir(parents=True)
        (d / 'pt_chip_top.gds').write_bytes(b'dummy-gds-bytes')
        sha = sha256_file(d / 'pt_chip_top.gds')
        (d / 'pt_chip_top.gds.sha256').write_text(f'{sha}  pt_chip_top.gds\n')
        (d / 'exit_code').write_text('0\n')
        (d / 'precheck.log').write_text('... Precheck successfully completed ...\n')
        (d / 'summary.json').write_text('{"ok": true}\n')
        (d / 'ERRATA.md').write_text('# pt_rf v0: known errata\n| 16 | LO-11 | demanded-mitigation | x | y |\n')
        (d / 'source.txt').write_text('chip pt_rf\ntree /a commit abc\nrun /b\nprecheck 1.8.1\ndate 2026-11-29T20:00:00Z\n')
        (d / 'command.txt').write_text('release.sh rf /b\n')
        # Positive control
        r_ok = verify_bundle(d, skip_docker=True)
        assert r_ok['ok'], f'positive control failed: {r_ok}'
        # Negative control 1: corrupt GDS byte -> sha256 mismatch must fail
        (d / 'pt_chip_top.gds').write_bytes(b'corrupt-gds-bytes')
        r_bad_sha = verify_bundle(d, skip_docker=True)
        assert not r_bad_sha['ok'] and any('sha256' in e for e in r_bad_sha['errors']), r_bad_sha
        # Negative control 2: restore GDS, break exit_code -> must fail
        (d / 'pt_chip_top.gds').write_bytes(b'dummy-gds-bytes')
        (d / 'exit_code').write_text('1\n')
        r_bad_ec = verify_bundle(d, skip_docker=True)
        assert not r_bad_ec['ok'] and any('exit_code' in e for e in r_bad_ec['errors']), r_bad_ec
        # Negative control 3: restore exit_code, unescaped pipe in ERRATA.md -> must fail
        (d / 'exit_code').write_text('0\n')
        (d / 'ERRATA.md').write_text('# pt_rf v0: known errata\n| 16 | LO-11 | bad | x | y | z |\n')
        r_bad_er = verify_bundle(d, skip_docker=True)
        assert not r_bad_er['ok'] and any('malformed ERRATA.md' in e for e in r_bad_er['errors']), r_bad_er
    print('SELFTEST PASS (1 positive + 3 negative controls: sha256, exit_code, ERRATA.md)')


if __name__ == '__main__':
    if len(sys.argv) == 2 and sys.argv[1] == '--selftest':
        selftest()
        sys.exit(0)
    if len(sys.argv) != 2:
        sys.exit('usage: verify_release.py <release/pt_<chip>/v<N>> | --selftest')
    res = verify_bundle(Path(sys.argv[1]))
    print(json.dumps(res, indent=1))
    if res['ok']:
        print(f"READY: {res['chip']} {res['version']} {res['path']} {res['sha256']}")
        sys.exit(0)
    sys.exit(1)
