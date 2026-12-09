"""Shared inputs of the assembly flow (host python and the tool image alike; no tool imports here).

load(chip)        -> instances, ports, masters of integration/chips/<chip>/chip.conn (check_top.py parser), the macro's c_*
                     control outputs added to `digital` (chips/provider_io.macro_ctl: the conn does not list them)
gds_candidates(m) -> GDS files that hold master m, best first (published, then staged; scratch only where named)
Geometry constants of the 1x1 slot, the provider-site map and the no-route-over set live here as well.
"""
import hashlib, json, os, re, sys
A = os.path.dirname(os.path.abspath(__file__))
ROOT = '/repo' if A == '/asm' else os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(A))))
if A != '/asm' and os.environ.get('ASM_DATA'): ROOT = os.environ['ASM_DATA']      # worktree runs: code here, data (scratch, ignored GDS) from the main checkout
P = ROOT+'/projects/programmable_transceiver_platform'
sys.path.insert(0, os.path.join(os.path.dirname(A), 'chips') if A != '/asm' else P+'/integration/chips')
# the chip conn / masters / bond map always come from THIS tree's integration/ (fp-wired 2026-11-28: with ASM_DATA, host-side
# floorplan.py read the data checkout's chip.conn and missed usb_gndsw); in the tool image /repo's integration/ is this tree
INTEG = os.path.dirname(A) if A != '/asm' else P+'/integration'
TP = os.path.dirname(INTEG) if A != '/asm' else P      # this tree's project dir (spec/ ...); in the tool image /repo's spec is the data checkout's
import check_top as ct
import provider_io as PIO
# KH_CONN=1 (default since v4): macro c_* ports, provider cells with their ties, the tied macro
# inputs hooked, provider cells bound in LVS, connectivity gate (KH-1..3, chips/provider_io.py, check_conn.py)
KH_CONN = os.environ.get('KH_CONN', '1') == '1'      # default on since v4 (every release build is KH_CONN=1; v4a6-rf lost an hour without it)

DIE = (0.0, 0.0, 3932.0, 5122.0)
CORE = (452.0, 452.0, 3480.0, 4670.0)        # die-fit core; the provider cells end 376 um from the die edge
IO_INNER = 376.0                             # inner edge of the provider ring cells
RING_W, RING_GAP = 14.0, 4.0                 # power-delivery G8: core ring 2 x 25 um, may narrow to 2 x 12 (taken: 2 x 14)
PAD_CLEAR = float(os.environ.get('PAD_CLEAR', '40'))                             # pad footprint growth the packer keeps free (core ring detour 2 x 14 + 4 + spacing)
BASE_RING = 'projects/programmable_transceiver_platform/analog/pads/generated/packaging-assembly.gds'
MASK = 'scratch/integration/signoff-gap/dl/precheck-live/assets/golden_masks/mask_1x1.gds'
AN = 'projects/programmable_transceiver_platform/analog/'

# master -> [(gds relative to the repo root, top cell or None)], tried before the masters.txt netlist path
SPECIAL = {
    'por': [(AN+'core_support/por/gds/gf180mcu_ocd_ip__por.gds.gz', 'gf180mcu_ocd_ip__por')],
    'tx_steer': [(AN+'pads/generated/steering-buffer-compact/tx_steering_buffer_flat.gds', 'tx_steering_buffer_flat')],
    'term_buffer': [(AN+'pads/generated/termination-buffer-candidate/compact-array/buffer_compensated_flat.gds', 'buffer_compensated_flat')],
    'tx_interlock': [(AN+'pads/generated/packaging-assembly.gds', 'attached_tx_interlock')],
    'pt_core_bias_rf': [('scratch/core-bias-rf/routing/pt_core_bias_routed.gds', 'pt_core_bias_rf')],
    'pt_core_bias_wired': [('scratch/core-bias-wired/routing/pt_core_bias_routed.gds', 'pt_core_bias_wired')],
    'pt_lc_qvco5': [(AN+'timing/generated/lcvco/pt_lc_qvco5.gds', 'pt_lc_qvco5')],
    'pt_usb_txdrv': [(AN+'wired_tx/generated/usbdrv.gds', None)],
    'iso_clamp': [(AN+'island_support/generated/views/layout/iso_clamp.gds', 'iso_clamp')],
    'pad_tlp': [(AN+'pads/generated/tlp-site/pad_tlp_flat.gds', 'pad_tlp_flat')],
    'pad_rf_pair': [(AN+'pads/generated/stress-safe-families/rf-pair/pad.gds', None)],
    'pad_rftxpad': [(AN+'pads/generated/stress-safe-families/rf-tx/pad.gds', None)],
    'pad_single_leg': [(AN+'pads/generated/stress-safe-families/single-leg/pad.gds', None)],
    'pad_refpad': [(AN+'pads/generated/stress-safe-families/reference/combined.gds', None)],
    'pad_hspad': [(AN+'pads/generated/stress-safe-families/wired-receive-hs/pad_hspad.gds', None)],
    'pad_wirepad': [(AN+'pads/generated/stress-safe-families/wired-receive-usb/combined.gds', None)],
    'pad_txpad': [(AN+'pads/generated/stress-safe-families/wired-transmit/combined.gds', None)],
}
# staged pad cells with the ASM-2 core-edge pins (pads owner, 2026-11-21), used before the published ones until they publish
STAGED_PADS = {}       # every custom pad family is published (option-A baselines; pinned pad_hspad ddcaaf79)
for _m, (_g, _c) in STAGED_PADS.items(): SPECIAL[_m] = [(_g, _c)]+SPECIAL[_m]
# owners' baseline handoffs (MANIFEST.json: {block: {gds, top}}), used before the published cells; the master is the top name
GRID_SNAP = {}       # master -> pitch: built with Metal5 channels on the grid phase; placed R0 with x0 = y0 = 0 (mod pitch)
HANDOFFS = ['scratch/timing/handoff']          # timing / wired RX (commit 860f6502)
for _d in HANDOFFS:
    try: _man = json.load(open(f'{ROOT}/{_d}/MANIFEST.json'))
    except OSError: continue
    for _k, _v in _man.items():
        if isinstance(_v, dict) and _v.get('gds') and _v.get('top') and os.path.exists(f'{ROOT}/{_d}/{_v["gds"]}'):
            SPECIAL[_v['top']] = [(f'{_d}/{_v["gds"]}', _v['top'])]+SPECIAL.get(_v['top'], [])
            if str(_v.get('grid', '')).startswith('m5_keep'): GRID_SNAP[_v['top']] = float(str(_v['grid']).split()[-1])
GRID_SNAP['pt_pll_ring_core'] = 70.0    # r12-grid, published in analog/timing/generated (was the handoff 'grid: m5_keep 70')
for _n in ('isw_wired', 'isw_rf', 'isw_pll', 'isw_conv', 'isw_debug', 'atb_leaf_s', 'atb_leaf_f', 'atb_grp', 'atb_pad'):
    _p = AN+f'island_support/generated/isw/{_n}.gds'            # isw / atb in isw/ first, then the tracked views (PDS-27)
    SPECIAL[_n] = ([(_p, _n)] if os.path.exists(ROOT+'/'+_p) else [])+[(AN+f'island_support/generated/views/layout/{_n}.gds', _n)]
# baseline (MANDATE 1, 2026-11-22): every instance real layout; owners' current best GDS before publication
# chip-specific block versions (v6 Item 5 TIM-40: pt_wired takes r3_wired in exact r2 outline; pt_rf takes r3_rf in
# exact r1 outline so both chips get split-VG dual-OTA r3 with zero floorplan churn and exact macro_parity ok=true)
CHIP_MASTER_SPICE = {'rf': {'pt_pll_vreg2': ROOT+'/'+AN+'pll_vreg/generated/pt_pll_vreg2_r3_rf.ext.spice'}}
SPECIAL.update({
    'iso_clamp_x4': [(AN+'island_support/generated/iso-family/iso_clamp_x4.gds', 'iso_clamp_x4')],
    'iso_pd': [(AN+'island_support/generated/iso-family/iso_pd.gds', 'iso_pd')],
    'pt_lna_ind': [(AN+'rf_rx/generated/lna_ind.gds', None)],
    'pt_lna_deg': [(AN+'rf_rx/generated/lna_deg.gds', None)],
    'pt_refvcm': [(AN+'core_support/distribution/generated/pt_refvcm.gds.gz', 'pt_refvcm')],
    'pt_txpad_bias': [(AN+'core_support/distribution/generated/pt_txpad_bias.gds.gz', 'pt_txpad_bias')],
})
# per-chip sources: (chip, master) -> [(gds, cell)]; the digital macro baseline of each chip (DG9-12)
# the owner's own LEF replaces the label-based abstract (the macro GDS carries labels of internal nets too)
# MACRO_DIR=<dir under the repo root>/{chip} (default integration/macro/{chip}, tracked): a candidate macro for a variant run
_MD = os.environ.get('MACRO_DIR', 'projects/programmable_transceiver_platform/integration/macro/{chip}')      # tracked macro per chip (GDS gzipped, unpack_gds.sh)
CHIP_LEF = {(ch, 'pt_digital_macro'): _MD.format(chip=ch)+'/pt_digital_macro.lef' for ch in ('rf', 'wired')}
CHIP_SPECIAL = {(ch, 'pt_digital_macro'): [(_MD.format(chip=ch)+'/pt_digital_macro.gds', 'pt_digital_macro')] for ch in ('rf', 'wired')}
CHIP_SPECIAL[('rf', 'pt_pll_vreg2')] = [(AN+'pll_vreg/generated/pt_pll_vreg2_r3_rf.gds', 'pt_pll_vreg2')]
# staged blocks that replace a conn instance's master in the layout before the conn changes (coordinator, 2026-11-20):
# instance -> master, GDS, cell, placement rule (R0; x origin = x_mod[0] modulo x_mod[1] um), owner report with the grid ties
STAGED = {'wired': {'ptrim': dict(master='pt_ptrim', gds='scratch/timing/handoff/ptrim.gds', cell='pt_ptrim',
                                  x_mod=(313.05, 70.0), report='-', strap_w=10.5, via_pin='VSS'),   # r12 (wired RX), grid VSS Metal5 over its VSS strap
                    'wiredtx': dict(master='pt_wiredtx8', gds=AN+'wired_tx/generated/fast/pt_wiredtx8.gds', cell='pt_wiredtx8',
                                    x_mod=(20.75, 35.0), report='scratch/wired_tx/s13/top/out/report.json')}}
# ledger bookings that stand for a group of conn instances placed side by side on one bar (coordinator CB8-11: both
# wired_tx switch masters on one VISL bar beside pt_wiredtx8): booking -> members
# die-fit ledger bookings that no longer stand for anything (parts of pt_wiredtx8, power delivery 4.1c)
STALE_BOOK = {'wired': ['wtx_ser8d', 'wtx_mux8']}
GROUP_BOOK = {'rf': {'txmix_i': ['lo_txbuf', 'txmix_i']}}      # lo_txbuf abuts txmix_i (coordinator: hard rule)
# blocks the assembly places itself at fixed lower-left corners, R0 (power delivery 4.1c option B, commit c4276fd1):
# the wired_tx switch pair on the east edge beside the supply bonds, pt_wiredtx8 west of it, fed by a Metal5 bar
FIXED_PLACE = {'wired': {'isw_wired_tx_a': (2938.0, 2209.0), 'isw_wired_tx_b': (3206.0, 2209.0), 'wiredtx': (1913.95, 2209.0)}}
# island supply bars drawn by the assembly (Metal5, union of rectangles, die um), Via4 onto the listed instance pins under
# them; the grid gives way. pt_wired: RAIL_wired_tx from the isw_wired_tx_a/_b VISL bars to pt_wiredtx8's east edge
# (power delivery 4.1c option B, coordinator 2026-11-21: >= 180 um wide, IR closed at 56 mA); the run passes over the small
# blocks between them where they draw no Metal5, and enters the block's free corner (block x >= 598.7, y >= 236.1)
# rel = (instance, [(layer, block-coordinate rect)]) placed with that instance (R0); tie_vias = (instance, report tie names):
# Via4 where the Metal4 bar meets those Metal5 ties. pt_wiredtx8 WT57 (19367351): outline L 744.5 x 430.8, free corner
# x >= 598.7, y >= 266.36; island VDD ties T_main / T_post at y 423.1-430.8 (Metal5), east_island column; Metal4 band
# y 410.9-430.8, x 340-744 is island VDD only
ISLAND_BARS_OFF = False    # the VDD-VISL join (xy-overlap merge picked the VDD plate) is fixed: merge only Via4-joined Metal5
ISLAND_BARS = {'wired': [dict(net='RAIL_wired_tx', rects=[(2658.0, 2265.0, 3400.0, 2640.0)], expose=True,      # x0 2658.0 (was 2658.5): overlaps the wiredtx free-corner part (ends 2658.45); the 0.05 um gap split RAIL_wired_tx in LVS (fpw-2..fpw-11)
                              rel=('wiredtx', [('Metal5', (598.9, 266.6, 744.5, 430.8)), ('Metal4', (340.0, 411.2, 744.5, 430.8))]),
                              tie_merge=('wiredtx', ['east_island']),
                              tie_vias=('wiredtx', ['T_main_2', 'T_main_3', 'T_post_0', 'T_post_1', 'T_post_2', 'T_post_3']),
                              vias=[('isw_wired_tx_a', 'VISL'), ('isw_wired_tx_b', 'VISL')]),
                          # wired_cap (PDS-19 72.9 mA design): bar over isw_wired_cap's outline, exposed, so the router never
                          # digs into the switch for VISL (RAIL_wired_cap joined VDD/VSS there, 2026-11-24); trunk to wrx_cap / ptrim later
                          dict(net='RAIL_wired_cap', rects=[], expose=True, rel=('isw_wired_cap', [('Metal5', 'pin:VISL')]),      # VISL strips only: over the whole switch it crowded PG / ISO / EN
                               vias=[('isw_wired_cap', 'VISL')]),
                          # wired_rx (fp-wired 2026-11-27): same VISL-strip bar, so RAIL_wired_rx (3 um WIDE) reaches the switch on
                          # the bar instead of beside its Metal5 (fpw-3: 2 x Metal5 spacing RAIL_wired_rx / isw_wired_rx)
                          dict(net='RAIL_wired_rx', rects=[], expose=True, rel=('isw_wired_rx', [('Metal5', 'pin:VISL')]),
                               vias=[('isw_wired_rx', 'VISL')]),
                          # pll (fp-wired 2026-11-28): same VISL-strip bar (fpw-8 / fpw-12: RAIL_pll Metal4 spacing at isw_pll)
                          dict(net='RAIL_pll', rects=[], expose=True, rel=('isw_pll', [('Metal5', 'pin:VISL')]),
                               vias=[('isw_pll', 'VISL')])],
                # pt_rf rf_tx (PDS-20, 91.6 mA design): Metal5 bar over isw_rf_tx (joined to its VISL plate, Via4 onto VISL) and
                # 465 um south of it towards lo_txbuf / the TX mixers, cut round other blocks' Metal5 and the RF blocks; the bar
                # is a pin of RAIL_rf_tx (expose), so the router reaches the loads and isw_rf_tx_b from it, never VISL itself
                'rf': [dict(net='RAIL_rf_tx', rects=[], expose=True,
                            rel=('isw_rf_tx', [('Metal5', 'bbox'), ('Metal5', (0.0, -465.0, 243.1, 0.0))]),
                            vias=[('isw_rf_tx', 'VISL')]),
                       # rf_rx (plan-rf8 / rf9: 2 x Metal4 spacing of RAIL_rf_rx at isw_rf_rx's VISL): VISL-strip bar as on pt_wired
                       dict(net='RAIL_rf_rx', rects=[], expose=True, rel=('isw_rf_rx', [('Metal5', 'pin:VISL')]),
                            vias=[('isw_rf_rx', 'VISL')])]}
# routing blockages on all metal layers (die um): pt_rf: the 20 um between the core edge and isw_rf_tx's west side, where
# RAIL_rf_tx kept shorting into the switch (plan-rf5..rf9)
# VDD_LO decap island (coordinator 2026-11-29, lo_island.py): lo_vreg's outline + the decap block north of it (rf_place.json
# 'decap_vddlo', VDD pin on VDD_LO); MOS tiles + MIM, the grid gives way, VDD_LO rows Via4 onto lo_vreg VOUT. y0: row phase
# (a VDD_LO row over VOUT at y 834-859)
# v1 (coordinator 2026-12-01, VDD_LO ~1.0 nF): two extra island pieces beside the LO (extra), each with its own decap block
# and its own VSS tie to the grid; each piece has a routed VDD_LO pin window (expose) so the router joins it to VDD_LO
LO_ISLAND = {'rf': dict(net='VDD_LO', over='lo_vreg', pin='VOUT', decap='decap_vddlo', block=(2831.0, 862.0, 3286.0, 1249.0), y0=443.0,
                        expose=[(2336.0, 760.0, 2460.0, 860.0), (2412.0, 1480.0, 2572.0, 1580.0)],
                        extra=[(2412.0, 1262.0, 2572.0, 1580.0)],      # piece (a) west of lo_mmd dropped: no grid VSS to tie to (v1-rf10)
                        decaps=['decap_vddlo', 'decap_vddlo_b'])}
DECAP_NETS = {n_: {'VDD': 'VDD_LO', 'VSS': 'VSS'} for n_ in ('decap_vddlo', 'decap_vddlo_b')}      # decap arrays not on VDD / VSS (lvs_decap.py)
ROUTE_BLOCKS = {'rf': [(452.0, 3390.0, 471.0, 3680.0)],
                # v0 (fpw-29 DRT short): s_pg_wired_cap's wire ran over isw_wired_cap's unconnected ISO output pin (Metal4, 1.3 um
                # below its PG pin): ISO and PG of the switch tied together (contention). Block the ISO pin area for the router.
                # v1: a generic rule (every open '>-' output pin becomes a router blockage), placement-independent.
                'wired': [(3327.64, 666.67, 3353.62, 667.73)]}
# decap tiles the assembly places itself before the other blocks (power delivery 4.1d / PDS-16: the 14 tiles that did not
# place go inboard of pad_hs_rx, within 500 um of bidir[14], restoring 5.4 nF and the CDM reach): slot, count
FIXED_DECAP = {'wired': dict(slot=(2453.0, 960.0, 2953.0, 1440.0), count=14)}
# signal-flow adjacency the packer must keep (coordinator 2026-11-23, docs/layout/pt_<chip>-floorplan.png): pairs
# (a, b, max edge gap um, pull weight), applied both ways (whichever is placed second); relaxed only if impossible and
# then reported in floorplan.json 'relaxed'. KEEPAWAY adds (aggressor, victim, min gap um).
FLOW_ADJ = {
 'rf': [('lna_ind_p', 'lna', 8, 20), ('lna_ind_n', 'lna', 8, 20), ('lna_deg_p', 'lna', 8, 20), ('lna_deg_n', 'lna', 8, 20),
        ('rxmix_i', 'lo_ext', 120, 14), ('rxmix_q', 'lo_ext', 120, 14),
        ('dac_i', 'txmix_i', 200, 10), ('dac_q', 'txmix_q', 200, 10), ('dac_q', 'dac_i', 150, 6), ('txsum', 'txmix_i', 100, 4), ('rfdriver', 'txsum', 150, 4), ('rfdriver', 'pad_rf_tx', 150, 10), ('txmix_i', 'rfdriver', 150, 6), ('txmix_q', 'rfdriver', 150, 6),
        ('bbfilter_i', 'rxmix_i', 100, 5), ('bbfilter_q', 'rxmix_q', 100, 5), ('adc_i', 'bbfilter_i', 100, 5), ('adc_q', 'bbfilter_q', 100, 5),
        ('rx_ref_in', 'pad_ref', 100, 5), ('rxmix_i', 'lna', 100, 10), ('rxmix_q', 'lna', 150, 10),
        ('isw_rf_tx_b', 'isw_rf_tx', 8, 20), ('lo_txbuf', 'txmix_i', 60, 12), ('lo_txbuf', 'txmix_q', 60, 12), ('lo_txbuf', 'lo_ext', 1200, 16), ('rxmix_q', 'rxmix_i', 60, 14)],   # LO-ASM-6: LO branch <= ~2.1 mm   # PDS-20 switch pair; lo_txbuf r3 at the TX mixers
 'wired': [('ctle', 'pad_hs_rx', 60, 30), ('detect', 'pad_hs_rx', 150, 8), ('detect', 'ctle', 150, 6), ('slicer', 'ctle', 60, 12), ('ptrim', 'slicer', 60, 12), ('pll_cdr', 'ptrim', 80, 10),
           ('pll_tx', 'fix_wiredtx', 150, 8), ('ptrim', 'pll_cdr', 60, 8), ('slicer', 'ptrim', 60, 8), ('ctle', 'slicer', 100, 6), ('cdr', 'pll_cdr', 100, 4),
           ('wrx_cap', 'digital', 300, 2), ('wrx_cap', 'slicer', 200, 3),
           ('cascode_pump', 'pad_wire_tx', 60, 20)]}   # WT59: TX_CASCODE route <= 0.3 pF
# per-block halo (um) where many top-level nets meet: room for the router round the RF / LO chain (pt_rf at a 4 um default)
HALO_ITEMS = {'rf': {n: 15.0 for n in ('lo_ext', 'bbfilter_i', 'bbfilter_q', 'rxmix_i', 'rxmix_q', 'adc_i', 'adc_q', 'lna', 'lo_mmd', 'qvco', 'lo_txbuf', 'txmix_i', 'txmix_q', 'dac_i', 'dac_q', 'clockmux', 'core_bias')}}
FLOW_KEEPAWAY = {'rf': [('lo_txbuf', 'lna', 300), ('lo_txbuf', 'qvco', 200), ('rfdriver', 'pll_tx', 300), ('rfdriver', 'pll_cdr', 300), ('txmix_i', 'pll_cdr', 300), ('txmix_q', 'pll_cdr', 300)], 'wired': []}
# reserved slots for blocks not yet drawn, placed touching a partner (kept free of blocks; Metal1-3 blockage):
# name -> (w, h, partner). pt_lo_txbuf (LO owner, 2026-11-23): CML-to-CMOS I/Q buffer at the TX mixers; size provisional
# routing channels kept free of blocks (die um): pt_wired: wire_tx_data / controls from the macro's south edge straight down
# to pt_wiredtx8's top-edge pins (ASM-11a; block pins at die x ~1944-2034)
ROUTE_CHANNELS = {'wired': {'chan_wtxdata': (1924.0, 2650.0, 2134.0, 3027.0)}}
# grid kept 3 um off block signal pins (kl_place); pt_wired retried with wrx_cap r6 (Metal4 pins, TIM-33)
PIN_WINDOWS = {'rf': True, 'wired': True}
PIN_GATE_UM2 = 0.4      # gate area per analog block signal pin for the router antenna model: the SMALLEST gate seen in the deck (0.4-4.5 um2) is the pessimistic value (a 4.0 model left 2334 ANT.5)
# nets the deck still flags for antenna after the input diodes (2026-11-25, pt_rf tail 243): receiver pins modelled with a
# 0.02 um2 gate so the router jumps to Metal5 at the receiver
ANT_TIGHT = {'rf': ('HOST_CLK', 'BIAS_rfdriver', 'c_bbfilter_i_en', 'AUX_CK', 'ADCI_CODEB', 'CONV_CLK', 'CLK_OBS_DBG', 'c_lo_mmd_en', 'ATB1_LOCAL0', 'TXPH', 'ATBN_conv_ibias', 'ATB0', 'ADCI_OVL', 'ADCI_DONE', 'RING_OSC_CK', 'PLL_TX_FBCK',
                  # analog-sensitive nets kept free of diodes (ANT_LEN_EXCLUDE) that the plan-rf4 deck flagged: the router jumps them
                  'rf_rx_clk', 'RF_TX_N', 'RF_TX_P', 'TXLO_QP', 'TXLO_QN', 'TXLO_IP', 'TXLO_IN', 'LO_FB', 'OBS4_wsmp', 'ATB1_LOCAL2',
                  'ATB1_LOCAL3', 'ATB0_LOCAL1', 'CHAR_MIM_A', 'CHAR_RP_SMP', 'atb1_grp'),
             # v3 wired s4 precheck 1.8.2 antenna: c_ptrim_t7[2] (ptrim gate, 229 um Metal2 jog, ratio 589 > 400, no diode,
             # HPWL under ANT_DIODE_LEN). Matched on the bus base name (kl_abstract strips [n]), so all c_ptrim_t7 bits.
             'wired': ('c_ptrim_t7',)}
# grid slots no hook may take (die um, any slot containing the point): the second antenna pass (route.tcl) re-derives pin
# access after its jumpers and stops with DRT-1231 on a hook slot squeezed between two crossing signal nets
# (pt_rf VSS slot 978-998 x 4209.5-4217.5 under ATB1_LOCAL4 / CHAR_RP_DRV, 2026-11-25)
HOOK_SLOT_AVOID = {'wired': [(618.0, 3024.8), (652.0, 3042.7)],# (652.0, 3042.7): v1w-1 DRT 2 x Via4 Cut Short, atb1_leaf37 VDD hook HK73 dropping its via stack into the grid Via4 array of the slot 642-662 x 3037.4-3047.9 (a strap crossing)
                        # v1 (atb cells 0.48 um wider, INT-37): atb1_leaf37 VSS hook HK296 shorted into pdn from slot 608-628 x 3017.8-3031.8
                   'rf': [(988.0, 4213.5),
                          (1095.0, 4260.0), (3441.0, 540.0), (2958.0, 4719.0), (3068.0, 4719.0)]
                         + [(x_, 4719.0) for x_ in range(380, 3560, 10)]      # plan-rf25k / 25l: macro top-edge VSS hooks shorting at top VSS-ring slots (HK221, HK283, HK334): no hook on the top ring
                         + [(x_, y_) for x_ in range(2700, 2910, 10) for y_ in (385.0, 403.0)]}      # lo_vreg TRIM / BYP tie hooks on the south ring slots under it (HK66 / HK67 / HK252)      # plan-rf25g: router hooks HK5 / HK84 / HK221 / HK276 shorted into pdn at these slots
# grid stitches (die um): extra strap metal (net, layer, rect) drawn after the strap cuts and clipped by the same avoid set;
# Via4 lands wherever it crosses its own net on the other layer. pt_rf: the Metal5 verticals over lo_lf (x 2837-3208,
# y 1058-1223) were cut off below qvco and fed no pin; two Metal4 bars in the lo_lf / qvco channel join them to the grid
# west of lo_lf (PDS-25 finding 3, 2026-11-25)
GRID_STITCH = {'rf': [('VDD', 'Metal4', (2690.0, 1213.6, 3275.0, 1217.6)), ('VSS', 'Metal4', (2690.0, 1219.0, 3275.0, 1223.0))]}
# provider tie pins drawn straight to their strap slot instead of a router hook (kl_place): the POR_BYPASS in_c cell's PU / PD
# strips run 20 um into the cell and the router left 4 shorts on every KH run (VDD__HK331 / HK334 / HK336)
# pad families whose VDD / VSS pins do not reach the provider ring rails: hooked to the grid like a block pin (fpw-2: pad_tlp
# VDD / VSS on no net, PAD SUPPLY FAIL; its Metal2 pins sit 90-110 um into a 72 um-deep flat cell)
# entries: a pad instance (every grid pin of it) or an (instance, pin) pair. pad_tlp is not hooked (fpw-4: its hooks ran
# 250 um through the provider ring, 19 DRT; coordinator ruling: floating, named exception in LVS / padsup)
# plan-floorplan grid stitches (layer as for GRID_STITCH: given pre-swap, so 'Metal4' becomes the horizontal Metal5):
# pt_wired pll_tx VSS (12.2 mA, IR 28 mV on a 520 um plate): a VSS Metal5 stitch in the 10 um gap under wiredtx from x 2160
# (4 um short of the pll_tx pin, the plate lands on it) to the VSS Metal4 strap at x 2241-2263 (supply-hookup 2026-11-28)
# pt_wired pll_tx VSS (12.2 mA; coordinator 2026-11-28): the 10 um gap under wiredtx carries a VDD Metal5 row from x ~2205, so
# the VSS path is a Metal4 bridge under it (layer 'Metal5' here = Metal4 after the swap) from x 2160 to the VSS Metal4 strap at
# x 2241-2263, plus a short VSS Metal5 landing pad (x 2160-2200, clear of the VDD row) that the pin's plate lands on; Via4
# where they overlap. Both are cut 2.5 um off blocks' metal and off other-net straps.
# fpw-24: the stitch sat inside pll_tx's (pt_pll_ring_core, NO_OVER) 8 um no-over halo (top 2198.6 + 8), which cut all of
# it west of x ~2218; the plate then ran 516 um east (28 mV). 'over_noover': this ground stitch may use the halo (never the
# ring outline, block metal, pad openings or pin windows).
GRID_STITCH_PLAN = {'wired': [('VSS', 'Metal5', (2160.0, 2199.5, 2263.2, 2208.5), 'over_noover'), ('VSS', 'Metal4', (2155.3, 2199.3, 2200.0, 2208.5), 'over_noover')]}
DRAWN_STRAPS = {'wired': [dict(net='TERM_VCM', a=('usb_gndsw', 'TERM_VCM'), b=('pad_usb', 'TERM_VCM'), r_max=0.2)]}      # WRX-24 (coordinator 2026-11-28): <= 0.2 ohm
# routed wide straps (v3 track 3, PDN-18; kl_place + strap_route.py, no router NDR): pin a -> pin b (or b='bar': the net's
# island bar) on wide Metal4 / Metal5, drawn at placement. A strap whose layer change or pin landing gets < 2 Via4 cuts is
# not drawn (the net stays routed). route_rc_gate.py checks R against chips/<chip>/route_rc_ratchet_v3_1.txt (no net worse
# than v2). Heavy rail loads (>= 5 mA, chips/<chip>/pin_currents.json) go to the rail's bar, or to its switch output.
def _rs(net, loads, b, **kw): return [dict(net=net, a=a, b=b, **kw) for a in loads]
ROUTED_STRAPS = {      # v3.1 (st2-d): the t4 table less RAIL_conv (its 3.6 mm adc_q strap crossed the LNA: LNA_TANK_N / SRC_N
    # out of band in st2-b) and less wired RAIL_wired_rx ctle (HSRX_N / VSS__HK261 / c_ctle_en DRT shorts beside it)
    'rf': (_rs('VREG_TX', [('pll_vreg2', 'VOUT_TX')], ('pll_tx', 'VDD')) + _rs('VREG_CDR', [('pll_vreg2', 'VOUT_CDR')], ('pll_cdr', 'VDD'))
           + _rs('RF_TX_P', [('rfdriver', 'pad_p')], ('pad_rf_tx', 'PAD_P')) + _rs('RF_TX_N', [('rfdriver', 'pad_n')], ('pad_rf_tx', 'PAD_N'))
           + _rs('VDD_LO', [('qvco', 'VDD')], 'bar')
           + _rs('RAIL_rf_tx', [('lo_txbuf', 'VDD')], 'bar', widths=(8, 6, 4, 2)) + _rs('RAIL_rf_tx', [('rfdriver', 'VDD')], 'bar')
           + _rs('RAIL_lod', [('lo_mmd', 'VDD'), ('lo_ext', 'VDD'), ('lo_mmd_qdum', 'VDD'), ('lo_obs', 'VDD'), ('lo_obs_q', 'VDD')], ('isw_lod', 'VISL'))
           + _rs('RAIL_lo', [('lo_vreg', 'VIN')], ('isw_lo', 'VISL'))
           + _rs('RAIL_pll', [('pll_vreg2', 'VIN')], ('isw_pll', 'VISL'))),
    'wired': (_rs('VREG_TX', [('pll_vreg2', 'VOUT_TX')], ('pll_tx', 'VDD')) + _rs('VREG_CDR', [('pll_vreg2', 'VOUT_CDR')], ('pll_cdr', 'VDD'))
              + _rs('RAIL_wired_cap', [('wrx_cap', 'VDD'), ('ptrim', 'VDD_WIRE_SW')], 'bar')
              + _rs('RAIL_pll', [('pll_vreg2', 'VIN')], 'bar')),
}
_STRAP_OFF = set(filter(None, os.environ.get('STRAP_OFF', '').split(',')))      # trial pruning: STRAP_OFF=NET[,NET:inst] (not in the default build)
for _k in ROUTED_STRAPS: ROUTED_STRAPS[_k] = [s for s in ROUTED_STRAPS[_k] if s['net'] not in _STRAP_OFF and f"{s['net']}:{s['a'][0]}" not in _STRAP_OFF]
# PDN-13 supply hooks (kl_place): hooks carrying >= hookmc_ma get HOOKMC (2 x 2 cuts); pins >= gridstrap_ma without an
# EM-clean plate get a grid strap. heavy=True rates pins at max(chips/<chip>/pin_currents.json, island_trunks.HEAVY) (K2);
# both chips ship their s2 builds in v3 (pin_currents only, HOOKMC from 5 mA; coordinator freeze ruling 2026-12-04);
# 2 mA / heavy=True (s3) closes K2IR on pt_rf but moved RAIL_rf_rx +36 % and VREG_TX one-cut vias past the band.
# mc_pins (v4 PDN-13 close-out): these hooks get HOOKMC (2 x 2 cuts) whatever their current, without lowering hookmc_ma for
# every pin (s3 moved the rf band): the remaining K2IR pins of v3.1 (rf lo_vreg 27.5 mA HEAVY, rxmix_i/q 3.1, dac_i 2.3,
# iso_clk_obs VDD no joint; wired wordclk_rx 2.4 mA). v5 item 6a: pin_inset_pins insets the pt_pdn LEF pin by 0.5 um so
# TritonRoute drops a vertical multi-cut via inside the slot instead of a zero-area M4 edge butt-touch (rf iso_clk_obs.VDD);
# mc_narrow_pins uses HOOKMC_N (0.56 um M2-M4 / 0.44 um M5 + 2 x 2 vias + auto-taper + 0.5 um slot inset) so wired
# detect.VSS (0.44 um M5 pin 0.56 um from URX_N) gets >= 2 cuts with 0 PDN / M5 spacing shorts. kl_place also gives HOOKMC
# to every hook it re-slots off a strap (v3.1 prescale_conv.VSS lost its 0.39 um2 direct landing: 1 cut, 10.8 mV).
HOOK_CFG = {'rf': dict(hookmc_ma=5.0, gridstrap_ma=5.0, heavy=False,
                       mc_pins={('lo_vreg', 'VSS'), ('rxmix_i', 'VSS'), ('rxmix_q', 'VSS'), ('dac_i', 'VSS'), ('iso_clk_obs', 'VDD')},
                       pin_inset_pins={('iso_clk_obs', 'VDD'), ('txmix_i', 'VSS')},
                       mc_narrow_pins={('refvcm', 'VDD'), ('refvcm', 'VSS')},
                       no_mc_pins={('txmix_i', 'VSS')}),
            'wired': dict(hookmc_ma=5.0, gridstrap_ma=5.0, heavy=False,
                          mc_pins={('wordclk_rx', 'VSS')},
                          mc_narrow_pins={('detect', 'VSS')})}
PAD_HOOK = {'wired': {('pad_wire_tx', 'TMDS_BIAS'), ('pad_wire_tx', 'TMDS_P'), ('pad_wire_tx', 'TMDS_N')}}    # functional VSS ties (TMDS branch removed; coordinator 2026-11-27)
PAD_DIRECT_TIE = {'rf': {('io_bidir_16', 'PD'), ('io_bidir_16', 'PU')}, 'wired': {('io_bidir_16', 'PD'), ('io_bidir_16', 'PU')}}
# nets that get top-level antenna diodes at their receivers (kl_place, pt_antdiode)
ANT_DIODE = {'rf': ('c_bbfilter_i_en', 'ADCI_CODEB[0]', 'ADCI_CODEB[1]', 'ADCI_CODEB[2]', 'ADCI_CODEB[3]', 'ADCI_CODEB[4]', 'ADCI_CODEB[5]', 'ADCI_CODEB[6]', 'ADCI_CODEB[7]', 'ADCI_CODEB[8]', 'ADCI_CODEB[9]', 'ADCI_CODEB[10]', 'ADCI_CODEB[11]', 'ADCI_OVL', 'CLK_OBS_DBG', 'AUX_CK', 'HOST_CLK', 'CONV_CLK', 'PLL_TX_FBCK', 'c_lo_mmd_en',
              # coordinator 2026-11-27: every net that has violated in some run (fnmatch patterns)
              'ADCI_CODE[[]*', 'ADCI_CODEB[[]*', 'atb0_sw[[]*', 'atb1_sw[[]*', 'atb1_en', 'CONV_CLK_C', 'RAIL_pll', 'spi_mosi',
              'host_word_clk', 'island_en[[]*', 'c_rfdriver_en',
              # plan-rf4 deck (2026-11-27): core-bias controls (short but gate-tiny), island rails
              'c_bgap_*', 'c_biasgen_*', 'c_refchain_*', 'c_refbuf_*', 'c_pll_cdr_*', 'RAIL_*', 'AUX_PRESENT', 'PLL_CDR_LOCK', 's_pg_*',
              # v3 rf s4/s6 chip_antenna (coordinator 2026-12-05 00:1x): 10 x ANT.16_i_ANT.6 on BIAS_rfdriver (Metal5 perimeter
              # 5025, ratio 493.6 > 400 with 4.84 um2 of diode); the jumper-only repair (INT-42 v2 choice) does not clear it
              'BIAS_rfdriver')}
ANT_DIODE['wired'] = ANT_DIODE['rf']        # same names where they exist on pt_wired
# Metal2-only router blockages (die um): c_ptrim_t7[2] (v3 wired s4/s5/s5b, ANT.16_i_ANT.3 ratio 589 at the ptrim gate)
# left its ptrim T7_2 pin (2072, 859.8) on Metal2 and ran 229 um north before Via2. A diode does not help, because it joins on
# Metal3 and the deck judges the Metal2 stage (s5b), so Metal2 north of the ptrim T7 pins is blocked and the net climbs at
# once. kl_place keeps antenna diodes out of these rects.
# nets routed with the SPC2 / SPC3 / SPC4 spacing rules (route.tcl): rf s7 bootpath saw SPI ringing (spi_cs_n -1.4..+4.7 V at
# the macro); v4 rf K4 still saw 54.8 fF d2h_pin[6..8]->spi_mosi coupling because SPC2 omitted Metal1 (1.02 mm M1 on spi_mosi).
# v5 item 6c: SPC3 (M1/M2 1.12, M3/M4 1.68, M5 1.84) on spi_cs_n/sclk/miso (< 1.20 um bi_24t M2 exit clearance) and
# SPC4 (M1/M2 1.40, M3/M4 1.96, M5 2.00) on spi_mosi (< 1.63 um bi_24t M2 exit clearance) cut d2h_pin coupling with 0 DRT shorts.
SPC2_NETS = {}
SPC3_NETS = {'rf': ('spi_cs_n', 'spi_sclk', 'spi_miso')}
SPC4_NETS = {'rf': ('spi_mosi',)}
# INT-39: widen OpenROAD high-speed / RF / LO / clock routes via SIGW NDR (0.84-1.32 um across M1-M5, 2 x 2 vias, 2 x spacing).
SIGW_NETS = {
    'rf': ('LO_IP', 'LO_IN', 'LO_QP', 'LO_QN',
           'RF_RX_P', 'RF_RX_N',
           'RFA_I_P', 'RFA_I_N',
           'LOI_IP', 'LOI_IN', 'LOI_QP', 'LOI_QN',
           'TXLO_QP', 'TXLO_QN',
           'TXS_P', 'TXS_N', 'TXQ_P', 'TXQ_N',
           'HOST_CLK', 'WIRE_CK', 'REF_IN', 'REF_IN_N', 'VREF_CONV'),
    # 'wired': none in v6. The 6b87d1c9 wired set made the v6rel-wired route fail its gate (DRT short TXPH[3]
    # into wiredtx, HSRX_P to VSS__HK261 spacing); the trial without it was clean and is what first-light verified.
}
# v6 R1c preemption: extra-wide SIGW_LNA NDR (2.24-2.64 um M3-M5 + 2 x 2 vias, default auto-taper for clean OpenRCX)
# on wide-pin (>= 4.5 um) LNA DC+RF inductor nets whose v5 0.28 um routing (83-370 ohm) collapsed LNA tank DC bias into triode (0.44 / 0.81 V).
SIGW_LNA_NETS = {
    'rf': ('LNA_VTK', 'LNA_TANK_P', 'LNA_TANK_N', 'LNA_SRC_P', 'LNA_SRC_N', 'LNA_TAIL'),
}
ROUTE_BLOCKS_M2 = {'wired': [(2066.0, 877.0, 2080.0, 1000.0)]}
# Metal4-only router blockages (die um): WRX_EW[17] (v3 wired s5c/s5d, 5 x ANT.16_ii_ANT.4 ratio 985.4, DIODES_AREA=0)
# already had its 6 x 6 um diode antd_135 at (1949.75, 2986.57), but OpenROAD hopped onto Metal4 for 3.36 um at
# (1887.20, 2990.96)-(1887.20, 2994.32) between the Metal3 trunk and antd_135, disconnecting the diode at the Metal3
# etch stage (WRX_EW[15/16/18/19] all reached their diodes on Metal2/Metal3 with Via3=1). Blocking Metal4 in this
# 12 um strip (0 Metal4 pins inside) keeps WRX_EW[17] on Metal2/Metal3 to antd_135 without changing placement.
ROUTE_BLOCKS_M4 = {'wired': [(1830.0, 2986.0, 1956.0, 2998.0)]}
# CHAR_RP_SMP carries no diode (INT-42, v2; BIAS_rfdriver got one in v3, see ANT_DIODE['rf']): a 36 um2 junction on a characterisation sample node and on a bias
# node is a leakage / capacitance error; route.tcl's jumper-only antenna repair protects them
# plus every signal net whose pin bounding box (half perimeter) exceeds ANT_DIODE_LEN um: diodes do not depend on luck
# minimum-size diode (pt_antdiode_s, 0.9 x 0.9 um n+, ~1.2 fF) on excluded clock / status nets, gate ends only: net -> driver
# instance (coordinator 2026-11-28: LO_FB, WIRE_CK allowed; LO_VTDET allowed because DET is an inverter output, driven)
ANT_SMALL = {'LO_FB': 'lo_mmd', 'WIRE_CK': 'clockmux', 'LO_VTDET': 'lo_vtdet'}
ANT_SMALL_CHIP = {'wired': {'CDRPH[0]': 'pll_cdr', 'WRX_DW[8]': 'wrx_cap', 'WRX_EW[8]': 'wrx_cap', 'WRX_EW[17]': 'wrx_cap'}}      # WRX_EW[17]: v3 wired s5c 5 x ANT.16_ii_ANT.4 (ratio 985, gate 0.519 um2 at the macro pin wire_rx_edge[17], its long-net diode not joined at that layer)      # per chip, added to ANT_SMALL (pt_rf v0 built without them)      # WRX_DW[8] / WRX_EW[8]: fpw-31 ANT.16_ii_ANT.3 at the macro pins wire_rx_word[8] / wire_rx_edge[8] (their length-rule diode sat at the wrx_cap driver end); CDRPH[0]: v0 pt_wired fpw-30 10 x ANT.16_i_ANT.5 (ratio 452.8, gate 5.6 um2, no diode; min-size diode at each gate end)
# v1w-6: 4 x ANT.16_ii_ANT.3 on a WRX_DW word line (x 1850, 1.7 mm from wrx_cap to the macro): every wrx_cap -> macro word / edge
# line gets the min-size diode at its macro pin (the long-net diode sits at the wrx_cap end; v0 fixed only [8])
for _k in range(20): ANT_SMALL_CHIP['wired'].update({f'WRX_DW[{_k}]': 'wrx_cap', f'WRX_EW[{_k}]': 'wrx_cap'})
ANT_GATE_BIG = {'wired': {f'WRX_{w}[{_k}]' for w in ('DW', 'EW') for _k in range(20)}}      # these get the 6 x 6 um diode at the macro pin (v1w-7: min-size left 2 x ANT.16_ii_ANT.3)
ANT_DIODE_LEN = float(os.environ.get('ANT_DIODE_LEN', '600'))
# never by the length rule (coordinator 2026-11-27: a diode is a few fF and leaks at hot corners): RF / LO / baseband signal
# pairs, bias and reference nodes, ATB measurement nets, VCO / loop-filter nodes, CDR phases and forwarded clocks.
# The explicit ANT_DIODE list above still applies to them.
ANT_LEN_EXCLUDE = ('RF_*', 'BB_[IQ]_*', 'LNA_*', 'LO_*', 'LOI_*', 'TXLO_*', 'TXI_*', 'TXQ_*', 'TXS_*', 'BBI_*', 'BBQ_*', 'DACI_*', 'DACQ_*',
                   'ADCI_[NP]', 'ADCQ_[NP]', 'HSRX_*', 'WIRE_TX_*', 'WTX_EXT_*', 'REF_IN*', 'AUX_CLK_[NP]', 'WMON*', 'TX_CASCODE*', 'USB_*',
                   'BIAS_*', 'VCM*', 'VREF*', 'REF_VCM', '*IBIAS*', '*ibias*', 'ATB*', 'ATBN_*', 'ATBP_*', 'atb*_local*', 'ATB*_LOCAL*', 'CHAR_*',
                   '*VTUNE*', 'LO_CP', 'VREG_*', 'LO_VTDET', 'CDRPH[[]*', 'CKP[[]*', 'CKN[[]*', 'TXPH[[]*', 'PREF', 'WIRE_CK', 'WSMP_CK', '*FWD*', 'fwd_*', 'rf_tx_clk_out', 'rf_rx_clk', 'LNA_*')
# masters whose supply pins are labelled only on Metal1 inside the cell: pins also on their own Metal4/5 of that net (kl_abstract)
PIN_UP = {'por': ('vdd3v3', 'vss')}
# conn blocks placed by the second pass, where decap tiles give way (2026-11-24: with the taller RF / ATB cells the packer
# left lna_deg_p, isw_rf_tx_b and char_rffet unplaced)
PASS2 = {'rf': ['lna_deg_p', 'isw_rf_tx_b', 'char_rffet']}
# blocks the packer must not rotate (none at present; pt_wrx_cap fixed south of the macro blocked the west routing, 2026-11-24)
NOROT = {}
# conn blocks the second pass must put touching a named partner (hard: decap gives way, else reported)
HARD_NEXT_TO = {'rf': {'lna_deg_p': ('lna', 8.0), 'isw_rf_tx_b': ('isw_rf_tx', 5000.0), 'char_rffet': ('digital', 5000.0)}}     # coordinator ASM-15 ruling: lna_deg_p within 8 um of the LNA; isw_rf_tx_b touching the rf_tx bar (it reaches 465 um south of isw_rf_tx)
BOOK_NEAR = {}     # pt_lo_txbuf is published (LO-ASM-4) and placed as a conn block next to the TX mixers
TWIN = {'pt_adc_q': 'pt_adc_i', 'pt_dac_q': 'pt_dac_i'}
# provider-ring instances of the conn (not core blocks): their pins are on the template's IO cells
PROVIDER = PIO.PROVIDER

# no top-level routing over these masters on any layer (RF, LO, rings, spirals: fill keep-out set `rf`,
# integration/signoff/fill/keepouts.json); other blocks may be crossed on Metal4 / Metal5 where they draw no metal
NO_OVER = {'pt_lc_qvco5', 'pt_lna_ind', 'pt_lna_deg', 'pt_lna', 'pt_rxmix_i', 'pt_rxmix_q', 'pt_txmix_i', 'pt_txmix_q',
           'pt_txsum', 'pt_rfdriver', 'pt_lo_ext', 'pt_lo_mmd', 'pt_lo_mmd_qdum', 'pt_pll_ring', 'pt_pll_ring_core',
           'pt_ring_osc', 'pt_vco_replica', 'wtx_tcoil_rsv'}

# GF180 5LM: (name, drawing, label, via below)
METALS = [('Metal1', (34, 0), (34, 10), None), ('Metal2', (36, 0), (36, 10), (35, 0)), ('Metal3', (42, 0), (42, 10), (38, 0)),
          ('Metal4', (46, 0), (46, 10), (40, 0)), ('Metal5', (81, 0), (81, 10), (41, 0))]


def load(chip):
    inst, ports, _w, err = ct.parse(ct.read_conn(f'{INTEG}/chips/{chip}/chip.conn'))
    assert not err, err
    if KH_CONN: PIO.macro_ctl(inst)
    masters = ct.load_masters(open(INTEG+'/chips/masters.txt').read())
    for _m, _sp in CHIP_MASTER_SPICE.get(chip, {}).items():      # chip-specific block versions (pt_rf keeps pll_vreg2 r1)
        if _m in masters and masters[_m].get('kind') == 'file': masters[_m] = dict(masters[_m], path=_sp)
    return inst, ports, masters


def master_pins(masters, m):
    md = masters.get(m)
    if not md: return []
    return (md['pins'] if md['kind'] != 'file' else ct.subckt_pins(md['path'], md['sub'])) or []


def gds_candidates(masters, m, chip=None):
    staged = json.load(open(ROOT+'/scratch/reviews/die-fit/m45free_staged.json'))
    out = [dict(gds=g, cell=c, kind='published' if g.startswith(AN) else 'scratch') for g, c in CHIP_SPECIAL.get((chip, m), [])+SPECIAL.get(m, [])]
    md = masters.get(m)
    if md and md.get('path') and m not in SPECIAL:
        stem = re.sub(r'(\.ext|\.pex|\.lvs|_ext)?\.spice$', '', os.path.relpath(md['path'], ROOT))
        out.append(dict(gds=stem+'.gds', cell=md['sub'], kind='published' if md['kind'] == 'file' else 'staged'))
    if m in staged and 'file' in staged[m]:
        out.append(dict(gds=staged[m]['file'].lstrip('/'), cell=staged[m].get('top'), kind='staged'))
    t = TWIN.get(m)
    if t and t in staged and 'file' in staged[t]:
        out.append(dict(gds=staged[t]['file'].lstrip('/'), cell=staged[t].get('top'), kind='staged-twin'))
    out = [c for c in out if os.path.exists(ROOT+'/'+c['gds'])]
    for c in out:
        c['sha256'] = hashlib.sha256(open(ROOT+'/'+c['gds'], 'rb').read()).hexdigest()[:16]
    return out


def bond(chip):
    return [l.split()[:4] for l in open(f'{INTEG}/chips/{chip}/bond_map.txt') if l.strip() and not l.startswith('#')]


def sites():
    return json.load(open(P+'/analog/pads/generated/provider-sites.json'))['sites']


# provider-ring pins of the conn: (instance, conn pin) -> (bond net of the site, IO cell pin). Output enables, drive and
# slew of the D2H cells go to every D2H site (one net, many cells).
def provider_pins(inst, bondrows):
    site_of = {}
    for site, side, net, i in bondrows: site_of.setdefault(net, []).append(site)
    out = []
    def add(i, pin, net, iopin):
        if i in inst and pin in inst[i]['pins'] and inst[i]['pins'][pin][1] != '-':
            for s in site_of.get(net, []): out.append((i, pin, s, iopin))
    add('host', 'rst_n', 'RESET_N', 'Y'); add('host', 'sclk', 'SPI_SCLK', 'Y'); add('host', 'cs_n', 'SPI_CS_N', 'Y')
    add('host', 'mosi', 'SPI_MOSI', 'Y'); add('host', 'miso', 'SPI_MISO', 'A'); add('host', 'miso_oe', 'SPI_MISO', 'OE')
    add('host', 'h2d_clk', 'H2D_CLK', 'Y')
    for k in range(10):
        add('host', f'h2d_pin[{k}]', f'H2D[{k}]', 'Y'); add('host', f'd2h_pin[{k}]', f'D2H[{k}]', 'A')
    add('host', 'd2h_clk_pin', 'D2H_CLK', 'A')
    for net in [f'D2H[{k}]' for k in range(10)]+['D2H_CLK']:
        add('host', 'd2h_oe', net, 'OE'); add('host', 'd2h_sl', net, 'SL')
        add('host', 'd2h_pdrv[0]', net, 'PDRV0'); add('host', 'd2h_pdrv[1]', net, 'PDRV1')
    for p, n in (('clk_obs', 'CLK_OBS'), ('dbg_obs0', 'DBG_OBS0'), ('dbg_obs1', 'DBG_OBS1')):
        add('debug_pads', p, n, 'A'); add('debug_pads', p+'_oe', n, 'OE')
    add('pad_por_bypass', 'Y', 'POR_BYPASS', 'Y')
    for i, n in (('atb0_io', 'ATB0'), ('atb1_io', 'ATB1')):
        add(i, 'ASIG5V', n, 'ASIG5V')
    return out


# provider-ring cells (KH_CONN): one record per provider bond site, every core pin bound to a net or tied to VDD / VSS
# (chips/provider_io.sites, transcribed from integration/pt_provider_io.sv)
def provider_sites(inst, bondrows):
    return PIO.sites(inst, bondrows)
