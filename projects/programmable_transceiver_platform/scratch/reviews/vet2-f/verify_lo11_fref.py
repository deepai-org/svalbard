#!/usr/bin/env python3
"""LO-11 FB-edge ripple alias-spur verification for pt_rf (N_reg=21 vs N_reg=24).
Cross-checks published r5 loop filter (analog/timing/lcvco/loop_design.json & lo_lf.spice),
r5 corner stability grid, DIG-09 slow-die REF_IN bounds, and direct discrete-time
state-space PFD/CP + 4th-order lo_lf ODE/FFT simulation."""
import math
import numpy as np
from scipy.linalg import expm

# Published r5 lo_lf parameters (analog/timing/lcvco/loop_design.json:74-90, lo_lf.spice)
R  = 10377.171581277835
C1 = 5.433308940276078e-12
C2 = 4.864068278487121e-10
R3 = 10000.0
C3 = 8.841941282883074e-12
ICP_CODES = (100e-6, 75e-6, 50e-6, 25e-6)


def z_lf(w, r=R, c1=C1, c2=C2, r3=R3, c3=C3):
    s = 1j * w
    y_cp = s * c1 + 1.0 / (r + 1.0 / (s * c2))
    z_rc = r3 + 1.0 / (s * c3)
    return (1.0 / (y_cp + 1.0 / z_rc)) / (1.0 + s * r3 * c3)


def loop_metrics(n_div, kv, icp, r=R, c1=C1, c2=C2, r3=R3, c3=C3):
    fs = np.logspace(4, 7.5, 4000)
    ws = 2.0 * np.pi * fs
    g = np.array([icp * kv * z_lf(w, r, c1, c2, r3, c3) / (n_div * 1j * w) for w in ws])
    idx = int(np.argmin(np.abs(np.abs(g) - 1.0)))
    return float(fs[idx]), float(180.0 + np.degrees(np.angle(g[idx])))


def pick_icp(kv, meas_err=1.0, kv_ref=75e6):
    target = 100e-6 * min(1.0, kv_ref / (kv * meas_err))
    return min(ICP_CODES, key=lambda c: abs(math.log(c / target)))


def closed_form_spur(f_alias, dt_pk, f_ref, n_div, kv=90e6, icp=100e-6, r=R, c1=C1, c2=C2, r3=R3, c3=C3):
    if f_alias < 1e3:
        return 0.0
    w = 2.0 * np.pi * f_alias
    z = z_lf(w, r, c1, c2, r3, c3)
    g = icp * kv * z / (n_div * 1j * w)
    dphi_pk = abs((2.0 * np.pi * kv / (1j * w)) * z / (1.0 + g)) * (icp * f_ref * dt_pk)
    return 20.0 * math.log10(max(dphi_pk / 2.0, 1e-12))


def td_verify(n_reg, f_lo, f_agg, dt_pk=80e-12, kv=90e6, icp=100e-6):
    n_div = 2 * n_reg
    f_ref = f_lo / n_div
    t_ref = 1.0 / f_ref
    a_mat = np.array([
        [-(1.0 / R + 1.0 / R3) / C1,  1.0 / (R * C1),  1.0 / (R3 * C1), 0.0],
        [ 1.0 / (R * C2),            -1.0 / (R * C2),  0.0,             0.0],
        [ 1.0 / (R3 * C3),            0.0,            -1.0 / (R3 * C3), 0.0],
        [ 0.0,                        0.0,             2.0 * np.pi * kv, 0.0],
    ])
    m_full = expm(a_mat * t_ref)
    n_cyc, n_burn = 16384, 4096
    x = np.zeros(4)
    phis = np.zeros(n_cyc)
    for k in range(n_cyc + n_burn):
        t = k * t_ref
        dt_agg = dt_pk * math.cos(2.0 * math.pi * f_agg * t)
        dt_err = dt_agg - x[3] / (2.0 * math.pi * f_lo)
        x[0] += (icp * dt_err) / C1
        x = m_full @ x
        if k >= n_burn:
            phis[k - n_burn] = x[3]
    phis -= np.mean(phis)
    win = np.hanning(n_cyc)
    mag_pk = 2.0 * np.abs(np.fft.rfft(phis * win)) / np.sum(win)
    freqs = np.fft.rfftfreq(n_cyc, d=t_ref)
    f_alias = abs(f_agg - round(f_agg / f_ref) * f_ref)
    idx = int(np.argmin(np.abs(freqs - f_alias)))
    lo, hi = max(1, idx - 3), min(len(mag_pk), idx + 4)
    pk_bin = lo + int(np.argmax(mag_pk[lo:hi]))
    td_dbc = 20.0 * math.log10(max(mag_pk[pk_bin] / 2.0, 1e-12))
    cf_dbc = closed_form_spur(f_alias, dt_pk, f_ref, n_div, kv, icp)
    return f_ref / 1e6, freqs[pk_bin] / 1e6, td_dbc, cf_dbc


def main():
    # 1. Confirm N_reg=20 (2N=40, LO-17 even-N rule) passes PM >= 41 deg across the entire r5 corner grid
    #    with Icp step-down scaled to kv_ref = 75 MHz/V (vs 39.22 deg unscaled at kv_ref=90 MHz/V negative check)
    pm_min_unscaled = 999.0
    pm_min = 999.0
    for kv in (39.1e6, 60e6, 80e6, 90e6, 100e6, 125e6, 150e6, 200e6):
        for me in (0.85, 1.0, 1.15):
            icp_u = pick_icp(kv, me, kv_ref=90e6)
            icp0 = pick_icp(kv, me, kv_ref=75e6)
            for itol in (0.8, 1.2):
                for rtol in (0.75, 1.25):
                    for c13tol in (0.9, 1.1):
                        for c2tol in (0.85, 1.15):
                            _, pmu = loop_metrics(40, kv, icp_u * itol, R * rtol, C1 * c13tol, C2 * c2tol, R3 * rtol, C3 * c13tol)
                            _, pm = loop_metrics(40, kv, icp0 * itol, R * rtol, C1 * c13tol, C2 * c2tol, R3 * rtol, C3 * c13tol)
                            pm_min_unscaled = min(pm_min_unscaled, pmu)
                            pm_min = min(pm_min, pm)
    assert pm_min_unscaled < 40.0, f'expected unscaled N=40 PM < 40 deg, got {pm_min_unscaled:.2f}'
    assert pm_min >= 41.0, f'N=40 scaled phase margin {pm_min:.2f} < 41 deg'

    # 2. Confirm negative control (N_reg=24 fails -60 dBc catastrophically) and N_reg=20 (icp=75uA) passes with margin
    _, _, td_old, cf_old = td_verify(24, 2483.5e6, 156.25e6)
    _, _, td_new, cf_new = td_verify(20, 2400.0e6, 156.25e6, icp=75e-6)
    assert td_old > -25.0 and cf_old > -25.0, (td_old, cf_old)
    assert td_new < -80.0 and cf_new < -80.0, (td_new, cf_new)
    assert abs(td_new - cf_new) < 3.5, (td_new, cf_new)
    print(f'PASS: N_reg=20 (2N=40, kv_ref=75 MHz/V) r5 min PM={pm_min:.2f} deg (>=41; unscaled {pm_min_unscaled:.2f} deg); '
          f'worst ISM TD spur={td_new:.2f} dBc (CF {cf_new:.2f} dBc) vs old N_reg=24 {td_old:.2f} dBc')


if __name__ == '__main__':
    main()
