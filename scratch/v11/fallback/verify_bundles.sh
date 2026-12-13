#!/usr/bin/env bash
# Read each signed v9 release with its own v8 baseline, without writing ledgers.
set -euo pipefail
root=$(realpath "${1:?provide scratch/release}")
out=$(realpath "${2:?provide a new log directory}")
mkdir -m700 "$out"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE KL_IMAGE
export TMPDIR="$out"
cd "$(dirname "$0")"/../../../projects/programmable_transceiver_platform
export V11_DOCKER=$(command -v docker)
test -x "$V11_DOCKER"
cat > "$out/docker" <<'WRAP'
#!/usr/bin/env bash
set -eu
if [[ "$1" == run ]]; then
    shift
    exec "$V11_DOCKER" run --memory=4g --memory-swap=4g "$@"
fi
exec "$V11_DOCKER" "$@"
WRAP
chmod 700 "$out/docker"
# TMPDIR can be mounted noexec, so keep only the small wrapper on an executable volume.
wrapper=$(mktemp -d /tmp/v11-check.XXXXXXXX)
trap 'rm -f "$wrapper/docker"; rmdir "$wrapper"' EXIT
cp "$out/docker" "$wrapper/docker"
export PATH="$wrapper:$PATH"
for chip in wired rf; do
    test "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" -gt 62914560
    test "$(df -B1 "$out" |awk 'NR==2 {print $4}')" -gt 32212254720
    base="$root/pt_$chip"
    python3 -B integration/release/verify_release.py "$base/v9" --baseline "$base/v8" >"$out/$chip.log" 2>&1
    digest=$(sha256sum "$base/v9/pt_chip_top.gds" | cut -d' ' -f1)
    grep -Fx "READY: pt_$chip v9 $base/v9 $digest" "$out/$chip.log"
done
