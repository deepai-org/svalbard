# Wired receiver routing sensitivity

The model uses the v9 six-route DEF `c26a9a5c` from the wired boot-path extraction. The min and max SPEF hashes in `route-evidence.json` also appear in `../wired-bootpath-full.json`. The test replaces both lumped 20 fF HSRX loads in the v6 first-light bench with resistor chains and node capacitances. Pair coupling appears once per element. Other coupled nets are held at AC ground. The resistance sums come from OpenRCX and differ from the layout sheet-resistance estimates used for route regression. Compare the two extraction corners separately.

Run `python3 check_fe_routes.py /path/to/top_{min,max}.spef` in Bash to check both paths. Controls remove a resistor, cross a receiver endpoint and duplicate a coupling element. Each must fail on both corners.

Run `python3 route_fe.py /path/to/scratch/v6/firstlight-wired /path/to/top_max.spef NEW_OUTPUT FE_tt` in the original bench environment. Repeat with the minimum RC file and a new output directory. Use `FE_ctleoff_tt` for the open-bias control. The script uses the guarded ngspice 46 image, one CPU and a 6 GiB memory cap. The v6 bench imports paths from the v5 release checkout.

The stimulus is the archived 10 cm channel waveform from the v6 bench. This isolates the path from the pad through the CTLE to the sampler input. It does not validate the v9 TX, recovered clock, slicer or full link.
