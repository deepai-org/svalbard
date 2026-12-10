"""Verify that all routed LO ribbons have physical PMNDMY and are free of metal dummy."""
import argparse
import hashlib
import json
from pathlib import Path
import klayout.db as db
from lo_fill_region import lo_fill_region

p=argparse.ArgumentParser(description=__doc__)
for key in ('gds','tracks','fanout','output'):p.add_argument(key,type=Path)
p.add_argument('--filled',action='store_true',help='require a filled chip containing metal dummy')
a=p.parse_args()
layout=db.Layout();layout.read(str(a.gds))
top=layout.top_cell()
if layout.dbu!=.001:raise ValueError('unexpected database unit')
keep=lo_fill_region(json.loads(a.tracks.read_text()),a.fanout)
actual=db.Region(top.begin_shapes_rec(layout.layer(152,5))).merged()
miss=keep-actual
report=dict(gds_sha256=hashlib.sha256(a.gds.read_bytes()).hexdigest(),area_um2=keep.area()/1e6,missing_um2=miss.area()/1e6)
counts={}
for n,g in enumerate([34,36,42,46,81],1):
    dummy=db.Region(top.begin_shapes_rec(layout.layer(g,4)))
    counts['Metal'+str(n)]={'total':dummy.count(),'overlap_um2':(keep&dummy).area()/1e6}
report['dummy']=counts
a.output.write_text(json.dumps(report,indent=2))
raise SystemExit(not miss.is_empty() or any(v['overlap_um2'] for v in counts.values()) or a.filled and not all(v['total'] for v in counts.values()))
