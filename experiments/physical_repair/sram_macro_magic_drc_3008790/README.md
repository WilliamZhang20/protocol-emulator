# Standalone SRAM macro Magic full-rule DRC

Job `3008790` ran the same LibreLane `drc.tcl`, Magic container, PDK overlay
and `drc(full)` style as candidate-4 CTS6 job `3008689`, but used the standalone
PDK SRAM GDS as the top cell. It completed with exit 0 in 1m02s and reported
58,088 raw bounding-box markers. The report repeats Magic's note that its raw
count should be divided by 3 or 4 when interpreting violations.

The candidate-4 CTS6 top-level report contains 116,191 raw markers. A
reproducible comparison in
[`../candidate4_cts6_magic_drc_3008689/classify_macro_regions.py`](../candidate4_cts6_magic_drc_3008689/classify_macro_regions.py)
places every marker center within one of the two SRAM macro rectangles from
the final DEF and LEF. The two reports' per-rule counts are exactly 2x for
four categories; two SRAM-specific categories differ by 4 and 11 markers,
likely from boundary fragmentation. Thus the Magic findings are localized to
the macro geometry. The checked-in `src/config.json` explicitly disables
Magic DRC for this hardened SRAM's LEF-abstract integration and keeps KLayout
DRC enabled as the physical DRC signoff. `macro/.../README.md` documents the
known Metal4 OBS / GDS geometry difference behind the Magic overlap class.
This is an explicit project-flow exception; it is not an independent Magic
pass or proof of external foundry qualification. All other required physical
gates and their exceptions still need disposition.

Artifacts: full `drc.magic.rpt`, `slurm.log`, `env.tcl`, and `run.sbatch`.
The tested macro GDS is `/scratch/wzhang20/eda/physical_bdd/pdk_sram/gds/RM_IHPSG13_1P_1024x8_c2_bm_bist.gds`,
SHA-256 `b77d249f0c22b663aa7e78797f443b056b03cbdd122ef0923785046982574aba`.
The report SHA-256 is `fb86e1918ba5ff453e35f4ce8abb31089269b0c0868d2404f6eaf28ff6b588f8`.
