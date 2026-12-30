# GRID12 event delivery and progress

## Configuration before execution

[The host proof](verification/formal/prove_loader.py) checks the generated PEak
loader and the host state transition. Reset invalidates the image. A held
clear arms the first byte. During loading, accepted writes increment the
address, stalls preserve the staged payload and seeks abort the prefix.
Only the last write can seal the image. Invalid images force mesh hold and
suppress run. The proof covers command ordering, not payload integrity or
physical latch timing. See the [programming contract](programming/README.md).

## Delivery during boot and execution

[Row delivery checks](verification/check_paging.py) sweep all 896 boot
addresses. They compare switch and PE destinations with the flat image
layout, exercise both islands on the same edges and check the six-cycle
status guard after an SRAM page. The [block proofs](verification/formal/prove_blocks.py)
compare each PEak transition with its generated RTL. These checks do not
prove that an external peer can pause across a refill.

[Pin-level tests](../test/cocotb_tests/test_refill.py) exercise host and
SRAM arbitration, invalid ranges and recovery in RTL and flattened gates.
The [physical audit](../tools/refill_wires.py) traces all 640 instruction
latch inputs through inserted buffers and rejects a data tree shared
across PEs. It checks placement separately from functional correctness.

## What is guaranteed

A launch on one edge updates a producer's registered tap after that edge.
The combinational event fabric delivers the new value to the receiver for the
following edge. A WAIT instruction that sees its selected input high at that
edge takes its branch and emits its tag. A consumer that only enters WAIT
on that edge can lose the event. An event route has no queue. Use a held
level, an explicit acknowledgement, or a schedule that arms the consumer
before delivery. A sticky host flag does not automatically replay a PE event.

```text
edge                         1           2           3
producer                     launch      pulse=1     pulse=0
receiver, safe               arm         accept      done=1
receiver, late               idle        arm         waiting
```

The late case is a reachable RTL counterexample. The receiver waits forever
if the sender never retries. Another negative control alternates PCs forever
when the exit event stays low. Neither case is an observed fixture failure.

### Repeated handoffs

The [event proof](verification/formal/prove_events.py) specializes the
generated array to the `events` image. It checks the PCs and registered
taps of sites 9 and 1 against an idle, armed, in-flight and acknowledged
state machine. Reset cancels any transfer. The receiver may rearm on
the edge that observes its acknowledgement.

For each transaction, assume continuous run after reset, one arm at edge
0 and one sender launch at edge 0, 1, 2 or 3. No other arm or launch may
overlap the transfer. The receiver acknowledges exactly once, two edges
after launch. The launch deadline is an environment assumption. Launch
at edge 4 misses the edge 5 deadline, and no launch leaves the receiver
armed indefinitely. The proof checks the array event inputs and PE taps,
excluding pad and host latency.

## Checks and assumptions

| Check | Scope |
|---|---|
| [check_cycles](verification/check_cycles.py) | Persistent Python and SMT instances. Checks pre-edge pins, clocked state, separate instances, reset, parking, backpressure and reload. |
| [check_logic](verification/check_logic.py) and [prove_logic](verification/formal/prove_logic.py) | All 8,192 LUT selector combinations, arbitrary-state equivalence of the complete logic tile to generated RTL and negative controls for configuration mutations. |
| [prove](verification/formal/prove.py) and [prove_state](verification/formal/prove_state.py) | T/S register transitions, standalone datapath contracts and SMT equivalence of the generated transition, including arbitrary prior state. |
| `prove_switch.py` | Python sweep of the 14-output PEak function, SMT equivalence to generated Verilog, no combinational SCC and SAT equivalence of the 12-switch network to an independent XY specification. All 463 stored route bits, 48 taps and 42 external events are symbolic. All 720 source bits are compared. Checks latch reset, data bit, mask, enable address and strobe. |
| `check_dependencies.py` | Every tap to every site, multicast, corrupt routes, cyclic launches, unreachable instructions, conditional livelock and DMA conflicts. |
| `prove_events.py` | Arbitrary one-step T/S states, WAIT priority, monotone counts during uninterrupted service, serial rank above one bit, unread byte stability and fault on overflow. Proves the handoff and failure cases above on configured production RTL. |
| `prove_memory.py` | Both production islands with unconstrained SRAM response data. Inductive queue capacity and in-flight accounting, order for enqueue/dequeue including simultaneous operations, stalled requests, address increments, bounded service, segment arbitration and decreasing remainder. |
| [Row-memory proofs](../experiments/row_memory/prove.py) | The three- and four-client bank arbiters give persistent requests a grant within three and four clocks respectively. Checks row-memory prototype kernels separately. |
| `check_contracts.py` | Actual 12 MHz SPI regression configuration from reset through edge 56. Verifies exactly one TX handshake, one RX delivery, no selected stream fault and both tail tags under the example input schedule. Includes contradictory-environment and missing-finish controls. |
| `prove_progress.py` | Induction across SPI words in the 18 standard phased images. The invariant tracks Q0–Q5 and allows any values in the registered LUT cofactors Q6–Q7. See the [progress assumptions](README.md#verification). |

Use `make temporal-prove` for the PE, switch, memory and SPI deadline checks,
`make rows-prove` for the row prototype and arbitration and
`make temporal-progress` for the longer word induction. CI runs these on push.

The bank service bounds start at a local engine. A segment can hold a bank
while waiting for its PE. Under legal active queue state and uninterrupted
reset release, a queued writer pops within three cycles. An empty active reader
with remaining work or an outstanding request offers data within six sampled
states. Page traffic needs idle writer opportunities. Consumers must drain,
producers must supply data and external events must eventually arrive.
An endlessly corrected clock or repeatedly broken streak can delay expiry
indefinitely. These proofs do not establish analog setup/hold, SRAM bit-cell
correctness, arbitrary host behavior or universal protocol termination.

## Hardware and workload coverage

[The route decoder](verification/route_decode.py) walks packed switch
selectors back to their source. Fixed vectors cover every PE tap, boundary
signal and GPIO event at every destination. These checks establish connectivity.
End-to-end progress also depends on the host schedule and peer responses.

For a whole-array response deadline, use a compiled GRID12 image and a
[response contract](verification/examples/spi_response.json) with the PEak Python environment.

```sh
python3 -m architecture.verification.images architecture/verification/vectors/regressions build/contracts
.tools/peak39/bin/python -m architecture.verification.contracts \
  build/contracts/spi_12mhz.mesh_3x4_temporal.hex \
  architecture/verification/examples/spi_response.json \
  --yosys .tools/oss-cad-suite/bin/yosys
```

Each JSON row is `[port, first, last, mask, value]` with inclusive edge
numbers. A sixth field on an expectation can be `"once"` or `"eventually"`.
Without it, the masked comparison must hold throughout the interval. Edge
zero resets the array and subsequent edges run it with fixed configuration.
Unspecified inputs are free on each cycle. The checker rejects unsatisfiable
environments before searching for a violation. A failing contract reports
the failed expectations and a witness trace. Choose the deadline and required
outputs for the protocol. The boundary is the array ports, excluding the
pad synchronizers, host and memory controllers.

## Migration measurements

The [switch kernel](mesh/switch.py) owns all fourteen selections and legal turns.
[Structural RTL](mesh/grid.v.in) retains configuration latches, boundary masks,
named physical track buffers and the twelve instances. The deterministic mesh
and elastic byte plane remain independent.

Matched `make temporal-area` runs with SG13 typical 1.20 V at 25 °C gave
445,821.78 µm² before and 446,315.49 µm² after migration, excluding the SRAM
macros. The 493.71 µm² increase is 0.11% of mapped cell area. This comparison
does not include placement or routing.

## Recovered pin contracts

The historical GRID15 survey matched frozen images with host plans and peer
schedules before mapping to GRID12. The packet importer has been removed.
The original sweep covered 4,783 named tests. The checked-in GRID12 programs
are a separate regression suite.

Run `make temporal-i3c` to replay [the offset-burst image](verification/examples/images.jsonl)
and replay its ten tests at all twelve clock offsets. The original implementation
failed all twelve offsets. The compiler selects offset bursts from the explicit
[profile](verification/examples/i3c_sdr_12mhz.temporal.json).

A passing replay demonstrates progress
under the supplied schedules. It cannot prove termination for every external
device, runtime parameter, host-service gap or order of concurrent events.

The PE now captures a receive-only frame while its previous result is held.
The formal transition checks cover launch, retention of an unread result,
and fault on completion without space. XFER still requires output credit.
A fall-through host register and the PE result register hold two bytes.
A pop may drain the bypass or replace the front byte on the same edge.
Unbounded host starvation still causes observable overrun. Runtime UART
width updates select 8N1 or 8E1 and preserve the programmed divider.

Matched SG13 typical synthesis with the temporal-area target measured
446,315 µm² at fa1b311 and 449,453 µm² with these changes, excluding
SRAM macros. The separate row-lane and CRC prototypes are outside both runs.

## Migration equivalence

Run `make temporal-migration-check` with Git history available. The
[SAT harness](verification/formal/prove_migration.py) compares the current host,
stream CRC and DMA controllers against `ed6d111`. It separately replays the
original PEak migration from `f8994dc` to `3706472`, including the three PE
roles that existed then. Each comparison uses shared arbitrary register state
and inputs to check next state and outputs. The [host proof](verification/formal/prove_host.py)
relates each delivery counter to the newest event in the old shift history.
It checks all current outputs and the relation on the next edge.
At a cut instance both sides get the same child outputs
and must drive equal child inputs. This checks the parent independently of
the child. Physical cells, timing and untested parameter choices are outside
this comparison. Shallow checkouts can run `make temporal-generated-check`
without the historical sources.

## Power-up and unknown values

The ASIC has no guaranteed initial register contents. Apply reset with
the clock running. The two release flops isolate outputs during reset
and release. The host must load the entire image before starting a PE.
A PEak model's initial register value cannot replace those steps.

The serial frame count clears synchronously whenever reset is asserted
or execution stops. Each serial PE keeps five AND gates at the counter
D inputs. These prevent mapping from expressing clear through a bit and
its complement. With an unknown power-up value, both paths can remain
unknown in a four-state simulation even when both binary cases clear.

Run `make temporal-prove` for three complementary checks.

* Yosys SAT checks pad isolation with unknown internal inputs. It starts
  both execution PE types with undefined registers and checks 96 bits
  after one reset edge. The live parameter loads from configuration and
  the serial history samples the old line, so those fields are excluded.
* Z3 checks that the SG13 count masks preserve the PEak transition for
  every binary state, including parked rows.
* The PEak SMT model is compared with the emitted transition RTL.

Run `make gl-local NETLIST=... PDK_ROOT=...` on the mapped and final
netlists. Set `CHIP_PROGRAM=dma2_rx TESTS=cocotb_tests.test_chip
FILTER=chip_compiled_programs` for the isolated cold-start reproduction.
The full suite also exercises this transfer after a previous program.
Neither check establishes electrical reset timing or that every internal
signal is known. Inspect extracted timing separately.
