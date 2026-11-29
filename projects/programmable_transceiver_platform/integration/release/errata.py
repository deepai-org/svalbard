#!/usr/bin/env python3
"""Known-errata list for one chip release, generated from spec/risk-register.md.

  errata.py <rf|wired> <version> [--notes notes.md] > ERRATA.md

Every register row for the chip (or 'both') whose status is not mitigated or closed is a known
erratum, sorted by score. --notes prepends a hand-written summary (bring-up rules, the biggest
items). The register stays the single source; this only formats it."""
import re, sys, os, subprocess

chip, ver = sys.argv[1], sys.argv[2]
notes = sys.argv[sys.argv.index('--notes') + 1] if '--notes' in sys.argv else None
here = os.path.dirname(os.path.abspath(__file__))
reg = os.path.join(here, '..', '..', 'spec', 'risk-register.md')
rows = []
for line in open(reg):
    if not re.match(r'\| [A-Z]+-\d', line):
        continue
    c = [x.strip() for x in line.strip().strip('|').split('|')]
    if len(c) < 7:
        continue
    rid, score, chips, risk, block, status, mit = c[:7]
    if chips not in (chip, 'both') or status in ('mitigated', 'closed'):
        continue
    try:
        s = int(score)
    except ValueError:
        s = 0
    rows.append((s, rid, status, risk, mit))
rows.sort(key=lambda r: -r[0])
commit = subprocess.run(['git', '-C', here, 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip()

print(f'# pt_{chip} {ver}: known errata\n')
print(f'Generated from `spec/risk-register.md` at commit {commit}. Every open, demanded-mitigation or risk-accepted '
      f'register row for this chip is listed, highest score first. The register is the source: fix a row there, '
      f'not here.\n')
if notes:
    print(open(notes).read().rstrip() + '\n')
print(f'## All open items ({len(rows)})\n')
print('| Score | ID | Status | Erratum | Mitigation / workaround |')
print('|---|---|---|---|---|')
for s, rid, st, risk, mit in rows:
    print(f'| {s} | {rid} | {st} | {risk} | {mit} |')
