# Real MOS decap cells for the assembly (coordinator 2026-11-29: the 'decap' masters were empty placeholders).
# A cell is an array of pt_decap_tile (analog/decap, 40 x 40 um, 3.72 pF at 1 MHz, sha-pinned GDS), rows mirrored so the
# Metal1 rails are shared: rail k at y = 40 k is VSS for even k, VDD for odd k. Each rail carries a Metal2 + Metal3 bar
# (Via1 / Via2 rows) over its full length; the Metal3 bars are the cell's VDD / VSS pins. The assembly drops Via3 from the
# bars onto the grid's live Metal4 straps of the same net (kl_place, 'decap hookup').
# Layers used: tile (COMP .. Metal2) + Metal2 / Metal3 bars. Metal4 / Metal5 stay free (grid, MIM above).
import hashlib, math
import klayout.db as db

TILE_GDS = '/repo/projects/programmable_transceiver_platform/analog/decap/generated/pt_decap_tile.gds'
TILE_SHA = 'a88ef9646b27420138972e527c39a054bcc04b7fb4b37b1d6d61d22c56af0513'    # = generated/pt_decap_tile-kldrc.json (0 / 0)
TILE = 40.0
TILE_PF = 3.72              # analog/decap/README.md: tt / 27 C / 3.3 V at 1 MHz (3.63 pF at 100 MHz)
um = lambda v: int(round(v*1000))
_tile = {}


def tile_cell(ly):
    if ly in _tile: return _tile[ly]
    sha = hashlib.sha256(open(TILE_GDS, 'rb').read()).hexdigest()
    assert sha == TILE_SHA, f'pt_decap_tile.gds sha {sha} != checked {TILE_SHA}'
    src = db.Layout(); src.read(TILE_GDS)
    c = ly.cell('pt_decap_tile') or ly.create_cell('pt_decap_tile')
    if c.is_empty(): c.copy_tree(src.cell('pt_decap_tile'))
    _tile[ly] = c
    return c


def _vrow(cell, lay, x0, x1, yc, pitch=0.8, off=0.0):
    n = int((x1 - x0 - 0.26) // pitch) + 1
    s = x0 + (x1 - x0 - 0.26 - (n - 1)*pitch)/2 + off
    for i in range(n):
        x = s + i*pitch
        if x + 0.26 <= x1: cell.shapes(lay).insert(db.Box(um(x), um(yc - 0.13), um(x + 0.26), um(yc + 0.13)))
    return n


def build(ly, name, w, h):
    """Cell `name`, outline w x h um, floor(w/40) x floor(h/40) tiles from the origin. Returns (cell, pins, info)."""
    nx, ny = int(w // TILE + 1e-6), int(h // TILE + 1e-6)
    assert nx >= 1 and ny >= 1, (name, w, h)
    t = tile_cell(ly)
    c = ly.create_cell(name)
    for j in range(ny):
        tr = db.Trans(db.Vector(0, um(j*TILE))) if j % 2 == 0 else db.Trans(db.Trans.M0, db.Vector(0, um((j + 1)*TILE)))
        c.insert(db.CellInstArray(t.cell_index(), tr, db.Vector(um(TILE), 0), db.Vector(0, 0), nx, 1))
    L = {k: ly.layer(*v) for k, v in dict(m2=(36, 0), m3=(42, 0), v1=(35, 0), v2=(38, 0), m3l=(42, 10), bnd=(0, 0)).items()}
    X0, X1 = 0.5, nx*TILE - 0.5
    pins = {'VDD': [], 'VSS': []}
    for k in range(ny + 1):
        net = 'VSS' if k % 2 == 0 else 'VDD'
        yc = k*TILE
        if k == 0: y0, y1 = 0.2, 1.1          # edge bars 0.2 um in: stacked cells keep M2.2a / M3.2a (plan-rf25e decap_bank_04 / _05)
        elif k == ny: y0, y1 = yc - 1.1, yc - 0.2
        else: y0, y1 = yc - 1.0, yc + 1.0
        b = db.Box(um(X0), um(y0), um(X1), um(y1))
        c.shapes(L['m2']).insert(b); c.shapes(L['m3']).insert(b)
        ym = (y0 + y1)/2
        _vrow(c, L['v1'], X0 + 0.2, X1 - 0.2, ym)
        _vrow(c, L['v2'], X0 + 0.2, X1 - 0.2, ym, off=0.4)
        c.shapes(L['m3l']).insert(db.Text(net, db.Trans(db.Vector(um((X0 + X1)/2), um(ym)))))
        pins[net].append(('Metal3', [X0, y0, X1, y1]))
    c.shapes(L['bnd']).insert(db.Box(0, 0, um(w), um(h)))
    info = dict(tiles=nx*ny, nx=nx, ny=ny, w=w, h=h, mos_pF=round(nx*ny*TILE_PF, 2))
    return c, pins, info


def write_lef(path, key, w, h, pins):
    """No pins for the router (the assembly draws the Via3 onto the grid itself; plan-rf25: unconnected Metal3 pin bars kept
    DRT at ~380 violations): OBS Metal1 / Metal2 full, Metal3 the rail bars + 0.5 um (the rest of Metal3 stays routable)."""
    Lr = [f'MACRO {key}', '  CLASS BLOCK ;', '  ORIGIN 0 0 ;', f'  FOREIGN {key} 0 0 ;', f'  SIZE {w:.3f} BY {h:.3f} ;', '  SYMMETRY X Y R90 ;']
    Lr += ['  OBS', '    LAYER Metal1 ;', f'      RECT 0 0 {w:.3f} {h:.3f} ;', '    LAYER Metal2 ;', f'      RECT 0 0 {w:.3f} {h:.3f} ;', '    LAYER Metal3 ;']
    Lr += [f'      RECT {max(0, r[0]-0.5):.3f} {max(0, r[1]-0.5):.3f} {min(w, r[2]+0.5):.3f} {min(h, r[3]+0.5):.3f} ;' for p, rs in sorted(pins.items()) for ln, r in rs]
    Lr += ['  END', f'END {key}', '']
    open(path, 'w').write('\n'.join(Lr))


def has_devices(ly, cell):
    """True if the cell's hierarchy draws a MOS gate (POLY2 30/0 over COMP 22/0)."""
    li = ly.find_layer(22, 0); lp = ly.find_layer(30, 0)
    if li is None or lp is None: return False
    comp = db.Region(cell.begin_shapes_rec(li)); poly = db.Region(cell.begin_shapes_rec(lp))
    return not (comp & poly).is_empty()
