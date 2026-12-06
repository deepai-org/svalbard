#!/bin/sh
# false mid-packet EOP count (RTL) over 500 us of continuous host signalling per run; see configs.txt
cd "$(dirname "$0")"
grep -v '^#' configs.txt | while read n w r c; do for ppm in 20 200; do for deb in 0 1 2 3 5 7; do
 echo "$n $w $r $c $ppm $deb"; done; done; done |
 xargs -P 2 -L 1 sh -c 'nice -n 10 vvp -n rtl.vvp +STORM=500 +SEED=7 +DEB=$5 +PPM=$4 +WSTB_HALF=$1 +RATE_KHZ=$2 +DETCLK_HALF=$3 > logs/storm/$0_ppm$4_deb$5.log 2>&1'
echo STORM_ALL_DONE
