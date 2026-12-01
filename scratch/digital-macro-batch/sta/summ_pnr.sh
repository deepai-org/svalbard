# summ.sh <rundir> <tag> ; env LIBPVT RC TC RATE K DLY [HWP] [SDCDIR]
SDCDIR=${SDCDIR:-/home/ubuntu/svalbard-macro/projects/programmable_transceiver_platform/integration}
docker run --rm --name dig-mb-sta-$2 --network none --cpus 1 --memory 8g --user $(id -u):$(id -g) -e HOME=/tmp -e OMP_NUM_THREADS=1 -e PT_CHIP="$PT_CHIP" \
 -e LIBPVT="$LIBPVT" -e RC="$RC" -e TC="$TC" -e RATE="$RATE" -e K="$K" -e DLY="$DLY" -e HWP="$HWP" -e REF_PERIOD="$REF_PERIOD" -e WTX_PERIOD="$WTX_PERIOD" -e WSTB_PERIOD="$WSTB_PERIOD" -e CTW_PERIOD="$CTW_PERIOD" -e RFTX_PERIOD="$RFTX_PERIOD" -e RFRX_PERIOD="$RFRX_PERIOD" \
 -v ${CLIB:-/home/ubuntu/svalbard-macro/projects/programmable_transceiver_platform/verification/digital_hardening/liberty}:/clib:ro -v $SDCDIR:/sdc:ro \
 -v $1:/mrun:ro -v /home/ubuntu/svalbard-macro/scratch/digital-macro-batch/sta:/w:ro --entrypoint /bin/bash svalbard/librelane-gf180-guarded:2026.11 -lc 'sta -no_init -exit /w/summ_pnr.tcl' > /home/ubuntu/svalbard-macro/scratch/digital-macro-batch/sta/$2.log 2>&1
