"""Check reachable P&R-excluded diodes against signed v8 on both v9 streams."""
from pathlib import Path
import hashlib,json
import klayout.db as db

def read(path,info):
    with Path(path).open('rb') as f:
        assert hashlib.sha256(f.read()).hexdigest()==info['sha256']
    layout=db.Layout()
    layout.read(path)
    return layout

def layers(layout):
    return {(layout.get_info(i).layer,layout.get_info(i).datatype):i for i in layout.layer_indexes()}

def positions(layout,macro,child):
    root=layout.cell(macro)
    index=layout.cell(child).cell_index()
    def visit(cell,trans):
        if cell.cell_index()==index:
            yield str(trans)
        elif index in cell.called_cells():
            for inst in cell.each_inst():
                if inst.cell_index==index or index in inst.cell.called_cells():
                    for t in inst.cell_inst.each_cplx_trans():
                        yield from visit(inst.cell,trans*t)
    return sorted(visit(root,db.ICplxTrans()))

baseline=json.loads(Path('/v8-exclusions.json').read_text())
cases=json.loads(Path('v9-exclusions.json').read_text())
assert len(cases)==4 and len(baseline)==2
reports=[]
for i,chip in enumerate(('wired','rf')):
    ref=baseline[i]
    macro='pt_core_bias_'+chip
    old=read(ref['gds'],ref)
    a=layers(old)
    assert all('dyn_dfxtp_2' not in x for x in ref['reachable_library_cells'])
    for record in cases[i::2]:
        for k in ('exclusions','direct_parent_instances','reachable_library_cells'):
            assert record[k]==ref[k],k
        assert not record['exclusions']['drc_exclude.cells']['used_excluded']
        new=read(record['gds'],record)
        b=layers(new)
        assert old.dbu==new.dbu
        report=dict(chip=chip,baseline=ref['sha256'],candidate=record['sha256'],cells={})
        for ly in [old,new]:
            assert len(positions(ly,'pt_chip_top',macro))==1
        names=record['exclusions']['pnr_exclude.cells']['newly_excluded_used']
        assert len(names)==2
        for name in names:
            assert record['reachable_library_cells'][name]=='gf180mcu_as_sc_mcu7t3v3__diode_2'
            pos=positions(old,macro,name)
            assert pos and pos==positions(new,macro,name)
            covered=[]
            for key in sorted(a.keys()|b.keys()):
                def shapes(ly,m):
                    return db.Region(ly.cell(name).begin_shapes_rec(m[key])) if key in m else db.Region()
                before,after=shapes(old,a),shapes(new,b)
                assert (before^after).is_empty(),(name,key)
                if not before.is_empty():covered.append(key)
            assert covered
            report['cells'][name]=dict(instances=len(pos),relative_transforms=pos,zero_xor_layers=covered)
        reports.append(report)
        del new
    del old
print(json.dumps(reports,indent=2))
