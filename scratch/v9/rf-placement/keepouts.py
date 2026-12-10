"""Emit temporary external LO guide obstacles in die coordinates for the XT-01 trial."""
import json
import sys
from pathlib import Path

root=Path(sys.argv[1])
fp=json.loads((root/'floorplan.json').read_text())
blocks=fp['blocks']
pads=json.loads((root/'pads.json').read_text())['pads']
rectangles=[v['rect'] for n,v in blocks.items() if n in ('qvco','lna') or n.startswith(('lna_ind','lna_deg'))]
rectangles += [r for n,v in pads.items() if n.startswith('pad_rf_') for r in v['footprint']]
bounds=fp['die']
for r in rectangles:
    box=[max(bounds[0],r[0]-205),max(bounds[1],r[1]-205),min(bounds[2],r[2]+205),min(bounds[3],r[3]+205)]
    coords=' '.join(f'{v:.3f}' for v in box)
    for layer in range(2,6):
        print(f'create_obstruction -region {{{coords}}} -layer Metal{layer}')
