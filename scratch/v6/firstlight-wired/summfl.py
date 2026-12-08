"""Collect prep_*.json, runs/FE_*/result.json, runs/FL_*|NEG_*/result.json into firstlight-wired-v6.json (no waveforms)."""
import json, glob
from pathlib import Path
H = Path(__file__).resolve().parent
out = dict(prep={}, fe={}, loop={})
for f in sorted(glob.glob(str(H / 'prep_*.json'))):
    out['prep'][Path(f).stem] = json.loads(Path(f).read_text())
for f in sorted(glob.glob(str(H / 'runs' / '*' / 'result.json'))):
    r = json.loads(Path(f).read_text()); c = r.get('case', Path(f).parent.name)
    if c.startswith('FE_'):
        out['fe'][c] = {k: v for k, v in r.items() if k != 'prep'}
    else:
        out['loop'][c] = {k: r.get(k) for k in ('case', 'pass', 'bit_errors', 'bits_checked', 'min_bits', 'f_prevote_err_ppm', 'f_end_err_ppm',
                                              'sample_phase_pkpk_ui', 'sample_phase_rms_ui', 'up_activity', 'dn_activity', 'vctrl_end',
                                              'holdp_min_after', 'vstart', 'samplers', 'fl', 'sha256', 'rail_v', 'vreg_v', 'corner',
                                              'line_rate_bps', 'runtime_s', 'error')}
        out['loop'][c]['fe_case'] = r.get('fe_result', {}).get('case')
(H / 'firstlight-wired-v6.json').write_text(json.dumps(out, indent=1, default=float))
for c, r in out['fe'].items():
    print(c, {k: r.get(k) for k in ('pad_diff_pp_mV', 'sl_diff_pp_mV', 'sl_cm_V', 'sl_eye_h_mVppd_best', 'sl_open_phases_ui', 'sl_ideal_errors_best', 'steady_maxdiff_mV')})
for c, r in out['loop'].items():
    print(c, {k: r.get(k) for k in ('pass', 'bit_errors', 'bits_checked', 'f_prevote_err_ppm', 'f_end_err_ppm', 'sample_phase_pkpk_ui', 'up_activity', 'dn_activity')})
