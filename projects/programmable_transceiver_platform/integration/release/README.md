# Shuttle Release Bundle (`pt_rf` and `pt_wired`)

Minimal, reproducible flow for generating a ready-to-submit wafer.space GF180 GDSII release (`v0`, `v1`, ...), with provenance and known errata bundled alongside the filled GDS.

## 1. Produce a verified submission (`release.sh`)

```bash
# Run from the integration/release/ directory (or repo root) on a streamed chip run dir:
SRC_TREE=/path/to/assembly/tree \
  projects/programmable_transceiver_platform/integration/release/release.sh <rf|wired> <routed-run-dir>
```

For the new v11 layouts, set `RELEASE_VERSION=v11` on each release
command. The v10 supplement has no layout directory. Use the signed
v9 bundle of the same chip as the `verify_release.py --baseline`
argument. Selecting a version leaves the release checks unchanged.
Existing paths are rejected, including symlinks. With no selection,
the script keeps the historical first-free numbering.

Steps executed by `release.sh`:
1. Copies `chip/pt_chip_top.gds` (+ `manifest.json`) into a temporary work directory.
2. Runs official dummy fill (`signoff/fill/run_fill.sh rf 2`, PDK `2fdf40d` fill scripts).
3. Runs official wafer.space precheck (`signoff/precheck/run_precheck.sh`, precheck `1.8.3` by default, `PC_VER=182` for 1.8.2 and `PC_VER=181` for 1.8.1).
4. On pass (`exit_code == 0` and `"Precheck successfully completed"`), writes `scratch/release/pt_<chip>/v<N>/` containing:
   - `pt_chip_top.gds` (filled submission GDS) and `pt_chip_top.gds.sha256`
   - `precheck_out.oas` (precheck output with ID cells filled in)
   - `precheck.log`, `summary.json`, `summary.txt`, `exit_code`, `rf_fill.log`, `*.lyrdb.gz`
   - `source.txt` (git commits, branches, run-artifact sha256s, precheck/PDK versions, UTC date), `command.txt`, and any `uncommitted-*.patch`.

## 2. Generate `ERRATA.md` (`errata.py`)

```bash
python3 projects/programmable_transceiver_platform/integration/release/errata.py \
  <rf|wired> v<N> \
  --notes projects/programmable_transceiver_platform/integration/release/notes-<rf|wired>.md \
  > scratch/release/pt_<chip>/v<N>/ERRATA.md
```

- Single source of truth for open items: `spec/risk-register.md` (sorted highest score first; `mitigated`/`closed` rows omitted).
- Release-specific bring-up rules and assembly/macro caveats live in `notes-rf.md` and `notes-wired.md` (update those two files for each new revision `v1`, `v2`, ...).

## 3. Ready-to-submit checklist (per chip)

- [ ] `pt_chip_top.gds` exists and `sha256sum -c pt_chip_top.gds.sha256` passes
- [ ] `exit_code` is `0` and `precheck.log` contains `Precheck successfully completed`
- [ ] `source.txt` and `command.txt` record the exact assembly run, git commits, and precheck/PDK versions
- [ ] `ERRATA.md` is present, up to date for `v<N>`, and has zero malformed Markdown rows
