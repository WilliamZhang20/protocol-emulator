# Protocol MLIR

The registered [dialect](mlir/Protocol.td), verifier, interpreter, analysis,
scheduling and actor emission are C++ and TableGen. One native executable
reads MLIR. No Python process is needed to analyze or simulate a protocol.

```text
       protocol.process + protocol.phase
          typed SSA and local transitions
                        |
              verify and normalize
               /                \
     event interpreter       GRID12 scheduling
            |                       |
      timed events           hardware operands
            |                       |
            |                 PEak assembler,
            |                placement, routing
            |                       |
            +--- pin comparison --- RTL
```

## Build

Use the shared CIRCT distribution firtool-1.164.0, a C++17 compiler and jq.
The checks workflow pins the distribution and verifies its SHA-256.
From the repository root on a compatible Linux host, run

```sh
export CIRCT_PREFIX=/path/to/firtool-1.164.0
protocol/mlir/build.sh
export PROTOCOL_OPT=build/protocol-opt
protocol/mlir/test.sh
```

On the cluster, the sibling compiler's existing Ubuntu container supplies
the required glibc and Z3. Use these commands instead.

```sh
../protocol-emulator-compiler/tools/circt_container/run.sh sh protocol/mlir/build.sh
export PROTOCOL_OPT=protocol/mlir/container.sh
protocol/mlir/test.sh
```

## Run before mapping

[Receiver](mlir/examples/receiver.mlir) waits for a falling edge and samples
eight bits at 1 µs intervals. The first sample is one period after the edge.

```mlir
protocol.process "rx" {
  protocol.phase "wait" attributes {then = "receive"} {
    %start = protocol.edge "data" to 0
    protocol.wait %start
  }
  protocol.phase "receive" attributes {then = "wait"} {
    %tick = protocol.periodic 1000 ns
    %bit = protocol.sample "data" on %tick
    %byte = protocol.collect %bit : i8
    protocol.write %byte to "samples" : i8
  }
}
```

```sh
d=protocol/mlir/examples
"$PROTOCOL_OPT" "$d/receiver.mlir"
"$PROTOCOL_OPT" "$d/receiver.mlir" --run "$d/receiver.json"
"$PROTOCOL_OPT" "$d/duplex.mlir" --analyze
"$PROTOCOL_OPT" "$d/receiver.mlir" --grid12 50000000
```

The first command prints normalized MLIR. The [normalization pass](mlir/main.cpp)
fuses a phase-local, single-use sample, collect and write chain into a capture.
The example peer produces a write of 255 at 8010 ns. The receiver then waits
for the next start edge. At 50 MHz the target pass chooses a 50-clock divider.

### Control flow and dataflow

Each process owns its phase. A phase starts with one event source and ends
with a commit or conditional branch. The branch targets form a local control
flow graph. Inside each phase, typed SSA values connect operations and can
feed several consumers. Events have type `!protocol.event`, separate from
`i1` data. A clock edge, change, periodic tick or channel receive can trigger
a phase. Physical resources, grid coordinates and target clock rates enter
during lowering.

- `protocol.read` sees the old state. Updates, drives, writes and sends take
  effect together. `arith` supplies integer operations, comparisons and selects.
  `protocol.crc` takes a seed and consumes the most significant bit first,
  with the leading polynomial coefficient implicit and no final XOR.
- `elapsed` measures nanoseconds since phase entry. `interval` measures time
  since the preceding event in this phase, initially since entry. Collection
  defers effects until the group completes. Use `lsb_first` for low bit first.
- A channel connects one sender to one receiver of the same integer width.
  It holds one word. A blocked sender retains its transaction, ignores new
  wire events and can time out. Consumers can run at the same timestamp.
  The simulator bounds zero-time transitions to catch runaway cycles.
- [Checked receiver](mlir/examples/checked.mlir) splits serial input and
  CRC-8 checking across processes. [PS/2](mlir/examples/ps2.mlir) checks
  start, parity and stop. [NEC](mlir/examples/nec.mlir) measures falling-edge
  intervals, thresholds symbols and checks inverse bytes. This subset omits
  repeat codes and individual pulse-width validation. These three examples
  exercise the interpreter. Their complete graphs have no GRID12 mapping yet.

### Execution contract

- [Interpreter](mlir/Interpreter.h) time is integer nanoseconds. Each process
  starts at its first phase. Time jumps to the next peer change, tick or
  deadline. Each process owns a local phase and accumulator.
- Peer pin changes at one instant commit together before sampling. Duplicate
  writes are errors. Initial levels do not produce edges. The optional
  reactive peer can return a driven bit to an input after a positive delay,
  with optional inversion. See the [native tests](mlir/test.sh).
- Use `then`, `invalid`, `timeout_ns` and `expired` as phase attributes.
  Completion wins a tie with a deadline. Partial collection is discarded
  on timeout. A successor cannot reuse the edge consumed by its predecessor.
  An omitted successor terminates the process. Invalid parity falls through
  to the normal successor unless an invalid branch is supplied.
- Joins observe sticky termination. A terminal timeout also counts as
  termination. Enabled joins resolve before join timeouts. A process listed
  in `blocked` is still active at the observation horizon.
- Serial collection defaults to MSB first. Serialization is MSB first. Input buffers are hex
  strings read from their start on entry. Capture traces support 1–63 bits.
  Biphase frames use a preamble, start, LSB-first byte, parity and stop for
  each payload byte and checksum. Pulse-pair parity includes the parity bits.
  Simultaneous falls count once and invalidate the frame.
- The [analysis](mlir/Analysis.h) checks names, reachability, ownership and
  mandatory completion cycles. It explores local phase combinations up to
  10,000 markings with nondeterministic outcomes for data and timeouts.
  Interference describes possible overlap of phase-local scratch state.
  The `blocked_joins` field includes stalled channel cycles. A blocked marking
  needs a timing-feasible witness. This bounded search cannot prove liveness.

## Native double-buffered SRAM streams

Use `--ping-pong` for repeated, externally clocked, MSB-first byte transfers.
It runs the [MLIR allocation pass and GRID12 image emitter](mlir/Banking.h)
in C++. The image, host interface and pin tests use no Python compiler or
assembler. The target programs the revision 7 PEak fabric.

```sh
mkdir -p build/stream
"${PROTOCOL_OPT:-build/protocol-opt}" protocol/mlir/examples/spi_stream.mlir \
  --grid12 50000000 --ping-pong build/stream/flash \
  '{"sck":0,"mosi":2,"miso":1}' 8
protocol/mlir/test-stream.sh
```

The native scheduler also recognizes [two alternating capture phases](mlir/examples/alternating_adc.mlir). Bind `sck`, `miso` and `aux` to distinct GPIOs and use an even block size. Each bank receives complete byte pairs. The west S4 and east S7 shifters select the data pin by PC while the switch routes stay fixed. The [pin test](mlir/stream_pins.cpp) drives complementary bits so a stale selection is observable.

The last number sets bytes per direction per block. The compiler writes
`flash.bin` (896 bytes), `flash.mlir` (bases, descriptors, switches and
completion signals) and `flash.h` (a C++17 plan for [Stream.h](mlir/Stream.h)).
Add `protocol/mlir` to the host compiler's include path.

| Block | TX address | RX address | DMA switch | Host work during transfer |
| --- | --- | --- | --- | --- |
| 0 | 0–7 | 8–15 | S4 | Both buffers already primed |
| 1 | 1024–1031 | 1032–1039 | S7 | Drain west RX and fill west TX for block 2 |
| 2 | 0–7 | 8–15 | S4 | Drain east RX and fill east TX for block 3 |

Both single-direction buffers can use their entire 1024-byte bank.
Duplex uses two disjoint regions of up to 512 bytes each per bank.
The clock must be shared in duplex. Separate registered selectors at
logic sites 0 (RX) and 5 (TX) change sides on their own DMA completion.
The host waits for both directions before reusing a bank. GPIO stays at
the upper left. This fixed placement supports one stream per direction.
Joins, periodic triggers, and extra logic are rejected by this target.

1. Load the image with RUN clear. Hold the external clock idle. Call
   `start(westTX, eastTX)` once and allow DMA prefetch before clocking.
2. Poll `recycle(rx, nextTX)` in order. A false return means the block is
   still active. A true return gives the completed block and rearms that
   bank. Pass one block of storage per enabled direction. Unused pointers
   may be null.
3. Call `drain(rx)` until it succeeds for each of the final two blocks.
   Stop external edges at the last bit. The second drain clears RUN.

The host must finish service within one peer block. A late recycle throws
and requires a restart. External SCK has no automatic backpressure. Pause
it beforehand if service is uncertain. The [pin tests](mlir/stream_pins.cpp)
use 16 fabric clocks per half-cycle (1.5625 MHz SCK at 50 MHz) and eight
clocks per host command. Higher speeds remain unverified.
Tests cover a NOR flash READ with a 24-bit address and externally asserted
chip select, 12-bit ADC samples in 16-bit words, and RGB565 pixel data.
The peer supplies the clock and transaction framing.

Optional `--crc writer crc8` checks each received block including its
trailer. Bind `"crc_fault":3` to expose a sticky fault from either island.
Use `reader` for TX. Profiles are `crc7`, `crc8`, `crc16`, `crc32` and
`crc32c`, MSB-first with seed zero and zero-residue checking. The host or
peer supplies trailers. The pin checks inject errors on each side for
CRC8 RX and CRC16 TX.

## Single-image actor flow


The [scheduler](mlir/Schedule.h) selects independent stream actors. The
[emitter](mlir/Emit.h) binds GPIO, ports, local instructions, LUT operands
and DMA reservations. One JSONL record crosses into the existing hardware
backend. Only that downstream assembly, placement and routing step needs
the Python hardware tools.

```sh
mkdir -p build/protocol
"$PROTOCOL_OPT" "$d/duplex.mlir" --grid12 50000000 --emit duplex \
  '{"sck":0,"miso":1,"mosi":2,"done":3}' 1 >build/protocol/actors.jsonl
python3 -m architecture.compiler.lower build/protocol/images build/protocol/actors.jsonl
bash experiments/sigrok/blind/build.sh
python3 experiments/sigrok/blind/mlir_run.py --quick
python3 experiments/sigrok/blind/mlir_run.py --sigrok
```

The arguments after the image name are pin bindings and buffer capacity
in bytes. Optional `--bank west|east` selects a DMA bank (west by default).
For a single edge-clocked byte, TX and RX use the switch directly. TX uses
a logic tile to hold the output stable between edges. Periodic sampling and
joined completion keep the corresponding PE programs.

Add `--crc reader|writer PROFILE` after the bank selection to observe one
stream on its local integrity unit. Bind two free GPIOs named `crc_data`
and `crc_pending`. For example, compile an east-bank receiver with

```sh
mkdir -p build/protocol
"$PROTOCOL_OPT" protocol/mlir/examples/edge_rx.mlir --grid12 50000000 \
  --emit edge_rx '{"sck":0,"miso":1,"crc_data":2,"crc_pending":3}' 1 \
  --bank east --crc writer crc32c >build/protocol/edge_rx.jsonl
python3 -m architecture.compiler.lower build/protocol/images build/protocol/edge_rx.jsonl
```

The profiles `crc7`, `crc8`, `crc16`, `crc32` and `crc32c` select the
zero-seeded, MSB-first hardware recurrence. Here `crc32c` selects polynomial
0x1EDC6F41 without reflection or a final XOR. Starting on the first cycle
of pending, sample 32 bits MSB first. Narrow results are zero extended.
This convenience mode holds pending and repeats the result until reset.
Use the [island program](../architecture/crc/temporal.md#compiler-interface)
for explicit acknowledgement, multiple phases or simultaneous checkers.

The long run uses sigrok-cli on PATH or SIGROK_CLI.
The [test harness](../experiments/sigrok/blind/mlir_run.py) sends stimulus
to the native executable and drives the generated images through
host and GPIO pins. It compares traces and SRAM readback.

| Example | Demonstrated mapping and limits |
|---|---|
| [Periodic RX](mlir/examples/receiver.mlir) | One shifter, two alternating PCs, one writer. Exact integer period of 1–255 clocks. A falling edge on sample eight belongs only to the finishing byte. |
| [SPI](mlir/examples/duplex.mlir) | One externally clocked byte per direction, one output latch and a registered join. Mode 3 peer with 6–20 clock half-periods. TX changes after three clocks, completion after five. |
| [Wiegand](mlir/examples/wiegand.mlir) | Two parity windows, collision and completion pins. Five-clock verdict latency. |
| [AM230x](mlir/examples/sensor.mlir) | Four raw bytes. The chip qualifies the request, appends the sum, and drives an open-drain reply on GPIO 0 at 1 MHz. The test allows six clocks of accumulated synchronization and launch latency. |
| [Maple Bus](mlir/examples/dual.mlir) | Raw header and payload. The chip appends XOR, alternates clock and data roles and generates delimiters on GPIO 0 and 1 at 50 MHz. TX only. |
| [Qi](mlir/examples/qi.mlir) | Framed differential biphase TX. Compare every edge relative to the first driven edge, excluding DMA launch latency. Independently decoded by sigrok. |

The two raw senders use a single-use octet stream from `protocol.payload`
through `protocol.append` into a timed transmitter. The C++ pass checks the
graph, clock, checksum and GPIO bindings before selecting the existing PEak
actor expansion. The native interpreter evaluates the graph independently.
Neither sender requires a host-generated waveform or checksum. Both use
the west reader and the whole fabric. Unsupported profiles fail compilation.

[Logic lowering](mlir/Logic.h) enumerates a small process using the same
transition evaluator as the interpreter. Each phase must use the same external
edge and drive the same one or two pins. At most three sampled inputs and
eight registers fit before checking LUT support, selector banks and routing.
[Placement within a tile](mlir/Pack.h) has a bounded search budget.
A search failure cannot establish hardware infeasibility.

The compiler computes live state at each phase entry to a fixed point.
Each transition packs the values needed by its successor. In
[alternate](mlir/examples/alternate.mlir), two four-bit histories use four
shared registers plus one phase bit and one output register. The pin tests
also exercise [NRZI](mlir/examples/nrzi.mlir), [AMI](mlir/examples/ami.mlir)
and [CRC-3](mlir/examples/crc3.mlir) with independent symbol scoreboards and
three clocks of output latency. No individual codec is selected by name in
this lowering. Timed waits, buffered operations and arbitrary communicating
graphs still require additional scheduling and lowering support.

## Live instruction refill

See [two-row paging, host registers 0x2060–67 and native MLIR examples](../architecture/config/pages.md).
