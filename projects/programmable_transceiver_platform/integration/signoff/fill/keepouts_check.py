#!/usr/bin/env python3
"""Check that every placed / chip.conn master has an explicit entry in fill/keepouts.json
(either a keep-out row in 'rows' or a documented exemption in 'exempt' / 'exempt_prefixes').

Prevents silent fill regressions (MT-03 / INT-39) when blocks are added or renamed
(e.g. pt_core_bias -> pt_core_bias_{rf,wired}, pt_wiredtx -> pt_wiredtx8).

Usage:
  python3 keepouts_check.py                         # check both chips' chip.conn + selftest
  python3 keepouts_check.py --run <assembly_run>    # also check <run>/masters.json or chip/manifest.json
  python3 keepouts_check.py --selftest              # negative-control self-test only
  python3 keepouts_check.py --fill-assert <f>.assert.json   # INT-40 post-fill: 0 dummy polygons in protected boxes

Every row must be in the release keep-out set (RELEASE_KSET, the set release.sh passes to run_fill.sh) and carry both
PMNDMY and NDMY (INT-40: a row outside the release set, or PMNDMY alone, leaves the block to dummy COMP).
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
KO_PATH = os.path.join(HERE, "keepouts.json")
RELEASE_KSET = "analog"


def load_keepouts(path=KO_PATH):
    data = json.load(open(path))
    rows = {r["master"]: r for r in data.get("rows", [])}
    exempt = data.get("exempt", {})
    prefixes = tuple(data.get("exempt_prefixes", []))
    dup = set(rows) & set(exempt)
    if dup:
        raise ValueError(f"masters in both rows and exempt: {sorted(dup)}")
    return rows, exempt, prefixes


def is_covered(master, rows, exempt, prefixes):
    if master in rows:
        return "keepout"
    if master in exempt:
        return "exempt"
    if any(master.startswith(p) for p in prefixes):
        return "exempt_prefix"
    return None


def parse_conn_masters(chip):
    chips_dir = os.path.join(PROJ, "integration", "chips")
    if chips_dir not in sys.path:
        sys.path.insert(0, chips_dir)
    import check_top as ct
    inst, _ports, _w, err = ct.parse(ct.read_conn(os.path.join(chips_dir, chip, "chip.conn")))
    if err:
        raise RuntimeError(f"chip.conn ({chip}) parse error: {err}")
    return {info["master"] for info in inst.values()}


def parse_run_masters(run_dir):
    masters = set()
    mj = os.path.join(run_dir, "masters.json")
    mf = os.path.join(run_dir, "chip", "manifest.json")
    pj = os.path.join(run_dir, "place.json")
    if os.path.isfile(mj):
        masters |= set(json.load(open(mj)).keys())
    if os.path.isfile(mf):
        for inst in json.load(open(mf)).get("instances", []):
            if inst.get("master"):
                masters.add(inst["master"])
    if os.path.isfile(pj):
        blks = json.load(open(pj)).get("blocks", {})
        if isinstance(blks, dict):
            for info in blks.values():
                if isinstance(info, dict) and info.get("master"):
                    masters.add(info["master"])
    if not masters:
        raise FileNotFoundError(f"no masters.json / manifest.json / place.json in {run_dir}")
    return masters


def check_masters(label, masters, rows, exempt, prefixes):
    missing = sorted(m for m in masters if not is_covered(m, rows, exempt, prefixes))
    n_ko = sum(1 for m in masters if m in rows)
    n_ex = len(masters) - n_ko - len(missing)
    status = "PASS" if not missing else "FAIL"
    print(f"[{status}] {label}: {len(masters)} masters ({n_ko} keepout, {n_ex} exempt, {len(missing)} unlisted)")
    if missing:
        for m in missing:
            print(f"  UNLISTED: {m}")
    return len(missing) == 0


def check_rows(rows):
    bad = [f"{m}: not in set {RELEASE_KSET}" for m, r in rows.items() if RELEASE_KSET not in r.get("sets", [])]
    bad += [f"{m}: layers {r['layers']} lack PMNDMY+NDMY" for m, r in rows.items() if not {"PMNDMY", "NDMY"} <= set(r["layers"])]
    print(f"[{'FAIL' if bad else 'PASS'}] rows: {len(rows)} keep-out rows in release set '{RELEASE_KSET}' with PMNDMY+NDMY")
    for b in bad:
        print(f"  {b}")
    return not bad


def check_fill_assert(path):
    a = json.load(open(path))
    ok = a.get("stripped") is True and a.get("boxes", 0) > 0 and a.get("total") == 0
    print(f"[{'PASS' if ok else 'FAIL'}] fill assert {path}: {a.get('total')} dummy polygons in {a.get('boxes')} protected boxes"
          f" (stripped {a.get('stripped')}, removed {a.get('removed_instances')} fill instances)")
    for k, v in sorted(a.get("per_box", {}).items()):
        print(f"  {k}: {v}")
    return ok


def run_selftest(rows, exempt, prefixes):
    # Negative control (MANDATE 4a): an unknown block must fail
    ok_neg = not check_masters("selftest-negctl (must FAIL)", {"pt_fake_unlisted_block"}, rows, exempt, prefixes)
    ok_pos = check_masters("selftest-posctl (must PASS)", {"pt_lc_qvco5", "pt_wiredtx8", "pt_digital_macro"}, rows, exempt, prefixes)
    ok_rows = not check_rows({"pt_fake_pm_only": {"layers": ["PMNDMY"], "sets": ["rf"]}})
    print("  (row negative control above must FAIL)")
    if not (ok_neg and ok_pos and ok_rows):
        print("SELFTEST FAIL")
        return False
    print("SELFTEST PASS (negative control caught, positive control passed)")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", action="append", default=[], help="assembly run directory to check")
    ap.add_argument("--selftest", action="store_true", help="run negative/positive self-test only")
    ap.add_argument("--keepouts", default=KO_PATH)
    ap.add_argument("--fill-assert", action="append", default=[], help="strip_fill.py *.assert.json; requires 0")
    args = ap.parse_args()

    rows, exempt, prefixes = load_keepouts(args.keepouts)
    ok = run_selftest(rows, exempt, prefixes)
    if args.selftest:
        sys.exit(0 if ok else 1)
    if args.fill_assert:
        ok = all([check_fill_assert(f) for f in args.fill_assert])
        print("FILL ASSERT", "PASS" if ok else "FAIL")
        sys.exit(0 if ok else 1)
    ok &= check_rows(rows)

    for chip in ("rf", "wired"):
        m = parse_conn_masters(chip)
        ok &= check_masters(f"chip.conn ({chip})", m, rows, exempt, prefixes)
    for rdir in args.run:
        m = parse_run_masters(rdir)
        ok &= check_masters(f"run ({os.path.basename(rdir.rstrip('/'))})", m, rows, exempt, prefixes)

    print("KEEPOUTS CHECK", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
