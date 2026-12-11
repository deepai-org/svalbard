* tx_1t_300_ss.cir
.include /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/design.ngspice
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice res_typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice mimcap_typical
.lib /home/ubuntu/svalbard/scratch/digital-libchar/pdk/libs.tech/ngspice/sm141064.ngspice diode_typical
.option temp=27 gmin=1e-12 reltol=1e-3
* netlist /tmp/v7b-lna-screen/mod21-bbfilter_q/pt_bbfilter_q.rc.spice sha256 111b3c54104a9bc7caf09ac3a9edfc35b427e01ffc6775040293c1d08d2ce3f0
.include /tmp/v7b-lna-screen/mod21-bbfilter_q/pt_bbfilter_q.rc.spice
VDD VDD 0 3.30
Vibs vib 0 3.3
Ib vib ibias 10u
Vcmr cmr 0 1.65
Vap dac_p cmr DC 0 AC 0.5
Van dac_n cmr DC 0 AC -0.5
Vbp rx_in_p cmr 0
Vbn rx_in_n cmr 0
Ven en 0 3.30
Vdir_tx dir_tx 0 3.30
Vinj inj 0 0
Vrx_direct rx_direct 0 0
Vbyp_s1 byp_s1 0 0
Vbyp_s23 byp_s23 0 0
Vobs_sel0 obs_sel0 0 0
Vobs_sel1 obs_sel1 0 0
Vbw0 bw0 0 3.3
Vbw1 bw1 0 3.3
Vbw2 bw2 0 3.3
Vbw3 bw3 0 3.3
Vgain0 gain0 0 0
Vgain1 gain1 0 0
Vgain2 gain2 0 3.3
Vgain3 gain3 0 0
Vgain4 gain4 0 0
Vgain5 gain5 0 0
Vgainc0 gainc0 0 0
Vgainc1 gainc1 0 0
Vqt0 qt0 0 0
Vqt1 qt1 0 3.30
Vqt2 qt2 0 3.30
Vqt3 qt3 0 0
Visland_off island_off 0 0
Vfc_fine0 fc_fine0 0 0
Vfc_fine1 fc_fine1 0 0
Vfc_fine2 fc_fine2 0 0
Vdcf0 dcf0 0 0
Vdcf1 dcf1 0 0
Vdcf2 dcf2 0 0
Vdcf3 dcf3 0 0
Vdcf4 dcf4 0 0
Vdcf5 dcf5 0 0
Vdcf6 dcf6 0 0
Vdcf7 dcf7 0 0
Vdcf_sign dcf_sign 0 0
X1 rx_in_p rx_in_n tx_in_p tx_in_n inj_p inj_n out_rx_p out_rx_n out_tx_p out_tx_n obs_p obs_n ibias en dir_tx inj rx_direct byp_s1 byp_s23 obs_sel0 obs_sel1 bw0 bw1 bw2 bw3 gain0 gain1 gain2 gain3 gain4 gain5 gainc0 gainc1 qt0 qt1 island_off atb_vcm atb_vbp VDD 0 qt2 qt3 fc_fine0 fc_fine1 fc_fine2 dcf0 dcf1 dcf2 dcf3 dcf4 dcf5 dcf6 dcf7 dcf_sign pt_bbfilter_q
Cl1 out_rx_p 0 1p
Cl2 out_rx_n 0 1p
Cl3 mix_p 0 1p
Cl4 mix_n 0 1p
Cl5 obs_p 0 1p
Cl6 obs_n 0 1p


.options klu
R_DACQ_P dac_p tx_in_p 1554.7344085524321
C1_DACQ_P dac_p 0 4.5341350000000003e-13
C2_DACQ_P tx_in_p 0 4.5341350000000003e-13
R_BBQ_TX_P out_tx_p mix_p 1242.2063784119414
C1_BBQ_TX_P out_tx_p 0 2.6298000000000006e-13
C2_BBQ_TX_P mix_p 0 2.6298000000000006e-13
R_DACQ_N dac_n tx_in_n 1398.0071997752302
C1_DACQ_N dac_n 0 4.252870000000001e-13
C2_DACQ_N tx_in_n 0 4.252870000000001e-13
R_BBQ_TX_N out_tx_n mix_n 1213.6948177196884
C1_BBQ_TX_N out_tx_n 0 3.3216750000000006e-13
C2_BBQ_TX_N mix_n 0 3.3216750000000006e-13
.control
ac dec 60 1k 300meg
let out=v(mix_p)-v(mix_n)
wrdata bbfilter_q.dat out
quit
.endc
.end
