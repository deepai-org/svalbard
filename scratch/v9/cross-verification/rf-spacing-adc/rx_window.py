"""Report the extended mixer and converter diagnostic from independently checked traces."""
import hashlib
import json


def render(folder, capture, checked, channels):
    report = json.loads((folder/'drive-replay.json').read_text())
    for name in ('switch-metrics.json', 'mixer-switches.dat', 'contact.spice'):
        assert hashlib.sha256((folder/name).read_bytes()).hexdigest() == report['inputs'][name]
    assert checked == json.loads((folder/'capture-replay.json').read_text())
    assert set(report['switches']) == set(capture['switches']) and len(capture['switches']) == 8
    counts = []
    minima = []
    for name, obs in report['switches'].items():
        assert obs['last_four'] == capture['switches'][name] and obs['devices'] == 6
        long = obs['last_240']
        counts.append(long['off_limit_missed_cycles'])
        minima.append(long['highest_cycle_minimum_V'])
    limits = str(min(counts)) if min(counts) == max(counts) else f'{min(counts)}–{max(counts)}'
    lines = [f'**RX mixer turn-off.** Across eight switch paths, each missed the 0.50 V off limit '
             f'in {limits} of 240 periods from 80 to 180 ns. The highest cycle minimum was '
             f'{max(minima):.3f} V.']
    for name, frames in sorted(channels.items()):
        codes = [f["code"] for f in frames if f["completion_observed"]]
        assert len(codes) == checked['completed'][name]
        lines.append(f'Channel {name} completed {len(codes)} of four conversions with signed codes {codes}.')
    lines.append('Completion does not establish signal fidelity.')
    return ' '.join(lines)
