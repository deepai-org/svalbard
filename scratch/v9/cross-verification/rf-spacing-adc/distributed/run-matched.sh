set -euo pipefail
cd "matched-$1"
trap 'echo $? > done.exit' EXIT
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
cp ../clean-contact-run/{adc-capture-vectors.txt,.spiceinit} .
spef="../../../rf813-clean-v2-rcx-preview/top_$1.spef"
test "$(sha256sum "$spef"|cut -d' ' -f1)" = "$(jq -r .spef network.json)"
test "$(sha256sum ../clean-contact-run/contact.spice|cut -d' ' -f1)" = "$(jq -r .source network.json)"
sha256sum ../routed-$1/contact.spice /home/ubuntu/svalbard/scratch/pad-ngspice47/ngspice-47/src/ngspice contact.spice network.json .spiceinit adc-capture-vectors.txt "$spef" ../{verify_drive.py,routed_lo.py,run-matched.sh,match_paths.py,width-targets.json,width_targets.py,quoted/decode-frames.py,quoted/verify-capture.py,contact-startup/measure.py} $(awk '/^\.(include|lib) /{print $2}' contact.spice|sort -u) > inputs.sha256
while [ "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" -lt 50331648 ];do sleep 30;done
ulimit -v 2097152
nice -n 19 timeout 21600 /home/ubuntu/svalbard/scratch/pad-ngspice47/ngspice-47/src/ngspice -b contact.spice > contact.log 2>&1
python3 ../quoted/verify-capture.py diagnostic.dat > capture-verify.log
python3 ../quoted/decode-frames.py > frames.json
python3 ../contact-startup/measure.py 180 > switch-metrics.json
python3 ../verify_drive.py . switch-metrics.json > drive-replay.json
python3 /tmp/v9b-publish-main/scratch/v9/cross-verification/check_rx_frames.py . >capture-replay.json
sha256sum --quiet -c inputs.sha256
sha256sum frames.json diagnostic.dat mixer-switches.dat capture-verify.log switch-metrics.json drive-replay.json capture-replay.json > results.sha256
