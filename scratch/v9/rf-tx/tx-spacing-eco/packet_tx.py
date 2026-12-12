"""Render measured RFT-03 operating points for the reviewed RF spacing ECO."""
import hashlib
import json
import math
from pathlib import Path

DEF = '7de6a92082175b10971d2442a080213d111af5d4bc71cf50f646d97c8b9d77ec'
SPEF = 'c9e921eeef199e62dbabbb67bdfebff6826ab8423408e4fbc8a50c3f6b8ae206'
CODES = (0, 1, 2, 3, 7, 15)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lookup(manifest, name):
    value, = [line[:64] for line in manifest.read_text().splitlines()
              if Path(line[66:]).name == name]
    return value


def screen(case):
    keys = ('input_rms_V', 'pout_dBm', 'evm_dB', 'aclr_dB_lower', 'aclr_dB_upper',
            'mask_margin_dB', 'above_table_fraction', 'clipped_dac_fraction_i',
            'clipped_dac_fraction_q')
    values = [case[key] for key in keys]
    assert all(math.isfinite(x) for x in values)
    rms, power, evm, lower, upper, mask, outside, ci, cq = values
    assert all(0 <= x <= 1 for x in (ci, cq, outside))
    assert case['within_table'] is (outside == 0)
    passed = outside == 0 and power >= -10 and evm <= -27 and min(lower, upper) >= 28 and mask >= 0
    assert passed is case['meets_joint_MCS7_screen']
    return (f'{rms:.4f} | {power:.2f} | {evm:.2f} | {lower:.2f} / {upper:.2f} | '
            f'{mask:.2f} | {ci:.2%} / {cq:.2%} | {outside:.4%} | {"pass" if passed else "fail"} |')


def render(folder):
    if not __debug__:
        raise RuntimeError('Assertions required')
    cmd = folder/'routed-command'
    boundary = folder/'power-boundary.jsonl'
    results = cmd/'results.sha256'
    assert sha(cmd/'inputs.sha256') == lookup(results, 'inputs.sha256')
    assert lookup(cmd/'inputs.sha256', 'top_max.spef') == SPEF
    loads = folder/"tx-route-loads.json"
    assert sha(loads) == lookup(cmd/"inputs.sha256", loads.name)
    records = json.loads(loads.read_text())
    assert records["routed_def_sha256"] == DEF and records["spef_sha256"] == SPEF
    assert lookup(folder/'boundary-inputs.sha256', 'top_max.spef') == SPEF
    assert lookup(folder/'boundary-inputs.sha256', 'routed.def') == DEF
    rows = [json.loads(line) for line in boundary.read_text().splitlines()]
    assert tuple(row['code'] for row in rows) == CODES
    lines = ['**RFT-03 routed packet simulation at TT.** '
             f'The DAC and baseband loads use DEF `{DEF[:8]}` and maximum-corner SPEF `{SPEF[:8]}`. '
             'The HE20 MCS7 screen requires mean power ≥ −10 dBm, EVM ≤ −27 dB, both ACLRs ≥ 28 dB, '
             'mask margin ≥ 0 dB and full carrier table coverage at one operating point.',
             '', 'The first point for each filter code uses a 0.50 V RMS command. The second '
             'targets −10 dBm or reports the 1.10 V endpoint when power falls short. '
             'The screen uses unrounded measurements. DAC clipping is included.', '',
             '| Code | RMS (V) | Power (dBm) | EVM (dB) | Lower / upper ACLR (dB) | Mask margin (dB) | I / Q clipping | Outside table | Joint screen |',
             '|---|---:|---:|---:|---:|---:|---:|---:|---|']
    passes = 0
    for row in rows:
        code = row['code']
        src = cmd/f'code-{code}.json'
        assert sha(src) == lookup(results, src.name)
        fixed, = json.loads(src.read_text())['cases']
        assert fixed['input_rms_V'] == 0.5
        target = row['case']
        if target.get('unbracketed'):
            target = target['high']
            assert target['input_rms_V'] == 1.1 and target['pout_dBm'] < -10
        else:
            assert 0.5 <= target['input_rms_V'] <= 1.1 and abs(target['pout_dBm'] + 10) < 1e-5
        for case in (fixed, target):
            lines.append(f'| {code} | ' + screen(case))
            passes += case['meets_joint_MCS7_screen']
    lines.extend(['', f'{passes} of 12 simulated points passed the joint screen. '
                  f'Boundary data SHA-256 `{sha(boundary)}`.', ''])
    return '\n'.join(lines)


if __name__ == '__main__':
    import sys
    print(render(Path(sys.argv[1])))
