# RF TX driver findings for the v9 candidate

| Finding | Evidence | Release disposition |
|---|---|---|
| Low-power bypass at nominal gain | At 0.3 V differential baseband drive, the matched v8 and v9 chain simulations give −38.78 and −42.11 dBm. The requirement is above −40 dBm. With the board matching network, v9 gives −38.86 dBm. Driver current is 1.41 mA within the 5 mA limit. | New nominal-gain regression in the block characterization. With the existing mixer high-gain control enabled at the same drive, the chain gives −33.36 dBm and the board-matched output gives −30.04 dBm at 1.41 mA. Nominal gain remains open. See [gain-control measurements](bypass-gain-control.json). |
| Driver allocation | The signed v8 GDS and v9 candidate contain the same driver polygons. The GDS bounding box is 562.85 × 250.66 µm, or 141,084 µm² against an allocation of 98,100 µm². | Inherited allocation miss. |
| Small-signal stability | At nominal process with 262 Ω source resistance per leg, the capacitance-only model has minimum differential output conductance −0.4798 mS. The criterion requires a positive value throughout the sweep. The minimum nominal open-load 22 nH kick decay is 7.8× against a 10× requirement. | Open. The block characterization uses a historical capacitance-only extraction. The release carrier model uses the embedded driver's processed RC extraction. |

The earlier passing driver summary references different GDS and SPICE files. The matched bypass measurements are in [matched-bypass.json](matched-bypass.json). Driver geometry and extraction provenance are recorded in [signed-v8-driver-xor.json](signed-v8-driver-xor.json) and [driver-history-xor.json](driver-history-xor.json).
