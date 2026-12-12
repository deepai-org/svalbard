"""Check selected RF master placements and recursive polygon XOR against the canonical release."""
import hashlib
import json
from pathlib import Path
import klayout.db as k


def digest(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def load(path):
    layout = k.Layout()
    layout.read(str(path))
    assert layout.dbu == .001
    return layout


def region(layout, cell, pair):
    idx = layout.find_layer(*pair)
    return k.Region() if idx is None else k.Region(cell.begin_shapes_rec(idx))


manifest, masters, stream = map(Path, ('/manifest.json','/masters.json','/chip.gds'))
meta = json.loads(masters.read_text())
chip = load(stream)
assert chip.top_cell().name == 'pt_chip_top'
instances = json.loads(manifest.read_text())['instances']
result = dict(manifest=digest(manifest),masters=digest(masters),stream=digest(stream),cells={})
assert result['stream'] in ('93f0647b83e34f9ae1780d938258c97acc54cbb17207694a9805a412ab5be673',
                            '32951a5cf832edfdd5948c1278b42666441bf89911effe515c1f82887b176e63')
selected = """core_bias pll_cdr pll_tx cdr prescale_hf clockmux pll_vreg2 lna lna_ind_p
lna_ind_n lna_deg_p lna_deg_n rxmix_i rxmix_q lo_ext bbfilter_i bbfilter_q adc_i adc_q refbuf"""
for name in selected.split():
    inst, = [i for i in instances if i['name']==name]
    master = meta[inst['master']]
    path = Path('/repo') / master['gds']
    assert digest(path).startswith(master['sha'])
    reference = load(path)
    actual = chip.cell(inst['cell'])
    ref = reference.cell(inst['cell']) or reference.top_cell()
    match, = [i for i in chip.top_cell().each_inst()
              if i.cell == actual and str(i.trans)==inst['trans']]
    assert not match.is_regular_array()
    layers = sorted({(i.layer,i.datatype) for layout in (reference,chip)
                     for i in layout.layer_infos()})
    records = {}
    for layer in layers:
        a,b = region(reference,ref,layer),region(chip,actual,layer)
        if a.is_empty() and b.is_empty():
            continue
        assert (a ^ b).is_empty(), (name, layer)
        records['%d/%d'%layer] = a.area()
    assert records
    result['cells'][name] = dict(gds=master['gds'],sha=digest(path),transform=inst['trans'],
                                 cell=actual.name,zero_xor_area_dbu2=records)
print(json.dumps(result,indent=2))
