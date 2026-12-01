# GF180 characterization chip: what to measure

The transceiver design leans on numbers that the public GF180MCU PDK does not give, or gives without silicon
correlation at our frequencies (risk register MOD-00 and the guesses in `spec/design-assumptions.md`). This chip
would measure them once, on our own silicon, so later designs use measured data instead of estimates.

Principles: every structure answers a question the design actually asked. Each one is de-embedded (open/short/thru
dummies next to every RF structure), replicated across the die (gradients, mismatch) and on several dies (lot
spread). Everything is reachable through the same wafer.space chip-on-board and test board as the transceiver, plus
a few probe pads for on-wafer RF where possible.

## 1. Devices at RF (the biggest gap)

| Question | Structure | Measure |
| --- | --- | --- |
| How do MOSFETs behave at 0.1–10 GHz (gate resistance, NQS, induced gate noise)? | 2-port DUTs: nfet/pfet 3.3 V and 6 V, several W/L and finger counts, single- and double-sided gate contacts | S-parameters to ≥ 10 GHz, ft/fmax, Rg, Cgs/Cgd vs bias; noise figure / NFmin, Rn, Γopt on a subset |
| How good are the passives? | Inductors (the LNA, QVCO and choke geometries we use, plus a sweep of turns, width and spacing), varactors, MIM, MOS caps, poly/diff resistors | S-parameters → L, Q, SRF; C and Q vs bias; R vs frequency |
| What does a pad and bond look like? | Each custom pad family (rf-pair, rf-tx, wired-receive-hs, -usb, single-leg) and the provider pads, with and without ESD | Pad C and loss, return loss through the COB trace and connector, ESD diode C vs voltage |
| How lossy is the substrate, and how much do blocks couple through it? | Substrate-coupling pairs at 50–500 µm spacing, with and without guard rings, deep-nwell and the isolation we use | Isolation (S21) vs frequency and spacing |
| How lossy are long on-chip lines? | Transmission lines on Metal4/5 and stacked, with ground shields, 1–3 mm | Loss, Z0 and delay to 10 GHz (sets LO and clock route budgets) |

## 2. DC and low-frequency device data

- **Mismatch:** arrays of matched pairs (MOS, resistor, MIM, MOS cap) at several sizes and spacings. Pelgrom
  coefficients for Vt and β, and resistor/cap matching. These set offset, the DAC/ADC linearity and the I/Q balance.
- **Corners and temperature:** ring oscillators (several cell types and loads) and threshold monitors, at many sites.
  Map where each die sits in the process spread, and correlate with the speed-binning and supply-trim rule.
- **Leakage and gate current** vs voltage and temperature for the devices and decap we use (standby current, decap
  leakage).
- **Body effect, output resistance, gm/Id curves** across W/L (the basis for analog sizing).

## 3. Reliability and yield numbers we had to assume

- **Defect density (D0):** large comb/serpentine arrays for metal shorts and opens, plus large-area gate-oxide and MIM
  capacitor arrays split into individually testable sections. This gives measured D0 for oxide and MIM. Dead-chip
  rule 4 currently assumes 0.1/cm² and 0.5/cm².
- **Decap short behaviour:** decap tiles with deliberately weakened sections, to confirm the tie circuit limits a
  shorted cell (~30 mA in simulation).
- **Latch-up and ESD:** test structures for the pad ESD (HBM/CDM pass level per pad family) and latch-up trigger
  current at our guard-ring spacings. That replaces the assumed handling-level margin.
- **Antenna damage:** gates with antenna ratios across and beyond the rule limit, measured for Vt shift and leakage,
  to see how conservative the antenna rules are.

## 4. Power delivery and noise

- **Supply impedance:** a grid section with on-chip current steps (programmable load) and supply sensing, to measure
  the real PDN impedance and droop versus the package model (PDN-02, the pessimistic network).
- **Bond and package:** a known on-chip load driven through each supply bond, to extract bond-wire and COB inductance.
- **Regulator test cells:** the LDO types we use (lo_vreg, pll_vreg2), with access to their outputs, to measure PSRR
  and noise against simulation.
- **Supply-to-signal coupling:** a ring PLL and a QVCO with deliberate supply ripple injection, to measure spur
  sensitivity directly (the LO-11 and TIM-39 questions).

## 5. Circuit-level calibration blocks

Small copies of the blocks whose models we doubted, each with direct observation:

- QVCO tuning range and phase noise vs supply (the LO-11 / pessimistic-tank question);
- a ring PLL with jitter observation;
- a CTLE + slicer with an external stimulus;
- an SAR ADC and a DAC (INL/DNL against the mismatch data);
- a standard-cell timing test: delay chains of the cells the digital macro uses, at each corner. This checks the
  liberty timing and the slow-die derating rule directly.

## 6. Extraction and model correlation

- **Extraction check:** structures with known geometry (long wires, coupled pairs, via stacks, plates) measured for
  R and C. This checks our qualified R+C extraction recipe against silicon.
- **Thermal:** heater + sensor pairs to measure on-chip thermal resistance (relevant if any block self-heats).

## What it would settle

| Assumption today | Answered by |
| --- | --- |
| RF MOS, inductor, varactor, MIM and pad models are trustworthy at GHz (MOD-00) | §1 |
| Decap/oxide/MIM defect density for dead-chip rule 4 | §3 |
| Pessimistic package and PDN network (PDN-02) | §4 |
| Spur sensitivity of the LO and ring PLL (LO-11, TIM-39) | §4, §5 |
| Slow-die speed and the 3.50 V trim rule | §2, §5 |
| Accuracy of our R+C extraction recipe | §6 |

A practical first version fits on one shuttle slot. Put the RF device and passive set (§1) and the defect-density
arrays (§3) first: they replace the largest guesses. The rest can share the remaining area.
