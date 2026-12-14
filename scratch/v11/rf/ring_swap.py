"""Stage only the RF CDR macro ECO. Run with the pinned image's Python and pya."""
import hashlib, json, sys
from pathlib import Path
import pya
if not __debug__:raise RuntimeError('assertions required')
ROOT='pt_pll_ring'
TOP='pt_chip_top'
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''):h.update(block)
    return h.hexdigest()
def load(path,name):
    l=pya.Layout()
    l.read(str(path))
    assert l.dbu==.001 and [c.name for c in l.top_cells()]==[name]
    return l
def same(c,d):
    # LayoutDiff also compares layer tables, including unrelated empty layers.
    a,b=c.layout(),d.layout()
    for info in a.layer_infos():b.layer(info)
    for info in b.layer_infos():a.layer(info)
    return pya.LayoutDiff().compare(c,d,0,0)
def macro(l):
    c=l.cell(ROOT)
    if l.top_cell()!=c:
        inst,=[i for i in l.top_cell().each_inst() if i.cell==c]
        assert str(inst.trans)=='r0 3270920,3984980' and inst.size()==1
        assert c.parent_cells()==1 and sum(1 for _ in c.each_parent_inst())==1
    tree=set(c.called_cells())|{c.cell_index()}
    for k in c.called_cells():
        child=l.cell(k)
        assert child.name.startswith(ROOT+'__'),child.name
        assert all(i.parent_cell_index() in tree for i in child.each_parent_inst())
    return c
def owners(l):
    result={}
    for inst in l.top_cell().each_inst():
        cell=inst.cell
        for k in [cell.cell_index(),*cell.called_cells()]:
            result.setdefault(l.cell(k).name,set()).add(cell.name)
    return {k:sorted(v) for k,v in result.items()}

def clear(c):
    c.prune_subcells(-1)
    c.clear()
def run(old,pub,new,out,identity=False):
    assert not out.exists() and not out.is_symlink()
    assert digest(old)=='32951a5cf832edfdd5948c1278b42666441bf89911effe515c1f82887b176e63'
    assert digest(pub)=='c5bf0dfa87463c34e5da4924db0aa7f377181dea0e86e42cdede76e825dc94ec'
    a=load(old,TOP)
    b=load(pub,ROOT)
    n=load(new,ROOT)
    owner=out.with_name('cell_owner.json')
    assert not owner.exists() and not owner.is_symlink()
    assert owners(a)==json.loads(old.with_name('cell_owner.json').read_text())
    c=macro(a)
    assert same(c,macro(b))
    assert macro(n).bbox()==c.bbox()
    assert same(c,macro(n))==identity
    clear(c)
    c.copy_tree(n.top_cell())
    assert same(macro(a),macro(n))
    opts=pya.SaveLayoutOptions()
    opts.gds2_write_timestamps=False
    a.write(str(out),opts)
    # Compare the serialized candidate, then remove only the exclusive
    # subtree on both sides. Retain placement, parent routing and TX.
    clear(c)
    v=load(out,TOP)
    assert same(macro(v),macro(n))
    new_owners=owners(v)
    clear(macro(v))
    original=load(old,TOP)
    clear(macro(original))
    assert same(original.top_cell(),v.top_cell())
    owner.write_text(json.dumps(new_owners,sort_keys=True))
    print(json.dumps(dict(identity=identity,source=digest(old),published=digest(pub),
                          candidate=digest(new),staged=digest(out)),indent=2))
if __name__=='__main__':
    assert len(sys.argv)==5 or (len(sys.argv)==6 and sys.argv[5]=='--identity')
    run(*(Path(s) for s in sys.argv[1:5]),identity=len(sys.argv)==6)
