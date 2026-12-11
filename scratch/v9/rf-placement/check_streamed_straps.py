"""Compare RF placement straps at the same mesh pitch as the signed v8 stream."""
import argparse
import json
import math
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("stream_check", type=Path)
args = parser.parse_args()
reference = json.loads(Path(__file__).with_name("v8-strap-resistance.json").read_text())["rf"]
paths = json.loads((args.stream_check / "paths.json").read_text())
if paths.keys() != reference["paths"].keys():
    raise ValueError("RF strap set differs from signed v8")
rows = {}
for net, path in paths.items():
    ref_path = reference["paths"][net]
    candidate = json.loads((args.stream_check / f"{net}-resistance.json").read_text())
    [baseline] = [row for row in reference["meshes"]
                  if row["net"] == net and row["max_pitch_um"] == candidate["max_pitch_um"]]
    measured = candidate["resistance_ohm"]
    reached = path["reached"] and all(path[k] == ref_path[k] for k in ("source", "sink"))
    rows[net] = {"v8_ohm": baseline["resistance_ohm"], "candidate_ohm": measured,
                 "passed": candidate["net"] == net and reached and math.isfinite(measured)
                 and 0 < measured <= baseline["resistance_ohm"]}
print(json.dumps(rows, indent=2))
raise SystemExit(any(not row["passed"] for row in rows.values()))
