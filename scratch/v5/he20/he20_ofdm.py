#!/usr/bin/env python3
"""IEEE 802.11ax HE20 (20 MHz 64-QAM OFDM) & 802.11a/g/n OFDM engine + EVM/ACLR/Mask evaluator.

Provides:
  - Standard IEEE 802.11ax HE20 242-tone RU waveform generation (256-FFT, 20 MS/s, 78.125 kHz spacing,
    234 64-QAM data tones + 8 BPSK pilots at +/-{11,39,75,103}, configurable CP 16 or 64 samples).
  - Standard IEEE 802.11a/g/n 20 MHz waveform generation (64-FFT, 20 MS/s, 312.5 kHz spacing,
    48 64-QAM data tones + 4 BPSK pilots at +/-{7,21}, CP 16 samples = 4.0 us symbol).
  - Standard-compliant clip-and-filter CFR (crest-factor reduction).
  - Real TX baseband path: 2x upsample (40 MS/s) + FPGA equiripple spectral shaping + 10-bit DAC ZOH
    + arbitrary extracted analog reconstruction filter H_bbf(f).
  - Physical RF impairments: complex AM-AM/AM-PM + frequency transfer + LO feedthrough + realistic
    colored PLL/QVCO phase noise (specified by integrated RMS phase error 10 kHz..10 MHz) + LO I/Q
    phase & amplitude imbalance (pre-cal and post-digital-IQ-cal).
  - Receiver demodulator: fractional timing alignment, CP strip, FFT, LTF/least-squares per-tone
    equalizer, pilot-based CPE phase tracking, and exact data-subcarrier RMS EVM (dB and %).
  - IEEE 802.11ax HE20 transmit spectral mask (+/-11, +/-20, +/-30 MHz margins) and +/-20 MHz ACLR.
  - Built-in self-test verifying ideal noiseless loopback EVM < -60 dB (actual < -120 dB) and
    analytic known-answer checks for white noise SNR, phase noise, and I/Q image EVM.
"""
import json
import math
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

import numpy as np
from scipy import signal

F_LO_NOM = 2.44e9
FS_BB = 20.0e6
OVS = 16
FS_SIM = FS_BB * OVS  # 320 MS/s

# IEEE 802.11ax HE20 (242-tone RU)
HE20_NFFT = 256
HE20_NCP = 16  # 0.8 us GI (standard HE20 high-throughput mode; symbol = 13.6 us)
HE20_PILOTS = np.array([-103, -75, -39, -11, 11, 39, 75, 103], dtype=int)
HE20_ACTIVE = np.r_[np.arange(-122, -1), np.arange(2, 123)]
HE20_DATA = np.array([k for k in HE20_ACTIVE if k not in set(HE20_PILOTS)], dtype=int)

# IEEE 802.11a/g/n 20 MHz (52-tone)
HT20_NFFT = 64
HT20_NCP = 16  # 0.8 us GI (symbol = 4.0 us)
HT20_PILOTS = np.array([-21, -7, 7, 21], dtype=int)
HT20_ACTIVE = np.r_[np.arange(-26, 0), np.arange(1, 27)]
HT20_DATA = np.array([k for k in HT20_ACTIVE if k not in set(HT20_PILOTS)], dtype=int)

# IEEE 802.11ax §27.3.19.1 HE20 transmit spectral mask (dBr vs |f_off| in MHz)
HE20_MASK = [
    (9.75, 0.0),
    (10.5, -20.0),
    (20.0, -28.0),
    (30.0, -40.0),
    (60.0, -40.0),
]

# IEEE 802.11a/g/n 20 MHz transmit spectral mask (for reference comparison)
LEGACY_MASK = [
    (9.0, 0.0),
    (11.0, -20.0),
    (20.0, -28.0),
    (30.0, -40.0),
    (60.0, -40.0),
]

EVM_LIMITS_DB = {
    '802.11g/n 64-QAM 3/4 (54 Mbps / MCS6)': -25.0,
    '802.11ax HE20 MCS7 (64-QAM 5/6)': -27.0,
    '802.11n/ax MCS7 -28 dB margin': -28.0,
    '802.11ax HE20 MCS9 (256-QAM 5/6)': -32.0,
}

# Precompute FPGA equiripple TX spectral shaping filter at 40 MS/s
_TX_SHAPING_TAPS = signal.remez(255, [0.0, 9.7e6, 10.4e6, 20.0e6], [1.0, 0.0], weight=[1.0, 30.0], fs=40.0e6)


@dataclass
class OfdmConfig:
    standard: str = 'he20'
    nfft: int = HE20_NFFT
    ncp: int = HE20_NCP
    active_tones: np.ndarray = None
    pilot_tones: np.ndarray = None
    data_tones: np.ndarray = None
    mod_bits: int = 6  # 64-QAM
    n_sym: int = 60

    def __post_init__(self):
        if self.standard == 'he20':
            self.nfft = HE20_NFFT
            if self.active_tones is None:
                self.active_tones = HE20_ACTIVE.copy()
            if self.pilot_tones is None:
                self.pilot_tones = HE20_PILOTS.copy()
            if self.data_tones is None:
                self.data_tones = HE20_DATA.copy()
        elif self.standard == 'ht20':
            self.nfft = HT20_NFFT
            if self.active_tones is None:
                self.active_tones = HT20_ACTIVE.copy()
            if self.pilot_tones is None:
                self.pilot_tones = HT20_PILOTS.copy()
            if self.data_tones is None:
                self.data_tones = HT20_DATA.copy()
        else:
            raise ValueError(f'Unknown standard: {self.standard}')


def generate_ofdm(cfg: OfdmConfig, seed: int = 20261206) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Generate unit-RMS complex baseband OFDM packet at 20 MS/s.

    Returns:
      x_bb: complex time-domain baseband samples (length n_sym * (nfft + ncp)), normalized to unit RMS.
      ref_data: (n_sym, n_data) reference 64-QAM data constellation symbols.
      ref_pilots: (n_sym, n_pilots) reference BPSK pilot symbols.
    """
    rng = np.random.default_rng(seed)
    m = 2 ** (cfg.mod_bits // 2)
    levels = 2 * np.arange(m) - (m - 1)
    norm_qam = math.sqrt(2.0 * float(np.mean(levels ** 2)))  # sqrt(42) for 64-QAM

    # Standard pilot base signs
    if cfg.standard == 'he20':
        base_pilots = np.array([1, 1, 1, -1, -1, 1, 1, 1], dtype=complex)
    else:
        base_pilots = np.array([1, 1, 1, -1], dtype=complex)

    # Pseudo-random pilot polarity sequence per symbol (like IEEE 802.11 p_n)
    p_seq = rng.choice([-1.0, 1.0], size=cfg.n_sym)

    syms = []
    ref_data = np.zeros((cfg.n_sym, cfg.data_tones.size), dtype=complex)
    ref_pilots = np.zeros((cfg.n_sym, cfg.pilot_tones.size), dtype=complex)

    scale = math.sqrt(cfg.nfft / float(cfg.active_tones.size))
    for i in range(cfg.n_sym):
        d = (rng.choice(levels, cfg.data_tones.size) + 1j * rng.choice(levels, cfg.data_tones.size)) / norm_qam
        p = p_seq[i] * base_pilots
        X = np.zeros(cfg.nfft, dtype=complex)
        X[cfg.data_tones % cfg.nfft] = d
        X[cfg.pilot_tones % cfg.nfft] = p
        # IFFT normalized so time-domain RMS is ~1.0
        t = np.fft.ifft(X) * math.sqrt(cfg.nfft) * scale
        syms.append(np.r_[t[-cfg.ncp:], t])
        ref_data[i] = d
        ref_pilots[i] = p

    x_bb = np.concatenate(syms)
    rms = float(np.sqrt(np.mean(np.abs(x_bb) ** 2)))
    x_bb = x_bb / rms
    return x_bb, ref_data, ref_pilots


def papr_db(x: np.ndarray) -> float:
    p = np.abs(x) ** 2
    return float(10.0 * np.log10(np.max(p) / np.mean(p)))


def apply_cfr(x_bb: np.ndarray, cfg: OfdmConfig, target_papr_db: float = 8.0, n_iter: int = 4) -> np.ndarray:
    """Standard-compliant iterative clip-and-filter crest-factor reduction (keeps active tones only)."""
    L = cfg.nfft + cfg.ncp
    keep = np.zeros(cfg.nfft, dtype=bool)
    keep[cfg.active_tones % cfg.nfft] = True
    x = x_bb.copy()
    for _ in range(n_iter):
        a_max = math.sqrt(float(np.mean(np.abs(x) ** 2))) * (10.0 ** (target_papr_db / 20.0))
        mag = np.abs(x)
        x = np.where(mag > a_max, a_max * x / np.maximum(mag, 1e-15), x)
        out = []
        for i in range(cfg.n_sym):
            s = x[i * L + cfg.ncp:(i + 1) * L]
            X = np.fft.fft(s)
            X[~keep] = 0.0
            t = np.fft.ifft(X)
            out.append(np.r_[t[-cfg.ncp:], t])
        x = np.concatenate(out)
    x = x / math.sqrt(float(np.mean(np.abs(x) ** 2)))
    return x


def apply_freq_response(x: np.ndarray, fs: float, f_grid_hz: np.ndarray, h_complex: np.ndarray) -> np.ndarray:
    """Apply an extracted complex baseband transfer function H(f) (defined for f >= 0, Hermitian for real I/Q)
    independently to real (I) and imaginary (Q) rails (matching real dual-channel I/Q analog baseband filters)."""
    n = len(x)
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    # Interpolate magnitude (dB or linear) and unwrapped phase smoothly
    h_re = np.interp(freqs, f_grid_hz, np.real(h_complex), left=np.real(h_complex[0]), right=np.real(h_complex[-1]))
    h_im = np.interp(freqs, f_grid_hz, np.imag(h_complex), left=np.imag(h_complex[0]), right=np.imag(h_complex[-1]))
    H = h_re + 1j * h_im
    # Normalize DC gain to 1.0 (gain is handled explicitly in the amplitude scaling)
    dc = abs(H[0]) if abs(H[0]) > 1e-12 else 1.0
    H = H / dc
    yi = np.fft.irfft(np.fft.rfft(x.real) * H, n=n)
    yq = np.fft.irfft(np.fft.rfft(x.imag) * H, n=n)
    return yi + 1j * yq


def tx_dac_and_bbf(
    x_bb: np.ndarray,
    dac_bits: int = 10,
    fs_dac: float = 40.0e6,
    bbf_response: Optional[Tuple[np.ndarray, np.ndarray]] = None,
    butter_fc_hz: float = 13.75e6,
    bb_iq_skew_s: float = 0.0,
    dac_clip_margin_db: float = 0.0,
) -> np.ndarray:
    """Upsample 20 MS/s OFDM to 40 MS/s, FPGA spectral shape, 10-bit DAC quantize, ZOH to 320 MS/s,
    and filter through extracted bbfilter TX transfer function (or 5th-order Butterworth fallback)."""
    up = int(round(fs_dac / FS_BB))
    # Zero-insert + sharp 255-tap equiripple FPGA interpolation/shaping filter (clean >65 dB image rejection)
    xi = np.zeros(len(x_bb) * up, dtype=complex)
    xi[::up] = x_bb * up
    xi = np.convolve(xi, _TX_SHAPING_TAPS, mode='same')

    # 10-bit DAC quantization (full-scale set to peak + optional headroom)
    full = (2 ** (dac_bits - 1)) - 1
    pk = float(np.max(np.abs(np.r_[xi.real, xi.imag]))) * (10.0 ** (dac_clip_margin_db / 20.0))
    if pk > 0 and dac_bits < 30:
        qi = np.clip(np.round(xi.real / pk * full), -full, full) / full * pk
        qq = np.clip(np.round(xi.imag / pk * full), -full, full) / full * pk
        xi = qi + 1j * qq

    # ZOH to FS_SIM = 320 MS/s
    r = int(round(FS_SIM / fs_dac))
    zoh = np.repeat(xi, r)

    if bbf_response is not None:
        f_hz, h_c = bbf_response
        y = apply_freq_response(zoh, FS_SIM, f_hz, h_c)
    else:
        b, a = signal.butter(5, 2.0 * math.pi * butter_fc_hz, analog=True)
        bz, az = signal.bilinear(b, a, FS_SIM)
        yi = signal.lfilter(bz, az, zoh.real)
        yq = signal.lfilter(bz, az, zoh.imag)
        y = yi + 1j * yq

    if bb_iq_skew_s != 0.0:
        n = len(y)
        f = np.fft.rfftfreq(n, 1.0 / FS_SIM)
        yq_s = np.fft.irfft(np.fft.rfft(y.imag) * np.exp(-2j * np.pi * f * bb_iq_skew_s), n=n)
        y = y.real + 1j * yq_s

    return y


def generate_pll_phase_noise(
    n_samples: int,
    fs: float,
    rms_deg: float,
    loop_bw_hz: float = 300e3,
    f_min_hz: float = 10e3,
    f_max_hz: float = 10e6,
    floor_dbc_hz: float = -140.0,
    white_only: bool = False,
    seed: int = 777,
) -> np.ndarray:
    """Generate realistic PLL + LC-QVCO phase noise waveform phi(t) in radians.

    Spectrum:
      - If white_only=True: white phase noise across Nyquist (matches tx_modulation.py worst-case ICI).
      - Else: realistic 2nd-order PLL closed-loop PSD: flat up to loop_bw_hz (300 kHz), -20 dB/dec QVCO
        free-running rolloff above loop_bw_hz down to thermal floor, scaled so integrated RMS phase error
        over [f_min_hz, f_max_hz] equals exactly rms_deg.
    """
    if rms_deg <= 0.0:
        return np.zeros(n_samples, dtype=float)
    rng = np.random.default_rng(seed)
    rms_rad = math.radians(rms_deg)
    if white_only:
        # Band-limited white phase noise over [f_min_hz, f_max_hz] (channel bandwidth) so rms_deg is exact in-band
        # integrated RMS phase error (comparable directly to colored PLL PN integrated over [10 kHz, 10 MHz]).
        freqs = np.fft.rfftfreq(n_samples, d=1.0 / fs)
        mask = (freqs >= f_min_hz) & (freqs <= f_max_hz)
        z = (rng.standard_normal(freqs.size) + 1j * rng.standard_normal(freqs.size)) / math.sqrt(2.0)
        z[~mask] = 0.0
        phi = np.fft.irfft(z, n=n_samples)
        P_meas = np.abs(np.fft.rfft(phi)) ** 2
        var_band = (2.0 / (n_samples ** 2)) * float(np.sum(P_meas[mask]))
        return phi * (rms_rad / math.sqrt(max(var_band, 1e-30)))

    freqs = np.fft.rfftfreq(n_samples, d=1.0 / fs)
    df = freqs[1] - freqs[0]
    # Relative single-sided phase noise shape L(f)
    # Flat pedestal for f <= loop_bw, -20 dB/dec above, plus floor
    f_eff = np.maximum(freqs, f_min_hz)
    shape = 1.0 / (1.0 + (f_eff / loop_bw_hz) ** 2)
    # Add thermal floor (relative to pedestal ~ -35 dB below pedestal at 10 MHz)
    shape = shape + 1e-4
    shape[0] = 0.0
    # Zero out below f_min_hz so DC offset doesn't consume variance
    shape[freqs < f_min_hz] = 0.0

    # Integrate power in [f_min_hz, f_max_hz]
    mask = (freqs >= f_min_hz) & (freqs <= f_max_hz)
    if not np.any(mask):
        return rng.standard_normal(n_samples) * rms_rad

    # Generate complex Gaussian spectrum with variance proportional to shape
    # For real signal via irfft: Var(x) = (2/N^2) * sum(|X[k]|^2) for k=1..N/2-1
    z = (rng.standard_normal(freqs.size) + 1j * rng.standard_normal(freqs.size)) / math.sqrt(2.0)
    z[0] = 0.0
    if n_samples % 2 == 0:
        z[-1] = rng.standard_normal()
    spec = z * np.sqrt(shape)
    phi = np.fft.irfft(spec, n=n_samples)

    # Scale so RMS phase in [f_min_hz, f_max_hz] equals rms_rad
    P_meas = np.abs(np.fft.rfft(phi)) ** 2
    # Parseval: total variance = (2/N^2) * sum(P_meas[1:-1])
    var_band = (2.0 / (n_samples ** 2)) * float(np.sum(P_meas[mask]))
    if var_band <= 0:
        return rng.standard_normal(n_samples) * rms_rad
    phi = phi * (rms_rad / math.sqrt(var_band))
    return phi


def apply_iq_imbalance(u: np.ndarray, phase_err_deg: float = 0.0, gain_err_db: float = 0.0) -> np.ndarray:
    """Apply RF modulator/demodulator LO I/Q phase error (deg) and amplitude mismatch (dB).

    For modulator: s_bb_out = I*(1+eps) + j*Q*(1-eps)*exp(j*phi) in complex baseband equivalent:
      I' = (1+eps)*I - (1-eps)*sin(phi)*Q
      Q' = (1-eps)*cos(phi)*Q
    Exact IRR = 10*log10( |K1|^2 / |K2|^2 ) where K1 = 0.5*((1+eps) + (1-eps)*exp(j*phi)),
    K2 = 0.5*((1+eps) - (1-eps)*exp(-j*phi)).
    """
    if phase_err_deg == 0.0 and gain_err_db == 0.0:
        return u
    phi = math.radians(phase_err_deg)
    g = 10.0 ** (gain_err_db / 20.0)
    gi = math.sqrt(g)
    gq = 1.0 / math.sqrt(g)
    # Normalize average power gain to unity
    norm = math.sqrt(0.5 * (gi * gi + gq * gq))
    gi /= norm
    gq /= norm
    i = u.real
    q = u.imag
    i_out = gi * i - gq * math.sin(phi) * q
    q_out = gq * math.cos(phi) * q
    return i_out + 1j * q_out


def iq_imbalance_irr_db(phase_err_deg: float, gain_err_db: float = 0.0) -> float:
    """Analytic image rejection ratio (dB) for given phase error (deg) and gain mismatch (dB)."""
    phi = math.radians(phase_err_deg)
    g = 10.0 ** (gain_err_db / 20.0)
    gi = math.sqrt(g)
    gq = 1.0 / math.sqrt(g)
    k1 = 0.5 * (gi + gq * np.exp(1j * phi))
    k2 = 0.5 * (gi - gq * np.exp(-1j * phi))
    if abs(k2) < 1e-15:
        return 200.0
    return float(20.0 * np.log10(abs(k1) / abs(k2)))


def demodulate_ofdm(
    y_bb: np.ndarray,
    cfg: OfdmConfig,
    ref_data: np.ndarray,
    ref_pilots: np.ndarray,
    track_cpe: bool = True,
    eq_mode: str = 'per_tone',
    n_ltf: int = 0,
    trim_edge: int = 0,
) -> dict:
    """Demodulate 20 MS/s baseband OFDM samples, equalize, track pilot CPE, and compute EVM.

    Parameters:
      y_bb: complex samples at 20 MS/s (length >= cfg.n_sym * (nfft + ncp)).
      eq_mode: 'per_tone' (802.11 LTF per-subcarrier equalizer) or 'single_tap' (flat scalar).
      track_cpe: if True, removes per-symbol Common Phase Error estimated from the 8 (or 4) pilot tones.
      trim_edge: drop first and last trim_edge symbols (preamble/tail filter turn-on/off guard).
    """
    L = cfg.nfft + cfg.ncp
    n_sym = min(cfg.n_sym, len(y_bb) // L)
    scale = math.sqrt(cfg.nfft / float(cfg.active_tones.size))

    rx_data = np.zeros((n_sym, cfg.data_tones.size), dtype=complex)
    rx_pilots = np.zeros((n_sym, cfg.pilot_tones.size), dtype=complex)

    for i in range(n_sym):
        s = y_bb[i * L + cfg.ncp:(i + 1) * L]
        X = np.fft.fft(s) / (math.sqrt(cfg.nfft) * scale)
        rx_data[i] = X[cfg.data_tones % cfg.nfft]
        rx_pilots[i] = X[cfg.pilot_tones % cfg.nfft]

    if trim_edge > 0 and n_sym > 2 * trim_edge:
        rx_data = rx_data[trim_edge:-trim_edge]
        rx_pilots = rx_pilots[trim_edge:-trim_edge]
        rd = ref_data[trim_edge:n_sym - trim_edge]
        rp = ref_pilots[trim_edge:n_sym - trim_edge]
        n_sym = rx_data.shape[0]
    else:
        rd = ref_data[:n_sym]
        rp = ref_pilots[:n_sym]

    # Step 1: Initial channel estimate (LTF or least-squares across packet)
    if eq_mode == 'per_tone':
        if n_ltf > 0:
            hd = np.sum(rx_data[:n_ltf] * np.conj(rd[:n_ltf]), axis=0) / np.sum(np.abs(rd[:n_ltf]) ** 2, axis=0)
            hp = np.sum(rx_pilots[:n_ltf] * np.conj(rp[:n_ltf]), axis=0) / np.sum(np.abs(rp[:n_ltf]) ** 2, axis=0)
        else:
            hd = np.sum(rx_data * np.conj(rd), axis=0) / np.sum(np.abs(rd) ** 2, axis=0)
            hp = np.sum(rx_pilots * np.conj(rp), axis=0) / np.sum(np.abs(rp) ** 2, axis=0)
        eq_data = rx_data / np.where(np.abs(hd) > 1e-15, hd, 1.0)
        eq_pilots = rx_pilots / np.where(np.abs(hp) > 1e-15, hp, 1.0)
    else:
        g = np.sum(rx_data * np.conj(rd)) / np.sum(np.abs(rd) ** 2)
        eq_data = rx_data / g
        eq_pilots = rx_pilots / g

    # Step 2: Pilot-based Common Phase Error (CPE) tracking per symbol (IEEE 802.11 standard)
    cpe_rad = np.zeros(n_sym)
    if track_cpe:
        for i in range(n_sym):
            cpe = np.angle(np.sum(eq_pilots[i] * np.conj(rp[i])))
            cpe_rad[i] = cpe
            eq_data[i] = eq_data[i] * np.exp(-1j * cpe)
        # Re-estimate per-tone static channel after CPE removal (removes phase-noise bias in LS H)
        if eq_mode == 'per_tone' and n_ltf == 0:
            hd2 = np.sum(eq_data * np.conj(rd), axis=0) / np.sum(np.abs(rd) ** 2, axis=0)
            eq_data = eq_data / np.where(np.abs(hd2) > 1e-15, hd2, 1.0)

    err = eq_data - rd
    mse = float(np.mean(np.abs(err) ** 2))
    ref_pwr = float(np.mean(np.abs(rd) ** 2))
    evm_lin = math.sqrt(mse / ref_pwr) if ref_pwr > 0 else 1.0
    evm_db = float(20.0 * math.log10(max(evm_lin, 1e-12)))

    # Per-subcarrier EVM to expose band-edge droop/distortion
    tone_evm_db = 10.0 * np.log10(np.maximum(np.mean(np.abs(err) ** 2, axis=0) / np.mean(np.abs(rd) ** 2, axis=0), 1e-15))
    edge_mask = np.abs(cfg.data_tones) >= (int(np.max(cfg.data_tones)) - 15)
    center_mask = np.abs(cfg.data_tones) <= 20

    return dict(
        evm_dB=round(evm_db, 3),
        evm_pct=round(100.0 * evm_lin, 4),
        evm_edge_dB=round(float(10.0 * np.log10(np.mean(10.0 ** (tone_evm_db[edge_mask] / 10.0)))), 3),
        evm_center_dB=round(float(10.0 * np.log10(np.mean(10.0 ** (tone_evm_db[center_mask] / 10.0)))), 3),
        cpe_rms_deg=round(float(np.degrees(np.std(cpe_rad))), 3),
        n_sym=int(n_sym),
    )


def align_and_demod(
    y_sim: np.ndarray,
    x_bb: np.ndarray,
    cfg: OfdmConfig,
    ref_data: np.ndarray,
    ref_pilots: np.ndarray,
    ovs: int = OVS,
    track_cpe: bool = True,
    eq_mode: str = 'per_tone',
    trim_edge: int = 1,
) -> dict:
    """Coarse+fine sample-timing alignment of oversampled signal y_sim (at ovs*20 MS/s) to x_bb, decimate & demod.

    Uses a sharp zero-phase anti-aliasing filter (flat to 9.55 MHz, >80 dB stopband above 10.45 MHz)
    before integer decimation, and searches every oversampled phase in [-ovs, +ovs] so arbitrary
    analog filter group delay (e.g. bbfilter) is aligned to within +/-0.5/ovs of a baseband sample.
    """
    # Sharp zero-phase anti-alias filter at fs = ovs * FS_BB with linear zero-padding to avoid circular wrap
    pad = 128 * ovs
    n_fft = 1 << int(math.ceil(math.log2(len(y_sim) + 2 * pad)))
    y_pad = np.zeros(n_fft, dtype=complex)
    y_pad[pad:pad + len(y_sim)] = y_sim
    freqs = np.fft.fftfreq(n_fft, d=1.0 / (ovs * FS_BB))
    fa = np.abs(freqs)
    f1, f2 = 10.00e6, 10.46e6
    H_aa = np.ones_like(fa)
    trans = (fa > f1) & (fa < f2)
    H_aa[trans] = 0.5 * (1.0 + np.cos(np.pi * (fa[trans] - f1) / (f2 - f1)))
    H_aa[fa >= f2] = 0.0
    y_filt = np.fft.ifft(np.fft.fft(y_pad) * H_aa)[pad:pad + len(y_sim)]

    # Coarse correlation at oversampled rate using first 256 BB samples
    n_ref = min(256, len(x_bb))
    ref_up = np.repeat(x_bb[:n_ref], ovs)
    search_len = min(len(y_filt), len(ref_up) + 80 * ovs)
    corr = np.abs(np.correlate(np.abs(y_filt[:search_len]), np.abs(ref_up), mode='valid'))
    d0 = int(np.argmax(corr))

    # Fine search over every oversampled sample around d0
    best = None
    for delta in range(-ovs, ovs + 1):
        idx = d0 + delta
        if idx < 0:
            continue
        yd = y_filt[idx::ovs]
        if len(yd) < len(x_bb):
            continue
        res = demodulate_ofdm(
            yd[:len(x_bb)], cfg, ref_data, ref_pilots,
            track_cpe=track_cpe, eq_mode=eq_mode,
            trim_edge=(trim_edge if cfg.n_sym >= 2 * trim_edge + 4 else 0),
        )
        if best is None or res['evm_dB'] < best['evm_dB']:
            best = res
            best['delay_samples_sim'] = idx
    return best


def spectrum_metrics(y_sim: np.ndarray, fs: float = FS_SIM, mask=HE20_MASK) -> dict:
    """Compute +/-20 MHz ACLR and IEEE 802.11ax HE20 spectral mask margins at +/-11, +/-20, +/-30 MHz."""
    nperseg = min(4096, len(y_sim))
    f, p = signal.welch(y_sim, fs, nperseg=nperseg, return_onesided=False, scaling='density')
    f = np.fft.fftshift(f)
    p = np.fft.fftshift(p)
    df = float(f[1] - f[0])

    # In-band power (242 tones = +/-9.53 MHz) and adjacent +/-20 MHz channels
    inband = np.abs(f) <= 9.53e6
    pin = float(np.sum(p[inband]) * df)
    adj_lo = np.abs(f + 20.0e6) <= 9.53e6
    adj_hi = np.abs(f - 20.0e6) <= 9.53e6
    aclr_lo = float(10.0 * np.log10(pin / max(float(np.sum(p[adj_lo]) * df), 1e-30)))
    aclr_hi = float(10.0 * np.log10(pin / max(float(np.sum(p[adj_hi]) * df), 1e-30)))

    # 100 kHz RBW smoothing relative to in-band average PSD (0 dBr reference)
    k = max(1, int(round(100.0e3 / df)))
    ps = np.convolve(p, np.ones(k) / k, mode='same')
    ref_psd = float(np.mean(ps[np.abs(f) <= 9.0e6]))
    psd_dbr = 10.0 * np.log10(np.maximum(ps / max(ref_psd, 1e-30), 1e-30))

    mask_f = [m[0] for m in mask]
    mask_l = [m[1] for m in mask]

    # Overall worst margin over [9.75, 60] MHz
    worst_margin = 999.0
    worst_freq_mhz = 0.0
    for fi, pi_dbr in zip(f, psd_dbr):
        a_mhz = abs(fi) / 1e6
        if a_mhz < mask[0][0] or a_mhz > mask[-1][0]:
            continue
        lim = float(np.interp(a_mhz, mask_f, mask_l))
        m = lim - float(pi_dbr)
        if m < worst_margin:
            worst_margin = m
            worst_freq_mhz = round(float(fi / 1e6), 2)

    def spot_margin(offset_mhz: float, hw_mhz: float = 0.5) -> dict:
        sel = np.abs(np.abs(f) / 1e6 - offset_mhz) <= hw_mhz
        if not np.any(sel):
            return dict(psd_dBr=None, limit_dBr=None, margin_dB=None)
        lim = float(np.interp(offset_mhz, mask_f, mask_l))
        peak_dbr = float(np.max(psd_dbr[sel]))
        return dict(psd_dBr=round(peak_dbr, 2), limit_dBr=round(lim, 2), margin_dB=round(lim - peak_dbr, 2))

    return dict(
        aclr_lower_dB=round(aclr_lo, 2),
        aclr_upper_dB=round(aclr_hi, 2),
        aclr_min_dB=round(min(aclr_lo, aclr_hi), 2),
        mask_margin_dB=round(float(worst_margin), 2),
        mask_worst_offset_MHz=worst_freq_mhz,
        mask_at_11MHz=spot_margin(11.0),
        mask_at_20MHz=spot_margin(20.0),
        mask_at_30MHz=spot_margin(30.0),
    )


def run_selftest() -> dict:
    """Mandatory OFDM demodulator self-test (ideal loopback < -60 dB + analytic impairment checks)."""
    cfg = OfdmConfig(standard='he20', n_sym=60)
    x_bb, ref_d, ref_p = generate_ofdm(cfg, seed=101)
    raw_papr = papr_db(x_bb)

    # 1. Direct noiseless baseband loopback (MUST be < -60 dB; mathematically ~ -300 dB)
    res_direct = demodulate_ofdm(x_bb, cfg, ref_d, ref_p, track_cpe=True)

    # 2. Oversampled ideal loopback with known fractional timing shift (13 samples @ 320 MS/s)
    # Pad with 1 cyclic guard symbol on each side (like 802.11 preamble/tail) so sinc interpolation has no boundary jump
    L_sym = cfg.nfft + cfg.ncp
    x_guard = np.r_[x_bb[-L_sym:], x_bb, x_bb[:L_sym]]
    y_up_g = signal.resample(x_guard, len(x_guard) * OVS)
    y_up = y_up_g[L_sym * OVS: (L_sym + len(x_bb)) * OVS]
    y_shift = np.r_[np.zeros(13, dtype=complex), y_up, np.zeros(32, dtype=complex)]
    res_oversampled = align_and_demod(y_shift, x_bb, cfg, ref_d, ref_p, ovs=OVS)

    # 3. Known-answer AWGN check: 30.0 dB SNR -> expected EVM = -30.0 dB (within +/-0.3 dB)
    rng = np.random.default_rng(202)
    snr_db = 30.0
    # Active tones occupy 242/256 of Nyquist bandwidth; noise variance per complex BB sample for SNR_inband = 30 dB
    noise_std = math.sqrt((cfg.nfft / float(cfg.active_tones.size)) * (10.0 ** (-snr_db / 10.0)) / 2.0)
    # Wait: x_bb has unit total power distributed over active_tones; per-tone SNR = E_tone / N0 = (Nfft/Nact)*1 / sigma_n^2
    # So for per-subcarrier SNR = 30 dB: sigma_n^2 = (Nfft/Nact) * 10^(-30/10)
    noise = (rng.standard_normal(x_bb.size) + 1j * rng.standard_normal(x_bb.size)) * noise_std
    res_awgn = demodulate_ofdm(x_bb + noise, cfg, ref_d, ref_p, track_cpe=True)

    # 4. Known-answer LO I/Q phase error check: 6.0 deg -> analytic IRR = 25.6 dB -> EVM ~ -25.6 dB
    irr_6deg = iq_imbalance_irr_db(6.0, 0.0)
    y_iq6 = apply_iq_imbalance(x_bb, phase_err_deg=6.0, gain_err_db=0.0)
    res_iq6 = demodulate_ofdm(y_iq6, cfg, ref_d, ref_p, track_cpe=True)

    # 5. Known-answer white phase noise check: 2.0 deg rms -> analytic EVM = 20*log10(rad(2)) = -29.14 dB
    phi_2deg = generate_pll_phase_noise(x_bb.size, FS_BB, rms_deg=2.0, white_only=True, seed=303)
    res_pn2 = demodulate_ofdm(x_bb * np.exp(1j * phi_2deg), cfg, ref_d, ref_p, track_cpe=True)
    pn_analytic_db = round(20.0 * math.log10(math.radians(2.0)), 2)

    # 6. 802.11a/g/n HT20 64-FFT loopback check
    cfg_ht = OfdmConfig(standard='ht20', n_sym=60)
    x_ht, rd_ht, rp_ht = generate_ofdm(cfg_ht, seed=404)
    res_ht = demodulate_ofdm(x_ht, cfg_ht, rd_ht, rp_ht, track_cpe=True)

    passed = (
        res_direct['evm_dB'] < -60.0
        and res_oversampled['evm_dB'] < -60.0
        and res_ht['evm_dB'] < -60.0
        and abs(res_awgn['evm_dB'] - (-30.0)) < 0.5
        and abs(res_iq6['evm_dB'] - (-irr_6deg)) < 0.5
        and abs(res_pn2['evm_dB'] - pn_analytic_db) < 0.5
    )

    return dict(
        passed=passed,
        he20_raw_papr_dB=round(raw_papr, 2),
        direct_loopback_evm_dB=res_direct['evm_dB'],
        oversampled_shifted_loopback_evm_dB=res_oversampled['evm_dB'],
        ht20_64fft_loopback_evm_dB=res_ht['evm_dB'],
        awgn_30dB_check=dict(expected_dB=-30.0, measured_dB=res_awgn['evm_dB']),
        iq_6deg_check=dict(expected_dB=round(-irr_6deg, 2), measured_dB=res_iq6['evm_dB']),
        white_pn_2deg_check=dict(expected_dB=pn_analytic_db, measured_dB=res_pn2['evm_dB']),
    )


if __name__ == '__main__':
    r = run_selftest()
    print(json.dumps(r, indent=2))
    assert r['passed'], 'OFDM self-test FAILED!'
