# Timer and counter PE

Edit `events.py` and `spec.py`, then use `make timer-rtl timer-check`
from the root in the [shared PEak environment](../shifter/README.md#regeneration).
Normal builds read only `src/timer_pe.v`. The frozen original in
`formal/timer_pe/original.v.ref` is a verification input.

## Event and data paths

The PEak family in `events.py` decodes eight actions from the mode, three
fabric inputs, and four state predicates. The Python specialization is
checked for all 1,024 inputs. The complete transition in `spec.py` uses
this decoder for both Python execution and hardware generation. Its
`cycle` helper takes integer inputs and returns the next register values
and the combinational configured flag sampled before the edge.

`lower.py` elaborates the transition with Magma, turns two-entry array
lookups into Comb muxes and closes the feedback loop with synchronous
CIRCT Seq registers. The only Verilog template, `ports.v.in`, declares
the public interface. The wrapper connects parameters and exposes state
for formal verification. The checked-in cores cover the chip (W=16) and
formal harnesses (W=8). For an additional width, use the PEak Python
interpreter to run `architecture/timer/generate.py --width 12`, for example.
The normal generation target restores the standard widths.

The datapath selects the operand before a single
decrementer, saturates counter updates at zero, and uses a common expiry
path for normal and resynchronized ticks. An edge cannot suppress a tick
already due. A simultaneous correction sets the next countdown even if a
pending shadow write is committed. The chip uses LIVE=0, so only counter
limits can be written while running. The generic LIVE=1 timer retains
its shadow registers. No port, latency, or host bit assignment changed.

Timer modes 0–3 use aux for hold, event counting, elapsed-time capture
and cyclic correction respectively. A late edge beyond half a period
targets the following sample. The widened sum retains carry through
the jump limit and saturation. Counter modes 4–7 count all steps, runs
of ones, runs of zeros and runs of equal bits. Clear wins over a step.
Bits 3–7 must be zero for configured to assert.

## Physical choices

The default and GDS profile retain seven full 16-bit units. Define
`MIXED_TIMERS` for this optional layout. The physical specialization is
fixed at synthesis and cannot be changed with a host write.

| RESYNC | Cells in mixed grid | Phase adjustment |
|---|---|---|
| 0 | 3, 4 | None |
| 1 | 8, 11, 14 | Unlimited only |
| 2 | 5, 12 | Unlimited or bounded by mode bits 15–8 |

Edit `contract.py` for the physical layout and placement requirement.
Run `make timer-profile` to update the mesh and, when checked out next
to this repository, the compiler's standalone hardware contract.
`make timer-check` checks both artifacts for drift. A standalone RTL
checkout checks the mesh only.

Compile mixed-grid programs with the sibling compiler target
`mesh_3x5_edgeio_d_mixed`, followed by normal switch translation and
cascade conversion. The window intermediate retains its rev D identifier.
The compiler limits candidate cells, checks capacity and checks the final
binding. The host bitstream has no profile identifier. A generic image
can require unsupported hardware, so check imported images before use.
The pin test loader checks this when MIXED_TIMERS=1.

Run `make cascade-check MIXED_TIMERS=1` for the structural check and
`make -C test SIM=verilator LUT_CASCADE=1 MIXED_TIMERS=1` for chip tests.
Omit MIXED_TIMERS for full timers. Run `make timer-equiv` for the 16-bit
state and output proof. It proves reset and one-step preservation for
both LIVE settings at each capability. Only supported mode words are
admitted for restricted units. The independent 8-bit reference properties
and mutation checks run with `make -C formal timer_pe timer_pe-mutations`.
Run `make timer-differential` with Icarus Verilog on PATH to compare the
Python model against every generated register and the configured flag for
500 seeded cycles at each width.

## Measurements

Yosys 0.67+111 and IHP sg13cmos5l typical 1.20 V 25 C mapping, before
placement. The isolated slack uses OpenSTA at 1.08 V 125 C, a 20 ns clock,
ideal clocks and register endpoints. The whole-chip comparison uses
Slang with LUT_CASCADE, matching shifter and CRC implementations, the
same cell library and two SRAM black boxes. SRAM area is excluded.

| Layout | Seven isolated tiles, µm² | Whole chip, µm² | Worst isolated slack, ns |
|---|---:|---:|---:|
| Original | 129,475 | 435,186 | 10.326 |
| Generated full | 117,636 | 430,365 | 10.705 |
| Generated mixed | 94,463 | 406,311 | 10.705 |

The mixed total uses a basic corner and edge, two full edges and an
unlimited corner, edge and interior. The slack column uses only those
actual placements. Whole-chip optimization changes the amount of logic
shared or pruned. The separate area columns cannot be added together.
For tile measurements use [the synthesis study](../../experiments/switch_grid/pe_area/README.md).
These results do not establish post-route timing.

## Workloads

* Both layouts passed 52 standard and 28 split-pad precommit programs.
  The static audit covers all 84 cascade images, including images outside
  the fast regression.
* The compiler now counts counters against shared timer capacity. The
  existing LUT implementation handles short delays when the timer grid
  fills. In combos3, 881 of 1,000 unedited sources mapped and packed into
  cascade logic. The previous 657 switch images were byte-identical.
  The 119 remaining designs need five or six shifters. This benchmark
  uses no phase correction.
* All 224 newly mapped programs passed SPI exchange on the mixed RTL mesh
  at host delays of 0 and 997 clocks. Of those, 186 passed the complete
  pin suite. The other 38 reported host receive-register overruns in the
  concurrent serial test. The host service policy was unchanged.
* For phase coverage, the USB device, USB device IN, USB device RX and
  Ethernet RX examples were rebuilt with both pin assignments. Each
  passed pin simulation on the mixed grid. Constraining the compiler to
  four phase-capable cells by removing phase correction at cell 14
  also passed these eight runs on the five-capable grid. The saved USB
  device IN images in both pin modes would need remapping for that change.
