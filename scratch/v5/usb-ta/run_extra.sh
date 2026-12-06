#!/bin/sh
# Token-length packets (64 UI = 133 ns, the shortest packet that needs a device response), worst signal / ppm storms,
# negative controls and the ta_delay known answer. R48I = wire_rx_clk 48 MHz, det_clk 39.06 MHz (AUX 312.5 MHz / 2 / 4).
cd "$(dirname "$0")"
R48I="+WSTB_HALF=5.20833 +RATE_KHZ=1920000 +DETCLK_HALF=3.2"
R48C="+WSTB_HALF=5.20833 +RATE_KHZ=1920000 +DETCLK_HALF=2.08333"
{
for deb in 1 2; do for tad in 0 2; do echo "tok_R48I_deb${deb}_tad${tad} $R48I +N=24 +PKT=133.3 +PPM=20 +SEED=11 +DEB=$deb +TAD=$tad"; done; done
echo "tok_R48C_deb1_tad0 $R48C +N=24 +PKT=133.3 +PPM=20 +SEED=11 +DEB=1 +TAD=0"
echo "ka_R48I_deb1_tad7 $R48I +N=24 +PKT=300 +PPM=20 +SEED=11 +DEB=1 +TAD=7"
echo "neg_gateoff_R48I_deb1_tad0 $R48I +N=24 +PKT=300 +PPM=20 +SEED=11 +DEB=1 +TAD=0 +TA=0"
for deb in 1 2; do for sd in 7 8; do
 echo "storm_R48I_deb${deb}_a400_ppm500_s$sd $R48I +STORM=500 +SEED=$sd +DEB=$deb +PPM=500"
 echo "storm_R48I_deb${deb}_a250tr800_ppm20_s$sd $R48I +STORM=500 +SEED=$sd +DEB=$deb +PPM=20 +AMP=250 +TR=800"
 echo "storm_R48I_deb${deb}_a250tr800_ppm500_s$sd $R48I +STORM=500 +SEED=$sd +DEB=$deb +PPM=500 +AMP=250 +TR=800"
done; done
} | xargs -P 2 -L 1 sh -c 'n=$0; nice -n 10 vvp -n rtl.vvp "$@" > logs/extra/$n.log 2>&1'
echo EXTRA_ALL_DONE
