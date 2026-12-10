* chdet_extpr_typical_27_3.3_ct9_losin2.44_0.37.cir
.include /home/ubuntu/svalbard/scratch/integration/signoff-run/pc182/pdk/ciel/gf180mcu/versions/90e033ba34bd5ee3091c8ea0d61c04c5f038fd74/gf180mcuD/libs.tech/ngspice/design.ngspice
.lib /home/ubuntu/svalbard/scratch/integration/signoff-run/pc182/pdk/ciel/gf180mcu/versions/90e033ba34bd5ee3091c8ea0d61c04c5f038fd74/gf180mcuD/libs.tech/ngspice/sm141064.ngspice typical
.lib /home/ubuntu/svalbard/scratch/integration/signoff-run/pc182/pdk/ciel/gf180mcu/versions/90e033ba34bd5ee3091c8ea0d61c04c5f038fd74/gf180mcuD/libs.tech/ngspice/sm141064.ngspice res_typical
.lib /home/ubuntu/svalbard/scratch/integration/signoff-run/pc182/pdk/ciel/gf180mcu/versions/90e033ba34bd5ee3091c8ea0d61c04c5f038fd74/gf180mcuD/libs.tech/ngspice/sm141064.ngspice mimcap_typical
.lib /home/ubuntu/svalbard/scratch/integration/signoff-run/pc182/pdk/ciel/gf180mcu/versions/90e033ba34bd5ee3091c8ea0d61c04c5f038fd74/gf180mcuD/libs.tech/ngspice/sm141064.ngspice diode_typical
.option temp=27 gmin=1e-12 reltol=1e-3
.include ../routed-rx/lna_extpr.spice
.include mix-i.spice
.include mix-q.spice
VDD VDD 0 3.3
Vibs vib 0 3.3
Ib1 vib ib1 10u
Ib2 vib ib2 10u
Ib3 vib ib3 10u
Ven en 0 3.3
Vgain_lo gain_lo 0 0
Vbyp byp 0 0
Visland_off island_off 0 0
Venm enm 0 3.3
Vofs0i ofs0i 0 0
Vofs1i ofs1i 0 0
Vofs2i ofs2i 0 0
Vofs3i ofs3i 0 0
Vofs4i ofs4i 0 0
Vofsgi ofs_signi 0 0
Vofs0q ofs0q 0 0
Vofs1q ofs1q 0 0
Vofs2q ofs2q 0 0
Vofs3q ofs3q 0 0
Vofs4q ofs4q 0 0
Vofsgq ofs_signq 0 0
Vgate block_enable 0 PWL(0 0 550n 0 551n 1 1050n 1 1051n 0)
Bs s 0 V=0.007104687717163608*sin(2*pi*2.406e9*time)+0.15905414575341015*sin(2*pi*2.436e9*time)*v(block_enable)
Ep a_p 0 s 0 0.5
En a_n 0 s 0 -0.5
Rsp a_p sp 50
Rsn a_n sn 50
Lbwp pad_p bwqpa 2.45e-09
Rbwp bwqpa bwqp 0.7512
Lbx0p bwqp bx0p 1e-13
Rbx0p bx0p bl0_p 3.833e-05
Lbwn pad_n bwqna 2.45e-09
Rbwn bwqna bwqn 0.7512
Lbx0n bwqn bx0n 1e-13
Rbx0n bx0n bl0_n 3.833e-05
Cbx1d bl0_p bl0_n 4e-14
Rbx1d bl0_p bl0_n 8.153e+04
Lbx2p bl0_p bx2p 9.368333333333333e-10
Rbx2p bx2p bl2_p 0.3591
Lbx2n bl0_n bx2n 9.368333333333333e-10
Rbx2n bx2n bl2_n 0.3591
Cbx3d bl2_p bl2_n 6.2425e-14
Rbx3d bl2_p bl2_n 5.224e+04
Lbx4p bl2_p bx4p 9.368333333333333e-10
Rbx4p bx4p bl4_p 0.3591
Lbx4n bl2_n bx4n 9.368333333333333e-10
Rbx4n bx4n bl4_n 0.3591
Cbx5d bl4_p bl4_n 6.2425e-14
Rbx5d bl4_p bl4_n 5.224e+04
Lbx6p bl4_p bx6p 9.368333333333333e-10
Rbx6p bx6p bl6_p 0.3591
Lbx6n bl4_n bx6n 9.368333333333333e-10
Rbx6n bx6n bl6_n 0.3591
Cbx7d bl6_p bl6_n 6.2425e-14
Rbx7d bl6_p bl6_n 5.224e+04
Lbx8p bl6_p bx8p 3e-10
Rbx8p bx8p bl8_p 0.115
Lbx8n bl6_n bx8n 3e-10
Rbx8n bx8n bl8_n 0.115
Cbx9d bl8_p bl8_n 8e-14
Rbx9d bl8_p bl8_n 4.077e+04
Lbx10p bl8_p bx10p 1e-09
Rbx10p bx10p bl10_p 0.3833
Lbx10n bl8_n bx10n 1e-09
Rbx10n bx10n bl10_n 0.3833
Cbx11d bl10_p bl10_n 1.25e-13
Rbx11d bl10_p bl10_n 2.609e+04
Lbx12p bl10_p bx12p 6.6e-10
Rbx12p bx12p bl12_p 0.1686
Lbx12n bl10_n bx12n 6.6e-10
Rbx12n bx12n bl12_n 0.1686
Cbx13d bl12_p bl12_n 1.34e-13
Rbx13d bl12_p bl12_n 2.434e+04
Lbx14d bl12_p bx14m 3.8345022637209516e-08
Rbx14d bx14m bl12_n 14.7
Cbx15p bl12_p bx15p 8.488867297808837e-13
Rbx15p bx15p bl15_p 0.7684
Cbx15n bl12_n bx15n 8.488867297808837e-13
Rbx15n bx15n bl15_n 0.7684
Rbjp sp bl15_p 1m
Rbjn sn bl15_n 1m
.include /tmp/v8b-integration/projects/programmable_transceiver_platform/analog/pads/generated/stress-safe-families/rf-pair/physical-r-typ.spice
Xrp pad_p pad_n 0 VDD patb rf_pad
Rpatb patb 0 1g
Bllip lip 0 V=2.44+0.37*sin(2*pi*2.4e+09*time)
Bllin lin 0 V=2.44-0.37*sin(2*pi*2.4e+09*time)
Bllqp lqp 0 V=2.44-0.37*cos(2*pi*2.4e+09*time)
Bllqn lqn 0 V=2.44+0.37*cos(2*pi*2.4e+09*time)
Vlob lobias 0 0
Vhib hib 0 3.3
Vct0 ct0 0 3.3
Vct1 ct1 0 0
Vct2 ct2 0 0
Vct3 ct3 0 3.3
Vatt0 att0 0 0
Vatt1 att1 0 0
Vatt2 att2 0 0
Vatt3 att3 0 0
Vatt4 att4 0 0
Vse se 0 0
Vrt rt 0 0
XL rf_in_p rf_in_n rfo_p rfo_n rfq_p rfq_n ib1 en gain_lo byp ct0 ct1 ct2 se rt island_off nb vdcm VDD 0 ct3 att0 att1 att2 att3 att4 srcp_b srcn_b tkp_b tkn_b lobias scm_b vtk_b pt_lna
Xdegp srcp_coil scm_coil 0 pt_lna_deg
Xdegn srcn_coil scm_coil 0 pt_lna_deg
* pt_lna_deg: LNA source degeneration, variant nom
* L=0.312 nH, Rs=1.74 ohm, Q_series=2.7, Q_eff=2.7 @ 2.44 GHz, substrate nominal
.subckt pt_lna_deg A B VSS
LS A M 0.3115n
RS M B 1.7368
CS A B 20.718f
COXA A SA 45.138f
COXB B SB 45.138f
RSIA SA VSS 6230.53
RSIB SB VSS 6230.53
CSIA SA VSS 24.0750f
CSIB SB VSS 24.0750f
.ends pt_lna_deg

XI rfo_p_mx rfo_n_mx lip lin bip bin ib2 enm ofs0i ofs1i ofs2i ofs3i ofs4i ofs_signi island_off avi abi hib VDD 0 pt_rxmix_i
XQ rfq_p_mx rfq_n_mx lqp lqn bqp bqn ib3 enm ofs0q ofs1q ofs2q ofs3q ofs4q ofs_signq island_off avq abq hib VDD 0 pt_rxmix_q
Cbi1 bip 0 1p
Cbi2 bin 0 1p
Cbq1 bqp 0 1p
Cbq2 bqn 0 1p
.save v(bip) v(bin) v(bqp) v(bqn)

.options sparse method=gear rshunt=1e11 gmin=1e-10
R_RF_RX_P pad_p rf_in_p 155.475
Ca_RF_RX_P pad_p 0 7.632450000000001e-14
Cb_RF_RX_P rf_in_p 0 7.632450000000001e-14
R_LNA_TANK_P tkp_b tkp_coil 105.4125
Ca_LNA_TANK_P tkp_b 0 9.4078e-14
Cb_LNA_TANK_P tkp_coil 0 9.4078e-14
R_LNA_SRC_P srcp_b srcp_coil 45.5375
Ca_LNA_SRC_P srcp_b 0 4.28845e-14
Cb_LNA_SRC_P srcp_coil 0 4.28845e-14
Xtankp vtk_coil tkp_coil 0 pt_lna_ind
R_RFA_I_P rfo_p rfo_p_mx 42.8875
Ca_RFA_I_P rfo_p 0 1.7204750000000002e-14
Cb_RFA_I_P rfo_p_mx 0 1.7204750000000002e-14
R_RFA_Q_P rfq_p rfq_p_mx 38.7
Ca_RFA_Q_P rfq_p 0 6.92085e-15
Cb_RFA_Q_P rfq_p_mx 0 6.92085e-15
R_RF_RX_N pad_n rf_in_n 159.875
Ca_RF_RX_N pad_n 0 7.36825e-14
Cb_RF_RX_N rf_in_n 0 7.36825e-14
R_LNA_TANK_N tkn_b tkn_coil 51.224999999999994
Ca_LNA_TANK_N tkn_b 0 2.205605e-14
Cb_LNA_TANK_N tkn_coil 0 2.205605e-14
R_LNA_SRC_N srcn_b srcn_coil 38.824999999999996
Ca_LNA_SRC_N srcn_b 0 1.58716e-14
Cb_LNA_SRC_N srcn_coil 0 1.58716e-14
Xtankn vtk_coil tkn_coil 0 pt_lna_ind
R_RFA_I_N rfo_n rfo_n_mx 45.625
Ca_RFA_I_N rfo_n 0 1.9674899999999998e-14
Cb_RFA_I_N rfo_n_mx 0 1.9674899999999998e-14
R_RFA_Q_N rfq_n rfq_n_mx 40.949999999999996
Ca_RFA_Q_N rfq_n 0 7.213e-15
Cb_RFA_Q_N rfq_n_mx 0 7.213e-15
R_LNA_VTK vtk_b vtk_coil 116.55
Ca_LNA_VTK vtk_b 0 6.85655e-14
Cb_LNA_VTK vtk_coil 0 6.85655e-14
R_LNA_TAIL scm_b scm_coil 51.262499999999996
Ca_LNA_TAIL scm_b 0 5.49565e-14
Cb_LNA_TAIL scm_coil 0 5.49565e-14

.control
set wr_singlescale
set wr_vecnames
save v(bip) v(bin) v(bqp) v(bqn)
tran 10p 1550n 50n 8p
let vi=v(bip)-v(bin)
let vq=v(bqp)-v(bqn)
wrdata recovery.dat vi vq
quit
.endc
.end
