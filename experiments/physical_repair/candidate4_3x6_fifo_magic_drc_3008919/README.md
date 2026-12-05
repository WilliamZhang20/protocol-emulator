# Candidate-4 native 3x6+FIFO full-rule Magic DRC

Slurm job `3008919` completed with exit code 0. The tested GDS is archived in
`../candidate4_3x6_fifo_3008422/final_gds.gds` and matched the input SHA-256
`645574c7cafd2a337a041404187ce26ee00dbfbb7639db8bd03e5f0a7ee09006`.
The full-rule report SHA-256 is
`0552df0f43832027effc883164e9278efabca5dfc790a31a031398496dc2bcc4`.

Magic reports 116,195 raw bounding-box markers. Using the final DEF macro
placements (2.88, 81.0) and (1574.4, 81.0) microns, with SRAM LEF size
146.88 x 336.46 microns, all marker centers fall within one of the two SRAM
macro boxes: 58,100 and 58,095 markers. The standalone SRAM report contains
58,088 markers. Per-rule counts match exactly at 2x for four rules; SRAM
N-well spacing differs by 8 markers and SRAM contact overlap differs by 11,
consistent with boundary fragmentation. There are zero marker centers outside
the macro boxes. The reproducible comparison is archived as
`classification_dynamic.json` with hashes for the reports, placement source
and LEF. Regenerate from the repo root with:

```sh
python3 experiments/physical_repair/classify_magic_macro_drc.py \
  experiments/physical_repair/candidate4_3x6_fifo_magic_drc_3008919/drc.magic.rpt \
  experiments/physical_repair/sram_macro_magic_drc_3008790/drc.magic.rpt \
  --resolved experiments/physical_repair/candidate4_3x6_fifo_3008422/resolved.json
```

This localizes the reported findings to SRAM macro geometry; it does not make
the report clean. The repo's `src/config.json` explicitly sets
`RUN_MAGIC_DRC: 0`, describes the macro as foundry-hardened, and keeps
KLayout DRC enabled as physical DRC signoff. `macro/.../README.md` documents
that project policy for LEF-abstract Metal4 OBS / Magic overlap findings.
This is an explicit design-flow exception, not evidence of external foundry
qualification or zero exceptions across all physical checks. The complete
GDS still needs all required enabled checks, including KLayout and LVS, and
separate disposition of timing, antenna, fanout, PDN and routing findings.
Artifacts copied here: `drc.magic.rpt`, `slurm.log`, and `env.tcl`.
