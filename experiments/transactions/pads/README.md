# GRID15 pin routing

See the [switch-local experiment](LOCAL.md) for a follow-up with both directions attached to boundary switches.

Advance **hybrid** to detailed routing. Keep the current production contract until
the compiler can encode the new selectors and reject impossible placements.
The candidate uses the same 8,848 bits with different meanings. Never send a
legacy image directly to this RTL.

    synchronized pin events ───────────────► all three PE rows
    row 0 ──► one local selector ─┐
    row 1 ──► one local selector ─┤
    row 2 ──► one local selector ─┼─► six signals + 0/1 ─► six data muxes
    all rows ► three selectors ───┘                     └► six OE muxes

Inputs retain global reach. Of 1,354 images, 1,084 use the same event in
multiple rows and 166 request more than four events in one row. A four-event
row limit would require remapping. Hybrid adds no cycles and uses no new
switch tracks. It supports six distinct dynamic output sources, at most four
from any one row. Two rows together can use at most five. The packer checks
the full assignment, including independent enables.

## Results

All four candidates encoded 1,354/1,354 images and passed 52 regular and 28
split-pad pin simulations each. The standard suite excludes ethernet_tx_coded
(both modes), i3c_sdr_target and streams_rx2_32_fast12. Timing covers all 84.
The SAT proof checks combinational selectors. The image audit separately
checks source identity and switch use.

Matched SG13CMOS5L production floorplan through initial global routing.
Areas in µm² exclude SRAM. Wire lengths in µm. Setup and hold are worst
configured clock slacks in ns over fast, typical and slow corners.

| Output network | Synthesis | After CTS | Wire | Setup | Hold |
|---|---:|---:|---:|---:|---:|
| Production | 477667 | 543108 | 3300552 | 2.0712 | −0.1205 |
| Six global selectors | 476760 | 541526 | 3221834 | −0.2804 | −0.1284 |
| Perimeter | 474803 | 539113 | 3217608 | 3.0714 | −0.1347 |
| Hybrid | 473939 | 539229 | 3234643 | 1.7931 | −0.1521 |
| Paired enables | 477802 | 542736 | 3244492 | 2.3732 | −0.1534 |

Six global selectors missed setup in four images. Paired enables saved little
and constrain future pin assignments. Direct perimeter taps fit 522 images.
Adding vertical routing reached 1,347, overlapping taps reached 1,352 and
the final side taps reached all 1,354. This consumed 1,198 additional switch
selections across 891 images, preserving previously occupied tracks.

### After identical hold repair and incremental global routing

| Design | Cell area | Setup | Hold | Slow output minimum | Passing clock cases |
|---|---:|---:|---:|---:|---:|
| Production | 610811 | 1.9876 | 0.0956 | 7.6812 | 84/84 |
| Hybrid | 606948 | 1.7848 | 0.1763 | 6.4871 | 84/84 |
| Perimeter | 605852 | 3.2022 | −0.0406 | 4.7321 | 0/84 |

Hybrid saves 0.63% in cell area and 2.0% in initial wire length. USB device
in split mode sets its setup limit. Without image constraints the slow output
minimum is +5.4583 ns for hybrid and −11.0030 ns for perimeter. Unrestricted
clock setup remains negative even for production (−9.8141 ns, hybrid
−10.5969 ns). These are estimated parasitics. Hybrid passed supply connectivity
checks. Detailed routing, extracted timing, DRC and LVS remain open.

Separately, hybrid and perimeter each passed the [memory prototype](../memory/README.md)
pin tests with selectable TX and two secondary SRAM pages. Each passed 11
triple-UART cases, six migrated SPI/UART cases and one triple 256-byte burst.
The physical measurements above exclude those memory changes.

## Reproduce

From this directory in the chip tool environment, set IMAGES to the directory
of 1,354 compiled hex files. Use a fresh destination under the checkout.

```sh
export PYTHONPATH=$(realpath ../../..)
python3 study.py "$IMAGES"
python3 verify.py "$IMAGES"
python3 test_pads.py
yosys -p 'read_verilog -formal -sv select.v proof.sv; prep -flatten -top proof; chformal -lower; sat -verify -prove-asserts'
out="$PYTHONPATH/build/io-study/release-hybrid"
fixtures=../../grid_fabric/reorg/grid15
python3 candidate.py hybrid "$out" "$fixtures/compiled_sw" "$fixtures/compiled_nibble_sw"
python3 "$out/tools/precommit_sim.py" --jobs 4
```

Use shared, pairs or border for the other designs. For the combined experiment,
generate the memory prototype first and pass --pages with its own fixtures.
The package validates source contracts, reset and release writes, configuration
length and load bytes before publishing a versioned directory.

Run the same LibreLane floorplan through global routing for each package.
From its run directory use `python3 "$pads/cases.py" "$out" "$netlist"` with
pads pointing here and netlist pointing to that design's synthesized Verilog.
Use LibreLane's OpenROAD environment with RSZ_ENV pointing to the resizer
environment file and CHECK_ODB pointing to the global route database.
For repair, run the initialization of replay.tcl through estimate_parasitics
then source repair.tcl and cells.tcl. Set CHECK_ODB to repaired.odb and run
replay.tcl in a fresh process. Pass its log to timing.py. The parser requires
84 unique cases with six clock reports and three output groups each.
