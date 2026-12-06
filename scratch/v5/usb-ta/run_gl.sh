#!/bin/sh
# Same bench, same plusargs on the v4 shipped post-route netlist (gl.vvp) and on the RTL (rtl.vvp): per-trial lockstep.
cd "$(dirname "$0")"
R48I="+WSTB_HALF=5.20833 +RATE_KHZ=1920000 +DETCLK_HALF=3.2"
R24I="+WSTB_HALF=10.41667 +RATE_KHZ=960000 +DETCLK_HALF=3.2"
R12C="+WSTB_HALF=20.83333 +RATE_KHZ=480000 +DETCLK_HALF=2.08333"
{
echo "tok_R48I_deb1_tad0 $R48I +N=12 +PKT=133.3 +PPM=20 +SEED=21 +DEB=1 +TAD=0"
echo "tok_R48I_deb2_tad2 $R48I +N=12 +PKT=133.3 +PPM=20 +SEED=22 +DEB=2 +TAD=2"
echo "R24I_deb0_tad0 $R24I +N=8 +PKT=300 +PPM=20 +SEED=23 +DEB=0 +TAD=0"
echo "R12C_deb1_tad2_resetdefaults $R12C +N=6 +PKT=300 +PPM=20 +SEED=24 +DEB=1 +TAD=2"
echo "neg_gateoff_R48I_deb1_tad0 $R48I +N=4 +PKT=300 +PPM=20 +SEED=25 +DEB=1 +TAD=0 +TA=0"
} > gl_cases.txt
for v in rtl gl; do
 xargs -P 2 -L 1 sh -c 'n=$0; nice -n 10 vvp -n '$v'.vvp "$@" > logs/gl/$n.'$v'.log 2>&1' < gl_cases.txt
done
echo GL_ALL_DONE
