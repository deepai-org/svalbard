#!/bin/sh
# EOP -> c_usb_hs_drv latency matrix (RTL), 24 trials each, 300 ns host packets, host +20 ppm; see configs.txt
cd "$(dirname "$0")"
grep -v '^#' configs.txt | while read n w r c; do for deb in 0 1 2 3; do for tad in 0 2; do
 echo "$n $w $r $c $deb $tad"; done; done; done |
 xargs -P 2 -L 1 sh -c 'nice -n 10 vvp -n rtl.vvp +N=24 +PKT=300 +PPM=20 +SEED=11 +DEB=$4 +TAD=$5 +WSTB_HALF=$1 +RATE_KHZ=$2 +DETCLK_HALF=$3 > logs/lat/$0_deb$4_tad$5.log 2>&1'
echo LAT_ALL_DONE
