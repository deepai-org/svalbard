"""Isolated equal-length M3 wires with three width rules in one DEF."""
from pathlib import Path
layers=[(280,30000),(560,60000),(1120,90000)]
rows=['VERSION 5.8 ;','DIVIDERCHAR "/" ;','BUSBITCHARS "[]" ;','DESIGN width_control ;','UNITS DISTANCE MICRONS 1000 ;','DIEAREA ( 0 0 ) ( 200000 120000 ) ;']
for l in range(1,6):
    for axis in 'XY':rows.append(f'TRACKS {axis} 560 DO 200 STEP 560 LAYER Metal{l} ;')
rows+=['NONDEFAULTRULES 3 ;']
for width,_ in layers:
    rows.append(f' - W{width} '+ ' '.join(f'+ LAYER Metal{l} WIDTH {width if l==3 else 560} SPACING 560' for l in range(1,6))+' ;')
rows+=['END NONDEFAULTRULES','COMPONENTS 0 ;','END COMPONENTS','PINS 6 ;']
for width,y in layers:
    for i,x in enumerate([20000,120000]):
        rows.append(f" - P{width}_{i} + NET N{width} + DIRECTION {['INPUT','OUTPUT'][i]} + USE SIGNAL + PORT + LAYER Metal3 ( -140 -140 ) ( 140 140 ) + FIXED ( {x} {y} ) N ;")
rows+=['END PINS','NETS 3 ;']
for width,y in layers:
    rows.append(f' - N{width} ( PIN P{width}_0 ) ( PIN P{width}_1 ) + USE SIGNAL + NONDEFAULTRULE W{width} + ROUTED Metal3 ( 20000 {y} ) ( 120000 * ) ;')
rows+=['END NETS','END DESIGN']
Path('straight/route/routed.def').write_text('\n'.join(rows)+'\n')
