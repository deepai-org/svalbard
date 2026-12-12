"""Check candidate identities and selected RF measurements. Run under normal Python."""
from pathlib import Path
import hashlib
import gzip
import json

if not __debug__:
    raise RuntimeError("Assertions required")
here = Path(__file__).resolve().parent
repo = here.parents[4]

def read(name):
    return json.loads((here / name).read_text())

def manifest(path):
    return {name: digest for digest, name in
            (row.split("  ", 1) for row in path.read_text().splitlines())}

ref = manifest(repo / "projects/programmable_transceiver_platform/integration/signoff/eco/rf-ground-link.sha256")
raw = ref["chip/pt_chip_top.gds"]
filled = ref["fill/analog_filled.gds"]
assert raw.startswith("32951a5c") and filled.startswith("4e5d57b3")
assert hashlib.sha256((here / "../strict.json").read_bytes()).hexdigest() == ref["strict.json"]
strict = read("../strict.json")
assert strict["candidate_def_sha256"] == ref["route/routed.def"]
nets = strict["metrics_v8_candidate"]
assert len(nets) == 27 and strict["passed"] and not strict["failures"]
for name, row in nets.items():
    for key in ("r_ohm", "m1_um", "single_cut"):
        before, after = row[key]
        assert 0 <= after <= before, (name, key)

before = read("final-lo-extraction.json")
after = read("filled-lo-extraction.json")
assert before.pop("gds_sha256") == raw and after.pop("gds_sha256") == filled
assert before == after and set(before["grounded"]) == {
    f"{block}/VSS_{i}" for block in ("rx_pair", "lo_txbuf") for i in (1, 2, 3)}
assert set(before["signal_vertices"]) == {"LO_IP", "LO_IN", "LO_QP", "LO_QN"}

bb = read("signoff/lvs_bb/summary.json")
assert bb["pass"] and bb["lvs_pass"] and bb["gds_sha256"] == raw
assert (bb["pins_checked"], bb["instances_bound"]) == (9730, 210)
delta = read("lvs/v8-delta.json")
assert delta["gds"] == raw and delta["delta"] == {}
for path, digest in manifest(here / "lvs/ground-check.sha256").items():
    if path.startswith("lvs/") and not path.endswith(".spice"):
        assert hashlib.sha256((here/path).read_bytes()).hexdigest() == digest
assert delta["candidate_report"] == hashlib.sha256((here / "lvs/chip/lvs.json").read_bytes()).hexdigest()
assert (here / "lvs/independent-short-gate.log").read_text().strip() == "LVS GATE PASS: 0 finding(s)"

assert delta["baseline_report"] == hashlib.sha256((here / "lvs/v8.json").read_bytes()).hexdigest()
old, new = read("lvs/v8.json"), read("lvs/chip/lvs.json")
assert new["pass"] is False and not new["instances_in_ref_not_bound"]
assert len(new["findings"]) == 11 and old["findings"] == new["findings"]
assert read("drc/chip_density/counts.json")["total"] == 1270
assert f"sha256={raw} decks=density deck=live workers=1 exit=0" in (here/"drc/chip_density/meta.txt").read_text()

k = read("killers/k11-preview/k11_backpower.json")
assert manifest(here / "killers/k11-preview/inputs.sha256")["fill/analog_filled.gds"] == filled
assert k["verdict"] == "PASS" and not k["findings"]
assert len(k["neg"]) == 3 and all(row["detected"] for row in k["neg"].values())
assert read("drc/final_filled_density/counts.json")["total"] == 0
assert f"sha256={filled} decks=density deck=live workers=1 exit=0" in (here/"drc/final_filled_density/meta.txt").read_text()
assert read("drc/chip_filled_density_negctl/counts.json")["total"] > 0
assert (here/"drc/chip_filled_density_negctl/src_sha256").read_text().strip() == filled

def check_boot(report, corners):
    assert report["corners"] == corners and report["chip"] == "rf"
    for key in ("chip/pt_chip_top.gds", "route/routed.def"):
        value, = [v for p,v in report["inputs"].items() if p.endswith("/" + key)]
        assert value == ref[key]
    rows = report["analysis"]
    assert len(rows) == 3 * len(corners) and set(rows) == set(report["waveforms"])
    for corner in corners:
        por = rows["powerup_"+corner]["digital_por_n"]
        assert por["asserted_at_1v"] and len(por["releases"]) == 1 and not por["reasserts"]
        assert 5 <= por["release_after_vdd90_ms"] <= 60
        for suffix in ("", "_aggr"):
            spi = rows["spi_"+corner+suffix]
            clk = spi["spi_sclk"]
            assert clk["board_edges"] == clk["macro_pin_edges"] == clk["receiver_edges"] == 32
            assert max(clk["delay_receiver_ns"]) < 20 and clk["slew_pin_ns"] < 10
            miso = spi["spi_miso"]
            assert miso["driver_edges"] == miso["pad_edges"] == miso["board_edges"] == 16
        print(corner, "POR delay (ms)", por["release_after_vdd90_ms"])

check_boot(read("boot-tt.json"), ["tt"])

def via(stage):
    return json.loads(gzip.decompress((here / f"via-audit/{stage}.json.gz").read_bytes()))

rejected = via("rejected")
assert rejected["gds_sha256"].startswith("d1209c1b")
assert rejected["distinct_cuts"] == 20872
unfilled = via("unfilled")
for stage, gds in (("unfilled", raw), ("filled", filled), ("control", filled)):
    row = via(stage)
    assert row["gds_sha256"] == gds and row["def_sha256"] == ref["route/routed.def"]
    assert row["distinct_cuts"] == 20756 and not row["shared"]
    assert row["nets"] == unfilled["nets"] and len(row["nets"]) == 813
    if stage == "control":
        assert row["dropped"] and row["missing"] == [["HOST_CLK", "HMC_Via4_2X2", *row["dropped"]]]
    else:
        assert not row["missing"] and row["dropped"] is None
assert rejected["nets"].keys() == unfilled["nets"].keys()
assert {n for n,v in rejected["nets"].items()
        if v["via_counts"] != unfilled["nets"][n]["via_counts"]} == {"HOST_CLK", "VREF_CONV", "WIRE_CK"}
full = read("boot-full.json")
early = read("boot-tt.json")
check_boot(full, ["tt", "ss", "ff"])
assert full["inputs"] == early["inputs"]
for key in ("analysis", "waveforms"):
    assert all(full[key][case] == data for case, data in early[key].items())

for seed, expected in [('none', None), ('disconnect_c_pin', 'open_missing_pin'),
                       ('unbind_provider_pad', 'unbound_ref_instances'),
                       ('non_bond_single_pin', 'non_bond_single_pin_net')]:
    row = read(f'killers/binding/k1-{seed}.json')
    assert row['chip'] == 'rf' and row['gds_sha256'] == raw
    assert row['seed_defect']['mode'] == seed and row['seed_defect']['applied'] is bool(expected)
    assert row['pass_'] is (expected is None)
    if expected:
        assert any(x['kind'] == expected for x in row['p0_findings'])
    else:
        assert row['p0_findings'] == []
        counts = row['counts']
        assert counts['ref_instances'] == counts['phys_bound_instances'] == 263
        assert counts['provider_pad_pins_verified'] == counts['provider_pad_pins_expected'] == 468
        assert counts['provider_pad_instances'] == 62
        assert set(counts['phys_zero_pin_l2n_instances']) == {'char_rffet', 'char_rffet_open', 'char_rffet_short'}
devices = read('device_check.json')
assert devices['checked'] == 195 and devices['fail'] == []
assert read('wellmerge.json') == {'chip':'rf', 'findings':[], 'wells':{'NWELL':5540, 'DNWELL':2}}
assert (here/'lvs/padsup.log').read_text().endswith('PAD SUPPLY OK\n')
for name, stream in [('chip_pt_chip_top', raw), ('fill_analog_filled', filled)]:
    diode = read(name + '-diodes.json')
    assert diode['sha256'] == stream and diode['diodes'] == 1656
    assert diode['uncovered'] == 0 and diode['control_uncovered'] == 1 and diode['control_exact']
assert read('final-pins-audit.json') == dict(nets=813, ports=2266, disconnected=[],
                                             missing_groups=[], extra_groups=[], split_ports={})
lo = read('early-filled-check/lo01.json')
gap = read('early-filled-check/lo-clearance.json')
assert lo['gds_sha256'] == gap['gds_sha256'] == filled and lo['lo01_geometry_pass']
assert len(lo['spirals']) == 2 and all(s['nearest_opening_dy_um'] == 1200.5 for s in lo['spirals'])
assert gap['minimum_um'] == 229.645 and gap['meets_200um']
paths = read('early-filled-check/lengths.json')
assert sorted(r['length_um'] for b in paths.values() for r in b['routes'].values()) == [1895.99]*4 + [5123.95]*4
assert unfilled['nets']['RAIL_rf_tx']['wire_nm']['Metal2'] == 64840
ribbon = read('ribbon-check.json')
assert ribbon['gds_sha256'] == filled and ribbon['missing_um2'] == 0
assert len(ribbon['dummy']) == 5 and all(d['overlap_um2'] == 0 for d in ribbon['dummy'].values())
for s in lo['spirals']:
    assert s['x_um'] in (2560, 3100.4)
    for pad, gap in [('pad_rf_rx', 1200.5), ('pad_rf_tx', 3732.5)]:
        assert min(abs(s['y_um']-y) for y in lo['pad_opening_y_um'][pad]) == gap
wells = here/'killers/k8-full'
assert manifest(wells/'rf.sha256')['/tmp/v9b-route-staging/rf813-clean-v2/chip/pt_chip_top.gds'] == raw
for path, digest in manifest(wells/'rf-results.sha256').items():
    assert hashlib.sha256((wells/path).read_bytes()).hexdigest() == digest
for seed, finding in [('none', None), ('spice_wrong_bulk', 'wrong_domain_5v_pmos_bulk'),
                      ('gds_drop_ntap', 'untapped_active_nwell')]:
    w = read(f'killers/k8-full/rf-{seed}.json')
    assert w['counts']['spice_blocks_scanned'] == 53
    assert w['counts']['spice_mos_scanned'] == 43836 + (seed == 'spice_wrong_bulk')
    assert w['pass_'] is (finding is None)
    assert {f['kind'] for f in w['p0_findings']} == ({finding} if finding else set())
smoke = read('layout-smoke/summary.json')
assert smoke['gds_sha256'] == raw and smoke['pass'] and smoke['selftest']
assert smoke['mode'] == 'layout' and not smoke['faults_by_check']
assert smoke['test']['result'] == 'PASS' and not smoke['test']['warnings']
coverage = smoke['test']['coverage']
assert coverage == read('layout-smoke/v8.json')['test']['coverage']
assert coverage['ports_toggled_0_1'] == coverage['ctl_ports_on_chip'] == 127
assert not coverage['untoggled'] and coverage['consumer_pins'] == 314
assert coverage['rejected'] == ['rfpll.config.band_min=15: ERROR_INFO=0x31 CONFIG_ERROR=0x08']
for mode in ['extract','extract-cut']:
    netlist = here/'layout-smoke'/mode/'layout.spice'
    if mode == 'extract':
        expected = smoke['netlist_sha256']
    else:
        expected = '0cc39583da9295891dc0c4d35494815b8405804e0eacb77d5cee28198ba627d1'
        assert read('layout-smoke/test-cut/summary.json')['netlist_sha'] == expected[:16]
    assert hashlib.sha256(netlist.read_bytes()).hexdigest() == expected
    for suffix in ('04','05'):
        line, = [r for r in netlist.read_text().splitlines() if r.startswith('Xdecap_bank_'+suffix+' ')]
        assert line.split()[1:3] == ['VDD','VSS']
faults = read('layout-smoke/test-cut/summary.json')['faults']
assert {row['check'] for row in faults} == {'pad_tie','ctl_wire','pad_wire','rail','por_bypass',
                                             'pad_pull','spi_miso','reset_value'}
for seed, expected in [('none',None), ('flip_output_oe','pad_ctl_mismatch'),
                       ('swap_diff_pn','diff_pn_mismatch'), ('bad_por_bypass_pull','pad_ctl_mismatch'),
                       ('island_en_tied_vdd','isw_tied_on')]:
    row = read(f'killers/binding/k9-{seed}.json')
    assert row['chip'] == 'rf' and row['counts']['chip_smoke_reset_ok']
    assert row['seed_defect']['mode'] == seed and row['seed_defect']['applied'] is bool(expected)
    assert row['pass_'] is (expected is None)
    assert {fault['kind'] for fault in row['p0_findings']} == ({expected} if expected else set())

width_data = gzip.decompress((here/'routes/widths.json.gz').read_bytes())
assert hashlib.sha256(width_data).hexdigest() == ref['final-stream-check/widths.json']
widths = json.loads(width_data)
fixed = unfilled['nets']
assert set(fixed) == set(widths)
assert sum(r['segment_count'] for r in widths.values()) == 26679
for name, width in widths.items():
    assert width['segment_count'] > 0 and width['layers']
    assert all(w['missing_um2'] == w['missing_regions'] == 0 for w in width['layers'].values())
protected = {n for n in fixed if fixed[n]['protected']}
assert len(protected) == 23 and protected == set(nets).intersection(fixed)
assert sum('Metal1' in row['layers'] for row in widths.values()) == 331
assert {n for n in protected if 'Metal2' in widths[n]['layers']} == {'RAIL_rf_tx'}
for name in protected:
    assert 'Metal1' not in widths[name]['layers']
    assert nets[name]['m1_um'][1] == nets[name]['single_cut'][1] == 0
    arrays = fixed[name]['via_counts']
    assert arrays and all(v.endswith(('_2X2', '_1X2')) for v in arrays)
straps = read('routes/strap-comparison.json')
paths = read('routes/paths.json')
assert set(straps) == set(paths) == set(nets)-protected == {'RF_TX_N','RF_TX_P','VREG_CDR','VREG_TX'}
for name, values in straps.items():
    mesh = read('routes/'+name+'-resistance.json')
    path = paths[name]
    assert path['reached'] and path['via4_in_component'] == path['placement_via4'] == mesh['via4_count']
    assert mesh['max_pitch_um'] == 0.5 and abs(mesh['residual_A']) < 1e-10
    assert values['passed'] and 0 < mesh['resistance_ohm'] == values['candidate_ohm'] <= values['v8_ohm']

from read_drc import check as recount
for tag, stream, deck, count in (
        ('chip_main',raw,'main',0),
        ('final_filled_main',filled,'main',0),
        ('chip_density',raw,'density',1270),
        ('chip_antenna',raw,'antenna',0),
        ('final_filled_antenna',filled,'antenna',0),
        ('final_filled_density',filled,'density',0),
        ('chip_filled_density_negctl','2aa83d59ed4c2caa839d7939ed41d3723066dc3493e3e9141d63dd2e8e78eab1','density',3)):
    assert recount(here/'drc'/tag,stream,deck,count) == read(f'drc/{tag}/recount.json')
runner = read('layout-smoke/release-runner.json')
assert runner['gds_sha256'] == raw and runner['pass'] and runner['selftest']
assert runner['test']['coverage'] == coverage and runner['netlist_sha256'] == smoke['netlist_sha256']
for name, digest in manifest(here/'killers/k9-release/results.sha256').items():
    assert hashlib.sha256((here/name).read_bytes()).hexdigest() == digest
for seed in ('none','flip_output_oe','swap_diff_pn','bad_por_bypass_pull','island_en_tied_vdd'):
    assert read('killers/k9-release/'+seed+'.json') == read('killers/binding/k9-'+seed+'.json')
# Prove that the release checks used the stream compared with this ECO.
release_dir = here / 'release'
comparison = read('release/rf-fill-compare.json')
preview = comparison['preview']
stream = comparison['release']
assert comparison['equivalent'] and preview['sha256'] == filled
assert stream['sha256'] == '93f0647b83e34f9ae1780d938258c97acc54cbb17207694a9805a412ab5be673'
assert stream['cells'] == 2506 and len(stream['fill_elements']) == 7
for key in ('cells', 'canonical_sha256', 'fill_elements'):
    assert preview[key] == stream[key]
inputs = manifest(release_dir/'inputs.sha256')
assert inputs['rf/analog_filled.gds'] == stream['sha256']
assert hashlib.sha256((release_dir/'rf-fill-compare.json').read_bytes()).hexdigest() == inputs['../../rf-fill-compare.json']
for name in ('analog_ko.json','analog_stripped.assert.json'):
    assert hashlib.sha256((release_dir/name).read_bytes()).hexdigest() == inputs['rf/'+name]
tool = 'projects/programmable_transceiver_platform/integration/signoff/fill/fill_short_check.py'
assert hashlib.sha256((repo/tool).read_bytes()).hexdigest() == inputs['/tmp/v9b-clean-release/'+tool]
stripped = read('release/analog_stripped.assert.json')
assert stripped['stripped'] and stripped['total'] == 0 and not stripped['per_box']
assert stripped['boxes'] == len(set(read('release/analog_ko.json')['instances'])) == 64
route_inputs = manifest(release_dir/'route-inputs.sha256')
assert route_inputs['fill/analog_filled.gds'] == stream['sha256']
for name in ('route/routed.def','fixed_names.json'):
    assert route_inputs[name] == ref[name]
for stage in ('filled','control'):
    check = json.loads(gzip.decompress((release_dir/(stage+'.json.gz')).read_bytes()))
    prior = via(stage)
    assert check.pop('gds_sha256') == stream['sha256']
    assert prior.pop('gds_sha256') == filled and check == prior
for name, digest in manifest(release_dir/'results.sha256').items():
    if name.startswith('via-audit/'):
        data = gzip.decompress((release_dir/(Path(name).name+'.gz')).read_bytes())
    elif name.endswith('widths.json'):
        data = width_data
    elif name.endswith('strap-comparison.json'):
        data = (here/'routes/strap-comparison.json').read_bytes()
    else:
        data = (release_dir/name).read_bytes()
    assert hashlib.sha256(data).hexdigest() == digest, name
for name, digest in manifest(release_dir/'release-input.sha256').items():
    if name == '../rf-fill-compare.json':
        assert digest == inputs['../../rf-fill-compare.json']
    elif name != 'chip/manifest.json':
        assert digest == ref[name]
assert manifest(release_dir/'filled-lo-input.sha256')['fill/analog_filled.gds'] == stream['sha256']
lo = read('release/filled-lo-extraction.json')
assert lo.pop('gds_sha256') == stream['sha256'] and lo == before
spacing = read('release/early-filled-check/lo01.json')
clear = read('release/early-filled-check/lo-clearance.json')
ribbon = read('release/fill/ribbon-check.json')
assert all(r['gds_sha256'] == stream['sha256'] for r in (spacing, clear, ribbon))
assert spacing['lo01_geometry_pass'] and len(spacing['spirals']) == 2
assert all(s['x_um'] >= 1700 and s['nearest_opening_dy_um'] >= 1000 for s in spacing['spirals'])
assert clear['meets_200um'] and clear['minimum_um'] >= 200
assert clear['keepout_area_um2'] == ribbon['area_um2'] > 0 and ribbon['missing_um2'] == 0
assert len(ribbon['dummy']) == 5 and all(x['overlap_um2'] == 0 for x in ribbon['dummy'].values())
tx = read('release/fill/tx-model-provenance.json')
assert tx['stream_sha256'] == stream['sha256']
assert set(tx['blocks']) == {'pt_txmix_i','pt_txmix_q','pt_txsum'}
assert all(not block['xor_area_dbu2'] for block in tx['blocks'].values())
lengths = read('release/early-filled-check/lengths.json')
assert set(lengths) == {'rx_pair','lo_txbuf'}
for bundle in lengths.values():
    assert len(bundle['mismatch_um']) == 4 and not any(bundle['mismatch_um'].values())
for name, sha in [('chip_pt_chip_top',raw), ('fill_analog_filled',filled),
                  ('release-stream_fill_analog_filled',stream['sha256'])]:
    report = read('release/'+name+'-diodes.json')
    assert report['sha256'] == sha and report['diodes'] == 1656
    assert report['uncovered'] == report['uncovered_area_dbu2'] == 0
    assert report['control_exact'] and report['control_uncovered'] == 1
for path,digest in manifest(release_dir/'k10.sha256').items():
    assert hashlib.sha256((release_dir/Path(path).name).read_bytes()).hexdigest()==digest
real = read('release/real.json')
seed = read('release/seeded.json')
assert real['gds']==seed['gds'] and not real['seeded']
assert real['fail']==real['in_pad']==real['in_boxes']==real['in_boxes_block']==0
assert len(real['touch'])==7 and not any(real['touch'].values())
assert sum(real['dummies'].values())==738220
assert all(real['dummies'][layer]==v['total'] for layer,v in ribbon['dummy'].items())
assert seed['seeded']=={'Metal1':1,'pad':1,'boxes':1}
assert seed['fail']==3 and seed['in_pad']==seed['in_boxes']==1
assert seed['touch']['Metal1']==sum(seed['touch'].values())==1
assert seed['in_pad_per_layer']['Metal3']==sum(seed['in_pad_per_layer'].values())==1
assert all(seed['dummies'][k]-v==int(k in ('Metal1','Metal2','Metal3')) for k,v in real['dummies'].items())
summary = read('release/lo-summary.json')
assert summary['inputs']['analog_filled.gds'] == stream['sha256']
assert summary['inputs']['routed.def'] == ref['route/routed.def']
assert summary['inputs']['strict.json'] == ref['strict.json']
for key,path in [('spiral_geometry','early-filled-check/lo01.json'),
                 ('keepout','early-filled-check/lo-clearance.json'),
                 ('extracted','filled-lo-extraction.json'),
                 ('paths','early-filled-check/lengths.json')]:
    assert summary[key] == read('release/'+path)
    assert summary['inputs'][Path(path).name] == hashlib.sha256((release_dir/path).read_bytes()).hexdigest()
caps = summary['unfilled_openrcx_total_pF']
assert set(caps['min']) == set(caps['max']) == set(lo['signal_vertices'])
assert all(0 < caps['min'][n] < caps['max'][n] for n in caps['min'])
assert (min(caps['max'].values()),max(caps['max'].values())) == (0.802528,0.930987)
print("Selected RF checks passed", raw, stream['sha256'])
