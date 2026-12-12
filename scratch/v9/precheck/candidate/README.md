# PDK exclusions on the v9 streams

The v9 raw and filled GDS files on both chips contain the same reachable gf180mcu_as_sc_mcu7t3v3 cells as signed v8. The PDK update adds diode_2 to pnr_exclude.cells. This is a newly excluded cell in use. No reachable cell matches drc_exclude.cells. Neither chip uses dyn_dfxtp_2.

The two diode definitions occur 32 and 17 times under the single core bias instance on each chip after expanding the hierarchy. The first count includes repeated instances of the four bias generator definitions. The second comes from the bandgap. Every transform relative to core bias matches v8. Polygon XOR inside both diode definitions is empty across all 12 populated layers. The comparison does not authorize use in new P&R or establish shuttle acceptance.

In the original staging environment run run.sh then compare.sh from this directory. The first checks the source file hashes across extraction. The second binds all six GDS digests, validates parent counts and compares expanded transforms and cell geometry. The filled inputs are the staged wired 67dd90ed and RF 93f0647b GDS files. The raw inputs are wired 92484ead and RF 32951a5c.
