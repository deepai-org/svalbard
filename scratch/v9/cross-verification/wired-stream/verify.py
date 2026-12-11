"""Require the measured stream identities, ten placed references, old CDR control and shared dummy geometry."""
from pathlib import Path
import json
from hashlib import sha256

root = Path(__file__).resolve().parent


def read(name):
    return json.loads((root/name).read_text())


def check():
    expected = read('../wired-stage-precheck-inputs.json')
    streams = dict(raw=expected['inputs']['chip/pt_chip_top.gds'], filled=expected['release'],
                   v8='b13ff463f85116a8764c01b779f18aaf86d5324d3b01b00130d67c7995a4d2b9')
    real = read('origin/real.json')
    assert real['in_boxes_block'] == 1326 and real['fail'] == real['in_boxes'] == real['in_pad'] == 0
    boxes_hash = sha256((root/'origin/analog_ko.json').read_bytes()).hexdigest()
    refs = read('raw.json')['instances']
    assert set(refs) == {'wiredtx','pll_tx','pll_cdr','pad_wire_tx','pad_hs_rx','ctle','slicer','rxselect','cdr','ptrim'}
    assert all(item['layers'] > 0 and not item['deltas'] for item in refs.values())
    for stage, digest in streams.items():
        origin = read(f'origin/{stage}.json')
        assert origin['sha256'] == digest and origin['boxes_sha256'] == boxes_hash
        assert origin['shapes_sha256'] == read('origin/v8.json')['shapes_sha256']
        assert origin['sources'] == {'pt_wiredtx8_dcomp':{'22':1326}}
        assert origin['total'] == 1326 and origin['by_box'] == {'wiredtx':1326}
        if stage == 'v8':
            continue
        good, control = read(stage+'.json'), read('old-control/'+stage+'.json')
        assert good['stream'] == control['stream'] == digest
        assert good['manifest'] == control['manifest'] == expected['inputs']['chip/manifest.json']
        assert good['instances'] == refs
        differences = {k:v['deltas'] for k,v in control['instances'].items() if v['deltas']}
        assert differences == {'cdr':{'204/0':202767775}}
    print('10 cells matched twice, both old CDR controls detected, 1326 dummy shapes unchanged across three streams')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('requires assertions')
    check()
