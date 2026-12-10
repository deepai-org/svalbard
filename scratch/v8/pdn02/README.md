# PDN-02 macro supply screen

E8 and E12 use the model sources at 1e5cfaeb under scratch/integration/m1-pdn. Set PDN_MODEL_DIR to that directory, PDN_RELEASE_RUN to the corresponding signed v6rel-rf or v6rel-wired run (v7 reused its geometry), and PDN_RESULTS to an existing output directory. Run run.py chip=rf or chip=wired with NumPy and SciPy. The historical model reads the die-fit and budget inputs under /home/ubuntu/svalbard.

| Chip | Hooked MOS arrays | MOS pF | E8 macro ripple at required current, mV pk-pk | E12 macro droop, nominal 2.4 mm / pessimistic 2.4 mm / pessimistic 3.5 mm, mV |
|---|---:|---:|---:|---:|
| RF | 41 | 1703.8 | 618.4 at 40 mA | 721.4 / 954.8 / 995.2 |
| Wired | 82 | 2745.4 | 518.8 at 60 mA | 537.8 / 677.1 / 639.0 |

E8 uses the worst modeled network and pessimistic single-phase launch. E12 uses the concurrent full-load scenario. The two chip placements report zero grid MIM. The model retains intrinsic macro, island and ring capacitance and adds the placed MOS arrays with the historical tile time constant of 335 ps. Both supply hookups are checked for each array. The mesh uses regional coverage from the released placement, its M5-horizontal/M4-vertical orientation, and the 14 µm M4/M5 core ring. Package, substrate, digital switching load and array ESR remain modeled. The macro tap is spatially averaged across mesh nodes inside the macro. E12 omits background DC IR loss from other loads. The real release does not have measured silicon droop data.

## Boot setup timing

OpenROAD regenerated max-RC SPEF from the shipped-v2 macro DEFs (export GDS 7a6ff91a RF, 77f10d5f wired). OpenSTA read the shipped gate netlist, regenerated SPEF and released SDC with propagated clocks, HOST_RATE_DIV=4, 5 MHz SPI. Unstressed ss32 at 3.15 V and 110 MHz gave SCLK / host-divider setup slack +36.040 / +2.250 ns RF and +34.140 / +3.510 ns wired.

The concurrent E12 stress was applied as a sustained rail reduction, rounded down to 2.15 / 2.50 V RF and 2.47 / 2.82 V wired for 3.15 / 3.50 V setpoints. At each low voltage, ngspice characterized six cell types at ss32. Each uniform cell-delay multiplier is the largest within-cell 90th percentile delay ratio, rounded up to 0.01. Clock delays retain the SDC early/late OCV. This is a sustained-droop setup screen. Actual quiet-boot droop, time-dependent cell timing, hold and recovery/removal across the whole die need separate qualification.

| Chip | Setpoint V | Delay multiplier | Host MHz | SPI setup ns | Host-divider setup ns |
|---|---:|---:|---:|---:|---:|
| RF | 3.15 | 2.16 | 110 | +5.805 | −4.278 |
| RF | 3.50 | 1.84 | 110 | +22.853 | −0.986 |
| RF | 3.15 | 2.16 | 70 | +5.805 | +0.917 |
| Wired | 3.15 | 1.59 | 110 | +19.205 | +0.887 |
| Wired | 3.50 | 1.45 | 110 | +28.280 | +2.510 |

Per-clock setup results and input hashes are in results/boot-sta.json. The historical rcx.tcl and sta.tcl are in scratch/pdn02-boot in commit 2eb3d5fd. Repeat with the floorplan's released macro export and netlist, the six cell names in boot-sta.json, the values above, max SPEF, and the checked-in ss32 characterized Liberty decks. The host-divider result does not establish timing closure on all clocks or external pin windows.
