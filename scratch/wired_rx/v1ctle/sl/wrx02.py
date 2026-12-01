"""WRX-02: published pt_slicer (current generated/slicer.ext.spice) at the SL common mode pt_ctle r5 delivers.
Reuses r10ctle/sl10.py (sims.py benches, CM override) with results redirected here.  usage: wrx02.py plan|offs <ck> <cm>"""
import sys
from pathlib import Path
sys.path.insert(0, '/home/ubuntu/svalbard/scratch/wired_rx/r10ctle')
import lib10 as L
H = Path(__file__).resolve().parent
L.H = H; L.RUN = H / 'run'; L.RUN.mkdir(exist_ok=True); L.NET = H / 'net'; L.NET.mkdir(exist_ok=True)
import sl10
RINGS = (625e6, 781.25e6, 810e6)          # quarter rate: 2.5 / 3.125 / 3.24 Gb/s
src = sl10.plan.__code__
import inspect
code = inspect.getsource(sl10.plan).replace('rings = (312.5e6, 625e6, 337.5e6, 405e6)', 'rings = RINGS')
ns = dict(sl10.__dict__); ns['RINGS'] = RINGS; exec(code, ns)
a = sys.argv[1:]
if a[0] == 'plan': ns['plan'](a[1], float(a[2]), 'trimmed' in a)
if a[0] == 'offs': sl10.offs(a[1], float(a[2]))
