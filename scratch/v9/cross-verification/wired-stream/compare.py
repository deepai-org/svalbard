"""Compare first-light reference cell geometry and transforms against the wired candidate."""
import hashlib,json
from pathlib import Path
import klayout.db as k

def digest(path):
    with open(path,'rb') as file:
        return hashlib.file_digest(file,'sha256').hexdigest()

def read(path):
    ly=k.Layout()
    ly.read(str(path))
    assert ly.dbu==0.001
    return ly

def geometry(ly,cell,layer):
    li=ly.find_layer(*layer)
    return k.Region() if li is None else k.Region(cell.begin_shapes_rec(li))

refs={'wiredtx':'wired_tx/generated/fast/pt_wiredtx8.gds',
      'pll_tx':'timing/generated/pll_ring_core.gds',
      'pll_cdr':'timing/generated/pll_ring.gds',
      'pad_wire_tx':'pads/generated/stress-safe-families/wired-transmit/combined.gds',
      'pad_hs_rx':'pads/generated/stress-safe-families/wired-receive-hs/pad_hspad.gds',
      **{n:f'wired_rx/generated/{n}.gds' for n in ('ctle','slicer','rxselect','cdr','ptrim')}}
manifest=json.loads(Path('/manifest.json').read_text())
chip=read('/chip.gds')
output=dict(stream=digest('/chip.gds'),manifest=digest('/manifest.json'),instances={})
for name,rel in refs.items():
    path=Path('/handoff')/f'{name}.gds' if name in ('cdr','ptrim') else Path('/coord')/rel
    ref=read(path)
    inst,=[i for i in manifest['instances'] if i['name']==name]
    actual=chip.cell(inst['cell'])
    cell=ref.cell(inst['cell']) or ref.top_cell()
    matches=[i for i in chip.top_cell().each_inst() if i.cell==actual and str(i.trans)==inst['trans']]
    assert len(matches)==1,(name,inst['trans'])
    layers=sorted({(l.layer,l.datatype) for ly in (chip,ref) for l in ly.layer_infos()})
    result=dict(source=str(path),sha256=digest(path),reference=cell.name,streamed=actual.name,
                transform=inst['trans'],layers=0,deltas={})
    for layer in layers:
        a,b=geometry(ref,cell,layer),geometry(chip,actual,layer)
        if a.is_empty() and b.is_empty():continue
        result['layers']+=1
        xor=(a^b).area()
        if xor:result['deltas']['%d/%d'%layer]=xor
    assert result['layers']>0
    output['instances'][name]=result
print(json.dumps(output,indent=2))
