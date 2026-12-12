# v9 zero-area check

Run `python3 check.py` to compare the archived results. Supply one or both absolute pt_wired/v9 and pt_rf/v9 bundle paths to verify each delivered GDS hash and compare its decompressed zero-area report byte for byte. The RF report here comes from step 09 of the active 1.8.3 run. This check covers a single precheck step.

Run `python3 count.py <stream.gds>` with KLayout Python to regenerate a count file. The scanner visits reachable geometry through hierarchy, skips text, flags nonpositive areas and tests a degenerate box on each of seven dummy layers. The two chip input files are the filled streams. The RF read and id files correspond to steps 01 and 05. Counts include repeated occurrences.

| Stream | Nontext layer-purpose pairs | Shapes | Nonpositive areas |
|---|---:|---:|---:|
| RF filled | 55 | 43,468,846 | 0 |
| RF read | 49 | 43,468,846 | 0 |
| RF ID | 49 | 43,468,886 | 0 |
| Wired filled | 54 | 44,019,943 | 0 |

The precheck reader maps poly and five metal layers from datatype 4 to datatype 0. COMP 22/4 remains distinct. The RF read counts match that mapping exactly. ID insertion adds eight shapes to each metal drawing layer. The zero-area reports cover every nontext pair after mapping plus three additional pairs. The RF intermediate counts were measured directly. The wired comparison applies the reader map to the filled GDS counts and checks category coverage in the delivered XML. Counts alone cannot prove geometrical equivalence or electrical isolation.
