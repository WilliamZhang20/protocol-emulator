# Recovering switch spacing with two DMA channels

## Historical comparison

These measurements use the first global route in each archived CI run (stage 46), before repair. The corresponding step in the replays below is stage 22.

| CI commit | Change | PE ρ | Mean / max switch offset µm | Overflow |
|---|---|---:|---:|---:|
| [79f58f2](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/48849430585) | One TX/RX pair, no placement zones | 0.710 | 76 / 157 | 108 |
| [7b4ed2f](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/48939499751) | Two pairs, support zones | 0.541 | 142 / 215 | 633 |
| [31f0760](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/48991113281) | Shifted pin anchors away from SRAM | 0.502 | 138 / 186 | 128 |

The earlier zpinw replay (ρ 0.637) already had the support zones from 4ccc788. The last successful CI run before DMA2 used different placement rules. Restoring the pre-zone rules with two DMA channels gives 0.604. This recovers some of the regression. DMA2 added arbitration and connectivity as well as cells, and the evidence does not isolate which netlist changes account for the rest.

The switch registers were already temporarily anchored. The change to PE slots also moved their targets. The original switch row spans were 1005 and 985 µm, with 239 µm vertical separation. At 31f0760 these fell to 779 and 916 µm with 170 µm separation. The span is the x distance from the first to last switch in each row. Separation is the difference of mean y coordinates. Offset measures displacement from the centroid of the four adjacent PEs. A small offset alone can hide a collapsed grid.

## Synthesis

| Design | Mapped instances | Synthesized area µm² |
|---|---:|---:|
| 79f58f2 | 36,286 | 494,458 |
| 31f0760 | 37,757 | 513,763 |
| Dual DMA with COMPACT_LOGIC | 36,979 | 506,164 |

The packed build used e6e9f42 with only logic_pe.v differing from the 31f0760 Verilog inputs. The 7,599 µm² saving recovers 39% of the 19,305 µm² increase. This measures synthesis area, not die size. Packed LUTs require the matching image converter. No DMA RTL was removed or changed.

## Reproduction and interpretation

Use the [replay steps](README.md#replay), applying restore.patch after guided.patch in the sandbox. All variants retain switch sequential anchors through global placement. Generate the FIFO config first with sweep.py, then run restore.py, geometry.py and refine.py with the config directory as their argument. Reference replays start with the stage 24 CI checkpoint. For packed runs, set VERILOG_DEFINES to include COMPACT_LOGIC and regenerate the starting checkpoint through Odb.AddRoutingObstructions from the packed RTL. All other placement steps are identical.

* **restore.py** uses the FIFO setup with a 300 µm first row inset. oldslot keeps automatic junctions, oldsw restores zpinw targets, and spread widens and separates the rows. The suffix end guides PEs 3 and 4, top guides the first row, and edge guides the six outer-column PEs.
* **geometry.py** tests the original placement rules without zones (native). Other cases use the eight explicit switch targets from the 79f58f2 placement log with symmetric FIFO anchors. band keeps the 300/124 µm insets. fixed removes the insets, light also frees the pin anchors, and ends adds six guides per outer-column PE.
* **refine.py** starts from light. six and ten guide all PEs. bend guides the outer columns plus PEs 3 and 8. rows and endsplus use a 60 µm bottom inset with all PEs or the bend subset respectively.

These are single placement runs. DMA counts cover only the 124 named registers in the service strip. Freeing pin anchors can allow support logic to migrate into the fabric. Setup and hold are estimated slow and fast corner slacks in ns before repair. Residual overflow and negative slack require further work. The common flow reports the SRAM power grid warning before the project stripe extension. Final power connectivity, detailed route, signoff timing and GDS were not tested in these trials.

## First global route

| LUT | Case | PE ρ | Mean / max µm | Row spans µm | Separation µm | DMA | Overflow | Wire m | Setup ns | Hold ns |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Std | oldslot | 0.5631 | 122 / 189 | 857 / 937 | 168 | 64 | 124 | 3.604 | -1.6033 | 0.1980 |
| Std | oldsw | 0.5623 | 123 / 193 | 881 / 934 | 164 | 64 | 122 | 3.647 | -2.0721 | 0.2189 |
| Std | oldend | 0.6172 | 110 / 173 | 892 / 928 | 168 | 64 | 128 | 3.647 | -0.2106 | 0.1689 |
| Std | oldtop | 0.6089 | 113 / 204 | 896 / 965 | 174 | 64 | 300 | 3.774 | -1.9627 | 0.2211 |
| Std | oldedge | 0.5557 | 88 / 127 | 898 / 905 | 172 | 64 | 176 | 3.744 | -1.9462 | 0.0973 |
| Std | spread | 0.5649 | 120 / 194 | 956 / 1013 | 204 | 64 | 135 | 3.611 | -1.2730 | 0.1991 |
| Std | spedge | 0.5516 | 100 / 153 | 865 / 1006 | 208 | 64 | 168 | 3.746 | -2.1923 | 0.1630 |
| Std | sptop | 0.5776 | 118 / 204 | 970 / 1030 | 206 | 64 | 193 | 3.8 | -2.0042 | 0.1514 |
| Std | native | 0.6038 | 100 / 213 | 1014 / 972 | 230 | 0 | 160 | 3.452 | -2.6719 | 0.2257 |
| Std | band | 0.5288 | 118 / 262 | 987 / 949 | 225 | 64 | 138 | 3.662 | -2.3676 | 0.2046 |
| Std | fixed | 0.5095 | 143 / 301 | 985 / 896 | 220 | 64 | 271 | 3.646 | -0.9372 | 0.2288 |
| Std | light | 0.4868 | 120 / 217 | 980 / 1000 | 222 | 79 | 176 | 3.456 | -1.1874 | 0.2411 |
| Std | ends | 0.6753 | 83 / 154 | 991 / 994 | 238 | 81 | 176 | 3.442 | -2.4423 | 0.1756 |
| Std | bend | 0.6845 | 88 / 200 | 978 / 995 | 242 | 84 | 174 | 3.449 | -0.5201 | 0.1731 |
| Std | endsplus | 0.7622 | 89 / 176 | 944 / 1009 | 236 | 96 | 378 | 3.628 | -1.6099 | 0.1854 |
| Packed | native | 0.6 | 109 / 174 | 1002 / 952 | 224 | 0 | 18 | 3.319 | -1.8216 | -0.0336 |
| Packed | band | 0.5454 | 122 / 231 | 990 / 904 | 215 | 64 | 58 | 3.646 | -2.5902 | 0.2157 |
| Packed | fixed | 0.5198 | 137 / 276 | 992 / 868 | 207 | 64 | 401 | 3.764 | -0.3758 | 0.1276 |
| Packed | light | 0.5024 | 126 / 268 | 955 / 949 | 212 | 87 | 33 | 3.331 | -0.6895 | -0.0589 |
| Packed | ends | 0.581 | 111 / 206 | 983 / 958 | 224 | 89 | 45 | 3.348 | -1.4316 | -0.0342 |
| Packed | six | 0.7341 | 106 / 172 | 983 / 976 | 226 | 99 | 236 | 3.543 | -0.5183 | 0.1447 |
| Packed | ten | 0.7598 | 83 / 176 | 1027 / 986 | 234 | 96 | 65 | 3.503 | -1.7787 | 0.2167 |
| Packed | bend | 0.6494 | 105 / 202 | 996 / 982 | 224 | 87 | 49 | 3.439 | -0.6456 | 0.1788 |
| Packed | rows | 0.7461 | 98 / 162 | 1001 / 975 | 229 | 97 | 127 | 3.606 | -0.2859 | -0.0571 |
| Packed | endsplus | 0.6893 | 98 / 174 | 992 / 954 | 218 | 93 | 87 | 3.44 | -2.3389 | 0.2455 |
| Packed | corner | 0.6797 | 89 / 172 | 1037 / 870 | 242 | 64 | 371 | 4.092 | -1.4097 | 0.0106 |
| Packed | rim | 0.6574 | 85 / 133 | 1030 / 926 | 236 | 64 | 2072 | 4.114 | -2.1075 | 0.1279 |
| Packed | wide | 0.6793 | 74 / 118 | 1031 / 925 | 228 | 64 | 5346 | 4.287 | -2.0712 | 0.1737 |
| Packed | long | 0.7157 | 94 / 154 | 1009 / 866 | 212 | 66 | 4738 | 4.386 | -1.5635 | 0.1990 |

## Pin placement and decision

The packed ten-guide case restores switch spacing and improves PE correlation while reducing initial overflow to 65. It leaves just 23 of 95 tracked pin-side registers in their original corner, versus 95 in the dual-DMA control. Of 124 tracked DMA registers, 96 land in the service strip and 78 in their respective channel boxes. Switch 6 is still 176 µm from the center of its PEs.

Run pins.py after refine.py on the packed configs to reproduce corner, rim, wide and long. They vary only the pin zone relative to ten. All four hold 355 pin-side sequential cells during placement and retain 95 of 95 named registers within the assigned rectangle after global routing. Use pin_counts.py with run directories to check this subset. The corner case alone raises overflow from 65 to 371. The other three trade the corner for successively longer top strips and all exceed 2,000 overflow.

Keep both DMA channels for now. The ten-guide result establishes feasibility for grid spacing at global route. It misses the service-logic placement goal and needs timing repair. A useful next experiment is to separate actual edge I/O from host decode and configuration logic and apply different placement weights to each group. No default change is recommended from these results.
