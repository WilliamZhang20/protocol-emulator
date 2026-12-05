# Candidate-4 CTS6 Magic full-rule DRC

Job `3008689` ran LibreLane's `drc.tcl` in the same LibreLane 3.1.0.dev3
Apptainer image and IHP SG13CMOS5L PDK overlay as the physical flow, directly
on the archived CTS6 final GDS. Slurm completed with exit 0 in 35m49s. This is
an actual Magic `drc(full)` result; the earlier CTS6 PNR had `RUN_MAGIC_DRC=0`.

Magic reported 116,191 raw bounding-box records and notes that its count
"Should be divided by 3 or 4" when interpreting physical violations. The raw
records group as follows:

| Rule text | Raw boxes |
|---|---:|
| Metal2 minimum area < 5760 (`M2.d`) | 61,440 |
| Can't overlap those layers | 51,916 |
| Tie-diffusion extension (`LU.d`, `LU.d1`) | 1,156 |
| N-diffusion to N-well spacing in SRAM (`NW.d exception`) | 902 |
| Layer abut/partial overlap between subcells | 576 |
| SRAM N-diffusion/contact overlap (`Cnt.c SRAM exception`) | 147 |
| N-diffusion/contact overlap (`Cnt.c`) | 54 |
| **Total raw boxes** | **116,191** |

The two largest categories account for 113,356 raw boxes. Same-rule standalone
SRAM-macro job `3008790` completed exit 0 in 1m02s and reported 58,088 raw
boxes in one macro. Comparing that report to the full-chip report shows that
every one of the 116,191 full-chip box centers falls inside one of the two
SRAM macro placement rectangles. Per-rule counts equal exactly two macro
reports for four rules; the other two SRAM rules differ by +4 and +11 raw
boxes, consistent with GDS/top-level boundary fragmentation. The comparison
script and both reports are archived alongside this README. This is strong
evidence that the Magic findings are localized to SRAM macro geometry, rather
than the standard-cell fabric, but they remain DRC markers. The checked-in
`src/config.json` explicitly disables Magic DRC for the hardened SRAM's
LEF-abstract integration and keeps KLayout DRC enabled as physical DRC
signoff; `macro/.../README.md` documents the known LEF OBS/GDS geometry
difference. This is the project's explicit Magic exception, not an
independent Magic pass or proof of external foundry qualification. Do not
claim zero-exception signoff for the chip: timing, antenna, fanout, congestion,
PDN and other physical findings remain outside that macro-specific exception.

Artifacts:

- `drc.magic.rpt`: full report from the exact run.
- `classify_macro_regions.py`: reproducible placement-box/count comparison
  against the standalone macro DRC.
- `slurm.log`: job output and successful completion.
- `env.tcl`, `run.sbatch`: invocation and report settings.
- GDS tested: `/scratch/wzhang20/eda/candidate4_cts6/src/runs/cts6/final/gds/tt_um_protocol_emulator.gds`
- GDS SHA-256: `a92002cb519f431a125ce78fdedea6cd5cfe41816046e26083d3558a2602f609`
- DRC report SHA-256: `a7b4aa655b0642756069f3e8b4cc4eab4e47c3345548082245e43d8c1413b0a6`

This is CTS6 candidate-4 evidence, not a DRC result for either active 3x6
variant or the current CI GDS. It is not tapeout signoff: all 116,191 raw
markers are localized to the two SRAM macro footprints but still lack an
approved disposition; the other physical exceptions/gates remain open.
