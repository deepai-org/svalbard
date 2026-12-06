# SVALBARD

GF180 source repository for the **programmable transceiver**: two chips,
`pt_rf` and `pt_wired`.

Start here: [`projects/programmable_transceiver_platform/README.md`](projects/programmable_transceiver_platform/README.md)
(review state and mandate: `scratch/reviews/MANDATE.md`).

Releases: each chip's ready-to-submit GDS, `ERRATA.md`, `LEDGER.md`, and sign-off provenance are published as GitHub releases tagged
`pt_<chip>-v<N>` (latest published: [`pt_rf-v4`](https://github.com/deepai-org/svalbard/releases/tag/pt_rf-v4), [`pt_wired-v4`](https://github.com/deepai-org/svalbard/releases/tag/pt_wired-v4)).

## Repository map

```text
projects/programmable_transceiver_platform/   the two chips: spec, RTL, analog, integration, signoff, killers, release
ip/blocks/analog/                              reused analog blocks (wireline SerDes, RF) the transceiver builds on
flows/smoke/                                   tool/container smoke flows
processes/   env/                              process locks, pinned tool/container inputs
scripts/                                       shared analog-flow and evidence helpers
docs/                                          pin plan, layout practice, characterization chip note, review images
scratch/                                       run output, published blocks, reviews
```

Transceiver entry points are the `transceiver-*` targets in the `Makefile`
and the per-chip scripts under `integration/`. Earlier projects (PCIe Gen1
endpoint, Wi-Fi/NB-IoT radio, portfolio plans) were removed on 2026-11-26 and
remain in git history.
