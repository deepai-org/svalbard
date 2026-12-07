#!/usr/bin/env python3
"""Run KLayout precheck (main + antenna) and GF180 fill_all + chk9 fillcheck on v5 pt_lc_qvco5.gds."""
import collections, hashlib, json, os, shutil, subprocess, sys
import xml.etree.ElementTree as ET
from pathlib import Path

IMG = "docker.io/hpretl/iic-osic-tools@sha256:89641950bbf247c522188629992b6271e391e38372ca0f8e3c850480874948a3"
GDS = Path("/home/ubuntu/svalbard-v5b-qvco/scratch/v5/lo04/final_build/asm_v5/pt_lc_qvco5.gds")
OUT = Path("/home/ubuntu/svalbard-v5b-qvco/scratch/v5/lo04/final_build/signoff_extra")
OUT.mkdir(parents=True, exist_ok=True)
shutil.copyfile(GDS, OUT / "in.gds")

def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

def parse_lyrdb(path):
    by_rule, by_cell = collections.Counter(), collections.defaultdict(collections.Counter)
    for _, el in ET.iterparse(path, events=("end",)):
        if el.tag == "item":
            r = (el.findtext("category") or "?").strip("'")
            by_rule[r] += 1
            by_cell[el.findtext("cell") or "?"][r] += 1
            el.clear()
    return dict(total=sum(by_rule.values()), rules=dict(by_rule.most_common()),
                cells={c: dict(v.most_common()) for c, v in by_cell.items()})

# 1. KLayout precheck decks: main + antenna
DECKS = {"main": "all,-antenna,-density,-cup", "antenna": "antenna"}
res = dict(block="lcvco5", gds=str(GDS), gds_sha256=sha256(GDS), top="pt_lc_qvco5",
           image=IMG, variant="D", run_mode="deep", decks={})
for deck, dspec in DECKS.items():
    rep = f"/work/{deck}.lyrdb"
    (OUT / f"{deck}.lyrdb").unlink(missing_ok=True)
    cmd = ("export PDK=gf180mcuD PDK_ROOT=/foss/pdks "
           "KLAYOUT_PATH=/foss/pdks/gf180mcuD/libs.tech/klayout:/foss/pdks/gf180mcuD/libs.tech/klayout/tech; "
           "klayout -v; klayout -b -r /foss/pdks/gf180mcuD/libs.tech/klayout/tech/drc/gf180mcu.drc "
           f"-rd input=/work/in.gds -rd topcell=pt_lc_qvco5 -rd report={rep} -rd decks='{dspec}' "
           "-rd variant=D -rd run_mode=deep -rd threads=2 -rd workers=1")
    with open(OUT / f"{deck}.log", "w") as log:
        p = subprocess.run(["nice", "-n", "10", "docker", "run", "--rm", "--network", "none", "--cpus", "2",
                            "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
                            "-v", f"{OUT}:/work", "--entrypoint", "/bin/bash", IMG, "-lc", cmd],
                           stdout=log, stderr=subprocess.STDOUT)
    logtxt = (OUT / f"{deck}.log").read_text(errors="replace")
    ver = next((l.strip() for l in logtxt.splitlines() if l.startswith("KLayout")), "?")
    res["klayout"] = ver
    lyrdb = OUT / f"{deck}.lyrdb"
    if p.returncode != 0 or not lyrdb.exists():
        res["decks"][deck] = dict(error=f"klayout exit {p.returncode}", total=None)
    else:
        res["decks"][deck] = parse_lyrdb(lyrdb)
    print(f"Precheck {deck}: {res['decks'][deck]}", flush=True)

res["clean"] = all(d.get("total") == 0 for d in res["decks"].values())
(OUT / "kldrc_precheck.json").write_text(json.dumps(res, indent=1) + "\n")

# 2. GF180 fill_all.rb + chk9.py fillcheck (26 um frame pad matching v4 pt_lc_qvco5-fillcheck.json)
fill_driver = r"""
import klayout.db as db, json, subprocess, sys

ly = db.Layout(); ly.read('/work/in.gds')
src = ly.cell('pt_lc_qvco5')
bb = src.dbbox()
pad = 26.0
frame = ly.create_cell('fill_frame')
frame.insert(db.CellInstArray(src.cell_index(), db.Trans()))
# PR_bndry (0/0) padded by 26 um to establish exact fill frame bbox
frame.shapes(ly.layer(0, 0)).insert(db.DBox(bb.left - pad, bb.bottom - pad, bb.right + pad, bb.top + pad))
ly.write('/work/framed.gds')
print('Wrote framed.gds bbox:', [bb.left - pad, bb.bottom - pad, bb.right + pad, bb.top + pad], flush=True)
"""
(OUT / "make_frame.py").write_text(fill_driver)

chk_code = r"""
import klayout.db as db, json
ly = db.Layout(); ly.read('/work/filled.gds')
top = max(ly.top_cells(), key=lambda c: c.bbox().area()); dbu = ly.dbu
mk = db.Region(top.begin_shapes_rec(ly.layer(151, 5))).merged()
sp = db.Region()
def walk(c, tr):
    for i in c.each_inst():
        t = tr * i.trans
        if i.cell.name == 'pt_spiral_ind':
            for l in (34, 36, 42, 46, 81):
                li = ly.find_layer(l, 0)
                if li is not None:
                    sp.insert(db.Region(i.cell.begin_shapes_rec(li)).transformed(t))
        else:
            walk(i.cell, t)
walk(top, db.Trans()); sp.merge()
near = sp.sized(int(25 / dbu))
out = dict(
    marker_mm2=round(mk.area() * dbu * dbu / 1e6, 8),
    frame_bbox_um=[top.bbox().left * dbu, top.bbox().bottom * dbu, top.bbox().right * dbu, top.bbox().top * dbu],
    layers={}
)
for name, l in (('COMP', 22), ('Poly2', 30), ('Metal1', 34), ('Metal2', 36), ('Metal3', 42), ('Metal4', 46), ('Metal5', 81)):
    i = ly.find_layer(l, 4)
    r = db.Region(top.begin_shapes_rec(i)) if i is not None else db.Region()
    out['layers'][name] = dict(
        dummies_total=r.count(),
        in_marker=(r & mk).count(),
        within_25um_of_spiral_metal=(r & near).count()
    )
print(json.dumps(out, indent=1))
open('/work/pt_lc_qvco5-fillcheck.json', 'w').write(json.dumps(out, indent=1) + '\n')
"""
(OUT / "run_chk.py").write_text(chk_code)

fill_cmd = (
    "python3 /work/make_frame.py && "
    "klayout -zz -r /foss/pdks/gf180mcuD/libs.tech/klayout/tech/scripts/fill_all.rb "
    "-rd input=/work/framed.gds -rd output=/work/filled.gds -rd threads=2 && "
    "python3 /work/run_chk.py"
)
with open(OUT / "fill.log", "w") as log:
    p = subprocess.run(["nice", "-n", "10", "docker", "run", "--rm", "--network", "none", "--cpus", "2",
                        "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
                        "-v", f"{OUT}:/work", "--entrypoint", "/bin/bash", IMG, "-lc", fill_cmd],
                       stdout=log, stderr=subprocess.STDOUT)
print("Fill exit:", p.returncode, flush=True)
if (OUT / "pt_lc_qvco5-fillcheck.json").exists():
    print((OUT / "pt_lc_qvco5-fillcheck.json").read_text(), flush=True)
else:
    print((OUT / "fill.log").read_text()[-2000:], flush=True)
