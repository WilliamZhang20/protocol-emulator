# P10 SRAM stripe obstruction-split physical checkpoint

This is a live checkpoint of Slurm job `3021146`, run tag
`current3x5_bist_m3_ant3_obssplit`. It is a **separate P10 physical-repair
run**, not the matched P10/FLEX experiment in `MATCHED_FLEX_PHYSICAL.md`. The
RTL source snapshot differs from the current FLEX branch; do not compare these
numbers as an architecture delta.

The run splits the M4 SRAM supply stripes around every intersecting SRAM LEF
M4 obstruction while retaining the overlap checker. Input provenance is
`/scratch/wzhang20/eda/candidate4_3x5_bist_m3_ant3_obssplit_20261204/source.sha256`;
key source hashes are `src/config.json` `36ee6082025605c0b38bba0db7cc0a4be98e4dc7db329e0e8eafb5a44e9f1a38`,
`src/mesh.v` `9e30c5239b2c29bf135665e6c677def539df1a9b790524fac93ed4beadd90063`,
and `src/word_network.v`
`2a203562a8289c34d7cbda55c813df738f494a85420ceadd5f00ffaec294f685`.

## Completed route and electrical checkpoints

At the live snapshot, the flow had completed detailed routing, antenna
checking, disconnected-pin checking, wirelength checking, post-route STA, and
IR analysis; Magic DRC had started. The saved DRT state reports zero route DRC
errors after optimization (iteration DRC counts: 49, 1, 0, 0, 5, 3, 3, 0),
zero antenna-violating nets and pins, and zero disconnected pins. Routed
wirelength is 2,059,725 µm with 284,765 vias.

Post-route STA after CTS reports, at the slow corner, setup slack +0.781 ns,
hold slack +0.967 ns, zero setup and hold violations, zero max-slew violations,
zero max-cap violations, and one max-fanout violation. Standard-cell area at
this checkpoint is 552,263 µm². This is substantially better than the
pre-CTS global-route timing counts, but one electrical violation remains.

IR report says VPWR and VGND shapes are connected and gives nominal-corner
worst drops of 0.03% / 0.02%. The flow warns that `VSRC_LOC_FILES` is not set,
so this is **not qualified IR-drop signoff evidence**. The GRT congestion
report still has total overflow 28 (Metal2 6, Metal3 18, Metal4 4).

## Remaining checks and limits

At checkpoint, job 3021146 was still running in `Magic.DRC`. It has not yet
reported final overlap, KLayout DRC, LVS, manufacturability, or terminal flow
status. `MAGIC_DRC_USE_GDS=0`, so Magic uses the SRAM abstract integration
view; it does not prove clean full-GDS Magic DRC or qualify the SRAM macro.
The result cannot establish zero physical violations or tapeout readiness.

Raw output and per-stage artifacts remain under
`/scratch/wzhang20/eda/candidate4_3x5_bist_m3_ant3_obssplit_20261204/`,
particularly `slurm.log` and
`src/runs/current3x5_bist_m3_ant3_obssplit/`. Recheck Slurm job 3021146 and
append its terminal reports before treating this checkpoint as a completed
repair result. It is a P10 repair diagnostic, not the selected fabric.

## Remaining max-fanout path localization

The post-route slow-corner check identifies `fanout4157/X`: limit 8, fanout 13,
slack -5. The routed DEF shows `net4157` carrying six antenna-diode A pins, five
configuration-latch D sinks (PE2 logic byte 46 bit 2; PE14 timer bytes 49, 51,
52, and 53 bit 2), and the next buffer input `fanout4156/A`. The violation is
therefore on the generic configuration-data distribution path after antenna
diode insertion, not on a protocol-specific datapath. Any repair must reduce
the post-diode load and retain zero antenna violations; the report at job
3019951 attributes the same fanout-13 condition to this net family.

## Magic DRC result; exact-layout DRC pending

Magic DRC completed with 96 `Metal4 spacing < 42 (M4.b)` markers. The marker
coordinates lie within the SRAM macro footprints. The configured Magic run
reads LEF/DEF and has `MAGIC_DRC_USE_GDS=0`; these 96 markers are therefore an
abstract-integration failure signature, not a full-GDS Magic result. The report
is at
`/scratch/wzhang20/eda/candidate4_3x5_bist_m3_ant3_obssplit_20261204/src/runs/current3x5_bist_m3_ant3_obssplit/71-magic-drc/reports/drc.magic.rpt`.
The flow has advanced to KLayout deep DRC on the streamed GDS, which is still
running at this checkpoint. This must be classified against the exact macro
GDS/LEF geometry; do not waive it based only on coordinate localization.
