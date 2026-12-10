# RF v8 routing evidence

The v7 filled GDS has SHA-256 `a908d2656347c5a0a501b1ceca4044a1fc52ba65ebcb20a629a02f7edd874209`. The [signoff record](fallback-signoff.json) identifies the corresponding unfilled GDS, routed DEF and physical checks.

| RF routing trial | Wide nets using Metal1 | Metal1 length | Short markers | Protected nets worse than v7 |
| --- | ---: | ---: | ---: | ---: |
| Channel obstructions, final post-antenna DEF | 25 of 29 | 5117.84 µm | 5 | 13 of 27 |
| Metal2 floor for global and detailed routing, first pass | 0 of 29 | 0 µm | 148 | See final pass |
| Metal2 floor, final post-antenna DEF | 0 of 29 | 0 µm | 279 | 7 of 27 |

The clock-class guides placed all 607 wide-net guide rectangles on Metal2 through Metal5. Detailed routing still used Metal1 with the channel obstructions. Applying the Metal2 floor directly to both routers eliminated that Metal1 use on the first pass. Its 148 shorts spanned four layers, with 53 markers naming the auxiliary clock pad. The final route also has 25 spacing markers. All 1,037 nets and 3,032 terminal assignments were retained, and OpenROAD reported routed connectivity. The shorts and protected-net regressions fail Item 2. Item 3 required a passing route, so RF v8 retains the v7 GDS identified above and carries forward the open routing errata. [Final route evidence](item2/metal2-floor-result/final-gate.json) · [Routed connectivity](item2/metal2-floor-result/connectivity.log). [Obstruction trial](item2/obstruction-result/final-gate.json) · [Metal2-floor inputs](item2/metal2-floor-inputs.json)

For Item 3, the [baseline measurements](item3-baseline.json) give the eight target resistances and their historical limits. All 1,188 DEF-width segments on these targets were covered by same-layer metal in the v7 filled GDS. The [coverage measurements](item3-v7-gds-widths.json) check width and placement. They do not independently extract resistance.
