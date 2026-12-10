"""Pack the RF LO cluster on a 1 um grid, using exact released outlines and pad clearances."""
import ctypes as C
import json
import re
import sys
from pathlib import Path

root=Path(sys.argv[1])
fp=json.loads((root/'floorplan.json').read_text())
pads=json.loads((root/'fp_pads.json').read_text())
names=['qvco','lo_mmd','lo_vreg','lo_vtdet','lo_ext','lo_obs','lo_obs_q','lo_mmd_qdum','decap_vddlo','decap_vddlo_b','atb1_leaf41']
blocks=fp['blocks']
names += [n for n,v in blocks.items() if n not in names and (n.startswith('atb') or n.startswith('decap_tile')) and v['rect'][2]>=1800 and 1050<v['rect'][1]<2115]
rows=['(set-option :timeout 45000)']
placed=[]
for name in names:
    a,b,c,d=blocks[name]['rect']
    w,h=round((c-a)*100),round((d-b)*100)
    x,y='x'+name,'y'+name
    for v in (x,y):
        rows.append(f'(declare-const {v} Int)')
    # positions in um, extents in 0.01 um
    l,b=f'(* 100 {x})',f'(* 100 {y})'
    r,t=f'(+ {l} {w})',f'(+ {b} {h})'
    rows.append(f'(assert (and (>= {x} 1650) (>= {y} 452) (<= {r} 348000) (<= {t} 278000)))')
    if name=='qvco':
        rows.append(f'(assert (<= {y} 652))')
    fixed=[v['rect'] for n,v in blocks.items() if n not in names]+[v for rects in pads.values() for v in rects]
    for A,B,D,E in [tuple(round(z*100) for z in rect) for rect in fixed if rect[2]>=1648 and rect[1]<=2782]+placed:
        rows.append(f'(assert (or (<= (+ {r} 200) {A}) (<= (+ {D} 200) {l}) (<= (+ {t} 200) {B}) (<= (+ {E} 200) {b})))')
    placed.append((l,b,r,t))
rows += ['(assert (and (>= xdecap_vddlo xlo_vreg) (<= (+ xdecap_vddlo 455) (+ xlo_vreg 1093)) (= ydecap_vddlo (+ ylo_vreg 410)) ))']
rows+=['(check-sat)','(get-value ('+' '.join(axis+n for n in names for axis in ('x','y'))+'))']
lib=C.CDLL('libz3.so.4')
lib.Z3_mk_config.restype=C.c_void_p
lib.Z3_mk_context.argtypes=[C.c_void_p];lib.Z3_mk_context.restype=C.c_void_p
lib.Z3_eval_smtlib2_string.argtypes=[C.c_void_p,C.c_char_p];lib.Z3_eval_smtlib2_string.restype=C.c_char_p
ctx=lib.Z3_mk_context(lib.Z3_mk_config())
out=lib.Z3_eval_smtlib2_string(ctx,'\n'.join(rows).encode()).decode()
print(out)
