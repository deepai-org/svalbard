#!/usr/bin/env python3
"""Macro drop-in parity + M4/M5 OBS diff gate (v5 block signoff, runs inside tool.sh KLayout python).

Checks a candidate macro GDS against its v4 baseline GDS:
  1. Exact 0.000 um top-cell outline bbox parity.
  2. Exact 0.000 um pin-label & pin-shape parity (same layer semantics as kl_abstract.py).
  3. M4 (46/0) and M5 (81/0) geometry XOR diff, flagging any added/moved M4/M5 shapes
     within 5.0 um of any supply/strap pin (VDD/VSS/VDDB/RAIL/VISL/VOUT/DVDD/DVSS).

Usage (via tool.sh):
  tool.sh rf python3 /asm/macro_parity.py <v4_gds> <cand_gds> [--cell <name>] [--halo 5.0] [--json out.json]
"""
import argparse, collections, json, re, sys
import klayout.db as db

METALS = [
    ('Metal1', (34, 0), (34, 10)),
    ('Metal2', (36, 0), (36, 10)),
    ('Metal3', (42, 0), (42, 10)),
    ('Metal4', (46, 0), (46, 10)),
    ('Metal5', (81, 0), (81, 10)),
]
SUPPLY_RE = re.compile(r'^(VDD|VSS|VDDB|DVDD|DVSS|RAIL|VISL|VOUT|AVDD|AVSS|VPWR|VGND)', re.I)


def load_cell(path, cell_name=None):
    ly = db.Layout()
    ly.read(path)
    c = ly.cell(cell_name) if cell_name else None
    if c is None:
        tops = sorted(ly.top_cells(), key=lambda t: -t.bbox().area())
        if not tops:
            raise RuntimeError(f'{path}: no top cells')
        c = tops[0]
    return ly, c


def extract_pins(ly, c):
    um = lambda v: int(round(v / ly.dbu))
    pins = collections.defaultdict(list)
    for ln, d, l in METALS:
        li = ly.find_layer(*l)
        dl = ly.find_layer(*d)
        if li is None or dl is None:
            continue
        for s in c.shapes(li).each():
            if not s.is_text():
                continue
            name = s.text.string
            pt = s.text.trans.disp
            around = db.Box(pt.x - um(25), pt.y - um(25), pt.x + um(25), pt.y + um(25))
            reg = db.Region(c.begin_shapes_rec_touching(dl, db.Box(pt, pt).enlarged(1, 1))).merged()
            hit = [p for p in reg.each() if p.inside(pt)]
            for p in hit:
                rr = db.Region(p) & db.Region(around)
                for q in rr.each():
                    for t in q.decompose_trapezoids(1):
                        bb = t.bbox()
                        if bb.width() >= um(0.2) and bb.height() >= um(0.2):
                            pins[name].append((ln, (bb.left, bb.bottom, bb.right, bb.top)))
    return {k: sorted(set(v)) for k, v in sorted(pins.items())}


def region_of(ly, c, layer_dt):
    li = ly.find_layer(*layer_dt)
    if li is None:
        return db.Region()
    return db.Region(c.begin_shapes_rec(li)).merged()


def box_um(b, dbu):
    return [round(b.left * dbu, 4), round(b.bottom * dbu, 4), round(b.right * dbu, 4), round(b.top * dbu, 4)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ref_gds')
    ap.add_argument('cand_gds')
    ap.add_argument('--cell', default=None)
    ap.add_argument('--halo', type=float, default=5.0, help='supply-pin M4/M5 OBS check halo in um')
    ap.add_argument('--json', dest='out_json', default=None)
    args = ap.parse_args()

    ly_r, c_r = load_cell(args.ref_gds, args.cell)
    ly_c, c_c = load_cell(args.cand_gds, args.cell)
    dbu = ly_r.dbu
    assert abs(ly_c.dbu - dbu) < 1e-12, f'dbu mismatch: {dbu} vs {ly_c.dbu}'

    br, bc = c_r.bbox(), c_c.bbox()
    outline_ok = (br == bc)

    pr = extract_pins(ly_r, c_r)
    pc = extract_pins(ly_c, c_c)
    missing_pins = sorted(set(pr) - set(pc))
    extra_pins = sorted(set(pc) - set(pr))
    changed_pins = {}
    for k in sorted(set(pr) & set(pc)):
        if pr[k] != pc[k]:
            changed_pins[k] = dict(ref_count=len(pr[k]), cand_count=len(pc[k]))
    pins_ok = (not missing_pins and not extra_pins and not changed_pins)

    halo_dbu = int(round(args.halo / dbu))
    sup_reg = db.Region()
    sup_names = []
    for name, entries in pr.items():
        if SUPPLY_RE.match(name):
            sup_names.append(name)
            for _ln, bb in entries:
                sup_reg.insert(db.Box(*bb).enlarged(halo_dbu, halo_dbu))
    sup_reg.merge()

    m45_diff = {}
    obs_near_supply_ok = True
    for ln, dt in (('Metal4', (46, 0)), ('Metal5', (81, 0))):
        rr = region_of(ly_r, c_r, dt)
        rc = region_of(ly_c, c_c, dt)
        added = (rc - rr).merged()
        removed = (rr - rc).merged()
        near_add = (added & sup_reg).merged()
        near_rem = (removed & sup_reg).merged()
        if not near_add.is_empty():
            obs_near_supply_ok = False
        m45_diff[ln] = dict(
            added_polys=added.count(),
            removed_polys=removed.count(),
            added_area_um2=round(added.area() * dbu * dbu, 4),
            removed_area_um2=round(removed.area() * dbu * dbu, 4),
            near_supply_added_polys=near_add.count(),
            near_supply_removed_polys=near_rem.count(),
            near_supply_added_bboxes=[box_um(p.bbox(), dbu) for p in list(near_add.each())[:10]],
        )

    ok = outline_ok and pins_ok and obs_near_supply_ok
    rep = dict(
        ok=ok,
        ref_cell=c_r.name,
        cand_cell=c_c.name,
        outline_ok=outline_ok,
        ref_bbox_um=box_um(br, dbu),
        cand_bbox_um=box_um(bc, dbu),
        pins_ok=pins_ok,
        pin_count_ref=len(pr),
        pin_count_cand=len(pc),
        missing_pins=missing_pins,
        extra_pins=extra_pins,
        changed_pins=changed_pins,
        supply_pins_checked=sup_names,
        halo_um=args.halo,
        obs_near_supply_ok=obs_near_supply_ok,
        m45_diff=m45_diff,
    )
    if args.out_json:
        with open(args.out_json, 'w') as f:
            json.dump(rep, f, indent=2)
    print(json.dumps(rep, indent=2))
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
