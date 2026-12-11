import sys
import json
import numpy as np
from pathlib import Path

end = float(sys.argv[1]) * 1e-9 if len(sys.argv) == 2 else 4e-9
p = Path('mixer-switches.dat')
with p.open() as f:
    names = f.readline().lower().split()
    data = np.loadtxt(f)
assert names[0] == 'time' and data.shape[1] == len(names) == 13
t = data[:, 0]
assert np.isfinite(data).all() and np.all(np.diff(t) > 0) and abs(t[-1] - end) <= 1e-14
# Use the final four full periods of this startup capture.
period = 1 / 2.4e9
windows = [end - i * period for i in reversed(range(5))]
assert np.diff(t).max() < period / 40
def volts(name):
    return data[:, names.index('v(' + name + ')')]
report = {}
for ch, rf in [('i','rfo'), ('q','rfq')]:
    for polarity in ['p','n']:
        gate = volts('l' + ch + polarity)
        for side, other in [('p',polarity), ('n','n' if polarity == 'p' else 'p')]:
            a = volts(rf + '_' + side + '_mx')
            b = volts('x' + ch + '.x_' + other)
            # Treat the lower-potential diffusion as the effective nMOS source.
            drive = gate - np.minimum(a, b)
            cycles = [drive[(t >= start) & (t < stop)] for start, stop in zip(windows, windows[1:])]
            report[f'{ch}_{polarity}_rf{side}'] = dict(
                lowest_cycle_peak_V=min(float(x.max()) for x in cycles),
                highest_cycle_minimum_V=max(float(x.min()) for x in cycles),
                off_limit_missed_cycles=sum(int(x.min() > 0.50) for x in cycles))
print(json.dumps(dict(window_ns=[v * 1e9 for v in (windows[0], windows[-1])], switches=report), indent=2))
