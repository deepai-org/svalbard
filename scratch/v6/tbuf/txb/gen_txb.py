"""v6 Item 6 pt_txpad_bias regen with BUF_REF top resistor RR_T at w=2 l=$TXB_REFT_L um (ratio ~0.6 VDD; shipped 20 um = VDD/2),
through generate_ext/generate_dist; port antenna diodes skipped on EN / EN_DET as in the shipped v4 cell (as v5 txb/gen_nodiode.py).
usage: TXB_REFT_L=13.33 gen_txb.py --scratch DIR --publish DIR pt_txpad_bias"""
import os, sys
D = '/home/ubuntu/svalbard-v6a-tb/projects/programmable_transceiver_platform/analog/core_support/distribution'
sys.path.insert(0, D); sys.argv = ['generate_ext.py'] + sys.argv[1:]
import circuits_ext
L = float(os.environ['TXB_REFT_L'])
_orig = circuits_ext.Circuit.r
def r(self, name, a, b, **kw):
    if self.name == 'pt_txpad_bias' and name == 'RR_T': kw = dict(w=2.0, l=L)
    return _orig(self, name, a, b, **kw)
circuits_ext.Circuit.r = r
import generate_dist as gd, layoutlib
gd.ANALOG_IMAGE = 'sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305'
layoutlib.PORT_DIODE_SKIP |= {'EN', 'EN_DET'}
exec(open(D + '/generate_ext.py').read())
