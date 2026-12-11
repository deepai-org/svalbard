import argparse
import hashlib
import json
from pathlib import Path
import klayout.db as db
layout=db.Layout()
parser = argparse.ArgumentParser(description="Compare the instantiated TX cells with the GDS used for their RC extraction.")
parser.add_argument('gds', type=Path)
parser.add_argument('characterization', type=Path)
args = parser.parse_args()
gds = args.gds
layout.read(str(gds))
result={}
for block in ['txmix_i','txmix_q','txsum']:
    name='pt_'+block
    source=args.characterization/'generated'/(block+'.gds')
    ext=args.characterization/'extraction'/block
    record=json.loads((ext/'rcx.json').read_text())
    assert record['top']==name and record['ports_match_ref']
    instances=[i for i in layout.cell('pt_chip_top').each_inst() if i.cell.name==name]
    assert len(instances)==1 and not instances[0].is_regular_array(), name
    ref=db.Layout()
    ref.read(str(source))
    embedded=layout.cell(name)
    target=ref.cell(name)
    assert embedded is not None and target is not None and layout.dbu==ref.dbu
    xor={}
    layers=set(layout.layer_infos())|set(ref.layer_infos())
    for info in layers:
        if info.layer<0: continue
        def polygons(l,c):
            idx=l.find_layer(info)
            return db.Region() if idx is None else db.Region(c.begin_shapes_rec(idx))
        area=(polygons(layout,embedded)^polygons(ref,target)).area()
        if area: xor[str(info)]=area
    result[name]=dict(source_sha256=hashlib.file_digest(source.open('rb'),'sha256').hexdigest(),xor_area_dbu2=xor)
    assert result[name]['source_sha256']==record['gds_sha256']
    result[name]['transform']=str(instances[0].cplx_trans)
    result[name]['netlist_sha256']=hashlib.file_digest((ext/(name+'.rc.spice')).open('rb'),'sha256').hexdigest()
out=dict(stream_sha256=hashlib.file_digest(gds.open('rb'),'sha256').hexdigest(),blocks=result)
print(json.dumps(out,indent=2))
assert all(not item['xor_area_dbu2'] for item in result.values())
