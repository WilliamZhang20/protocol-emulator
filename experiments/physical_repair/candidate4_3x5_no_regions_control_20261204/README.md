# Matched 3x5 control without GPL regions

Job `3016831` started after `3016463` was cancelled following its severe GRT
failure. The control uses the same 3x5 source, flow settings, PDN/Magic
settings, and PDK snapshot. A control-specific plugin
flag keeps the original GPL blockage removal/restoration lifecycle but skips
creating PE regions. `MESH_REGIONS` remains true so both runs execute the same
obstruction preprocessing and restore steps; the only effective config delta
is `MESH_REGION_GUIDANCE: default true -> false`. The preserved
`config_no_regions.json` is derived from the parent run's `config_full_pnr.json`;
the batch script rechecks the one-key effective delta before launching LibreLane.

This isolates whether GPL-only PE-region guidance contributed to the large
Metal3 global-route overflow. It is not a new resource-map candidate and does
not change RTL. The run inherits `ERROR_ON_ILLEGAL_OVERLAPS=0`, so even a clean
result cannot establish zero-exception signoff. Compare matched GPL density,
DPL locality, post-CTS timing, GRT overflow by layer, wirelength/vias, detailed
route DRC, antenna, Magic/KLayout DRC, LVS, PDN, and all electrical checks.

The parent run recorded 74,431 global-route overflow units and was cancelled
during post-GRT repair so this matched control could proceed. Job `3016831` has
completed GRT and is continuing post-GRT repair. Its GRT overflow is 28 (M2 5,
M3 18, M4 5), with 2,767,629 um wirelength and 284,065 vias. The matched
region-guided run had 74,431 overflow (M2 635, M3 73,543, M4 253), 5,028,948
um wirelength, and 376,346 vias. Disabling GPL PE-region guidance therefore
reduces overflow by 74,403 units and wirelength by 81.7%; vias fall 32.5%. The
parsed layer-by-layer result and both GRT log hashes are in `grt_comparison.json`.
This rejects the current GPL PE regions as a placement strategy. The no-region
control completed streamout but failed the deferred Magic DRC gate; it is not
tapeout-ready. Its exact GDS and final blockers are summarized in
`signoff_summary.json`.

At detailed placement, the no-region control DEF is byte-identical to P10
(SHA-256 `5b24545d37b9074399d85c04f1080b7ff29410e40f5312277354c2a19b2025d8`).
Its mean/P95/max logical-neighbor centroid distances are 409.84/838.52/861.33
um, versus 294.20/451.41/552.63 um for GPL guidance. The guidance also raises
equal-area density CV from 0.2232 to 0.2840. It therefore buys tighter PE
locality at a very large routing and uniformity cost; do not retain these
regions in the leading candidate. `no_region_placed_islands_dpl.json` records
the control's island geometry and provenance.

The extraction overlap checker was also rerun on the exact final GDS with its
gate enabled and Magic loading the actual SRAM GDS. It reports 27 overlaps,
all geometrically inside the bank-0 SRAM macro; the candidate's separate
KLayout DRC, Magic DRC, and LVS reports are clean. Treat this as an SRAM
extraction/IP-view qualification item, not as proof of a top-level cell
overlap. See [`actual_gds_overlap_result.md`](actual_gds_overlap_result.md).
