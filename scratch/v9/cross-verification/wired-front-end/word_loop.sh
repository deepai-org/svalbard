set -euo pipefail
cd "$(dirname "$0")"
name=$1
trap 'echo $? > "word-loop-$name.exit"' EXIT
until [[ -s ../cdr/flat/calibration.exit ]]; do sleep 45; done
test "$(cat ../cdr/flat/calibration.exit)" = 0
for gate in ../cdr/flat/settled.exit word-source.exit;do
 until test -s "$gate";do sleep 45;done
 test "$(cat "$gate")" = 0
done
while (( $(awk '/MemAvailable/{print $2}' /proc/meminfo)<46137344 ));do sleep 30;done
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
nice -n 15 python3 word_loop.py "$name"
