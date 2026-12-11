set -euo pipefail
cd "$(dirname "$0")"
trap 'echo $? > rcx.exit' EXIT
d=/home/ubuntu/svalbard-coord
tool=$d/scratch/reviews/rc_audit/rcx.py
ref=$d/projects/programmable_transceiver_platform/analog/timing/generated/pll_ring.rc.spice
export SV_ANALOG_IMAGE=sha256:490e0fc74972de2e995f1fd70e4ae3ed7f4a7457e1d922a999e270d7ec0460d7 OPENBLAS_NUM_THREADS=1
sha256sum "$ref" "$tool" {old,new}/ring.gds > rcx-inputs.sha256
for v in old new;do
 test ! -e "$v/rcx"
 while (( $(awk '/MemAvailable/{print $2}' /proc/meminfo)<41943040 ));do sleep 30;done
 nice -n 15 python3 "$tool" "$v/ring.gds" pt_pll_ring "$v/rcx" --ref "$ref"
 sha256sum --quiet -c rcx-inputs.sha256
done
