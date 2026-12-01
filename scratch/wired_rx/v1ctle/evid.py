"""collect pt_ctle r6 evidence -> analog/wired_rx/generated/ctle-evidence.json (run after publish)"""
import json, hashlib, sys
from pathlib import Path
H = Path(__file__).resolve().parent; W = Path('/home/ubuntu/svalbard/projects/programmable_transceiver_platform/analog/wired_rx')
sha = lambda p: 'sha256:' + hashlib.sha256(Path(p).read_bytes()).hexdigest()
j = lambda p: json.loads((H / p).read_text()) if (H / p).exists() else None
CK = 'tt@t tt@s tt@f ss315@t ss315@s ss315@f ss350@t ss350@s ss350@f ff@t ff@s ff@f sf@t sf@s sf@f fs@t fs@s fs@f ssp315@t ssp315@s ssp315@f'.split()
ac, pk = j('res/r6/ac.json'), j('res/r6/pick.json')
rows = {}
for ck in CK:
    a = ac[f'{ck}_c0']; p = pk[ck]
    rows[ck] = dict(g1g25_c0_dB=a['g1g25'], sl_cm_V=a['sl_cm'], sl_off_mV=a['sl_off_mV'], idd_mA=round(-a['idd_ctle_mA'], 2),
                    **{r: [p[r]['eye_mVppd'], p[r]['width_ui'], p[r]['code']] for r in ('2.5G_T3', '3.125G_T3', '3.24G_T3')})
g = [rows[c]['g1g25_c0_dB'] for c in CK]; cm = [rows[c]['sl_cm_V'] for c in CK]
def gate1(ck, r):
    e, w, _ = rows[ck][r]; return e >= 60 and w >= 0.25
ev = dict(block='ctle', subckt='pt_ctle', revision='r6 (r5 replica-bias loop + 10 uA start-up sink on the replica follower)',
  source_hashes={'ctle.spice': sha(W / 'ctle.spice'), 'netlists.py': sha(W / 'netlists.py'), 'generated/ctle.gds': sha(W / 'generated/ctle.gds'),
                 'generated/ctle.ext.spice': sha(W / 'generated/ctle.ext.spice'), 'generated/slicer.ext.spice': sha(W / 'generated/slicer.ext.spice'),
                 'generated/rxselect.ext.spice': sha(W / 'generated/rxselect.ext.spice')},
  images=dict(analog='sha256:bd7a702bef0b85f5ebf67efca449f270fbeb185380ead204559fcd2457959305 (Magic 8.3.678, host ngspice for benches)',
              lvs='svalbard/librelane-gf180-guarded:2026.11 (netgen)'),
  bias_scheme='F1 resolution: replica-bias loop. IBIAS (10 uA, trimmed) only biases the error amplifier; the loop sets the tail current so that a 1/6 replica half circuit '
              'holds its follower output at 0.15 VDD (poly-ratio divider). I_tail x R_load and the SL common mode therefore follow neither IBIAS nor the poly sheet; '
              'the per-die IBIAS trim (core_support) no longer moves the operating point.',
  layout=j('lay/stage/ctle/layout.json'), publish=j('pub/ctle/publish.json'),
  published_gds_note='publish_checked re-uniquified the staged GDS (715f7479 -> published); rcx.py on the published GDS gives the same 4108 R, 4944626.2 ohm total, 3.672 pF coupling',
  rc_extraction=dict(recipe='scratch/reviews/rc_audit/rcx.py (extresist threshold/mindelay/minresist 0, simplify off, supplies resisted, fixcap C repair)', record=j('rcx6/rcx.json'),
     nets_without_r_note='22 routed nets without R are poly-only links of the reference divider / Rs ladder (dv*, sp_rl*_r*) plus vref and vgr (poly + PMOS gate only: no DC current)',
          controls=dict(conly=j('res/r6c/ac.json'), r_x1e_3=j('res/r6k1e-3/ac.json'), r_x10=j('res/r6k10/ac.json'))),
  chain=dict(bench='r11/chain rc11 + r10ctle ch10 chain: TX 50 ohm/leg, COB, pad_hspad physical-r-typ, per-corner termination code, 20 fF route, pt_ctle R+C, SL: published pt_slicer (one bank), '
                   'pt_rxselect r2 (off), pt_wmon_sel (off), 30 fF route; ideal 10 uA IBIAS; KLU solver', rows=rows,
             sl_cm_range_V=[min(cm), max(cm)], gain_spread_dB=round(max(g) - min(g), 2), gain_spread_wo_ssp_dB=round(max(g[:18]) - min(g[:18]), 2),
             g1_fail_cells=[f'{c} {r}' for c in CK for r in ('2.5G_T3', '3.125G_T3', '3.24G_T3') if not gate1(c, r)]),
  loop=j('res/r6/loop.json'), enable_powerup=j('res/r6/pup.json'), r5_without_startup_sink=j('res/rcx/pup.json'),
  transient=j('res/r6/tran.json'), transient_note='ideal clocks; _noklu = KLU run failed (timestep too small), rerun once without KLU. 2.4 / 2.0 Gb/s attempts dropped: bench not qualified at those rings (eye metric invalid)', slicer_wrx02=j('sl/slicer.json'))
(W / 'generated/ctle-evidence.json').write_text(json.dumps(ev, indent=1, default=str) + '\n'); print('ok', ev['chain']['sl_cm_range_V'], ev['chain']['gain_spread_dB'], ev['chain']['g1_fail_cells'])
