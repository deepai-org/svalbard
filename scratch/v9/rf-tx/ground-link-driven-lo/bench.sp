* RFT-06 bench corner=tt temp=27 solver=sparse
.include /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/design.ngspice
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice res_typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice diode_typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice mimcap_typical
.temp 27
.options method=gear reltol=1e-3 abstol=1e-12 vntol=1e-6
.include /tmp/v9b-mixer-l48-n5/extraction/txmix_i/pt_txmix_i.rc.spice
.include /tmp/v9b-mixer-l48-n5/extraction/txmix_q/pt_txmix_q.rc.spice
.include /tmp/v9b-mixer-l48-n5/extraction/txsum/pt_txsum.rc.spice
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
Vbbip bbip 0 PWL(0 1.65 2n 1.65 4n 1.7)
Vbbin bbin 0 PWL(0 1.65 2n 1.65 4n 1.5999999999999999)
Vbbqp bbqp 0 1.65
Vbbqn bbqn 0 1.65
Vdacip dacip 0 DC 1.65
Vdacin dacin 0 DC 1.65
Vdacqp dacqp 0 DC 1.65
Vdacqn dacqn 0 DC 1.65
VDTB vdd_tb 0 3.3
.include /tmp/v8b-rf8/lo-r6/pt_lo_txbuf.rc.spice
VTB_IP tb_ip 0 SIN(2.5 0.25 2440000000.0)
VTB_IN tb_in 0 SIN(2.5 -0.25 2440000000.0)
VTB_QP tb_qp 0 SIN(2.5 0.25 2440000000.0 1.0245901639344262e-10)
VTB_QN tb_qn 0 SIN(2.5 -0.25 2440000000.0 1.0245901639344262e-10)
XTB tb_ip tb_in tb_qp tb_qn loip loin loqp loqn vdd_tb VSS pt_lo_txbuf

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


R_TXLO_IP loip loip_TXLO_IP 17.96305344
C1_TXLO_IP loip 0 2.55183e-15
C2_TXLO_IP loip_TXLO_IP 0 2.55183e-15

R_TXI_P ip ip_TXI_P 72.50990909
C1_TXI_P ip 0 1.917315e-14
C2_TXI_P ip_TXI_P 0 1.917315e-14

R_BBI_TX_P bbip bbip_BBI_TX_P 1342.437865
C1_BBI_TX_P bbip 0 3.444415e-13
C2_BBI_TX_P bbip_BBI_TX_P 0 3.444415e-13

R_TXLO_IN loin loin_TXLO_IN 19.22326133
C1_TXLO_IN loin 0 3.835735e-15
C2_TXLO_IN loin_TXLO_IN 0 3.835735e-15

R_TXI_N in in_TXI_N 49.68519318
C1_TXI_N in 0 1.11517e-14
C2_TXI_N in_TXI_N 0 1.11517e-14

R_BBI_TX_N bbin bbin_BBI_TX_N 1358.15816
C1_BBI_TX_N bbin 0 3.19894e-13
C2_BBI_TX_N bbin_BBI_TX_N 0 3.19894e-13

R_TXLO_QP loqp loqp_TXLO_QP 53.41715797
C1_TXLO_QP loqp 0 2.817805e-14
C2_TXLO_QP loqp_TXLO_QP 0 2.817805e-14

R_TXQ_P qp qp_TXQ_P 71.95159393
C1_TXQ_P qp 0 7.9815e-14
C2_TXQ_P qp_TXQ_P 0 7.9815e-14

R_BBQ_TX_P bbqp bbqp_BBQ_TX_P 1242.206378
C1_BBQ_TX_P bbqp 0 2.6298e-13
C2_BBQ_TX_P bbqp_BBQ_TX_P 0 2.6298e-13

R_TXLO_QN loqn loqn_TXLO_QN 60.84101689
C1_TXLO_QN loqn 0 2.54092e-14
C2_TXLO_QN loqn_TXLO_QN 0 2.54092e-14

R_TXQ_N qn qn_TXQ_N 73.28695318
C1_TXQ_N qn 0 6.7932e-14
C2_TXQ_N qn_TXQ_N 0 6.7932e-14

R_BBQ_TX_N bbqn bbqn_BBQ_TX_N 1213.694818
C1_BBQ_TX_N bbqn 0 3.321675e-13
C2_BBQ_TX_N bbqn_BBQ_TX_N 0 3.321675e-13

R_TXS_P sp sp_TXS_P 40.89432467
C1_TXS_P sp 0 1.814095e-14
C2_TXS_P sp_TXS_P 0 1.814095e-14

R_RF_TX_P pad_p pad_p_RF_TX_P 5.51

R_TXS_N sn sn_TXS_N 131.5748194
C1_TXS_N sn 0 6.86525e-14
C2_TXS_N sn_TXS_N 0 6.86525e-14

R_RF_TX_N pad_n pad_n_RF_TX_N 9.68875

.control
tran 3p 16n 4n 4p
set wr_singlescale
wrdata driven-lo.dat v(loip,loin) v(loqp,loqn) v(loip_TXLO_IP,loin_TXLO_IN) v(loqp_TXLO_QP,loqn_TXLO_QN) v(lp,ln)
quit
.endc
.end
