#!/bin/bash
# Release one chip for the wafer.space GF180 shuttle:   release.sh <rf|wired> <routed assembly run dir>
#
# The run dir must hold the streamed chip (chip/pt_chip_top.gds from the assembly "stream" stage, which merges the macro
# GDS and already carries the template's seal ring and the four gf180mcu_ws_ip__* ID cells). This script does not
# write into the run dir. Steps:
#   1. copy chip/pt_chip_top.gds (+ manifest.json) into the release work dir
#   1b. chip power-up smoke test in layout mode (verification/chip_smoke/signoff_hook.sh <chip> <run> <wd>/chip_smoke --layout:
#      bench wired from the netlist extracted from the run's chip GDS, with its negative control). Every candidate; a FAIL
#      fails the candidate before fill (failed-<date>/ keeps the chip_smoke results). The bundle always carries
#      chip_smoke-summary.json (pass, selftest, faults_by_check, gds_sha256 = sha256 of the run's chip/pt_chip_top.gds) and
#      chip_smoke-{test,selftest}.log for verify_release.
#   2. fill (signoff/fill/run_fill.sh, keep-out set KSET: analog = every keepouts.json row, PMNDMY + DE-legal NDMY
#      tiles, dummies stripped from the protected boxes, INT-40 assertion of 0 dummy polygons there; rf also M1/M2 dense refill) with the fill scripts of PDK 2fdf40d (byte-identical in 90e033ba: fd_pr ad8d90a both), the PDK precheck 1.8.1
#      pins (its Poly2 fill avoids block-prefilled COMP dummy; the 792ef67 scripts gave 309 DCF.5 on fpw-29)
#   3. official wafer.space precheck (signoff/precheck/run_precheck.sh) on the filled GDS, environment PC_ENV
#      by PC_VER (default 183 = precheck 1.8.3 / PDK 18519922 for v9). For historical replay,
#      182 selects the v3–v8 environment and 181 selects the v2 environment. PC_ENV and PC_SHELL can override their paths.
#   4. on pass: release/<chip>/v<N>/ (N = next free or RELEASE_VERSION=vN) with pt_chip_top.gds (the filled layout = the submission), its
#      sha256, precheck.log + summary.json + exit_code, source.txt (git commit of this tree and of SRC_TREE = the tree the
#      run was assembled from, if given), uncommitted-<tree>.patch (git diff HEAD of each, if any), run dir,
#      sha256 of the run's chip GDS, routed.def and manifest), command.txt. The precheck's own output (ID filled in,
#      .oas) is kept as precheck_out.oas for reference.
#      ERRATA.md from the main checkout's errata.py, notes-<chip>.md and spec/risk-register.md (always current).
# Exit 0 only if chip_smoke and the precheck pass; a failing candidate goes to release/<chip>/failed-<date>/ (no GDS kept).
# Heavy jobs: fill (2 threads) then precheck (4 threads), one at a time.  Env: RELEASE_DIR (default <repo>/scratch/release).
set -u -o pipefail
[ $# -eq 2 ] || { sed -n 2,25p "$0"; exit 2; }
CHIP=${1#pt_}; RUN=$(realpath "$2")
case "$CHIP" in rf|wired) ;; *) echo "chip must be rf or wired"; exit 2;; esac
KSET=analog      # fill keep-out set, both chips (INT-40; pt_rf adds the M1/M2 dense refill, run_fill.sh)
HERE=$(cd "$(dirname "$0")" && pwd); SO=$(cd "$HERE/../signoff" && pwd); ROOT=$(cd "$HERE/../../../.." && pwd)
DATA=$(git -C "$ROOT" worktree list --porcelain | head -1 | sed 's/^worktree //')     # main checkout: PDK trees, scratch
export PC_VER=${PC_VER:-183}
case "$PC_VER" in 183|182|181) ;; *) echo "PC_VER must be 183, 182 or 181"; exit 2;; esac
export PC_ENV=${PC_ENV:-$DATA/scratch/integration/signoff-run/pc$PC_VER} PC_SHELL=${PC_SHELL:-signoff-devshell-$PC_VER}
export PDK_LIVE=${PDK_LIVE:-$DATA/scratch/integration/pdk-latest/fill-2fdf40d}   # scripts/ = fill scripts of PDK 2fdf40d
export OMP_NUM_THREADS=1
REL=${RELEASE_DIR:-$DATA/scratch/release}/pt_$CHIP
# v10 was a supplement. Allow a named release without a placeholder bundle.
if [[ -n ${RELEASE_VERSION:-} ]]; then
  [[ $RELEASE_VERSION =~ ^v(0|[1-9][0-9]*)$ ]] || { echo "Invalid RELEASE_VERSION (expected vN)" >&2; exit 2; }
  if [[ -e $REL/$RELEASE_VERSION || -L $REL/$RELEASE_VERSION ]]; then
    echo "Release path already exists: $REL/$RELEASE_VERSION" >&2
    exit 2
  fi
fi
G=$RUN/chip/pt_chip_top.gds
[ -f "$G" ] || { echo "no $G: run the assembly stream stage on the run first"; exit 1; }
case "$RUN/" in "$ROOT"/*) ;; *) [ "${ALLOW_OTHER_TREE:-0}" = 1 ] || { echo "run $RUN is not under this tree $ROOT: run the release.sh of the tree that built it (v4: the main-checkout release.sh used the wrong fill set); ALLOW_OTHER_TREE=1 overrides"; exit 2; } ;; esac
[ -f "$RUN/signoff/signoff.json" ] || [ "${ALLOW_ASYNC_SIGNOFF:-0}" = 1 ] || { echo "no $RUN/signoff/signoff.json: run signoff.sh $CHIP --all first (ALLOW_ASYNC_SIGNOFF=1 runs precheck alongside it; verify_release still requires a passing signoff.json)"; exit 2; }
[ -d "$PC_ENV/precheck" ] || { echo "no precheck environment $PC_ENV"; exit 1; }
PCVER="$(cat "$PC_ENV/VERSION" 2>/dev/null || echo unknown) $(grep -o 'PDK_COMMIT ?= [0-9a-f]*' "$PC_ENV/precheck/Makefile")"   # VERSION: written when the tree is built
mkdir -p "$REL" || exit 1; WD=$(mktemp -d "$REL/work-XXXX") || exit 1; trap 'rm -rf "$WD"' EXIT
echo "release pt_$CHIP from $RUN, precheck env $PC_ENV ($PCVER), work $WD"
mkdir -p "$WD/chip"; cp "$G" "$WD/chip/pt_chip_top.gds"; [ -f "$RUN/chip/manifest.json" ] && cp "$RUN/chip/manifest.json" "$WD/chip/"
# Bind sign-off to the exact stream used for fill, including asynchronous runs.
STREAM_SHA=$(sha256sum "$WD/chip/pt_chip_top.gds" | cut -d' ' -f1) || exit 1
valid_signoff() {
  jq -e --arg sha "$STREAM_SHA" '.pass_ == true and (.collect_only | not) and .gds_sha256 == $sha' "$1" >/dev/null
}
if [ "${ALLOW_ASYNC_SIGNOFF:-0}" != 1 ]; then
  valid_signoff "$RUN/signoff/signoff.json" || { echo "Sign-off must pass on input GDS $STREAM_SHA"; exit 2; }
fi
SM="$ROOT/projects/programmable_transceiver_platform/verification/chip_smoke/signoff_hook.sh"
"$SM" "$CHIP" "$RUN" "$WD/chip_smoke" --layout > "$WD/chip_smoke.out" 2>&1; SMRC=$?
tail -1 "$WD/chip_smoke.out"
save_smoke() { cp "$WD/chip_smoke/summary.json" "$1/chip_smoke-summary.json" 2>/dev/null || echo '{"pass": false, "error": "no summary"}' > "$1/chip_smoke-summary.json"
  for l in test selftest; do [ -f "$WD/chip_smoke/$l.log" ] && cp "$WD/chip_smoke/$l.log" "$1/chip_smoke-$l.log"; done; cp "$WD/chip_smoke.out" "$1/chip_smoke.out"; }
if [ "$SMRC" != 0 ]; then
  O=$REL/failed-$(date -u +%Y%m%dT%H%M%SZ); mkdir "$O" || exit 1; save_smoke "$O"
cp "$RUN/lvs/chip/lvs.json" "$O/lvs.json" 2>/dev/null || echo "WARNING: no $RUN/lvs/chip/lvs.json (verify_release fails without it)"      # INT-41
cp "$RUN/signoff/signoff.json" "$O/signoff.json" 2>/dev/null || echo "WARNING: no $RUN/signoff/signoff.json (verify_release fails without it)"
  echo "$0 $*" > "$O/command.txt"; echo "CHIP_SMOKE FAILED (layout mode, exit $SMRC): $O"; exit 1
fi
SIGNOFF_CHIP=$CHIP SIGNOFF_RUN=$WD "$SO/fill/run_fill.sh" "$KSET" 2 chip/pt_chip_top.gds > "$WD/fill.out" 2>&1 \
  && [ -f "$WD/fill/${KSET}_filled.gds" ] || { cat "$WD/fill.out"; echo "FILL FAILED"; exit 1; }
env -u OMP_NUM_THREADS "$SO/precheck/run_precheck.sh" "$WD/fill/${KSET}_filled.gds" pt_chip_top "$WD/precheck" 4 > "$WD/precheck.out" 2>&1
RC=$(cat "$WD/precheck/exit_code" 2>/dev/null || echo 99)
python3 "$SO/precheck/summarise.py" "$WD/precheck" > "$WD/summary.txt" 2>&1
grep -q "Precheck successfully completed" "$WD/precheck/precheck.log" || [ "$RC" != 0 ] || RC=98
if [ "$RC" = 0 ]; then
  if ! cp "$RUN/signoff/signoff.json" "$WD/signoff.json" || ! valid_signoff "$WD/signoff.json"; then
    echo "Release sign-off missing, failed or for a different GDS (expected $STREAM_SHA)"
    RC=97
  fi
fi
if [ "$RC" = 0 ]; then
  if [[ -n ${RELEASE_VERSION:-} ]]; then
    N=${RELEASE_VERSION#v}
  else
    N=0
    while [[ -e $REL/v$N || -L $REL/v$N ]]; do N=$((N + 1)); done
  fi
  O=$REL/v$N
else
  O=$REL/failed-$(date -u +%Y%m%dT%H%M%SZ)
fi
mkdir "$O" || exit 1; save_smoke "$O"
cp "$RUN/lvs/chip/lvs.json" "$O/lvs.json" 2>/dev/null || echo "WARNING: no $RUN/lvs/chip/lvs.json (verify_release fails without it)"      # INT-41
if [ "$RC" = 0 ]; then
  cp "$WD/signoff.json" "$O/signoff.json" || exit 1
else
  cp "$RUN/signoff/signoff.json" "$O/signoff.json" 2>/dev/null || true
fi
cp "$WD/precheck/precheck.log" "$WD/precheck/summary.json" "$WD/precheck/exit_code" "$WD/summary.txt" "$WD/fill/${KSET}_fill.log" "$O/"
[ "$KSET" = analog ] && cp "$WD/fill/analog_ko.json" "$WD/fill/analog_stripped.assert.json" "$O/"
for r in "$WD"/precheck/runs/precheck/*/reports/*.lyrdb; do [ -f "$r" ] && gzip -c "$r" > "$O/$(basename "$(dirname "$(dirname "$r")")")-$(basename "$r").gz"; done   # finding locations
for T in $(printf '%s\n' "$ROOT" ${SRC_TREE:-} | sort -u); do      # this tree + the run's source tree (SRC_TREE)
  n=$(basename "$T"); git -C "$T" diff HEAD > "$O/uncommitted-$n.patch"; [ -s "$O/uncommitted-$n.patch" ] || rm "$O/uncommitted-$n.patch"
done
{ echo "chip pt_$CHIP"; for T in $(printf '%s\n' "$ROOT" ${SRC_TREE:-} | sort -u); do
    echo "tree $T commit $(git -C "$T" rev-parse HEAD) branch $(git -C "$T" rev-parse --abbrev-ref HEAD) uncommitted $(git -C "$T" diff HEAD --stat | tail -1)"; done
  echo "errata, register, notes from tree $ROOT commit $(git -C "$ROOT" rev-parse HEAD)"
  echo "run $RUN"
  for f in chip/pt_chip_top.gds route/routed.def chip/manifest.json; do [ -f "$RUN/$f" ] && echo "run:$f $(sha256sum "$RUN/$f" | cut -c1-64)"; done
  echo "precheck $PCVER"; echo "date $(date -u +%FT%TZ)"; } > "$O/source.txt"
echo "$0 $*  (${RELEASE_VERSION:+RELEASE_VERSION=$RELEASE_VERSION }PC_ENV=$PC_ENV PC_SHELL=$PC_SHELL PDK_LIVE=$PDK_LIVE)" > "$O/command.txt"
if [ "$RC" = 0 ]; then
  mv "$WD/fill/${KSET}_filled.gds" "$O/pt_chip_top.gds"; (cd "$O" && sha256sum pt_chip_top.gds > pt_chip_top.gds.sha256)
  [ -f "$WD/precheck/out/pt_chip_top.oas" ] && mv "$WD/precheck/out/pt_chip_top.oas" "$O/precheck_out.oas"
  python3 "$ROOT/projects/programmable_transceiver_platform/integration/release/errata.py" "$CHIP" "v$N" --notes "$ROOT/projects/programmable_transceiver_platform/integration/release/notes-$CHIP.md" \
    --reg "$ROOT/projects/programmable_transceiver_platform/spec/risk-register.md" > "$O/ERRATA.md" || echo "WARNING: errata.py failed; ERRATA.md incomplete"
  echo "RELEASE pt_$CHIP v$N: $O  sha256 $(cut -c1-16 "$O/pt_chip_top.gds.sha256")"; exit 0
fi
tail -25 "$WD/summary.txt"; echo "PRECHECK FAILED (exit $RC): $O"; exit 1
