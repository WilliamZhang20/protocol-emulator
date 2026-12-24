# GRID15 shared CRC placement

The experiment uses [the channel-connected CRC](GRID15_CHANNEL_CRC.md) with
15 switches, one full shifter at H7 and four byte shifters at H6, H9, H10
and H13. The SRAMs stay at the edges. The CRC and its connection block
use ordinary standard cells. The dashed rectangle runs between the middle
and bottom rows, from (612.08, 204) to (1112.08, 284) µm. No PE slot
is reserved for CRC.

![Physical cell placement by function](GRID15_CRC_PLACEMENT.png)

## Measurements

Register-only guidance is the default for this experiment. It puts
65.1% of tracked CRC area in the strip and reduces PE area there by 89%.
Wire length grows 0.9% over the unguided layout. Holding the entire CRC
gives the cleanest outline but leaves 10,019 units of routing overflow,
9,172 on Metal3. These are single runs per setting.

| Temporarily fixed CRC cells | CRC inside | PE inside (µm²) | PE order /22 | Wire (m) | Overflow | Setup (ns) | Hold (ns) |
|---|---:|---:|---:|---:|---:|---:|---:|
| No guide | 2.5% | 10,385 | 19 | 3.108 | 0 | +1.4628 | -0.0710 |
| Registers | 65.1% | 1,167 | 20 | 3.136 | 0 | +1.9507 | -0.1020 |
| Registers + ¼ gates | 61.9% | 22 | 19 | 3.418 | 0 | +0.2215 | -0.0671 |
| Registers + ⅓ gates | 64.3% | 15 | 18 | 3.595 | 0 | -0.2179 | -0.1113 |
| Registers + ½ gates | 71.9% | 22 | 17 | 3.820 | 114 | -1.1047 | -0.0767 |
| All | 99.3% | 10 | 19 | 4.709 | 10,019 | -4.3985 | -0.1188 |

Each run starts from the same synthesized chip and floorplan. The guided
runs seed all identified CRC cells within the box and temporarily fix a
subset during global placement. All guides release before detailed
placement. The fractional variants fix all 173 registers plus a
deterministic sample of the other cells. The full guide fixes 1,586 cells.

The plots use a common set of instance names from the full guide. Of
20,826 µm² initially attributed to CRC and its taps, 19,752 µm² in
1,438 cells can be tracked by name. Area inside the box counts partial
cell overlaps. The spans are the area-weighted 5th to 95th percentiles
of cell centers on each axis. The ordering score counts the 12 horizontal
and 10 vertical PE neighbor pairs whose area centroids are in the intended
order. It does not measure equal spacing. Mesh labels are inferred from
connectivity and omit unclassified logic and newly inserted buffers.

Global routing starts directly from each clock-tree checkpoint, skipping
post-CTS timing repair for a matched comparison. Timing uses global-route
parasitics at 1.20 V, 25 °C, typical silicon and a 20 ns period. Hold
violations require repair. Detailed routing, extracted timing and physical
signoff remain open.

## Reproduction

From the repository root, use the generated cb-byte LibreLane config and
a writable private copy of the project plugins for each variant. The
optional audit writes strip-members.tsv beside the private plugin.

```sh
study=experiments/switch_grid/pe_area
python3 "$study/channel_strip.py" "$BASE" seq.json
python3 "$study/channel_strip.py" "$BASE" all.json all \
    --audit-plugin odb_mesh_regions.py "$PRIVATE/odb_mesh_regions.py"
for mode in free quarter third half
do
    python3 "$study/channel_strip.py" "$BASE" "$mode.json" "$mode"
done
```

Run Project.MeshRegions through OpenROAD.CTS from the common
Odb.AddRoutingObstructions checkpoint with each config. Run
OpenROAD.GlobalRouting from each CTS state with 48 threads. After
`estimate_parasitics -global_routing`, use `report_checks -path_delay max`
and `report_checks -path_delay min` for the worst setup and hold slack.
Pass the routed DEFs and sg13cmos5l standard-cell LEF to the plotter.

```sh
python3 "$study/strip_report.py" "$PRIVATE/strip-members.tsv" "$LEF" \
    "No CRC guide=$FREE_DEF" "Registers only=$SEQ_DEF" \
    "Full guide=$ALL_DEF" --png docs/GRID15_CRC_PLACEMENT.png
```

See [peripheral placement and dual CRC results](GRID15_CRC_ENGINES.md) for follow-up experiments.
