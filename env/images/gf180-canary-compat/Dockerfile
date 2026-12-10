# Stand-in for svalbard/librelane-gf180-canary:2026.08 when that image is unavailable (v9, 2026-12-10):
# the guarded iic-osic-tools image with the same ciel PDK revision (f6eeac7d), exposed at /pdk like the canary,
# Magic 8.3.678 / Netgen on PATH. Block DRC/LVS results from it are judged on their own; the final gate is precheck.
FROM svalbard/librelane-gf180-guarded:2026.11
USER root
RUN ln -sfn /foss/pdks /pdk && for t in magic netgen klayout ngspice; do d=$(dirname $(find /foss/tools/$t -maxdepth 3 -type f -name $t | head -1)); ln -sf $d/$t /usr/local/bin/$t; done
ENV PDK_ROOT=/pdk PDK=gf180mcuD
