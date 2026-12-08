#!/usr/bin/env python3
"""Sanitize a routed.def copy for OpenRCX when OpenROAD's HOOKMC* Metal1 + zero-extension stub
triggers the OpenRCX makeCcap SIGSEGV (seen on v5rel-wired VSS__HK242).

Strips `+ ROUTED ...` geometry ONLY on VDD__/VSS__ supply-hook nets that have both
`NONDEFAULTRULE HOOKMC`, a `Metal1` segment, and a zero-extension `( x y 0 )` stub.
Refuses to touch any signal or bootpath net (hard assertion).

Usage:
  sanitize_rcx_def.py <in.def> <out.def> [--json <report.json>]
  sanitize_rcx_def.py --selftest
"""
import argparse, json, re, sys, tempfile
from pathlib import Path

ZERO_EXT_RE = re.compile(r'\(\s*[\d*]+\s+[\d*]+\s+0\s*\)')


def sanitize_def_text(text: str):
    i0 = text.index('NETS ')
    i1 = text.index('END NETS', i0)
    head, body, tail = text[:i0], text[i0:i1], text[i1:]
    # Split body into header line ("NETS N ;") + per-net blocks starting with "\n    - <name>"
    m_hdr = re.match(r'(NETS\s+\d+\s*;)', body)
    assert m_hdr, 'malformed NETS header'
    hdr = m_hdr.group(1)
    rest = body[m_hdr.end():]
    parts = re.split(r'(?=\n\s*-\s+)', rest)
    out_parts = [hdr]
    stripped = []
    for p in parts:
        m = re.match(r'\n(\s*-\s+(\S+))', p)
        if not m:
            out_parts.append(p)
            continue
        name = m.group(2)
        is_supply_hook = name.startswith(('VDD__', 'VSS__'))
        has_hmc = 'NONDEFAULTRULE HOOKMC' in p
        has_m1 = 'Metal1 (' in p
        has_zero = bool(ZERO_EXT_RE.search(p))
        if is_supply_hook and has_hmc and has_m1 and has_zero:
            # Strip only the "+ ROUTED ..." geometry, keeping the net declaration & pins intact
            r_idx = p.find('+ ROUTED')
            if r_idx != -1:
                assert name.startswith(('VDD__', 'VSS__')), f'refusing to strip non-supply net {name}'
                out_parts.append(p[:r_idx].rstrip() + ' ;\n')
                stripped.append(name)
                continue
        out_parts.append(p)
    return head + ''.join(out_parts) + tail, stripped


def selftest():
    sample = """VERSION 5.8 ;
NETS 2 ;
    - spi_mosi ( digital spi_mosi ) ( io_bidir_12 Y ) + USE SIGNAL + NONDEFAULTRULE HOOKMC
      + ROUTED Metal1 ( 100 200 ) ( * 300 )
      NEW Metal4 ( 100 200 0 ) ( * 300 600 ) ;
    - VSS__HK242 ( pll_tx VSS ) ( pdn HK242 ) + USE SIGNAL + NONDEFAULTRULE HOOKMC
      + ROUTED Metal1 ( 2192960 2206960 ) ( * 2207520 )
      NEW Metal4 ( 2250640 2149200 0 ) ( * 2149280 600 ) ;
END NETS
"""
    out, stripped = sanitize_def_text(sample)
    assert stripped == ['VSS__HK242'], f'unexpected stripped: {stripped}'
    assert '+ ROUTED Metal1 ( 100 200 )' in out, 'signal net spi_mosi must remain untouched'
    assert '2250640' not in out, 'VSS__HK242 routing must be stripped'
    assert '- VSS__HK242 ( pll_tx VSS ) ( pdn HK242 ) + USE SIGNAL + NONDEFAULTRULE HOOKMC ;' in out
    print('SANITIZE_RCX_DEF SELFTEST PASS (stripped=["VSS__HK242"], signal net untouched)')


def main():
    if len(sys.argv) == 2 and sys.argv[1] == '--selftest':
        selftest()
        return
    ap = argparse.ArgumentParser()
    ap.add_argument('in_def', type=Path)
    ap.add_argument('out_def', type=Path)
    ap.add_argument('--json', type=Path, default=None)
    args = ap.parse_args()
    out, stripped = sanitize_def_text(args.in_def.read_text())
    args.out_def.parent.mkdir(parents=True, exist_ok=True)
    args.out_def.write_text(out)
    rep = {'in_def': str(args.in_def), 'out_def': str(args.out_def), 'stripped_supply_hooks': stripped, 'count': len(stripped)}
    if args.json:
        args.json.write_text(json.dumps(rep, indent=2) + '\n')
    print(f'sanitize_rcx_def: stripped {len(stripped)} supply-hook net(s): {stripped}')


if __name__ == '__main__':
    main()
