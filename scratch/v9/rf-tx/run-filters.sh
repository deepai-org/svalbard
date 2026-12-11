set -euo pipefail
cd "${1:-$(dirname "$0")}"
trap 'echo $? >run-filters.exit' EXIT
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
ulimit -v 4194304
d=/tmp/v9b-release-integration/scratch/v9/rf-tx
mkdir candidate-filters
python3 "$d/tx_route_loads.py" ../rf813-ground-link top_max.spef candidate-filters/recomputed.json
python3 - <<'CHECK'
import json,math
x,y=[json.load(open(f)) for f in ('candidate-filters/recomputed.json','tx-route-loads.json')]
for k,row in x['loads'].items():
 a=row.pop('series_ohm')
 b=y['loads'][k].pop('series_ohm')
 assert math.isclose(a,b,rel_tol=1e-14,abs_tol=0),k
assert x==y
CHECK
sha256sum "$d"/{filter_codes,tx_route_loads}.py "$d"/../../v8/rf-chain/decks/filter_{i,q}_ac.sp /tmp/v7b-lna-screen/mod21-bbfilter_*/pt_bbfilter*.rc.spice tx-route-loads.json top_max.spef >candidate-filters/inputs.sha256
nice -n 15 python3 "$d/filter_codes.py" candidate-filters/v9b-filter-codes --loads tx-route-loads.json
nice -n 15 python3 "$d/filter_codes.py" candidate-filters/v9b-filter-code2 --codes 2 --loads tx-route-loads.json
sha256sum --quiet -c candidate-filters/inputs.sha256
sha256sum candidate-filters/{inputs.sha256,v9b-filter-*/summary.json,v9b-filter-*/*/{*.sp,*.dat}} >candidate-filters/results.sha256
