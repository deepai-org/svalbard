"""Exercise the extracted TX LO buffer with the routed TX chain and an external quadrature drive."""
import argparse
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
for arg in ('carrier', 'reference', 'output'):
    parser.add_argument(arg, type=Path)
args = parser.parse_args()
carrier = args.carrier.read_text().split('.control\n')[0]
reference = args.reference.read_text()
buffer = re.search(r'^\.include (\S+/pt_lo_txbuf\.rc\.spice)$', reference, re.M)
if buffer is None or not Path(buffer[1]).is_file():
    raise ValueError('missing extracted LO buffer')
drive = re.search(r'^VTB_IP .*?^XTB [^\n]+$', reference, re.M | re.S)
if drive is None:
    raise ValueError('missing quadrature drive')
carrier, replaced = re.subn(r'^\.include \S+/lo_pwl\.inc$', buffer[0] + '\n' + drive[0], carrier, flags=re.M)
if replaced != 1 or not all(f'R_TXLO_{leg}' in carrier for leg in ('IP','IN','QP','QN')):
    raise ValueError('expected one playback source and four TXLO routes')
args.output.write_text(carrier + """.control
tran 3p 16n 4n 4p
set wr_singlescale
wrdata driven-lo.dat v(loip,loin) v(loqp,loqn) v(loip_TXLO_IP,loin_TXLO_IN) v(loqp_TXLO_QP,loqn_TXLO_QN) v(lp,ln)
quit
.endc
.end
""")
