set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for src in contact-startup ground-contact-run;do
 mkdir "$work/$src"
 cp "$src"/* "$work/$src/"
 for file in "$src"/*.dat.zst;do zstd -qd "$file" -o "$work/${file%.zst}";done
done
(cd "$work/ground-contact-run"; sha256sum -c results.sha256; python3 ../contact-startup/measure.py 180 | cmp - "$OLDPWD/drive-metrics.json")
python3 verify_drive.py "$work/contact-startup" contact-startup/metrics.json | cmp - drive-startup.json
python3 verify_drive.py "$work/ground-contact-run" drive-metrics.json | cmp - drive-ground.json
python3 ../check_rx_frames.py "$work/ground-contact-run" | cmp - adc.json
