# RF filter load replay

The earlier measured filter tables retain the v8 load networks. They provide controls for the effect of a changed carrier table. Report the six v9 settings only after replacing all DAC and baseband routes in both AC decks.

From the staging RC extraction directory run run-filters.sh with Bash. The script expects the sibling rf813-ground-link run and the saved v9 tx-route-loads.json and top_max.spef. It recomputes every route load, checking resistance to relative tolerance 1e-14 for floating-point summation order and checking every other field exactly. On each axis the four pi networks use the series resistance and half the total SPEF capacitance at each end. All other deck elements, including the assumed 1 pF mixer loads and the extracted filter model, remain unchanged. This small-signal replay does not establish nonlinear baseband behavior.

Once the 16 ns table and its packet input hashes are complete, run routed_filters.sh with the RC extraction directory as its argument. The fixed-command outputs are in trap-sweep/routed-command/code-*.json. The v9b-filter-*.json files there use matched mean power instead. The separate fixed-command directory retains the old filter-load control.
