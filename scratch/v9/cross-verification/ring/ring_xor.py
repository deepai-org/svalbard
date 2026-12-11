"""Compare streamed pll_cdr against the old and v9 published ring geometry."""
import hashlib,json,sys
from pathlib import Path
import klayout.db as k

def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):
    ly=k.Layout()
    ly.read(str(p))
    cell=ly.cell('pt_pll_ring')
    assert cell and ly.dbu==0.001
    return ly,cell
def region(pair,layer):
    ly,cell=pair
    li=ly.find_layer(*layer)
    return k.Region() if li is None else k.Region(cell.begin_shapes_rec(li))

base=Path('/work')
paths=[base/'old/ring.gds',base/'new/ring.gds',Path('/chip.gds')]
old,new,chip=map(load,paths)
manifest=json.loads(Path('/manifest.json').read_text())
inst,=[i for i in manifest['instances'] if i['name']=='pll_cdr']
assert inst['cell']=='pt_pll_ring'
placements=[str(i.trans) for i in chip[0].top_cell().each_inst() if i.cell.name=='pt_pll_ring']
assert inst['trans'] in placements
layers=sorted({(l.layer,l.datatype) for ly,_ in (old,new,chip) for l in ly.layer_infos()})
delta={}
for layer in layers:
    ref=region(new,layer)
    previous=region(old,layer)
    final=region(chip,layer)
    if ref.is_empty() and previous.is_empty() and final.is_empty():continue
    delta['%d/%d'%layer]=dict(area_dbu2=ref.area(),old_xor=(ref^previous).area(),stream_xor=(ref^final).area())
print(json.dumps(dict(sha256=list(map(sha,paths)),placement=inst['trans'],layers=delta),indent=2))
assert any(v['old_xor'] for v in delta.values()) and not any(v['stream_xor'] for v in delta.values())
