# Switch-local I/O on GRID15

See the [Tiny Tapeout northwest placement](NORTHWEST.md) for the pin-aware successor.

This candidate removes the event bus from all 15 PE input muxes and the
60-PE-signal output crossbar. The existing eight-pad pin selection, two-stage
synchronizers, event registers and electrical drive modes stay at the edge.
The diagram shows switch connectivity. It does not specify pad placement.

```
               1 event  1 event
                  v        v
    driver <---- L0 ----- L1 ----- T5 ----- T4 ----- S10 <--- 2 events
                  |        |        |        |        | ----> driver
                  |        |        |        |        |
    driver <---- T8 ----- L2 ----- T3 ----- S9 ----- S13 <--- 3 events
                  |        |        |        |        | ----> driver
                  |        |        |        |        |
    driver <---- S6 ----- S7 ----- T12 ---- T11 ---- T14 <--- 3 events
                  ^                                      ---> driver
               2 events
```

Each labelled site includes its switch. Each event decoder drives one
formerly grounded arrival. The west boundary's existing stream events stay
connected. Each driver reads its own site's four local signals, fourteen
arrival slots and two constants, separately for data and output enable.
Several boundary slots are still tied low. The destination pad remains
programmable. There is no extra pipeline stage. A remote PE can spend
multiple switch hops in a clock cycle.

## Routing experiment

The router holds all PE placements fixed and preserves occupied tracks,
including CRC injection and shifter return paths. It can copy an event
description to multiple decoders for fanout. It assigns the six output
drivers by backtracking and moves the complete pin control field with
each data/enable pair. Horizontal runs can turn vertically. Vertical runs
cannot turn horizontally. The input search is greedy, so failures below
are search outcomes, not proofs of architectural impossibility.

| Input access | Six east drivers | Three on each side |
|---|---:|---:|
| Original global events | 1131 | 1354 |
| Four events broadcast within each row | 998 | 1188 |
| Three events injected at each east switch | 1131 | 1312 |
| Distributed 12-event pattern above | untested | 1354 |

The final pattern uses six boundary switches for input. The first four
west-side event connections were selected after inspecting difficult
mappings including USB device and I3C. These are in-sample results.
Of 1,354 images, 1,350 program at least one extra switch selector. The
average is 12.22 and the maximum is 38. No PE was moved.
The independent symbolic decoder matched the PE, CRC, word and shifter
consumers and the multiset of enabled pad controls, data and enables
for all 1,354 images and both pin fixture sets (55 + 29). This checks
the modeled connections and does not establish every possible bitstream.

## Reproduction

Use the [same environment and production fixture directories](README.md).
Keep the local contract separate from production. Neither the selector
codes nor the placement of the event descriptions are interchangeable.

```sh
python3 local.py "$IMAGES"
python3 check_local.py "$IMAGES" "$fixtures/compiled_sw" "$fixtures/compiled_nibble_sw"
python3 test_pads.py
out="$PYTHONPATH/build/io-study/release-local"
python3 candidate.py local "$out" "$fixtures/compiled_sw" "$fixtures/compiled_nibble_sw"
unset CHIP_COMPILED CHIP_CONTRACT
python3 "$out/tools/precommit_sim.py" --jobs 4
```

Use the matching synthesized netlist when generating timing cases. All
physical timing comparisons use the same method as the [hybrid study](README.md).

## Validation

Verilator passed 52 regular and 28 split-pad pin regressions. The standard
exclusions are ethernet_tx_coded in both sets, i3c_sdr_target and
streams_rx2_32_fast12. Their images are included in the symbolic checks.
The versioned candidate's 84 hex images and reconstructed load bytes match
the vectors from the simulation run. The prototype uses the production
memory system. This experiment did not combine the extra SRAM pages with
the switch-local design.

The isolated Yosys/ABC estimate is 446,261 µm² versus 457,273 µm² in
production. The matched LibreLane synthesis result is 465,821 µm² versus
477,667 µm², a 2.48% reduction in standard-cell area before placement.

### Physical comparison

| GRID15 | Initial global wire (µm) | Repaired cells (µm²) | Configured setup (ns) | Hold (ns) | Slow pad min (ns) |
|---|---:|---:|---:|---:|---:|
| Production | 3300552 | 610811 | 1.9876 | 0.0956 | 7.6812 |
| Hybrid | 3234643 | 606948 | 1.7848 | 0.1763 | 6.4871 |
| Switch-local | 3089268 | 597308 | 0.2744 | 0.1412 | 0.2744 |

Switch-local passed all 84 configured cases after hold repair. Split-pad SWD
to uo_out[4] limits setup. I²C target read/write follows at +0.4518 ns.
Split-pad UART trio limits hold. The initial global route reported no
overflow. After repair both supply grids passed connectivity checks.

The 6.40% wire and 2.21% repaired cell savings are relative to production.
The fixed floorplan and SRAM sizes do not shrink. Unrestricted slow setup
and output slack remain negative at −11.0862 and −10.1109 ns respectively.
These measured cases do not bound arbitrary configurations. Prioritize
shorter output paths in driver assignment, then check detailed routing
and extracted timing before changing the default. DRC and LVS are open.
