#!/usr/bin/env python3
"""Verify a completed wafer.space shuttle release bundle (release/pt_<chip>/v<N>/).

  verify_release.py <release-dir> [--baseline <v0-dir>] [--write-ledger]
                    [--spec-dir <spec-dir>] [--reg <risk-register.md>]
                    [--allow-dirty-source] [--allow-no-chip-smoke]
  verify_release.py --selftest

Checks:
  1. pt_chip_top.gds matches pt_chip_top.gds.sha256
  2. exit_code == 0, precheck.log reports 'Precheck successfully completed',
     summary.json has all steps finished with 0 error/violation metrics,
     and all *.lyrdb.gz reports have 0 <item> entries
  3. chip_smoke-summary.json present (layout mode), pass == true, selftest == true,
     faults_by_check empty, and gds_sha256 matches source.txt run:chip/pt_chip_top.gds
  4. ERRATA.md present, valid 5-column Markdown table, zero unescaped '|' column shifts
  5. source.txt and command.txt present with required provenance fields
  6. Requirements ledger (no-drift rule): reads spec/interface-requirements.md,
     spec/performance-requirements.json, spec/risk-register.md and spec/tapeout-readiness.json;
     classifies every requirement ID for this chip as:
       - pass    (status == 'meets', evidence files exist, and embedded block GDS hash matches
                  shipped masters.json when present)
       - erratum (linked to an open risk-register ID in ERRATA.md; also catches stale-hash meets
                  rows if MOD-05 is open, else fails)
       - retired (explicit status == 'retired' with non-empty reason)
     Fails if any requirement has none of the above (or retired without reason).
     Includes 'chip_smoke (layout) pass|FAIL' in LEDGER.md.
     With --write-ledger, writes <release-dir>/LEDGER.md.
  7. With --baseline <v0-dir> (no-regression & requirement-set guard):
     - Requirement-set guard: fails if any requirement ID present in baseline is missing now,
       unless explicitly retired with reason.
     - Regression guard: fails on any pass -> fail / missing check across precheck steps,
       chip_smoke (v0 baselines without chip_smoke-summary.json treated as not-run),
       requirement pass statuses, and tapeout-readiness.json block checks, unless explicitly
       retired with reason.
     - ERRATA.md accounting: fails if any baseline ERRATA ID vanished while still open in register.
     - Route regression (route_regress.py): per-net R / Metal1 / single-cut vs the baseline DEF, 10 % alarm,
       0 -> positive flagged, missing metric fails; waivers in <release-dir>/route_waivers.txt.
     - Clean-main rule: fails if uncommitted-*.patch exists (unless --allow-dirty-source).
  8. pt_chip_top.gds (and precheck_out.oas if present) readable by KLayout with top cell pt_chip_top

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

ANALOG_IMAGE = os.environ.get('KL_IMAGE', 'sha256:490e0fc74972de2e995f1fd70e4ae3ed7f4a7457e1d922a999e270d7ec0460d7')   # KL_IMAGE as in signoff/env.sh (the sha image was pruned 2026-12-09)
VALID_STATUS = {'open', 'demanded-mitigation', 'risk-accepted'}
ALL_REG_STATUS = VALID_STATUS | {'mitigated', 'closed', 'superseded', 'retired', 'not-applicable'}
DEFAULT_SPEC_DIR = Path(__file__).resolve().parents[2] / 'spec'
ID_RE = re.compile(r'^[A-Z][A-Z0-9]*-\d+[a-z]?')
IR_ID_RE = re.compile(r'^\| ((?:WR|RF|HL)-[A-Z0-9-]+) \|', re.M)
RISK_REF_RE = re.compile(r'\b([A-Z]{2,4}-\d+[a-z]?)\b')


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


def chip_for_req_id(req_id: str) -> str:
    if req_id.startswith('RF-') or req_id.endswith('-RF'):
        return 'rf'
    if req_id.startswith('WR-') or req_id.endswith('-WIRED'):
        return 'wired'
    return 'both'


def req_applies(req_chip: str, chip_short: str) -> bool:
    return req_chip == 'both' or req_chip == chip_short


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


def parse_register_entries(reg_text: str) -> dict:
    """Parse spec/risk-register.md into {norm_id: {'status': str, 'reason': str, 'chip': str}}."""
    out = {}
    for ln in reg_text.splitlines():
        if not ln.startswith('|') or ln.startswith('|---') or ln.startswith('| ID '):
            continue
        raw_cols = [c.strip() for c in ln.strip()[1:-1].split('|')]
        if len(raw_cols) < 6:
            continue
        rid = norm_id(raw_cols[0])
        if not ID_RE.match(rid):
            continue
        chip = raw_cols[2] if raw_cols[2] in ('rf', 'wired', 'both') else 'both'
        status = None
        st_idx = None
        for idx in range(len(raw_cols) - 1, 1, -1):
            if raw_cols[idx] in ALL_REG_STATUS:
                status = raw_cols[idx]
                st_idx = idx
                break
        if status is not None:
            reason = ' | '.join(raw_cols[st_idx + 1:]).strip()
            out[rid] = dict(status=status, reason=reason, chip=chip)
    return out


def parse_interface_req_ids(ir_text: str) -> dict:
    """Return {req_id: {'chip': rf|wired|both, 'retired': bool, 'reason': str}} from interface-requirements.md."""
    out = {}
    for ln in ir_text.splitlines():
        m = re.match(r'^\| ((?:WR|RF|HL)-[A-Z0-9-]+) \|', ln)
        if not m:
            continue
        rid = m.group(1)
        retired = bool(re.search(r'\bretired\b', ln, re.I))
        reason = ''
        if retired:
            cols = [c.strip() for c in ln.strip()[1:-1].split('|')]
            reason = cols[-1] if cols else ''
        out[rid] = dict(chip=chip_for_req_id(rid), retired=retired, reason=reason)
    return out


def load_shipped_masters(rel_dir: Path) -> dict:
    """Read masters.json from the run dir recorded in source.txt (if available) -> {block_key: sha16}."""
    src_f = rel_dir / 'source.txt'
    if not src_f.is_file():
        return {}
    run_dir = None
    for ln in src_f.read_text().splitlines():
        if ln.startswith('run '):
            run_dir = Path(ln[4:].strip())
            break
    if not run_dir or not (run_dir / 'masters.json').is_file():
        return {}
    try:
        m = json.loads((run_dir / 'masters.json').read_text())
    except Exception:
        return {}
    out = {}
    for k, v in m.items():
        if isinstance(v, dict) and v.get('sha'):
            sha = str(v['sha']).replace('sha256:', '').lower()
            out[k] = sha
            if k.startswith('pt_'):
                out[k[3:]] = sha
    return out


def check_evidence_hashes(ev_paths: list, proj_root: Path, shipped_masters: dict):
    """Verify every evidence path exists and any embedded block gds_sha256 matches shipped_masters."""
    missing = []
    mismatches = []
    matched = []
    for rel in ev_paths:
        p = (proj_root / rel).resolve()
        if not p.is_file():
            missing.append(rel)
            continue
        if p.suffix == '.json' and shipped_masters:
            try:
                d = json.loads(p.read_text())
            except Exception:
                continue
            blk = d.get('block') or d.get('cell') or ''
            gsha = d.get('gds_sha256') or ''
            if isinstance(gsha, str):
                gsha = gsha.replace('sha256:', '').lower()
            if blk and len(gsha) >= 12 and blk in shipped_masters:
                ship = shipped_masters[blk]
                n = min(len(gsha), len(ship))
                if gsha[:n] == ship[:n]:
                    matched.append(f'{blk}:{ship[:12]}')
                else:
                    mismatches.append(f'{blk}({gsha[:8]}!={ship[:8]})')
    return missing, mismatches, matched


def map_req_to_errata(req_id: str, pr_row: dict, open_errata_ids: set, reg_entries: dict) -> list:
    """Resolve covering open risk-register IDs for a non-passing requirement.

    Requires an explicit open risk-register ID on the requirement row (`risk_ids`, `erratum`,
    or an explicit risk ID in `basis`/`primary_fix`/`owner`/`requirement`). No domain-prefix
    or MOD-00 auto-excusal fallback (INT-41).
    """
    hits = []
    if pr_row:
        # 1. Explicit risk_ids / erratum field on row
        for key in ('risk_ids', 'erratum'):
            val = pr_row.get(key)
            if isinstance(val, str) and val.strip():
                nid = norm_id(val)
                if nid in open_errata_ids:
                    hits.append(nid)
            elif isinstance(val, list):
                for item in val:
                    nid = norm_id(str(item))
                    if nid in open_errata_ids:
                        hits.append(nid)
        # 2. Explicit risk IDs mentioned in text fields
        blob = ' '.join(str(pr_row.get(k, '')) for k in ('basis', 'primary_fix', 'owner', 'requirement'))
        for m in RISK_REF_RE.findall(blob):
            if m in open_errata_ids and m not in hits:
                hits.append(m)
    return sorted(set(hits))


def parse_source_run_gds_sha(rel_dir: Path) -> str:
    """Read 'run:chip/pt_chip_top.gds <sha64>' from source.txt (empty string if absent)."""
    src_f = rel_dir / 'source.txt'
    if not src_f.is_file():
        return ''
    for ln in src_f.read_text().splitlines():
        if ln.startswith('run:chip/pt_chip_top.gds '):
            parts = ln.split()
            if len(parts) >= 2:
                return parts[1].strip().lower()
    return ''


def check_lvs_signoff(rel_dir: Path, chip_short: str, run_gds_sha: str) -> list:
    """lvs.json (top LVS by name) and signoff.json of the run the release came from, copied in by release.sh."""
    errs = []
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'assembly'))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import lvs_short_gate as LSG
    lf, sf = rel_dir / 'lvs.json', rel_dir / 'signoff.json'
    if not lf.is_file():
        errs.append('missing lvs.json (top LVS by name of the run)')
    else:
        try:
            probs = LSG.problems(json.loads(lf.read_text()), LSG.allowed(chip_short))
        except Exception as e:
            probs = [f'unreadable: {e}']
        errs.extend(f'lvs.json: {p}' for p in probs)
    if not sf.is_file():
        errs.append('missing signoff.json')
    else:
        try:
            sd = json.loads(sf.read_text())
        except Exception as e:
            return errs + [f'invalid signoff.json: {e}']
        if sd.get('pass_') is not True:
            errs.append('signoff.json pass_ is not true: ' + ', '.join(f"{r.get('check')} {r.get('status')}" for r in sd.get('checks', []) if r.get('status') not in ('pass', 'info', 'absent')))
        if sd.get('collect_only'):
            errs.append('signoff.json is --collect-only')
        if run_gds_sha and str(sd.get('gds_sha256', '')).lower() != run_gds_sha:
            errs.append(f"signoff.json gds_sha256 {str(sd.get('gds_sha256'))[:12]} != source.txt run:chip/pt_chip_top.gds {run_gds_sha[:12]}")
    return errs



def check_chip_smoke(rel_dir: Path, expected_gds_sha: str, required: bool = True):
    """Validate chip_smoke-summary.json (layout mode). Returns (info_dict, errors_list)."""
    cs_f = rel_dir / 'chip_smoke-summary.json'
    if not cs_f.is_file():
        if required:
            return dict(present=False, state='FAIL', detail='missing chip_smoke-summary.json'), ['missing chip_smoke-summary.json']
        return dict(present=False, state='not-run', detail='not run in baseline'), []
    try:
        data = json.loads(cs_f.read_text())
    except Exception as e:
        msg = f'invalid chip_smoke-summary.json: {e}'
        return dict(present=True, state='FAIL', detail=msg), [msg]

    errs = []
    if data.get('pass') is not True:
        errs.append(f"chip_smoke pass is not true ({data.get('pass')!r})")
    if data.get('selftest') is not True:
        errs.append(f"chip_smoke selftest is not true ({data.get('selftest')!r})")
    mode = data.get('mode')
    if mode != 'layout':
        errs.append(f'chip_smoke mode is not "layout" ({mode!r})')
    faults = data.get('faults_by_check')
    if not isinstance(faults, dict) or len(faults) != 0:
        errs.append(f'chip_smoke faults_by_check non-empty: {faults!r}')
    gsha = str(data.get('gds_sha256') or '').strip().lower()
    if expected_gds_sha:
        if gsha != expected_gds_sha:
            errs.append(
                f'chip_smoke gds_sha256 mismatch: {gsha[:12] or "missing"} != source.txt run:chip/pt_chip_top.gds {expected_gds_sha[:12]}'
            )
    elif len(gsha) != 64:
        errs.append(f'chip_smoke gds_sha256 missing or invalid ({gsha!r})')

    msha = str(data.get('macro_sha') or '').strip()
    state = 'pass' if not errs else 'FAIL'
    if not errs:
        detail = f'gds={gsha[:12]} macro={msha[:12] or "-"} selftest=pass faults=0'
    else:
        detail = '; '.join(errs)
    info = dict(
        present=True,
        state=state,
        mode=mode,
        passed=data.get('pass') is True,
        selftest=data.get('selftest') is True,
        faults_by_check=faults if isinstance(faults, dict) else {},
        gds_sha256=gsha,
        macro_sha=msha,
        detail=detail,
    )
    return info, errs


def build_ledger(chip_short: str, spec_dir: Path, rel_dir: Path, errata_ids: set,
                 reg_entries: dict, shipped_masters: dict, chip_smoke_info: dict = None):
    """Build requirements ledger & tapeout-readiness block-check snapshot.
    Returns (ledger_rows, block_checks, ledger_md_text, errors).
    """
    errs = []
    proj_root = spec_dir.parent
    ir_f = spec_dir / 'interface-requirements.md'
    pr_f = spec_dir / 'performance-requirements.json'
    tr_f = spec_dir / 'tapeout-readiness.json'

    ir_map = parse_interface_req_ids(ir_f.read_text()) if ir_f.is_file() else {}
    pr_rows = {}
    if pr_f.is_file():
        pr_data = json.loads(pr_f.read_text())
        for r in pr_data.get('rows', []):
            pr_rows[r['id']] = r

    all_ids = sorted(set(ir_map.keys()) | set(pr_rows.keys()))
    ledger_rows = []
    for rid in all_ids:
        pr_r = pr_rows.get(rid)
        ir_r = ir_map.get(rid)
        rchip = pr_r.get('chip') if pr_r else ir_r['chip']
        if not req_applies(rchip, chip_short):
            continue

        # Explicit retirement check (either in PR row, IR row, or register)
        pr_status = (pr_r or {}).get('status', '')
        retired_reason = (pr_r or {}).get('retired_reason') or (pr_r or {}).get('reason') or ''
        if pr_status == 'retired' or (ir_r and ir_r['retired']):
            reason = retired_reason.strip() or (ir_r['reason'].strip() if ir_r else '')
            if not reason:
                errs.append(f'ledger {rid}: retired without reason')
                ledger_rows.append(dict(id=rid, state='FAIL', detail='retired without reason'))
            else:
                ledger_rows.append(dict(id=rid, state='retired', detail=reason))
            continue

        if pr_r and pr_status == 'meets':
            ev = pr_r.get('evidence') or []
            missing, mismatches, matched = check_evidence_hashes(ev, proj_root, shipped_masters)
            if missing:
                errs.append(f'ledger {rid}: meets with missing evidence {missing}')
                ledger_rows.append(dict(id=rid, state='FAIL', detail=f'missing evidence: {missing}'))
            elif mismatches:
                if 'MOD-05' in errata_ids:
                    ledger_rows.append(dict(id=rid, state='erratum',
                                            detail=f'MOD-05 (stale evidence hash: {", ".join(mismatches)})'))
                else:
                    errs.append(f'ledger {rid}: stale evidence hash {mismatches} (MOD-05 not in ERRATA.md)')
                    ledger_rows.append(dict(id=rid, state='FAIL', detail=f'stale hash: {mismatches}'))
            elif not matched or pr_r.get('coverage') != 'full':
                # v8 Item 1b: pass needs evidence tied to the shipped geometry (a block GDS sha in the
                # evidence that matches masters.json) and full criterion coverage; otherwise it stays an erratum
                why = 'evidence not tied to shipped geometry' if not matched else f"coverage {pr_r.get('coverage')}"
                cov = map_req_to_errata(rid, pr_r, errata_ids, reg_entries)
                if cov:
                    ledger_rows.append(dict(id=rid, state='erratum', detail=f'{", ".join(cov)} (meets claimed; {why})'))
                else:
                    errs.append(f'ledger {rid}: meets claimed but {why}, and no ERRATA coverage')
                    ledger_rows.append(dict(id=rid, state='FAIL', detail=f'incomplete evidence: {why}'))
            else:
                ledger_rows.append(dict(id=rid, state='pass', detail=', '.join(matched)))
            continue

        # Otherwise must be covered by an open risk-register ID in ERRATA.md
        cov = map_req_to_errata(rid, pr_r, errata_ids, reg_entries)
        if cov:
            src_st = pr_status if pr_r else 'ir-untracked'
            ledger_rows.append(dict(id=rid, state='erratum', detail=f'{", ".join(cov)} ({src_st})'))
        else:
            errs.append(f'ledger {rid}: neither pass nor erratum nor retired')
            ledger_rows.append(dict(id=rid, state='FAIL', detail='no pass evidence and no ERRATA coverage'))

    # Snapshot tapeout-readiness.json block checks
    block_checks = {}
    if tr_f.is_file():
        tr = json.loads(tr_f.read_text())
        for grp in ('core_blocks', 'chain_blocks'):
            for bname, binfo in sorted((tr.get(grp) or {}).items()):
                for tname, tinfo in sorted((binfo.get('tests') or {}).items()):
                    if isinstance(tinfo, dict) and 'state' in tinfo:
                        block_checks[f'{bname}.{tname}'] = dict(
                            state=str(tinfo['state']),
                            reason=str(tinfo.get('retired_reason') or tinfo.get('note') or ''),
                        )

    # Render LEDGER.md
    cnt = {s: sum(r['state'] == s for r in ledger_rows) for s in ('pass', 'erratum', 'retired', 'FAIL')}
    cs_state = (chip_smoke_info or {}).get('state', 'not-run')
    cs_detail = ((chip_smoke_info or {}).get('detail') or '').replace('|', '\\|')
    lines = [
        f'# pt_{chip_short} {rel_dir.name}: requirements ledger',
        '',
        'Generated by `integration/release/verify_release.py` from `spec/interface-requirements.md`, '
        '`spec/performance-requirements.json`, `spec/risk-register.md`, and `spec/tapeout-readiness.json`.',
        '',
        f"Summary: pass {cnt['pass']}, erratum {cnt['erratum']}, retired {cnt['retired']}, fail {cnt['FAIL']} "
        f"(total {len(ledger_rows)} requirements; {len(block_checks)} block checks; chip_smoke (layout) {cs_state}).",
        '',
        '## Chip-level checks',
        '',
        '| Check | State | Detail |',
        '|---|---|---|',
        f'| chip_smoke (layout) | {cs_state} | {cs_detail} |',
        '',
        '## Requirements',
        '',
        '| ID | State | Evidence / Erratum / Reason |',
        '|---|---|---|',
    ]
    for r in ledger_rows:
        det = r['detail'].replace('|', '\\|')
        lines.append(f"| {r['id']} | {r['state']} | {det} |")
    lines += [
        '',
        '## Block readiness checks (`tapeout-readiness.json`)',
        '',
        '| Check | State |',
        '|---|---|',
    ]
    for ck, info in sorted(block_checks.items()):
        lines.append(f"| {ck} | {info['state']} |")

    return ledger_rows, block_checks, '\n'.join(lines) + '\n', errs


def load_baseline_ledger(baseline_dir: Path, chip_short: str):
    """Load baseline requirement states and block checks from baseline/LEDGER.md or git history via source.txt."""
    req_states = {}
    blk_states = {}
    ldg = baseline_dir / 'LEDGER.md'
    if ldg.is_file():
        sec = None
        for ln in ldg.read_text().splitlines():
            if ln.startswith('## Requirements'):
                sec = 'req'
            elif ln.startswith('## Block readiness'):
                sec = 'blk'
            elif ln.startswith('|') and not ln.startswith('|---') and not ln.startswith('| ID ') and not ln.startswith('| Check '):
                cols = [c.strip() for c in re.split(r'(?<!\\)\|', ln.strip()[1:-1])]
                if sec == 'req' and len(cols) >= 2:
                    req_states[cols[0]] = cols[1]
                elif sec == 'blk' and len(cols) >= 2:
                    blk_states[cols[0]] = cols[1]
        return req_states, blk_states, 'LEDGER.md'

    # Fallback for v0 bundles cut before LEDGER.md existed: read v0's recorded main commit from source.txt
    src_f = baseline_dir / 'source.txt'
    if not src_f.is_file():
        return req_states, blk_states, 'none'
    m = re.search(r'main checkout (\S+) commit ([0-9a-f]+)', src_f.read_text())
    if not m:
        return req_states, blk_states, 'none'
    repo, sha = Path(m.group(1)), m.group(2)
    if not (repo / '.git').exists():
        return req_states, blk_states, 'none'

    def git_show(rel):
        r = subprocess.run(['git', '-C', str(repo), 'show', f'{sha}:{rel}'], capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None

    ir_txt = git_show('projects/programmable_transceiver_platform/spec/interface-requirements.md')
    pr_txt = git_show('projects/programmable_transceiver_platform/spec/performance-requirements.json')
    tr_txt = git_show('projects/programmable_transceiver_platform/spec/tapeout-readiness.json')
    if ir_txt:
        for rid, info in parse_interface_req_ids(ir_txt).items():
            if req_applies(info['chip'], chip_short):
                req_states[rid] = 'retired' if info['retired'] else 'erratum'
    b_masters = load_shipped_masters(baseline_dir)
    proj_root = repo / 'projects' / 'programmable_transceiver_platform'
    if pr_txt:
        try:
            for r in json.loads(pr_txt).get('rows', []):
                if req_applies(r.get('chip', 'both'), chip_short):
                    st = r.get('status')
                    if st == 'meets':
                        missing, mismatches, _ = check_evidence_hashes(r.get('evidence') or [], proj_root, b_masters)
                        req_states[r['id']] = 'pass' if (not missing and not mismatches) else 'erratum'
                    else:
                        req_states[r['id']] = 'retired' if st == 'retired' else 'erratum'
        except Exception:
            pass
    if tr_txt:
        try:
            tr = json.loads(tr_txt)
            for grp in ('core_blocks', 'chain_blocks'):
                for bname, binfo in (tr.get(grp) or {}).items():
                    for tname, tinfo in (binfo.get('tests') or {}).items():
                        if isinstance(tinfo, dict) and 'state' in tinfo:
                            blk_states[f'{bname}.{tname}'] = str(tinfo['state'])
        except Exception:
            pass
    return req_states, blk_states, f'git:{sha[:8]}'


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


def verify_bundle(rel_dir: Path, *, baseline_dir: Path = None, spec_dir: Path = None,
                  reg_path: Path = None, write_ledger: bool = False,
                  allow_dirty_source: bool = False, allow_no_chip_smoke: bool = False,
                  skip_docker: bool = False):
    rel_dir = rel_dir.resolve()
    errs = []
    ver = rel_dir.name
    chip_dir = rel_dir.parent.name
    chip_short = chip_dir[3:] if chip_dir.startswith('pt_') else chip_dir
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
    errata_ids = {r[0] for r in errata_rows}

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
        if ver == 'v9':
            precheck = next((line for line in stxt.splitlines() if line.startswith('precheck ')), '')
            if not (re.search(r'\bgf180mcu-precheck 1\.8\.3\b', precheck) and
                    re.search(r'\bPDK_COMMIT \?= 18519922fbe66f4bb44388c662ab9bb1daa19f53\b', precheck)):
                errs.append('v9 requires precheck 1.8.3 with shuttle PDK 18519922 in source.txt')
    if not cmd_f.is_file() or not cmd_f.read_text().strip():
        errs.append('missing or empty command.txt')

    # 4b. chip_smoke (layout mode)
    run_gds_sha = parse_source_run_gds_sha(rel_dir)
    chip_smoke_info, cs_errs = check_chip_smoke(rel_dir, run_gds_sha, required=not allow_no_chip_smoke)
    errs.extend(cs_errs)

    # 4c. top LVS by name + signoff of the released run (INT-41): lvs.json judged by assembly/lvs_short_gate.py,
    #     signoff.json pass_ on the same unfilled GDS sha as source.txt
    errs.extend(check_lvs_signoff(rel_dir, chip_short, run_gds_sha))

    # 5. Requirements ledger (no-drift rule)
    sdir = spec_dir.resolve() if spec_dir else (DEFAULT_SPEC_DIR if DEFAULT_SPEC_DIR.is_dir() else None)
    rp = reg_path.resolve() if reg_path else ((sdir / 'risk-register.md') if sdir and (sdir / 'risk-register.md').is_file() else None)
    reg_entries = parse_register_entries(rp.read_text()) if rp and rp.is_file() else {}
    shipped_masters = load_shipped_masters(rel_dir)
    ledger_summary = None
    cur_req_states = {}
    cur_blk_checks = {}
    if sdir and ((sdir / 'performance-requirements.json').is_file() or (sdir / 'interface-requirements.md').is_file()):
        l_rows, cur_blk_checks, l_md, l_errs = build_ledger(
            chip_short, sdir, rel_dir, errata_ids, reg_entries, shipped_masters,
            chip_smoke_info=chip_smoke_info,
        )
        errs.extend(l_errs)
        cur_req_states = {r['id']: r['state'] for r in l_rows}
        if write_ledger:
            (rel_dir / 'LEDGER.md').write_text(l_md)
        ledger_summary = {
            'total': len(l_rows),
            'pass': sum(r['state'] == 'pass' for r in l_rows),
            'erratum': sum(r['state'] == 'erratum' for r in l_rows),
            'retired': sum(r['state'] == 'retired' for r in l_rows),
            'fail': sum(r['state'] == 'FAIL' for r in l_rows),
            'block_checks': len(cur_blk_checks),
            'written': write_ledger,
        }

    # 6. Baseline no-regression & requirement-set guard
    baseline_report = None
    if baseline_dir is not None:
        bdir = baseline_dir.resolve()
        b_chip = bdir.parent.name
        if b_chip != chip_dir:
            errs.append(f'baseline chip mismatch: {b_chip!r} vs {chip_dir!r}')
        # Clean-main source check
        patches = sorted(p.name for p in rel_dir.glob('uncommitted-*.patch'))
        if patches and not allow_dirty_source:
            errs.append(f'uncommitted patches present in release cut: {patches}')
        # Precheck step regression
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
        # ERRATA.md accounting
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
                dropped_ids = sorted(b_ids - errata_ids)
                added_ids = sorted(errata_ids - b_ids)
                if dropped_ids and reg_entries:
                    for did in dropped_ids:
                        ent = reg_entries.get(did)
                        if ent and not req_applies(ent.get('chip', 'both'), chip_short):
                            continue
                        if ent and ent['status'] in VALID_STATUS:
                            unmitigated_drops.append(f"{did}({ent['status']})")
                        elif ent and ent['status'] == 'retired' and not ent['reason']:
                            unmitigated_drops.append(f'{did}(retired-no-reason)')
                    if unmitigated_drops:
                        errs.append(f'ERRATA.md dropped still-open register IDs: {unmitigated_drops}')

        # Requirement-set guard + pass->fail regression (requirements & block checks)
        b_reqs, b_blks, b_src = load_baseline_ledger(bdir, chip_short)
        missing_reqs, req_regressions, blk_regressions = [], [], []
        pr_rows_cur = {}
        if sdir and (sdir / 'performance-requirements.json').is_file():
            pr_rows_cur = {r['id']: r for r in json.loads((sdir / 'performance-requirements.json').read_text()).get('rows', [])}
        if cur_req_states and b_reqs:
            for rid, bst in sorted(b_reqs.items()):
                if rid not in cur_req_states:
                    # Missing from current requirement tables unless explicitly retired in register with reason
                    reg_ent = reg_entries.get(rid)
                    if not (reg_ent and reg_ent['status'] == 'retired' and reg_ent['reason']):
                        missing_reqs.append(rid)
                else:
                    cst = cur_req_states[rid]
                    if bst == 'pass' and cst not in ('pass', 'retired'):
                        # v8 Item 1b: a deliberate correction names its reason in the requirement row
                        if not ((pr_rows_cur.get(rid) or {}).get('downgrade_reason') or '').strip():
                            req_regressions.append(f'{rid}({bst}->{cst})')
            if missing_reqs:
                errs.append(f'baseline requirement IDs missing without retirement: {missing_reqs}')
            if req_regressions:
                errs.append(f'requirement pass->non-pass regressions: {req_regressions}')

        if cur_blk_checks and b_blks:
            for ck, bst in sorted(b_blks.items()):
                if bst != 'pass':
                    continue
                cur = cur_blk_checks.get(ck)
                if cur is None:
                    blk_regressions.append(f'{ck}(pass->missing)')
                elif cur['state'] == 'retired':
                    if not cur['reason']:
                        blk_regressions.append(f'{ck}(retired-no-reason)')
                elif cur['state'] != 'pass':
                    blk_regressions.append(f"{ck}(pass->{cur['state']})")
            if blk_regressions:
                errs.append(f'block check pass->fail/missing regressions: {blk_regressions}')

        # v8 Item 1a: protected-net routing regression (R, Metal1, single cuts per net vs the SHA-pinned baseline DEF)
        import route_regress
        wf = rel_dir / 'route_waivers.txt'
        legacy_version = re.fullmatch(r'v[0-6]', bdir.name)
        if legacy_version and route_regress.source_run(bdir)[1] is None:
            rr = dict(ok=True, errors=[], alarms=[], waived=[], missing=[], reported=[], state='not-run (baseline has no routed DEF sha)')
        else:
            rr = route_regress.run(str(rel_dir), str(bdir), chip_short, str(wf) if wf.is_file() else None)
        for e in rr['errors']:
            errs.append(f'route regress: {e}')
        if rr['missing'] or rr['alarms']:
            errs.append(f"route regress vs baseline: alarms {rr['alarms']} missing {rr['missing']}")
        (rel_dir / 'route_regress.json').write_text(json.dumps(rr, indent=1)) if write_ledger else None

        # chip_smoke baseline regression check (v0 bundles without chip_smoke-summary.json are 'not-run', not a failure)
        b_cs_info, _ = check_chip_smoke(bdir, parse_source_run_gds_sha(bdir), required=False)
        cs_regression = None
        if b_cs_info['state'] == 'pass' and chip_smoke_info['state'] != 'pass':
            cs_regression = f"chip_smoke(pass->{chip_smoke_info['state']})"
            errs.append(f'chip_smoke regression vs baseline: {cs_regression}')

        baseline_report = dict(
            baseline=str(bdir),
            baseline_ledger_source=b_src,
            baseline_chip_smoke=b_cs_info['state'],
            chip_smoke_regression=cs_regression,
            route_regress=rr,
            uncommitted_patches=patches,
            missing_steps=missing_steps,
            dropped_errata_ids=dropped_ids,
            added_errata_ids=added_ids,
            unmitigated_drops=unmitigated_drops,
            missing_reqs=missing_reqs,
            req_regressions=req_regressions,
            block_check_regressions=blk_regressions,
        )

    # 7. GDS readable
    gds_info = None
    if not errs and gds.is_file():
        try:
            gds_info = check_gds_readable(rel_dir, skip_docker=skip_docker)
        except Exception as e:
            errs.append(str(e))

    out = dict(ok=not errs, errors=errs, chip=chip_dir, version=ver, path=str(rel_dir),
               sha256=got_sha, errata_rows=len(errata_rows), lyrdb_items=lyrdb_counts,
               chip_smoke=chip_smoke_info, gds_info=gds_info)
    if ledger_summary is not None:
        out['ledger'] = ledger_summary
    if baseline_report is not None:
        out['baseline_check'] = baseline_report
    return out


def _make_dummy_bundle(d: Path, chip: str, ver: str, errata_lines: list, run_dir: Path,
                       steps: list = None, with_chip_smoke: bool = True):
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
    run_gds_sha = '1' * 64
    (d / 'source.txt').write_text(
        f'chip {chip}\ntree /a commit abc\nrun {run_dir}\n'
        f'run:chip/pt_chip_top.gds {run_gds_sha}\nprecheck 1.8.1\ndate 2026-11-29T20:00:00Z\n'
    )
    (d / 'command.txt').write_text(f'release.sh {chip[3:]} {run_dir}\n')
    (d / 'lvs.json').write_text(json.dumps({'by_name': {'match': 1}, 'findings': [], 'layout_nets_on_no_reference_net': []}) + '\n')
    (d / 'signoff.json').write_text(json.dumps({'pass_': True, 'collect_only': False, 'gds_sha256': run_gds_sha, 'checks': []}) + '\n')
    if with_chip_smoke:
        (d / 'chip_smoke-summary.json').write_text(json.dumps({
            'mode': 'layout',
            'chip': chip[3:],
            'pass': True,
            'selftest': True,
            'faults_by_check': {},
            'gds_sha256': run_gds_sha,
            'macro_sha': '2' * 64,
        }) + '\n')


def selftest():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        proj = root / 'proj'
        sdir = proj / 'spec'
        sdir.mkdir(parents=True)
        run_dir = root / 'run_rf'
        run_dir.mkdir()
        (run_dir / 'masters.json').write_text(json.dumps({'pt_lna': {'sha': 'aaaa1111bbbb2222'}}))
        ev_f = proj / 'ev_lna.json'
        ev_f.write_text(json.dumps({'block': 'lna', 'gds_sha256': 'aaaa1111bbbb2222' + '0' * 48}))

        (sdir / 'interface-requirements.md').write_text(
            '| ID | Value |\n|---|---|\n'
            '| RF-BLE-SENS | -70 dBm |\n'
            '| RF-TX-POUT | 0 dBm |\n'
            '| RF-OLD-REQ | 1.0 dB |\n'
        )
        pr_base = {'rows': [
            {'id': 'RF-BLE-SENS', 'chip': 'rf', 'status': 'meets', 'coverage': 'full', 'evidence': ['ev_lna.json'], 'basis': 'ok', 'primary_fix': ''},
            {'id': 'RF-TX-POUT', 'chip': 'rf', 'status': 'fails', 'evidence': [], 'basis': 'RFT-07', 'primary_fix': 'fix'},
            {'id': 'RF-OLD-REQ', 'chip': 'rf', 'status': 'meets', 'coverage': 'full', 'evidence': ['ev_lna.json'], 'basis': 'ok', 'primary_fix': ''},
        ]}
        (sdir / 'performance-requirements.json').write_text(json.dumps(pr_base))
        (sdir / 'tapeout-readiness.json').write_text(json.dumps({
            'core_blocks': {'digital': {'tests': {'safe': {'state': 'pass'}}}},
            'chain_blocks': {'lna': {'tests': {'clean': {'state': 'pass'}}}},
        }))
        (sdir / 'risk-register.md').write_text(
            '| ID | Score | Chip | Description | Owner | Status | Mitigation |\n'
            '|---|---|---|---|---|---|---|\n'
            '| RFT-07 | 16 | rf | slow die TX power | rf_tx | demanded-mitigation | PA fallback |\n'
            '| RFR-17 | 12 | rf | filter rework | rf_rx | mitigated | reworked |\n'
            '| INT-99 | 10 | wired | closed on rf, open only on wired | int | open | wired v3 |\n'
            '| INT-98 | 10 | rf | still open on rf | int | open | rf v3 |\n'
        )

        v0 = root / 'pt_rf' / 'v0'
        v1 = root / 'pt_rf' / 'v1'
        # v0 mimics legacy baseline with no chip_smoke-summary.json
        _make_dummy_bundle(v0, 'pt_rf', 'v0', [
            '| 16 | RFT-07 | demanded-mitigation | x | y |',
            '| 12 | RFR-17 | open | x | y |',
            '| 10 | INT-99 | open | x | y |',
            '| 10 | INT-98 | open | x | y |',
        ], run_dir, with_chip_smoke=False)
        # Positive 1: legacy v0 (allow_no_chip_smoke=True) + write LEDGER.md
        r_v0 = verify_bundle(v0, spec_dir=sdir, write_ledger=True, allow_no_chip_smoke=True, skip_docker=True)
        assert r_v0['ok'] and (v0 / 'LEDGER.md').is_file() and r_v0['ledger']['pass'] == 2, f'pos v0 failed: {r_v0}'

        # Negative control (v8 Item 1b): 'meets' with evidence that carries no shipped-geometry sha stays an erratum
        ev_ng = proj / 'ev_nogeo.json'
        ev_ng.write_text(json.dumps({'block': 'lna', 'note': 'bench result, no gds sha'}))
        pr_ng = json.loads(json.dumps(pr_base))
        pr_ng['rows'][0].update(evidence=['ev_nogeo.json'], basis='RFT-07')
        (sdir / 'performance-requirements.json').write_text(json.dumps(pr_ng))
        r_ng = verify_bundle(v0, spec_dir=sdir, write_ledger=False, allow_no_chip_smoke=True, skip_docker=True)
        assert r_ng['ledger']['pass'] == 1 and r_ng['ledger']['erratum'] >= 2, f'incomplete-evidence control failed: {r_ng["ledger"]}'
        pr_ng['rows'][0].update(evidence=['ev_lna.json'])
        del pr_ng['rows'][0]['coverage']
        (sdir / 'performance-requirements.json').write_text(json.dumps(pr_ng))
        r_ng = verify_bundle(v0, spec_dir=sdir, allow_no_chip_smoke=True, skip_docker=True)
        assert r_ng['ledger']['pass'] == 1 and r_ng['ledger']['erratum'] >= 2
        (sdir / 'performance-requirements.json').write_text(json.dumps(pr_base))

        # A v7 baseline whose recorded DEF pin disappeared cannot be treated as legacy.
        v7_missing_pin = root / 'pt_rf' / 'v7'
        import shutil
        shutil.copytree(v0, v7_missing_pin)
        missing_pin = verify_bundle(v0, baseline_dir=v7_missing_pin, spec_dir=sdir,
                                    allow_no_chip_smoke=True, skip_docker=True)
        assert any('lacks run / run:route/routed.def' in e for e in missing_pin['errors'])

        # Positive 2: v1 with chip_smoke (layout), RFR-17 mitigated, INT-99 narrowed to wired-only (closed on rf),
        # & RF-OLD-REQ deliberately retired with reason, vs v0 baseline without chip_smoke
        pr_v1 = {'rows': [
            {'id': 'RF-BLE-SENS', 'chip': 'rf', 'status': 'meets', 'coverage': 'full', 'evidence': ['ev_lna.json'], 'basis': 'ok', 'primary_fix': ''},
            {'id': 'RF-TX-POUT', 'chip': 'rf', 'status': 'fails', 'evidence': [], 'basis': 'RFT-07', 'primary_fix': 'fix'},
            {'id': 'RF-OLD-REQ', 'chip': 'rf', 'status': 'retired', 'retired_reason': 'superseded by review', 'evidence': [], 'basis': '', 'primary_fix': ''},
        ]}
        (sdir / 'performance-requirements.json').write_text(json.dumps(pr_v1))
        _make_dummy_bundle(v1, 'pt_rf', 'v1', [
            '| 16 | RFT-07 | demanded-mitigation | x | y |',
            '| 10 | INT-98 | open | x | y |',
        ], run_dir, with_chip_smoke=True)
        r_v1 = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, write_ledger=True, skip_docker=True)
        assert r_v1['ok'] and r_v1['ledger']['retired'] == 1, f'pos v1 failed: {r_v1}'
        assert r_v1['chip_smoke']['state'] == 'pass' and r_v1['baseline_check']['baseline_chip_smoke'] == 'not-run', r_v1
        assert '| chip_smoke (layout) | pass |' in (v1 / 'LEDGER.md').read_text(), 'missing chip_smoke line in LEDGER.md'

        # Neg 1: corrupt GDS byte -> sha256 mismatch
        (v0 / 'pt_chip_top.gds').write_bytes(b'corrupt')
        r = verify_bundle(v0, spec_dir=sdir, allow_no_chip_smoke=True, skip_docker=True)
        assert not r['ok'] and any('sha256' in e for e in r['errors']), r
        (v0 / 'pt_chip_top.gds').write_bytes(b'dummy-gds-bytes')

        # Neg 2: non-zero exit_code
        (v0 / 'exit_code').write_text('1\n')
        r = verify_bundle(v0, spec_dir=sdir, allow_no_chip_smoke=True, skip_docker=True)
        assert not r['ok'] and any('exit_code' in e for e in r['errors']), r
        (v0 / 'exit_code').write_text('0\n')

        # Neg 3: malformed ERRATA row
        (v0 / 'ERRATA.md').write_text('# pt_rf v0: known errata\n| 16 | RFT-07 | bad | x | y | z |\n')
        r = verify_bundle(v0, spec_dir=sdir, allow_no_chip_smoke=True, skip_docker=True)
        assert not r['ok'] and any('malformed ERRATA.md' in e for e in r['errors']), r
        (v0 / 'ERRATA.md').write_text(
            '# pt_rf v0: known errata\n'
            '| 16 | RFT-07 | demanded-mitigation | x | y |\n'
            '| 12 | RFR-17 | open | x | y |\n'
            '| 10 | INT-99 | open | x | y |\n'
            '| 10 | INT-98 | open | x | y |\n'
        )

        # Neg 4: stale evidence hash on a meets row (without MOD-05) -> FAIL
        ev_f.write_text(json.dumps({'block': 'lna', 'gds_sha256': 'deadbeef' + '0' * 56}))
        r = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, skip_docker=True)
        assert not r['ok'] and any('stale evidence hash' in e for e in r['errors']), r
        ev_f.write_text(json.dumps({'block': 'lna', 'gds_sha256': 'aaaa1111bbbb2222' + '0' * 48}))

        # Neg 5: deleted v0 requirement ID without retirement -> FAIL
        (sdir / 'interface-requirements.md').write_text('| ID | Value |\n|---|---|\n| RF-BLE-SENS | -70 dBm |\n| RF-TX-POUT | 0 dBm |\n')
        (sdir / 'performance-requirements.json').write_text(json.dumps({'rows': pr_v1['rows'][:2]}))
        r = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, skip_docker=True)
        assert not r['ok'] and any('missing without retirement' in e and 'RF-OLD-REQ' in e for e in r['errors']), r

        # Neg 6: retired requirement without reason -> FAIL
        (sdir / 'performance-requirements.json').write_text(json.dumps({'rows': pr_v1['rows'][:2] + [
            {'id': 'RF-OLD-REQ', 'chip': 'rf', 'status': 'retired', 'evidence': [], 'basis': '', 'primary_fix': ''},
        ]}))
        r = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, skip_docker=True)
        assert not r['ok'] and any('retired without reason' in e for e in r['errors']), r
        (sdir / 'performance-requirements.json').write_text(json.dumps(pr_v1))

        # Neg 7: pass -> fail regression on a requirement -> FAIL
        pr_reg = json.loads(json.dumps(pr_v1))
        pr_reg['rows'][0]['status'] = 'fails'
        pr_reg['rows'][0]['basis'] = 'RFT-07'
        (sdir / 'performance-requirements.json').write_text(json.dumps(pr_reg))
        r = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, skip_docker=True)
        assert not r['ok'] and any('pass->non-pass' in e and 'RF-BLE-SENS' in e for e in r['errors']), r
        (sdir / 'performance-requirements.json').write_text(json.dumps(pr_v1))

        # Neg 8: tapeout-readiness block check pass -> fail regression -> FAIL
        (sdir / 'tapeout-readiness.json').write_text(json.dumps({
            'core_blocks': {'digital': {'tests': {'safe': {'state': 'fail'}}}},
            'chain_blocks': {'lna': {'tests': {'clean': {'state': 'pass'}}}},
        }))
        r = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, skip_docker=True)
        assert not r['ok'] and any('block check pass->fail' in e and 'digital.safe' in e for e in r['errors']), r
        (sdir / 'tapeout-readiness.json').write_text(json.dumps({
            'core_blocks': {'digital': {'tests': {'safe': {'state': 'pass'}}}},
            'chain_blocks': {'lna': {'tests': {'clean': {'state': 'pass'}}}},
        }))

        # Neg 9: non-empty .lyrdb.gz item + dirty patch -> FAIL
        with gzip.open(v1 / '15-klayout-drc-drc.klayout.lyrdb.gz', 'wt') as fh:
            fh.write('<report-database><items><item></item></items></report-database>\n')
        (v1 / 'uncommitted-svalbard.patch').write_text('diff\n')
        r = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, skip_docker=True)
        assert not r['ok'] and any('violation items' in e for e in r['errors']) and any('uncommitted patches' in e for e in r['errors']), r
        with gzip.open(v1 / '15-klayout-drc-drc.klayout.lyrdb.gz', 'wt') as fh:
            fh.write('<report-database><items></items></report-database>\n')
        (v1 / 'uncommitted-svalbard.patch').unlink()

        # Neg 10: chip_smoke-summary.json missing -> FAIL
        cs_saved = (v1 / 'chip_smoke-summary.json').read_text()
        (v1 / 'chip_smoke-summary.json').unlink()
        r = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, skip_docker=True)
        assert not r['ok'] and any('missing chip_smoke-summary.json' in e for e in r['errors']), r

        # Neg 11: chip_smoke pass=false -> FAIL
        cs_bad = json.loads(cs_saved)
        cs_bad['pass'] = False
        cs_bad['faults_by_check'] = {'spi': 1}
        (v1 / 'chip_smoke-summary.json').write_text(json.dumps(cs_bad))
        r = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, skip_docker=True)
        assert not r['ok'] and any('chip_smoke pass is not true' in e for e in r['errors']) and any('faults_by_check' in e for e in r['errors']), r

        # Neg 12: chip_smoke gds_sha256 mismatch -> FAIL
        cs_sha = json.loads(cs_saved)
        cs_sha['gds_sha256'] = '9' * 64
        (v1 / 'chip_smoke-summary.json').write_text(json.dumps(cs_sha))
        r = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, skip_docker=True)
        assert not r['ok'] and any('chip_smoke gds_sha256 mismatch' in e for e in r['errors']), r

        # Neg 13: baseline chip_smoke pass -> candidate fail regression -> FAIL
        (v0 / 'chip_smoke-summary.json').write_text(cs_saved)
        (v1 / 'chip_smoke-summary.json').write_text(json.dumps(cs_bad))
        r = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, skip_docker=True)
        assert not r['ok'] and any('chip_smoke regression vs baseline' in e for e in r['errors']), r
        (v1 / 'chip_smoke-summary.json').write_text(cs_saved)

        # Neg 14: dropping a still-open erratum that still applies to this chip (INT-98) -> FAIL
        (v1 / 'ERRATA.md').write_text('# pt_rf v1: known errata\n| 16 | RFT-07 | demanded-mitigation | x | y |\n')
        r = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, skip_docker=True)
        assert not r['ok'] and any('dropped still-open register IDs' in e and 'INT-98' in e for e in r['errors']), r

        # Neg 15 (INT-41): non-passing requirement WITHOUT explicit risk_id -> FAIL even when MOD-00 & same-prefix RFT-07 are open
        (v1 / 'ERRATA.md').write_text(
            '# pt_rf v1: known errata\n'
            '| 25 | MOD-00 | demanded-mitigation | x | y |\n'
            '| 16 | RFT-07 | demanded-mitigation | x | y |\n'
            '| 10 | INT-98 | open | x | y |\n'
        )
        pr_unmapped = json.loads(json.dumps(pr_v1))
        pr_unmapped['rows'][1]['basis'] = 'no risk id here'
        pr_unmapped['rows'][1].pop('risk_ids', None)
        (sdir / 'performance-requirements.json').write_text(json.dumps(pr_unmapped))
        r = verify_bundle(v1, baseline_dir=v0, spec_dir=sdir, skip_docker=True)
        assert not r['ok'] and any('RF-TX-POUT' in e and 'neither pass nor erratum nor retired' in e for e in r['errors']), r

    print('SELFTEST PASS (2 positive + 15 negative controls: sha256, exit_code, ERRATA, stale-hash, deleted-req, retired-no-reason, req-regression, block-check-regression, lyrdb+dirty-patch, chip_smoke-missing, chip_smoke-fail, chip_smoke-sha-mismatch, chip_smoke-baseline-regression, unmitigated-errata-drop, unmapped-req-no-fallback)')


def main():
    ap = argparse.ArgumentParser(description='Verify a wafer.space shuttle release bundle.')
    ap.add_argument('release_dir', nargs='?', help='Path to release/pt_<chip>/v<N>')
    ap.add_argument('--baseline', help='Baseline release dir (e.g. v0) for no-regression & requirement-set guard')
    ap.add_argument('--spec-dir', help='Path to spec/ dir (default: auto-detected from repo)')
    ap.add_argument('--reg', help='Risk register path (default: <spec-dir>/risk-register.md)')
    ap.add_argument('--write-ledger', action='store_true', help='Write <release_dir>/LEDGER.md')
    ap.add_argument('--allow-dirty-source', action='store_true', help='Allow uncommitted-*.patch with --baseline')
    ap.add_argument('--allow-no-chip-smoke', action='store_true', help='Allow missing chip_smoke-summary.json (for legacy v0 bundles)')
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
        spec_dir=Path(args.spec_dir) if args.spec_dir else None,
        reg_path=Path(args.reg) if args.reg else None,
        write_ledger=args.write_ledger,
        allow_dirty_source=args.allow_dirty_source,
        allow_no_chip_smoke=args.allow_no_chip_smoke,
    )
    print(json.dumps(res, indent=1))
    if res['ok']:
        print(f"READY: {res['chip']} {res['version']} {res['path']} {res['sha256']}")
        sys.exit(0)
    sys.exit(1)


if __name__ == '__main__':
    main()
