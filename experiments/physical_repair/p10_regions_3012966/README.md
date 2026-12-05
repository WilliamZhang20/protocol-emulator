# P10 region placement trial — Slurm job 3012966

This controlled physical run used the exact archived P10 source with only `MESH_REGIONS=false` changed to `true`. Resource mix, RX FIFO, CTS clustering size 6, die, PDK, constraints, and flow settings were held fixed. Input hashes and provenance are in `experiment_manifest.json`.

## Result

The run failed at `OpenROAD.GlobalPlacement` after 00:01:29 (Slurm exit 2), before detailed placement or routing. GPL-0301 reported 188.809% utilization in `mesh_cell_6`: region area 38,395.591 µm², GPL fixed-area charge 22,716.288 µm², and movable cell area 29,603.902 µm². The regional estimator had not accounted for the global-placement blockage charge. The pre-region ODB has 98,838.490 µm² of SRAM macros, a distinct metric; the 22,716.288 µm² GPL fixed-area charge is close to the 22,400.56 µm² core-clipped area of the two `GPL_BLOCKAGES` rectangles. This was a placement-estimator defect plus a severe cell-area imbalance; it is not evidence that the fabric itself exceeds die area.

The run's `GeneratePDN` stage reported `PSM-0069` on VPWR and VGND, including unconnected SRAM supply pins. This check occurs before the configured `Project.ExtendPowerStripes` step, so those warnings alone did not establish final grid connectivity.

The authoritative raw log remains at `/scratch/wzhang20/eda/p10_regions/physical.log`; its SHA-256 is recorded in the manifest. No route, timing, antenna, DRC, LVS, IR-drop, or final signoff result was produced by this trial.

## Saved-ODB geometry preflight (follow-up)

The corrected `odb_mesh_regions.py` was executed through OpenROAD Python against the pre-region ODB from this run. It reconstructed 15/15 regions and measured a 22,398 µm² core-clipped `GPL_BLOCKAGES` charge. The current hard rectangular geometry fails its preflight: best estimated cell utilization 1.11 against 0.85 and outside utilization 0.95 against 0.85. The estimator and plugin hashes, ODB hash, and raw preflight log are recorded under `region_preflight` in the manifest. This screen did not modify the ODB or run placement/routing.

I also screened the same assignment across `MESH_REGION_MAX_FANOUT` values
8, 12, 16, 24, 32, 48, 64, 96, 128, 192, and 256. Every case remained
infeasible: worst cell utilization was 1.11 against 0.85, and outside logic
utilization ranged from 0.91 to 0.96 against 0.85. Raising the traversal
threshold does not fix the current hard-region classifier/geometry. Treat this
hard-fence method as rejected for P10; a future locality attempt must change
the compiler-derived assignment or the physical grouping method, then pass a
new saved-ODB preflight before PNR.
An OpenDB binding probe on the same run's ODB rejected `SOFT`, `GUIDE`, and
`FENCE` as unknown region types; it accepted only `INCLUSIVE` and `EXCLUSIVE`.
Its script and output hashes are recorded in the manifest.

## Post-extension power-grid connectivity check

I ran OpenROAD `check_power_grid` on the saved stage-22 ODB, after
`Project.ExtendPowerStripes` and before the region/GPL steps. It reported
`PSM-0040` for both VPWR and VGND: all shapes on each net are connected. No
error report was emitted. The checker script, OpenROAD log, and exact input
ODB SHA-256 are recorded under `post_extension_pdn_check` in the manifest.
This resolves the earlier pre-extension connectivity warnings for that ODB;
it is not a final routed-ODB/GDS check, so the same check still belongs in the
final candidate's post-route signoff flow. The new `verify_power_grid` helper
in `librelane_plugin_sram_pdn.py` was then exercised against both saved ODBs:
it failed the pre-extension case for both nets and passed the post-extension
case for both. The helper source hash and its two OpenROAD log hashes are in
the manifest. A complete PNR flow has not yet exercised the plugin override.
The current checkout also enables `ERROR_ON_PDN_VIOLATIONS` and clears the
stale pre-extension metric only after the post-extension check succeeds. That
metric handoff is recorded in the manifest but needs a complete-flow run
before it can count as signoff evidence.
