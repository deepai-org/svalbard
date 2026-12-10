"""Quasistatic coupling screen for the v7 pad pairs, with straight outward bonds."""
from math import pi
import numpy as np

def mutual_pH(x, pair, length_um, samples=64):
    # Integrate Bz/I of both finite wires across each square turn.
    # Opposite currents close off die; their board return path is excluded.
    flux = 0.
    for width in (265., 210., 155.):  # 290 um outer diameter, 25 um metal, 27.5 um pitch
        u = ((np.arange(samples)+0.5)/samples-0.5)*width
        xx, yy = np.meshgrid(x+u, 1761.12+u)
        for pad_y, sign in zip(pair,(1,-1)):
            dy = yy-pad_y
            # Wires run from (58,pad_y,0) to (58-length,pad_y,0).
            near, far = xx-58, xx-58+length_um
            # Rationalized expression stays finite on the wire axis outside the segment.
            rn, rf = np.hypot(near,dy), np.hypot(far,dy)
            bz = dy*(far**2-near**2)/(rn*rf*(far*rn+near*rf))
            flux += sign*1e-7*1e-6*width**2*bz.mean()
    return abs(flux)*1e12

if __name__=='__main__':
    for pair in [(4354.5,4565.5),(1822.5,2033.5)]:
        for x in (2750.,3290.4):
            for length in (1500,2400,3500):
                m = mutual_pH(x,pair,length)
                # Extracted-QVCO injection calibration, integration-m23 section 6.
                kHz_per_mA = .71*2.45e9/(2*1.42)*2*pi*2.45e9*m*1e-18
                print(pair[0],x,length,round(m,5),round(kHz_per_mA,4))
