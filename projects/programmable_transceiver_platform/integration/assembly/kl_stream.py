# Stage `stream` (tool image, KLayout python):  tool.sh <chip> python3 /asm/kl_stream.py
# The router's wiring (/run/route/routed.def: wires and vias only, read with the PDK layer map) is merged into
# /run/placed.gds -> /run/chip/pt_chip_top.gds (top cell pt_chip_top), the assembled routed chip that the checks read from
# disk. Block and pad macros of the DEF are dropped (the placed GDS holds the real cells).
import glob, json, os, sys
import klayout.db as db
sys.path.insert(0, '/asm')
import common as C
TLEF = '/pdk/gf180mcuD/libs.ref/gf180mcu_fd_sc_mcu7t5v0/techlef/gf180mcu_fd_sc_mcu7t5v0__nom.tlef'
MAP = '/pdk/gf180mcuD/libs.tech/klayout/tech/gf180mcu.map'
DEF = os.environ.get('DEF', '/run/route/routed.def')
CD = '/run/' + os.environ.get('CHIP_DIR', 'chip')      # CHIP_DIR=preroute: the placed chip without router wiring (lint's preshort check)
opt = db.LoadLayoutOptions(); cfg = opt.lefdef_config
cfg.map_file = MAP; cfg.read_lef_with_def = False
cfg.lef_files = [TLEF, '/asm/hookmc_vias.lef']+sorted(glob.glob('/run/lef/*.lef'))      # HOOKMC vias (route.tcl)
cfg.produce_net_names = False; cfg.produce_pin_names = False; cfg.produce_inst_names = False
cfg.produce_cell_outlines = False; cfg.produce_regions = False; cfg.produce_blockages = False; cfg.produce_obstructions = False
cfg.produce_labels = False
cfg.macro_resolution_mode = 1
w = db.Layout(); w.read(DEF, opt); wt = w.top_cell()
macros = set()
for f in cfg.lef_files[1:]:
    for line in open(f):
        if line.startswith('MACRO '): macros.add(line.split()[1])
drop = 0
for i in list(wt.each_inst()):
    if i.cell.name in macros or i.cell.name.split('$')[0] in macros: i.delete(); drop += 1
for c in [c for c in w.top_cells() if c.name != wt.name]: w.prune_cell(c.cell_index(), -1)
ly = db.Layout(); ly.read('/run/placed.gds'); top = ly.cell('pt_chip_top')
wc = ly.create_cell('pt_top_wiring')
wc.copy_tree(wt)
top.insert(db.CellInstArray(wc.cell_index(), db.Trans()))
os.makedirs(CD + '', exist_ok=True)
ly.write(CD + '/pt_chip_top.gds')
# manifest for the sign-off flows (integration/signoff: keep-outs, DRC attribution, LVS by name)
PL = json.load(open('/run/place.json')); PADS = json.load(open('/run/pads.json'))
man = dict(top='pt_chip_top', instances=[])
for n, b in PL['blocks'].items():
    man['instances'].append(dict(name=n, master=b['master'], cell=b.get('cell', b['master']), trans=b['trans'], kind=b['kind'], bbox=b['bbox'], in_conn=b['in_conn']))
for n, v in PADS['pads'].items():
    man['instances'].append(dict(name=n, master=v['master'], cell=v['master'], trans=v['trans'], kind='published', bbox=v['bbox'], in_conn=True))
# provider ring cells of the conn's provider instances (host, debug_pads, pad_por_bypass, atb*_io, supply pads), one per bond
# site, named io_<site> as in the DEF: LVS binds them like blocks (chips/provider_io gives the reference pins and ties)
_ri = next(i for i in top.each_inst() if i.cell.name == 'retained_provider_ring')
_rc = [(c.cell.name, _ri.trans*c.trans, c.bbox().transformed(_ri.trans)) for c in _ri.cell.each_inst()]
inst, _p, _m = C.load(os.environ['CHIP'])
man['provider_mismatch'] = []
for r in (C.provider_sites(inst, C.bond(os.environ['CHIP'])) if C.KH_CONN else []):
    bb = PADS['io'].get(r['site'], {}).get('bbox')
    hit = [(cn, t, b) for cn, t, b in _rc if bb and abs(b.left/1000-bb[0]) < 0.01 and abs(b.bottom/1000-bb[1]) < 0.01 and abs(b.right/1000-bb[2]) < 0.01]
    if len(hit) != 1 or hit[0][0].split('$')[0] != r['cell']:
        man['provider_mismatch'].append(dict(site=r['site'], want=r['cell'], have=[h[0] for h in hit])); continue
    cn, t, b = hit[0]
    man['instances'].append(dict(name=r['name'], master=r['cell'], cell=cn, trans=str(t), kind='provider', bbox=[b.left/1000, b.bottom/1000, b.right/1000, b.top/1000], in_conn=True, conn_inst=r['inst']))
json.dump(man, open(CD + '/manifest.json', 'w'), indent=0)
owner = {}
for i in top.each_inst():
    c = i.cell
    for ci in [c.cell_index()]+list(c.called_cells()): owner.setdefault(ly.cell(ci).name, set()).add(c.name)
json.dump({k: sorted(v) for k, v in owner.items()}, open(CD + '/cell_owner.json', 'w'))
stat = {f'{ly.get_info(li)}': db.Region(wc.begin_shapes_rec(li)).count() for li in ly.layer_indexes() if not db.Region(wc.begin_shapes_rec(li)).is_empty()}
json.dump(dict(def_file=DEF, macro_instances_dropped=drop, wiring_shapes=stat), open(CD + '/stream.json', 'w'), indent=0)
print('dropped', drop, 'macro instances; wiring shapes per layer', stat)
