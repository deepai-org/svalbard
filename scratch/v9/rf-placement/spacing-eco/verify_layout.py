"""Compare routing layers in the trial and full stream, then verify unchanged static layers."""
import klayout.db as db
import json,sys
from pathlib import Path
base=db.Layout();base.read('base.gds')
trial=db.Layout();trial.read('v2.gds')
actual=db.Layout();actual.read(sys.argv[1])
mask=db.Layout();mask.read('v2ctx.gds')
roi=db.Region(mask.top_cell().begin_shapes_rec(mask.layer(999,0)))
assert actual.dbu==trial.dbu==base.dbu==mask.dbu==.001
wc=actual.cell('pt_top_wiring')
i,=[i for i in actual.cell('pt_chip_top').each_inst() if i.cell==wc]
assert i.cplx_trans==db.ICplxTrans()
def region(l,c,n):return db.Region(c.begin_shapes_rec(l.layer(n,0)))
rows={}
for n in [34,35,36,38,42,40,46,41,81]:
 a,b,c=region(base,base.top_cell(),n),region(trial,trial.top_cell(),n),region(actual,wc,n)
 assert (b^c).is_empty()
 delta=a^c
 assert (delta-roi).is_empty()
 if n in [34,35]: assert delta.is_empty()
 rows[n]=dict(changed_dbu2=delta.area(),before=a.count(),after=c.count())
print(json.dumps(rows,indent=2))
