# DMA placement on the switch grid

This experiment replays the [31f0760 CI checkpoint](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/48991113281) before the local logic-cell changes. All variants use the same netlist, clock target (20 ns), SRAM locations and routing obstructions. The production service zone seeds both DMA engines, then lets global placement move them freely. The experiment holds selected sequential cells during global placement and releases them for legalization.

## How to read the results

* PE ρ is the Spearman correlation from `tools/locality/measure.py` over all 105 pairs of 15 PEs. Higher is better. Neighbor distance measures physical separation of logical neighbors. Switch offset measures displacement from the local PE centers using `shade.py` across eight switches.
* DMA columns count distinct flip-flops driving named reader and writer nets with origins in the bottom service strip (x 420–1320, y 4–124 µm). This tracks 59 and 65 registers consistently. It excludes arbitration, unnamed flops and combinational logic. A register in the strip can still be outside its assigned half.
* Overflow is the final total overflow in the **first** global routing step. Wire length is the global route estimate. Setup and hold are slow and fast corner slacks using global routing parasitics before timing repair. Negative slack is a violation at this stage. These numbers cannot establish signoff timing or detailed routability.

## Variants

`ctl` is the original config. `split` holds sequential cells in the two reader/writer groups in x 420–710 and 1030–1320 µm, respectively. `reverse` swaps sides. `shared` puts both in one box. `near` moves the boxes inward and `compact` narrows them. `aligned` changes the first row inset from 450 to 160 µm. `fifo` restricts the split anchors to FIFOs.

Numbered variants add up to the indicated number of temporary anchors **per PE**, selected with a fixed random seed. The a and l families hold both DMA groups with first row insets of 450 and 160 µm. f12 holds both groups with free pin logic and zero left inset. Other f variants hold FIFO cells only, s only seeds DMA, and c holds matching count, pointer and inflight state. These use 160 µm except fa24 at 450 µm. See `sweep.py` for exact regexes and boxes.

## Replay

1. Restore the CI run and its PDK and project mounts in a sandbox with the original flow-ready config. Use LibreLane 3.1.0.dev3. Generate variants with `python3 sweep.py BASE_CONFIG OUT_DIR` and put the desired configs alongside the original in src. Five additional configs were screened at placement only.
2. For PE anchors apply `patch -p1 < guided.patch` in a sandbox copy of the plugin directory containing odb_mesh_regions.py. Put that directory on the container PYTHONPATH.
3. Run the project flow for each config with a unique run tag, using `--from Project.MeshRegions --to OpenROAD.GlobalRouting --with-initial-state runs/wokwi/24-odb-addroutingobstructions/state_out.json` with an absolute container path to the state.
4. Run `python3 score.py RUN_DIR 22 RESULTS_DIR TECH.lef STDCELL.lef` for the summary and map. Use 20 for post-CTS placement. Supply all applicable technology and standard-cell LEFs.
5. Copy rsta.sh and route_sta.tcl to the sandbox root. Export PDK_ROOT and LIBRELANE_IMAGE pointing to the IHP PDK parent and Apptainer image. Run `bash rsta.sh TAG 22` from there. Check for global routing RC and all six checks across three corners in TAG-22.sta. The script assumes the CI container paths and the stage numbering of this replay.

## Results

Keep the existing defaults. The FIFO variant warrants detailed routing. No completed layout reached ρ ≥ 0.70 while matching control overflow. The least congested layout meeting that correlation target was f12, which also changes pin placement and the first row inset. In split, f12 and l48 all 59 and 65 registers were inside their respective boxes at global routing.

### After global-route timing repair (stage 28)

| Layout | PE ρ | Mean/max switch offset µm | DMA in assigned boxes | Last overflow | Slow setup ns | Fast hold ns |
|---|---:|---:|---:|---:|---:|---:|
| ctl | 0.5012 | 131/161 | 0 + 0 | 139 | +1.3465 | +0.1568 |
| fifo | 0.5476 | 110/180 | 32 + 32 | 118 | +1.8437 | +0.1640 |

The maximum switch displacement worsened even though the mean improved. Both runs had residual congestion and missing-route warnings during repair. The control also logged incomplete setup repair. The slacks above are independent estimates from the saved stage 28 ODB using the same script as stage 22. Full extraction and detailed routing remain unverified.

### First global route (stage 22)

Twenty runs completed this step. Dashes mark three runs that reached the 40-minute job limit. Their placement columns use the post-CTS DEF (stage 20).

| Layout | PE ρ | Purity | Neighbor µm | Switch mean/max µm | DMA 1 / 59 | DMA 2 / 65 | Overflow | Wire m | Setup ns | Hold ns |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ctl | 0.5023 | 0.8903 | 378 | 138/186 | 0 | 0 | 128 | 3.579 | -2.3324 | 0.2304 |
| split | 0.4985 | 0.8984 | 406 | 63/112 | 59 | 65 | 250 | 3.812 | -2.3185 | 0.2102 |
| reverse | 0.4829 | 0.8952 | 425 | 70/130 | 59 | 65 | 321 | 3.828 | -1.7661 | 0.1758 |
| shared | 0.4875 | 0.8963 | 432 | 70/140 | 59 | 65 | 745 | 3.882 | -1.6242 | 0.1973 |
| near | 0.5212 | 0.8962 | 409 | 68/132 | 59 | 65 | 261 | 3.74 | -1.1352 | 0.1978 |
| fifo | 0.5463 | 0.8913 | 373 | 116/194 | 32 | 32 | 106 | 3.547 | -1.3397 | 0.2214 |
| compact | 0.4957 | 0.8967 | 406 | 59/107 | 59 | 65 | 303 | 3.808 | -2.0402 | 0.2046 |
| aligned | 0.5145 | 0.8903 | 404 | 71/126 | 59 | 65 | 229 | 3.761 | -0.9632 | -0.0295 |
| l36 | 0.7626 | 0.8898 | 311 | 55/127 | 59 | 65 | 2050 | 4.455 | -1.0159 | 0.1974 |
| l24 | 0.7257 | 0.8854 | 323 | 69/106 | 59 | 65 | 935 | 4.287 | -2.1471 | 0.1922 |
| a24 | 0.6976 | 0.8801 | 328 | 58/90 | 59 | 65 | 1656 | 4.283 | -1.8681 | 0.1523 |
| a36 | 0.7205 | 0.8929 | 324 | 52/102 | 59 | 65 | 3024 | 4.48 | -3.0234 | 0.1730 |
| l48 | 0.7634 | 0.8951 | 312 | 43/82 | 59 | 65 | 3751 | 4.648 | -1.2606 | 0.1490 |
| f12 | 0.7464 | 0.885 | 324 | 79/155 | 59 | 65 | 428 | 3.739 | -1.1162 | 0.0779 |
| a12 | 0.65 | 0.8859 | 352 | 63/90 | 59 | 65 | 855 | 4.081 | -2.0829 | 0.1640 |
| f24 | 0.7103 | 0.8816 | 337 | 69/91 | 40 | 43 | 1172 | 4.26 | -1.7966 | 0.1169 |
| f36 | 0.7503 | 0.8968 | 323 | 64/195 | 36 | 34 | 2363 | 4.459 | -2.4870 | 0.1652 |
| f48 | 0.7571 | 0.8886 | 315 | 41/60 | 42 | 47 | — | — | — | — |
| fa24 | 0.6739 | 0.8819 | 349 | 55/80 | 39 | 34 | 904 | 4.126 | -1.6969 | 0.1946 |
| s36 | 0.7557 | 0.9054 | 329 | 71/136 | 34 | 17 | 2486 | 4.424 | -3.4358 | 0.1911 |
| s48 | 0.7393 | 0.8885 | 316 | 49/95 | 47 | 12 | — | — | — | — |
| c36 | 0.7577 | 0.8948 | 313 | 47/95 | 59 | 64 | 1520 | 4.482 | -1.4029 | 0.1623 |
| c48 | 0.7616 | 0.8933 | 312 | 38/85 | 59 | 65 | — | — | — | — |

## Repair follow-up

Slurm jobs 3104788 and 3104846 exhausted their 59-minute allocations. Only ctl and fifo saved stage 28. The last completed checkpoints for split, reverse, near, compact and aligned were stage 26. Shared and the seven numbered full-DMA variants stopped after stage 23. No final repair slack is available for those 13 variants.

At stage 22 the earlier single-channel zpinw replay scored 0.637 with 346 µm neighbor spacing. The dual-channel control scored 0.502 with 378 µm spacing. The comparison includes a pin-zone and top-row inset change alongside the DMA and arbitration changes. In zpinw the top row progressed left to right from x 566 to 1566 µm at y 593–612 µm. In the dual-channel control PE03 sits at (1597, 587) and PE04 folds below it to (1479, 444). Moving both DMA groups to the perimeter alone gave 0.499. A useful next comparison would keep symmetric FIFO anchors and vary only a few top-row guides while preserving SRAM clearance.

See [switch spacing and compressed dual-DMA trials](SWITCHES.md) for the follow-up.
