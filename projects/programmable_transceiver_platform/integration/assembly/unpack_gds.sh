#!/bin/bash
# Block GDS above ~50 MB are committed gzipped (<name>.gds.gz; GitHub refuses files over 100 MB, git-lfs is not set up).
# This writes <name>.gds next to each tracked .gds.gz when it is missing or older (the .gds is gitignored).
#   unpack_gds.sh <checkout root> ...      (tool.sh runs it on this tree and on ASM_DATA)
for T in "$@"; do
  git -C "$T" ls-files -z '*.gds.gz' 2>/dev/null | while IFS= read -r -d '' z; do
    g="$T/${z%.gz}"; [ -e "$g" ] && [ "$g" -nt "$T/$z" ] && continue
    gzip -dc "$T/$z" > "$g.tmp.$$" && mv "$g.tmp.$$" "$g" || { rm -f "$g.tmp.$$"; echo "unpack_gds: failed on $z" >&2; exit 1; }
  done
done
