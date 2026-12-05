# P10 actual-GDS Magic extraction diagnostic

This short follow-up reruns only LibreLane `Magic.SpiceExtraction` and
`Checker.IllegalOverlap` using the final GDS/DEF from P10 job 3013299. The runner selects the last numbered step `state_out.json` and verifies that its GDS and DEF files exist before invoking LibreLane. It sets
`MAGIC_EXT_USE_GDS=true` and clears `MAGIC_EXT_ABSTRACT_CELLS`, so the SRAM's
actual GDS geometry is used instead of the LEF abstract whose Metal4 OBS bar
is documented as absent from the GDS. It also explicitly sets `ERROR_ON_ILLEGAL_OVERLAPS=true`, so a nonzero count fails the step. This
does not rerun PNR, Magic DRC, or LVS. Its purpose is to determine whether the
22 abstract-extraction overlaps disappear; any result still needs independent
GDS DRC/LVS and macro qualification.

Initial job `3013656` failed before the flow started because its container
omitted the project root from `PYTHONPATH`, so Librelane could not load the
custom `Project.ExtendPowerStripes` step. Retry `3013804` fixed the plugin
import but passed `MAGIC_EXT_ABSTRACT_CELLS=[]` through a CLI override; Magic
received an invalid empty Tcl regex and failed before the overlap check. Both
logs are archived under
`../p10_final_odb_replay_3013299/actual_gds_extract_missing_plugin.log` and
`actual_gds_extract_empty_regex.log`.

Retry `3013938` completed the GDS extraction and failed the deliberately
enabled overlap gate: Magic reported 27 illegal-overlap errors: 23 pwell/nwell intersections and 4
rmetal/metal intersections. The same feedback file has six additional
missing-terminal/device-to-supply extraction reports (33 entries total). This is not a clean pass. Mapping the feedback box centers (Magic CIF scale
0.005 µm/unit) to the exact DEF SRAM placements localizes all 27 overlap
markers to bank 1; the six missing-terminal reports fall outside both macro
boxes at x=1704.035–1719.84 µm, y=8.655–18.045 µm. The six missing-terminal reports geometrically fall inside two DEF/LEF decap
fillers: four in `FILLER_1_3542` (`sg13cmos5l_decap_8`) and two in
`FILLER_3_3575` (`sg13cmos5l_decap_4`). This maps them to standard-cell views,
not an SRAM or signal-net endpoint. It remains geometric attribution only:
qualify the exact filler-cell extraction views and applicable signoff deck
before classifying them as foundry violations or accepted extraction behavior.
See the manifest for input hashes and bounding boxes. The extracted SPICE and
Magic feedback are retained in the run directory; the concise feedback report
is archived as `actual_gds_feedback.txt`.

Exact-GDS full-rule Magic DRC job `3013847` is still running. Generic
post-antenna repair `3013724` waits for `3013938`, the exact-GDS Magic DRC, and
Anneal0-LR. The retry config and script are archived at
`../p10_final_odb_replay_3013299/config_actual_gds_extract.json` and
`actual_gds_extract_retry.sbatch`.
