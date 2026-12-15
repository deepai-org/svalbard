#!/bin/bash
# K4 bootpath: v11 changes only pt_pll_ring internals; route inputs (DEF/SPEF) must be sha-identical to v9 six-a, whose K4 evidence then carries.
R=/home/ubuntu/svalbard-coord/scratch/integration/v11-wired-vf; V=/home/ubuntu/svalbard-coord/scratch/integration/v9-wired-six-a
for f in route/routed.def $(cd $R && ls rcx/*.spef 2>/dev/null) ; do a=$(sha256sum $R/$f|cut -c1-64); b=$(sha256sum $V/$f 2>/dev/null|cut -c1-64); [ "$a" = "$b" ] && echo "SAME $f ${a:0:12}" || echo "DIFF $f ${a:0:12} ${b:0:12}"; done
