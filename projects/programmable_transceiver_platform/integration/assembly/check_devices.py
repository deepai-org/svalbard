# Gate (coordinator 2026-11-29, after the empty 'decap' placeholders): every placed block's cell must draw devices
# (COMP 22/0 under its hierarchy), unless its master is on the short explicit allow-list below (passives / markers).
#   tool.sh <chip> python3 /asm/check_devices.py [gds rel. to /run, default placed.gds]   (block list: /run/place.json)
# Prints 'DEVICE CHECK PASS' / 'DEVICE CHECK FAIL' (exit 1). NEG_EMPTY=1 adds an empty cell instance: must FAIL.
import fnmatch, json, os, sys
import klayout.db as db
ALLOW = {
    'pt_lna_ind': 'spiral inductor (metal only)',
    'pt_lna_deg': 'degeneration inductor (metal only)',
    'pt_char_rffet_open': 'RF FET de-embedding open (pads + metal only)',
    'pt_char_rffet_short': 'RF FET de-embedding short (pads + metal only)',
    'wtx_tcoil_rsv': 't-coil reservation (metal only)',
}
gds = '/run/' + (sys.argv[1] if len(sys.argv) > 1 else 'placed.gds')
mf = '/run/place.json'
ly = db.Layout(); ly.read(gds); top = ly.cell('pt_chip_top') or ly.top_cell()
man = json.load(open(mf))
blocks = man['blocks']
lc = ly.find_layer(22, 0)
memo = {}
def comp(ci):
    if ci not in memo:
        memo[ci] = lc is not None and not db.Region(ly.cell(ci).begin_shapes_rec(lc)).is_empty()
    return memo[ci]
if os.environ.get('NEG_EMPTY') == '1':
    e = ly.create_cell('neg_empty_block'); e.shapes(ly.layer(0, 0)).insert(db.Box(0, 0, 1000, 1000))
    top.insert(db.CellInstArray(e.cell_index(), db.Trans())); blocks = dict(blocks, neg_empty=dict(master='neg_empty_block', cell='neg_empty_block'))
cells = {}
for i in top.each_inst(): cells.setdefault(i.cell.name, i.cell_index)
bad = []; seen = 0
for n, b in blocks.items():
    c = b.get('cell', b['master']); m = b['master']
    if c not in cells: bad.append((n, c, 'cell not placed')); continue
    seen += 1
    if comp(cells[c]): continue
    if m in ALLOW or c in ALLOW: continue
    bad.append((n, c, 'no devices (no COMP)'))
json.dump(dict(checked=seen, allow=ALLOW, fail=bad), open('/run/device_check.json', 'w'), indent=0)
print(f'blocks checked {seen}; without devices (not allow-listed) {len(bad)}', bad[:12])
print('DEVICE CHECK', 'FAIL' if bad else 'PASS'); sys.exit(1 if bad else 0)
