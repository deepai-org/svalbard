"""Compare a diagnostic 10 ns low with an RTL-timed release from a disabled state."""
import hashlib,json,subprocess,sys
from pathlib import Path

here = Path(__file__).resolve().parent
out = Path(sys.argv[1]).resolve()
variant = sys.argv[2]
assert variant in ('brief', 'spi', 'free')
subprocess.run([sys.executable, str(here / 'ring.py'), str(out)], check=True)
path = out / 'tb.cir'
s = path.read_text()
t = 16 if variant == 'brief' else 10056
if variant != 'free':
    for amp in ('3.3', '10u'):
        original = f'PWL(0 0 2n 0 2.1n {amp})'
        assert s.count(original) == (2 if amp == '3.3' else 1)
        pulse = f'PWL(0 0 2n 0 2.1n {amp} 6n {amp} 6.1n 0 {t}n 0 {t}.1n {amp})'
        s = s.replace(original,pulse)
if variant != 'brief':
    # Unlike the diagnostic clamp, no external VCTRL drive exists in the RF macro.
    s = '\n'.join(line for line in s.splitlines() if not line.startswith(('.ic ', 'VPRE ', 'VPC ', 'SPRE ', '.model swpre ')))+'\n'
    s = s.replace('ib en vdd 0 0 vdd','ib en ens 0 0 vdd')
    if variant == 'free':
        s = s.replace('tran 5p 65n','tran 5p 200n')
    else:
        # Keep the reference running during the 10.05 us pause. An isolated
        # source adds breakpoints only during restart. Check the saved steps.
        s = s.replace('.control',f'Vstep step 0 pulse(0 1 {t-1}n 4p 4p 4p 16p)\nRstep step 0 1g\n.control')
        s = s.replace('tran 5p 65n 0 4p', f'tran 5p {t+200}n 0 1n')
path.write_text(s)
info = json.loads((out/'inputs.json').read_text())
for p in (path,Path(__file__)):
    info['hashes'][str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
info['variant'] = variant
(out/'inputs.json').write_text(json.dumps(info,indent=2))
