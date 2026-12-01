# PnR-only constraints for pt_digital_macro (macro batch round 7, 2026-12-01): the signoff SDC with the ref, wstb (wrx),
# wtx, hword and ctw periods tightened by 5 %, so placement, CTS and the resizer build margin in the domains that sit at
# about 0 ns at the tt / 3.30 V gate (each harden otherwise tipped a different wrx / ref path to -0.2..-0.5 ns).
# Signoff STA always uses integration/pt_digital_macro.sdc with the real periods.
set REF_PERIOD 9.5
set WSTB_PERIOD 5.7
set WTX_PERIOD 11.7
set HWORD_PERIOD 6.08
set CTW_PERIOD 6.08
source [file join [file dirname [info script]] pt_digital_macro.sdc]
