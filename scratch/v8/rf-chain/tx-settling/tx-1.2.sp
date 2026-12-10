* RFT-06 bench corner=tt temp=27 solver=sparse
.include /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/design.ngspice
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice res_typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice diode_typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice mimcap_typical
.temp 27
.options method=gear reltol=1e-3 abstol=1e-12 vntol=1e-6
.include /home/ubuntu/svalbard/scratch/v4b-sims/rft06/rc__v4_lo16_rc/tt_3p30__ssb_lin/txmix_i.spice
.include /home/ubuntu/svalbard/scratch/v4b-sims/rft06/rc__v4_lo16_rc/tt_3p30__ssb_lin/txmix_q.spice
.include /home/ubuntu/svalbard/scratch/v4b-sims/rft06/rc__v4_lo16_rc/tt_3p30__ssb_lin/txsum.spice
.include /home/ubuntu/svalbard/scratch/v4b-sims/rft06/rc__v4_lo16_rc/tt_3p30__ssb_lin/rfdriver.spice

VDMI vdd_mi 0 3.3
VDMQ vdd_mq 0 3.3
VDS vdd_s 0 3.3
VDD vdd_d 0 3.3
VSS VSS 0 0
VENMI en_mi 0 3.3
VENMQ en_mq 0 3.3
VENS en_s 0 3.3
VEND en_d 0 3.3
VSEL sel 0 0
VSAT satm 0 0.0
VMUTE mute 0 0
VBYP byp 0 0
VG0 g0 0 3.3
VG1 g1 0 3.3
VG2 g2 0 3.3
VG3 g3 0 3.3
IBMI 0 ib_mi 10u
IBMQ 0 ib_mq 10u
IBD 0 ib_d 10u
* Rail compliance clamps on ideal bias sources (prevents bogus ~4 V DC root per RFT-07 start_diag.py)
.model dclamp D(IS=1e-14)
DCL_MI ib_mi vdd_mi dclamp
DCL_MQ ib_mq vdd_mq dclamp
DCL_D ib_d vdd_d dclamp
VSE se 0 0
Vbbip bbip 0 PWL(0 1.65 2n 1.65 4n 2.25)
Vbbin bbin 0 PWL(0 1.65 2n 1.65 4n 1.0499999999999998)
Vbbqp bbqp 0 1.65
Vbbqn bbqn 0 1.65
Vdacip dacip 0 DC 1.65
Vdacin dacin 0 DC 1.65
Vdacqp dacqp 0 DC 1.65
Vdacqn dacqn 0 DC 1.65
VDTB vdd_tb 0 3.3
.include /tmp/v8b-rf8/released-tx/settled/lo_pwl.inc

XMI vdd_mi VSS bbip_BBI_TX_P bbin_BBI_TX_N dacip dacin loip_TXLO_IP loin_TXLO_IN ip_TXI_P in_TXI_N ib_mi en_mi sel satm atbmi_b atbmi_t pt_txmix_i
XMQ vdd_mq VSS bbqp_BBQ_TX_P bbqn_BBQ_TX_N dacqp dacqn loqp_TXLO_QP loqn_TXLO_QN qp_TXQ_P qn_TXQ_N ib_mq en_mq sel satm atbmq_b atbmq_t pt_txmix_q
XS vdd_s VSS ip in qp qn sp sn en_s atbs_cm pt_txsum
XD vdd_d VSS sp_TXS_P sn_TXS_N pad_p_RF_TX_P pad_n_RF_TX_N ib_d en_d mute byp g0 g1 g2 g3 se atbd_b atbd_p atbd_c pt_rfdriver
RPADP pad_p padx_p 2
RPADN pad_n padx_n 2
.include /tmp/v8b-integration/projects/programmable_transceiver_platform/analog/pads/generated/stress-safe-families/rf-tx/physical-r-typ.spice
Xpad padx_p padx_n 0 atb rf_pad
Ratb atb 0 1g
VFEED fdx vdd_d 0
LFP padx_p fp 20n
RFP fp fdx 10.220648099678794
LFN padx_n fn 20n
RFN fn fdx 10.220648099678794
CBKP padx_p bp 100p
CBKN padx_n bn 100p
RBDC bp 0 1e6
RBDCN bn 0 1e6
ETB s1 s2 bp bn 1
VTBS s1 s3 0
FTB bp bn VTBS 1
RS2 s2 0 1e6
RAS1 s3 s3x 869.548
VAS s3x s2 0
RAP s3 lp 2.88459
RAN s2 ln 2.88459
RAS2 lp ln 869.548
RLOAD lp ln 50


R_TXLO_IP loip loip_TXLO_IP 53.2875
C1_TXLO_IP loip 0 4.84363e-15
C2_TXLO_IP loip_TXLO_IP 0 4.84363e-15
R_TXI_P ip ip_TXI_P 94.575
C1_TXI_P ip 0 2.034575e-14
C2_TXI_P ip_TXI_P 0 2.034575e-14
R_BBI_TX_P bbip bbip_BBI_TX_P 2115.7
C1_BBI_TX_P bbip 0 6.16565e-13
C2_BBI_TX_P bbip_BBI_TX_P 0 6.16565e-13
R_TXLO_IN loin loin_TXLO_IN 33.9375
C1_TXLO_IN loin 0 3.241565e-15
C2_TXLO_IN loin_TXLO_IN 0 3.241565e-15
R_TXI_N in in_TXI_N 129.275
C1_TXI_N in 0 1.704305e-14
C2_TXI_N in_TXI_N 0 1.704305e-14
R_BBI_TX_N bbin bbin_BBI_TX_N 2088.9
C1_BBI_TX_N bbin 0 5.84665e-13
C2_BBI_TX_N bbin_BBI_TX_N 0 5.84665e-13
R_TXLO_QP loqp loqp_TXLO_QP 74.9625
C1_TXLO_QP loqp 0 4.110765e-14
C2_TXLO_QP loqp_TXLO_QP 0 4.110765e-14
R_TXQ_P qp qp_TXQ_P 102.888
C1_TXQ_P qp 0 5.39625e-14
C2_TXQ_P qp_TXQ_P 0 5.39625e-14
R_BBQ_TX_P bbqp bbqp_BBQ_TX_P 1278.82
C1_BBQ_TX_P bbqp 0 3.071955e-13
C2_BBQ_TX_P bbqp_BBQ_TX_P 0 3.071955e-13
R_TXLO_QN loqn loqn_TXLO_QN 81.8625
C1_TXLO_QN loqn 0 5.48095e-14
C2_TXLO_QN loqn_TXLO_QN 0 5.48095e-14
R_TXQ_N qn qn_TXQ_N 83.55
C1_TXQ_N qn 0 6.4839e-14
C2_TXQ_N qn_TXQ_N 0 6.4839e-14
R_BBQ_TX_N bbqn bbqn_BBQ_TX_N 1233.17
C1_BBQ_TX_N bbqn 0 3.76145e-13
C2_BBQ_TX_N bbqn_BBQ_TX_N 0 3.76145e-13
R_TXS_P sp sp_TXS_P 42.3375
C1_TXS_P sp 0 1.90648e-14
C2_TXS_P sp_TXS_P 0 1.90648e-14
R_RF_TX_P pad_p pad_p_RF_TX_P 5.5125
R_TXS_N sn sn_TXS_N 115.4
C1_TXS_N sn 0 5.93885e-14
C2_TXS_N sn_TXS_N 0 5.93885e-14
R_RF_TX_N pad_n pad_n_RF_TX_N 9.6875
.control
tran 3p 16n 4n 4p
let out=v(lp)-v(ln)
wrdata extended-settled/tx-1.2.dat out
quit
.endc
.end
