#!/bin/bash
# Dead-chip rule 1 boot-path decks: rcx.tcl (OpenRCX on <run>/route/routed.def -> top_{max,min}.spef), gen.py <chip> <run> <spef_dir> <decks_dir>,
# run_deck.sh <deck> (pinned analog image), analyze.py <decks_dir>. Results: notes-<chip>.md (rule 1 item).
# run_deck.sh <deck.spice> : runs one deck in the pinned analog image, writes <deck>.txt (wrdata) and <deck>.log.
# Solver ladder (v7 item 4): if the default options abort (timestep too small) or ngspice runs past K4_TIMEOUT, the default
# .txt/.log move to <decks>/../ladder/<deck>.default.* and the deck reruns once with the v4/v5 ladder option line.
# Image: the v1-v5 iic-osic digest 89641950 is gone; K4_IMAGE defaults to the guarded LibreLane image (ngspice-46).
D=$(cd "$(dirname "$1")" && pwd); F=$(basename "$1" .spice)
IMG=${K4_IMAGE:-sha256:490e0fc74972de2e995f1fd70e4ae3ed7f4a7457e1d922a999e270d7ec0460d7}   # svalbard/librelane-gf180-guarded:2026.11
POR_DIR=$(cd "$(dirname "$0")/models/por" && pwd) || exit 1
TMO=${K4_TIMEOUT:-10800}
LADDER='.option method=gear maxord=2 reltol=5e-3 trtol=7 rshunt=1e12 cshunt=1e-14'
case $F in powerup*) V="v(vdd) v(por_porb) v(digital_por_n) v(i_por_n_0) v(reset_n) v(digital_reset_n_pad) v(i_reset_n_pad_0) v(por_bypass) v(digital_por_bypass) v(i_por_bypass_0)";;
  *) V="v(spi_sclk) v(digital_spi_sclk) v(i_spi_sclk_0) v(spi_cs_n) v(digital_spi_cs_n) v(i_spi_cs_n_0) v(spi_mosi) v(digital_spi_mosi) v(i_spi_mosi_0) v(digital_reset_n_pad) v(i_reset_n_pad_0) v(d_spi_miso) v(digital_spi_miso) v(io_bidir_13_a) v(spi_miso) v(miso_b) v(io_bidir_13_oe)";; esac
# complete <txt>: the waveform exists and its last time point reaches the .tran stop time (within 0.1 %)
STOP=$(awk 'tolower($1)==".tran"{v=$3; m=1; if(v~/m$/)m=1e-3; else if(v~/u$/)m=1e-6; else if(v~/n$/)m=1e-9; sub(/[munp]$/,"",v); print v*m}' "$D/$F.spice")
complete() { [ -s "$1" ] && awk -v s="$STOP" 'END{exit !($1+0 >= 0.999*s)}' "$1"; }
run() {  # $1 = option line override ('' = deck as generated). Every attempt starts with no waveform or log on disk.
  rm -f "$D/$F.txt" "$D/$F.log"
  { if [ -n "$1" ]; then sed "s/^\.option .*/$1/" "$D/$F.spice"; else cat "$D/$F.spice"; fi; echo ".save $V"
    printf '.control\nset num_threads=1\nset wr_singlescale\nset wr_vecnames\noption numdgt=7\nrun\nwrdata /d/%s.txt %s\nquit\n.endc\n.end\n' "$F" "$V"; } > "$D/$F.run.spice"
  docker run --rm --network none --cpus 1 --memory 8g --user $(id -u):$(id -g) -e HOME=/tmp -v "$D":/d -v "$POR_DIR":/por:ro \
    --entrypoint /bin/bash $IMG -lc "export PATH=/foss/tools/bin:\$PATH; printf 'set ngbehavior=hsa\nset ng_nomodcheck\nset num_threads=1\n' > /tmp/.spiceinit; cd /tmp; timeout $TMO ngspice -b /d/$F.run.spice; echo ngspice-exit \$?" > "$D/$F.log" 2>&1
  RC=$?
  [ $RC = 0 ] && grep -q 'ngspice-exit 0' "$D/$F.log" && ! grep -qE 'Timestep too small|simulation\(s\) aborted' "$D/$F.log" && complete "$D/$F.txt"
}
L=""
if ! run ''; then
  mkdir -p "$D/../ladder"; for e in txt log; do [ -f "$D/$F.$e" ] && mv "$D/$F.$e" "$D/../ladder/$F.default.$e"; done
  L=" (ladder)"
  if ! run "$LADDER"; then
    for e in txt log; do [ -f "$D/$F.$e" ] && mv "$D/$F.$e" "$D/../ladder/$F.ladder.$e"; done
    echo "$F FAIL: default and ladder attempts both incomplete (docker rc $RC; see ../ladder/$F.*)"; exit 1
  fi
fi
echo "$F$L OK $(grep -o 'ngspice-exit [0-9]*' "$D/$F.log"); $(wc -l < "$D/$F.txt") rows to t=$STOP s"
