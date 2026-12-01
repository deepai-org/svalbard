lo_mmd (LO-17) strap work on fix/rc-wired-blocks, not published.
- r4old_*: audit R+C netlist of the published r4 (legacy recipe), KLU: N 44.29 (reproduces the audit) = must-fail.
- r5_*: first r5 plan (3 um power tracks, straps 20 um, 1-4 escape columns), legacy recipe: tt 3.15 V N 48.0; ss 3.15 V no division.
- r5bq_*: committed r5 plan (5 um tracks, straps 10 um, 2-4 escape columns on supply S/D of devices >= 4 um), qualified
  recipe (rcx.py diag): tt 3.15 V no division; tt 3.5 V N 50.00 pass; ss 32 C 3.5 V (2.74 GHz) no division, IDD 20.6 mA.
Bench: mmd_bench.py (audit 11a92262) with KLU.
