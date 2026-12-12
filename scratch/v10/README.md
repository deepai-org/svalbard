# v10 evidence replay

The h8 freeze retained the v9 wired and RF layouts. See [the supplement](fallback/SUPPLEMENT.md)
for the GDS hashes and the errata that accompany those layouts. The original
release bundles remain unchanged.

Run from scratch/v10 with Python 3.12 and NumPy, with assertions enabled.

```sh
python3 -B verify_evidence.py
python3 -B verify_evidence.py --rtl --release-root /path/to/scratch/release
```

The first command checks archived inputs and measurements without rerunning
ngspice. The second also uses Icarus Verilog and vvp for five SPI sequences,
then checks both local v9 bundles, the LVS exception inventory and rejection
tests. Use a full repository checkout with release tags and local pt_wired/v9
and pt_rf/v9 directories under the release root. Run the release verifier
separately for full sign-off.

A successful replay means the reported results are reproducible. Several
electrical tests failed.

* [Wired enable](wired-enable/README.md) covers command timing, ideal restart
  controls and the separate PFD case. The aborted fast run is a required
  negative control.
* [RF startup](rf-startup/README.md) covers rail timing and SPI programming.
  The nominal board trace misses the startup screen and sampling limit.
* [RF signal](rf-signal/README.md) separates mixer, filter and ADC controls.
  Direct injection cannot establish end-to-end receiver performance.
* [Release review](fallback/README.md) describes the fallback checks and
  supplement regeneration.
