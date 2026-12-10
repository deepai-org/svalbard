* RFT-06 bench corner=tt temp=27 solver=klu
.include /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/design.ngspice
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice res_typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice diode_typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice mimcap_typical
.temp 27
.options method=gear reltol=1e-3 abstol=1e-12 vntol=1e-6
.options klu
.include /home/ubuntu/svalbard/scratch/v4b-sims/rft06/rc__v4_lo16_rc/tt_3p30__ssb_lin/txmix_i.spice
.include /home/ubuntu/svalbard/scratch/v4b-sims/rft06/rc__v4_lo16_rc/tt_3p30__ssb_lin/txmix_q.spice
.include /home/ubuntu/svalbard/scratch/v4b-sims/rft06/rc__v4_lo16_rc/tt_3p30__ssb_lin/txsum.spice
.include /tmp/v8b-rf8/lo-r6/pt_lo_txbuf.rc.spice

VDMI vdd_mi 0 3.3
VDMQ vdd_mq 0 3.3
VDS vdd_s 0 3.3
VSS VSS 0 0
VENMI en_mi 0 3.3
VENMQ en_mq 0 3.3
VENS en_s 0 3.3
VSEL sel 0 0
VSAT satm 0 0.0
IBMI 0 ib_mi 10u
IBMQ 0 ib_mq 10u
Vbbip bbip 0 SIN(1.65 0.15 61000000.0 0 0 90.000000)
Vbbin bbin 0 SIN(1.65 -0.15 61000000.0 0 0 90.000000)
Vbbqp bbqp 0 SIN(1.65 0.15 61000000.0 0 0 0.000000)
Vbbqn bbqn 0 SIN(1.65 -0.15 61000000.0 0 0 0.000000)
Vdacip dacip 0 DC 1.65
Vdacin dacin 0 DC 1.65
Vdacqp dacqp 0 DC 1.65
Vdacqn dacqn 0 DC 1.65
VDTB vdd_tb 0 3.3
VTB_IP tb_ip 0 SIN(2.5 0.25 2440000000.0)
VTB_IN tb_in 0 SIN(2.5 -0.25 2440000000.0)
VTB_QP tb_qp 0 SIN(2.5 0.25 2440000000.0 1.0245901639344262e-10)
VTB_QN tb_qn 0 SIN(2.5 -0.25 2440000000.0 1.0245901639344262e-10)
XTB tb_ip tb_in tb_qp tb_qn loip loin loqp loqn vdd_tb VSS pt_lo_txbuf
CLOW_ip loip 0 22.0f
CLOW_in loin 0 22.0f
CLOW_qp loqp 0 22.0f
CLOW_qn loqn 0 22.0f

XMI vdd_mi VSS bbip bbin dacip dacin loip loin ip in ib_mi en_mi sel satm atbmi_b atbmi_t pt_txmix_i
XMQ vdd_mq VSS bbqp bbqn dacqp dacqn loqp loqn qp qn ib_mq en_mq sel satm atbmq_b atbmq_t pt_txmix_q
XS vdd_s VSS ip in qp qn sp sn en_s atbs_cm pt_txsum
CSLOAD_P sp 0 35f
CSLOAD_N sn 0 35f
.control
tran 2p 7.6393442623e-08 5.5e-08 5p
wrdata stage1.txt v(loip) v(loin) v(loqp) v(loqn) i(VDTB) v(sp)-v(sn)
quit
.endc
.end
