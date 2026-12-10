"""Measure 6 MHz wanted response with and without a 36 MHz blocker."""
import argparse
import json

import numpy as np
from pathlib import Path
from rx_metrics import measure


def amplitude(directory, name):
    return measure(directory / (name + '.dat'))['tone_Vpk_IQ_norm'][6]


def evaluate(directory, levels):
    reference = amplitude(directory, 'wanted-42')
    blocked = amplitude(directory, 'wanted-42_block-15')
    if sorted(set(levels)) != levels or levels[0] != -42:
        raise ValueError('supply unique increasing input levels starting at the -42 dBm reference')
    result = []
    for level in levels:
        value = amplitude(directory, f'wanted{level}')
        result.append(dict(input_dBm=level, output_Vpk_IQ_norm=value,
                           gain_change_dB=20*np.log10(value/reference)-(level+42)))
    bracket = next(([low['input_dBm'],high['input_dBm']]
                    for low,high in zip(result,result[1:])
                    if low['gain_change_dB'] > -1 >= high['gain_change_dB']), None)
    return dict(p1dB_bracket_dBm=bracket, strongest_tested_dBm=levels[-1], wanted_MHz=6, blocker_MHz=36, wanted_dBm=-42, blocker_dBm=-15,
                unblocked_Vpk_IQ_norm=reference, blocked_Vpk_IQ_norm=blocked,
                blocked_gain_change_dB=20*np.log10(blocked/reference), single_tone=result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--levels', nargs='+', type=int, default=[-42, -24, -18, -12])
    args = parser.parse_args()
    print(json.dumps(evaluate(args.directory, args.levels), indent=2))
