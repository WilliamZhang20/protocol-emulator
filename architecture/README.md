# GRID12 architecture

Start with [the 3 × 4 grid](mesh/fabric.py). Each of its four logic,
four timer and four serial sites has a local switch. Protocol pins stay in
the upper-left corner. SRAM and integrity units sit on the two sides.

| Directory | What it owns |
|---|---|
| [mesh](mesh/) | Array wiring, switch tracks, PE connection blocks and service taps |
| [io](io/) | External pads, GPIO events, host commands, packet checks and link state |
| [programming](programming/) | Boot image, instruction refill and island links |
| [timer_pe](timer_pe/execute.py) | Counters, intervals, timeouts and phase correction |
| [serial_pe](serial_pe/execute.py) | Frame admission, line coding, shifting and sampling |
| [sequencer](sequencer/) | Shared four-row instruction fetch, paging and writeback for T and S |
| [logic_pe](logic_pe/) | LUTs and registered feedback |
| [crc](crc/) | Island integrity units and stream checksum |
| [memory](memory/) | SRAM arbitration, bank ports, DMA channels and packet descriptors |
| [primitives](primitives/) | Shared PEak register and mux helpers |
| [sg13g2](sg13g2/) | Foundry cells and SRAM bindings |
| [placement](placement/README.md) | Grid anchors, placement checks and routing measurements |
| [verification](verification/README.md) | Model tests, formal proofs, RTL benches and test vectors |

## Where to start

- [Top-level wiring](project.v.in) connects the host, reset and pads.
  [Fabric integration](temporal_soc.v.in) connects the array, memory, I/O and integrity units.
- [Programming](programming/README.md) covers reset, boot and instruction refill.
  The [byte map](programming/address_map.md) lists site and peripheral fields.
- [Logic PE](logic_pe/README.md) walks through a two-cycle LUT program.
  [The timer and serial guide](sequencer/README.md) explains fetch and writeback.
- [SRAM and DMA](memory/README.md) describes the two edge ports.
  [Integrity](crc/temporal.md) covers the two island units.
- [Placement](placement/README.md) includes the [measured grid](placement/grid12.svg).
  [History](HISTORY.md) records previous designs.

## Follow one clock edge

- [Logic](logic_pe/tile.py) owns eight LUT registers and four host flags.
- [Timer and serial](sequencer/execute.py) share one instruction format and a
  [register layout](sequencer/registers.py). Read [the cycle guide](sequencer/README.md)
  for the order of fetch, execution and writeback.
- [Host link](io/link.py) samples the pins, retains stalled commands and
  updates the address and memory transaction registers.
- [Refill](programming/refill.py) tracks each island's cursor, outstanding read and
  five-byte write. The [PE fence](sequencer/paging.py) stalls a branch into an
  incomplete half.
- [DMA channels](memory/channel.py) track FIFO occupancy and outstanding reads.
  [Segment cursors](memory/segments.py) split transfers at bank boundaries.
- [Integrity units](crc/temporal.py) retain the accumulator, PC and pending
  result. The [stream engine](crc/stream.py) handles byte framing and trailers.

For each clocked model, one call returns the outputs visible before the edge
and commits the next state. See the [PE](verification/check_cycles.py) and
[controller](verification/check_controllers.py) tests for multi-cycle examples.
The [register helper](primitives/registers.py) allocates storage in the model's constructor.
Only the synthesis and proof adapters inject an arbitrary current value.
The wrappers connect the physical clock, storage arrays and configuration
latches. A combinational kernel has no clock of its own.

[Transition adapters](primitives/transition.py) derive their input ports from
the model's PEak signature. Use `state_step` for a single state word or
`adapter` to expose multiple registers. The [lowerer](peak_lower.py) preserves
`@name_outputs` ports. The logic tile exposes `next_q`, `outputs` and `next_h`.
The sequencer exports `next_state`, handoff signals and individual observation
ports. Its [observation list](sequencer/execute.py) also generates the local
probe wires. Only the adapter touches PEak signature internals.

Define register fields once in a [Layout](primitives/registers.py), low bit
first. The [wrapper generator](primitives/wrappers.py) uses those names and
widths to emit the register wiring. Each block owns its `wrapper.py` for
specialized wiring. See [sequencer](sequencer/wrapper.py), [DMA](memory/wrapper.py),
[host](io/wrapper.py), [mesh](mesh/wrapper.py) and [CRC](crc/wrapper.py).
The generator binds kernels by port name. Keep SRAM ports, configuration latches
and the SG13G2 serial counter reset mask in their structural templates.
The DMA [reader](memory/reader.v.in) and [writer](memory/writer.v.in) share
[control wiring](memory/channel.v.in). Their FIFO ports and assertions stay
in the individual templates. Generation rejects missing or unused template fields.

The optional [kernel registry](sg13g2/kernels.py) is empty by default.
An entry maps a module name to an architecture-relative SV file. Generation
lowers the override to Verilog, checks positional ports and proves every
output against the PEak-generated reference with Yosys SAT. A failed check
stops generation. Only generated `.v` files enter the submission manifest.

## GRID12 hardware blocks

| Hardware | Design source | RTL integration |
|---|---|---|
| Top-level wiring | [Tiny Tapeout wrapper](project.v.in), [fabric and peripherals](temporal_soc.v.in) | [Project](../src/project.v), [GRID12 SoC](../src/temporal_soc.v) |
| Packet path | [Serial framing](serial_pe/framing.py), [receive checks](io/packet_policy.py), [DMA descriptors](memory/descriptors.py) | [Packet policy](../src/packet_policy.v), [GRID12 SoC](../src/temporal_soc.v) |
| Host interface | [Link](io/link.py), [commands](io/command.py), [capture](io/capture.py) | [Host](../src/host_interface.v) |
| External I/O | [Pad multiplexing](io/pads.py), [GPIO drivers](io/gpio.py), [event inputs](io/datapath.py) | [Edge I/O](../src/edge_io.v) |
| Configuration | [Stream loader](programming/README.md), [write staging](programming/stage.py) | [Generated loader](../src/grid12_loader.v) |
| Array and site roles | [Fabric layout](mesh/fabric.py), [feedback](mesh/feedback.py), [ports](mesh/ports.py) | [Array](../src/temporal_array.v) |
| Logic PE | [Paired LUTs](logic_pe/) | [Logic tile](../src/tile_logic.v) |
| Timer and serial PEs | [Local control](sequencer/decode.py), [execution](sequencer/execute.py), [timer](timer_pe/execute.py), [serial](serial_pe/execute.py), [registers](sequencer/registers.py) | [Shared core specialized by ROLE](../src/temporal_pe.v) |
| Event switch | [Switch kernel](mesh/switch.py), [wiring](mesh/grid.v.in) | [Event mesh](../src/temporal_grid.v) |
| SRAM islands and DMA | [Stream arbiter](memory/arbiter.py), [FIFO control](memory/channel.py), [ports](memory/ports.py), [segments](memory/segments.py) | [Production memory](../src/temporal_memory.v) |
| Two island integrity units | [PEak controllers](crc/temporal.py), [DMA and switch ports](crc/island.py) | [Production image and routing](crc/temporal.md) |
| Stream checksum | [Shared CRC and framing](crc/stream.py) | [SoC connections](../src/temporal_soc.v) |

## Editing the chip

Change the PEak models listed in the [block index](#grid12-hardware-blocks), then run
`make temporal-rtl` to regenerate the chip. [The generator](generate.py) and [block registry](blocks.py)
pair the kernels with their wrappers. Never edit generated files under `src/`.

Protocol changes normally need only a new compiler image. Register layout
changes propagate through the generated wrappers. Change the templates
when physical connections or macro interfaces change.
The chip shell and [physical bindings](sg13g2/cells.py) are also generated.
`make temporal-generated-check` rejects changed or extra RTL in `src/` and
checks the submission manifest. The SRAM black box is simulation and
synthesis support and is excluded from the submission list.

Run `make temporal-prove` for the symbolic checks.
Run `make temporal-check` for regeneration, prototype comparisons, routing
and a configuration-bus traversal of the 12-site array.

## Verification

Run `make temporal-safety` for controller checks and symbolic proofs.
Run `make temporal-regression` for the cocotb pin tests. The
[verification guide](verification/README.md) explains the test inputs
and [proof boundaries](SAFETY.md).

## Experiments

The [loader](../experiments/loader/README.md),
[row-memory](../experiments/row_memory/README.md),
[CRC lane](../experiments/crc_lanes/README.md) and
[local routing](../experiments/local_routing/README.md) trials live outside the production generator.
