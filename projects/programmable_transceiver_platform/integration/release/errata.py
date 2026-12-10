#!/usr/bin/env python3
"""Known-errata list for one chip release, generated from spec/risk-register.md.

  errata.py <rf|wired> <version> [--notes notes.md] [--reg path/to/risk-register.md] > ERRATA.md

Every register row for the chip (or 'both') whose status is not mitigated or closed is a known
erratum, sorted by score. --notes prepends a hand-written summary (bring-up rules, v0-specific
deficiencies). The register stays the single source; this formats it cleanly and guards against
unescaped '|' characters inside the Risk prose (e.g. '|156.25 - 3 f_ref|' in LO-11)."""
import os
import re
import subprocess
import sys

VALID_STATUS = {'open', 'demanded-mitigation', 'risk-accepted', 'mitigated', 'closed'}


def _arg(flag):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else None


def _esc(text):
    return text.replace('|', '\\|')


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ('rf', 'wired'):
        sys.exit('usage: errata.py <rf|wired> <version> [--notes notes.md] [--reg risk-register.md]')
    chip, ver = sys.argv[1], sys.argv[2]
    notes = _arg('--notes')
    here = os.path.dirname(os.path.abspath(__file__))
    reg = _arg('--reg') or os.path.join(here, '..', '..', 'spec', 'risk-register.md')
    reg_dir = os.path.dirname(os.path.abspath(reg))

    rows = []
    with open(reg) as fh:
        for lineno, line in enumerate(fh, 1):
            if not re.match(r'\| [A-Z]+-[A-Z0-9]', line):
                continue
            c = [x.strip() for x in line.strip().strip('|').split('|')]
            if len(c) < 7:
                continue
            # Anchor status column from the right so any unescaped '|' in Risk prose does not shift columns
            st_idx = next((k for k in range(len(c) - 1, 3, -1) if c[k] in VALID_STATUS), None)
            if st_idx is None:
                raise ValueError(f'{reg}:{lineno}: no valid status column found in {c[:8]}')
            rid, score, chips = c[0], c[1], c[2]
            risk = ' | '.join(c[3:st_idx - 1])
            status = c[st_idx]
            mit = c[st_idx + 1] if st_idx + 1 < len(c) else ''
            if chips not in (chip, 'both') or status in ('mitigated', 'closed'):
                continue
            try:
                s = int(score)
            except ValueError:
                s = 0
            rows.append((s, rid, status, risk, mit))

    rows.sort(key=lambda r: (-r[0], r[1]))
    commit = subprocess.run(['git', '-C', reg_dir, 'rev-parse', '--short', 'HEAD'],
                            capture_output=True, text=True).stdout.strip()

    print(f'# pt_{chip} {ver}: known errata\n')
    print(f'Generated from `spec/risk-register.md` at commit `{commit}`. Every `open`, `demanded-mitigation`, '
          f'or `risk-accepted` register row for this chip is listed, highest score first. The register is the '
          f'single source of truth; release-specific assembly/macro state is summarised below.\n')
    if notes:
        print(open(notes).read().rstrip() + '\n')
    print(f'## All open risk-register items ({len(rows)})\n')
    print('| Score | ID | Status | Erratum | Mitigation / workaround |')
    print('|---|---|---|---|---|')
    for s, rid, st, risk, mit in rows:
        print(f'| {s} | {_esc(rid)} | {st} | {_esc(risk)} | {_esc(mit)} |')
    # ledger check (no orphaned requirement rows): same build_ledger as verify_release, no release dir
    import tempfile, pathlib
    sys.path.insert(0, here)
    import verify_release as vr
    with tempfile.TemporaryDirectory() as td:
        _, _, _, errs = vr.build_ledger(chip, pathlib.Path(reg_dir), pathlib.Path(td), {r[1].split()[0] for r in rows},
                                        vr.parse_register_entries(open(reg).read()), {})
    if errs:
        sys.stderr.write('errata.py: ledger errors\n' + '\n'.join(errs) + '\n')
        sys.exit(1)


if __name__ == '__main__':
    main()
