# Generic 3x6 resource screen

## Scope

This is a matched compiler and synthesis screen of the older `GROUP=2`
window-switch RTL, not a candidate-4-native expansion. Both RTL screens use
commit `61db0c0` as their base. The 3x6 experiment adds a column, two
 timer/counter resources and an IO resource, expands the host/config IDs, and
keeps the four shifters at cells 8, 10, 13 and 14 so the current four-bit
word-network endpoint fields can represent every shifter. The intended ten
2x2 windows and 48 directed tracks are packed into the RTL `GCELLS` constant.
The first hand-packed value was wrong; the corrected value is in the isolated
worktree `/tmp/protocol-emulator-fabric3x6-param/src/project.v`.

## Results

| Evidence | Matched 3x5 control | 3x6 candidate |
|---|---:|---:|
| Mapped programs | — | 911 / 1,030 |
| Singles mapped | — | 30 / 30 |
| Resource failures | — | 119 |
| Routing failures | — | 0 |
| IHP typical liberty cell area | 391,346.991 µm² | 449,896.545 µm² |
| Sequential cell area | 91,462.090 µm² | 104,787.043 µm² |

The mapped-area delta is **+58,549.554 µm² (+14.96%)** under the same Yosys
and IHP typical-liberty script. SRAM macro area is not included: the macro
black box reports unknown area in both logs. This is a synthesis estimate; it
does not include placement, clock-tree, filler/tap/antenna cells, routing,
congestion, timing repair or signoff.

All 119 unmapped stress programs are resource-limited by shifter demand:
50 need five shifters, 11 need six, and 58 need five shifters plus four logic
cells. These categories reconcile to 119. The target maps without routing
failures. The input corpus is 1,000 generated combinations (seed 13) plus 30
single programs; it is a capacity stress set, not a product requirements
suite.

The corrected RTL passes `chip-synth-check` (zero loops and zero other
problems) and `make synth-check`. The matching PDK-liberty mapped synthesis
screens use Yosys 0.67+111 and `sg13cmos5l_stdcell_typ_1p20V_25C.lib`; complete
logs are included here. The mapping script is
[`map_3x6_abi.py`](../../../../protocol-emulator-compiler/experiments/arch_study/map_3x6_abi.py).

## Conclusion and next gate

The resource mix improves stress mapping over candidate 4's 379/1,030 to
911/1,030, with an estimated +14.96% standard-cell area against this older
3x5 control. It is not evidence that a candidate-4-native 3x6 design fits the
current fabric surface. The six-column floorplan, SRAM-edge channels,
per-layer congestion, timing, candidate-4 RTL, gate-level behavior and
manufacturing checks remain unmeasured. The next useful physical experiment
must implement this resource mix in candidate-4 RTL and compare it with the
candidate-4 baseline under identical floorplan constraints and signoff gates.

## Artifact files

- [`map_results.json`](map_results.json): per-program ABI-compatible placement,
routing and failure classification.
- [`3x6-mapped-area.log`](3x6-mapped-area.log): 3x6 mapped-cell area screen.
- [`3x5-control-mapped-area.log`](3x5-control-mapped-area.log): matched 3x5
  control area screen.
- [`map_area.ys`](map_area.ys): shared synthesis script.
