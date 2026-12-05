# P10 post-antenna generic fanout repair

This is a same-RTL physical-flow repair experiment for the nominal P10
`fanout4062/X` violation. The exact stage-51 ODB shows two antenna-diode pins
and eight configuration-latch D pins on its output net. In the installed
LibreLane Classic flow, `RepairDesignPostGRT` precedes antenna-diode insertion;
the later `ResizerTimingPostGRT` step runs `repair_timing`. OpenROAD's generic
[`repair_design` command](https://openroad.readthedocs.io/en/latest/main/openroad/rsz/README.html)
also repairs max-fanout violations.

The trial inserts a `Project.PostAntennaDesignRepair` step immediately after
`OpenROAD.RepairAntennas`. It subclasses the existing generic
`RepairDesignPostGRT`, so it uses the same configuration and repair Tcl. The
only config delta is this flow-step insertion. The mesh and shifter RTL hashes
match the baseline exactly; no protocol-specific RTL was added.

Slurm job `3013724` completed on 2026-12-03. This repair is **not promoted**.
For its final GDS SHA-256
`11bc436061a286d7c4f7735da9d3b1d4506b3c2eb7bd854c4786a3f3a656b6ed`, the
flow reports 0 detailed-route DRC errors, 0 KLayout DRC errors, and 0 LVS
errors, but it still has 3 antenna nets/pins, 1 max-fanout violation across
corners, and 22 Magic illegal overlaps. Magic DRC was skipped, so its DRC
count is absent. Slow-corner setup slack is +0.7806 ns, with zero setup/hold
violations; max-slew and max-cap violations are zero. The routed design has
2,059,674 µm wire and 284,749 vias; stdcell area is 552,247 µm² and macro
area is 98,838.5 µm².

IR-drop reporting emitted values, but `VSRC_LOC_FILES` was unset; do not treat
them as qualified IR signoff. The flow also reports PDN unconnected-shape and
SRAM VDD warnings. Full metrics and final artifact hashes are in
[`experiment_manifest.json`](experiment_manifest.json). The final GDS and
reports are on scratch at
`/scratch/wzhang20/eda/p10_postant_fanout_repair_20261203/src/runs/p10_postant_fanout/final/`.
Inputs, hashes, and job dependency are in
[`experiment_manifest.json`](experiment_manifest.json). Exact
[`config_baseline.json`](config_baseline.json) and
[`config_variant.json`](config_variant.json) snapshots, the reusable plugin,
and submission script are archived alongside it. The manifest records equal
hashes for all 29 RTL source files.

Promotion requires the same exact-GDS checks as P10 and zero final max-fanout,
antenna, slew/cap, route DRC, KLayout/foundry DRC, LVS, PDN/IR, illegal-overlap,
and timing violations with no disabled checks or unapproved exceptions. Compare
area, setup/hold, global-route overflow, routed wire/vias, detailed-route DRC,
and all final signoff metrics against job `3013299`. This is a physical repair
of the P10 candidate, not a new resource mix or protocol-specific architecture.
