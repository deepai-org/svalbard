#!/bin/bash
# Dead-chip rule 1 boot-path decks: rcx.tcl (OpenRCX on <run>/route/routed.def -> top_{max,min}.spef), gen.py <chip> <run> <spef_dir> <decks_dir>,
# run_deck.sh <deck> (pinned analog image), analyze.py <decks_dir>. Results: notes-<chip>.md (rule 1 item).
# run_deck.sh <deck.spice> : runs one deck in the pinned analog image, writes <deck>.txt (wrdata) and <deck>.log
D=$(cd "$(dirname "$1")" && pwd); F=$(basename "$1" .spice)
case $F in powerup*) V="v(vdd) v(por_porb) v(digital_por_n) v(i_por_n_0) v(reset_n) v(digital_reset_n_pad) v(i_reset_n_pad_0) v(por_bypass) v(digital_por_bypass) v(i_por_bypass_0)";;
  *) V="v(spi_sclk) v(digital_spi_sclk) v(i_spi_sclk_0) v(spi_cs_n) v(digital_spi_cs_n) v(i_spi_cs_n_0) v(spi_mosi) v(digital_spi_mosi) v(i_spi_mosi_0) v(digital_reset_n_pad) v(i_reset_n_pad_0) v(d_spi_miso) v(digital_spi_miso) v(io_bidir_13_a) v(spi_miso) v(miso_b) v(io_bidir_13_oe)";; esac
{ cat "$D/$F.spice"; echo ".save $V"; printf '.control\nset num_threads=1\nset wr_singlescale\nset wr_vecnames\noption numdgt=7\nrun\nwrdata /d/%s.txt %s\nquit\n.endc\n.end\n' "$F" "$V"; } > "$D/$F.run.spice"
IMG=docker.io/hpretl/iic-osic-tools@sha256:89641950bbf247c522188629992b6271e391e38372ca0f8e3c850480874948a3
docker run --rm --network none --cpus 1 --memory 8g --user $(id -u):$(id -g) -e HOME=/tmp -v "$D":/d -v /home/ubuntu/svalbard/scratch/core_support/work/clean/por:/por:ro \
  --entrypoint /bin/bash $IMG -lc "cd /d; printf 'set ngbehavior=hsa\nset ng_nomodcheck\nset num_threads=1\n' > /tmp/.spiceinit; cd /tmp; ngspice -b /d/$F.run.spice" > "$D/$F.log" 2>&1
echo "$F rc=$? $(grep -ciE 'error|abort|too small' "$D/$F.log") err-lines; $(wc -l < "$D/$F.txt" 2>/dev/null) rows"
