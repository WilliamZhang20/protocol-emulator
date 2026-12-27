# GRID12 event delivery and progress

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

## Checks and assumptions

| Check | Scope |
|---|---|
| `prove_switch.py` | Python sweep of the 14-output PEak function, SMT equivalence to generated Verilog, no combinational SCC and SAT equivalence of the 12-switch network to an independent XY specification. All 418 stored route bits, 48 taps and 42 external events are symbolic. All 720 source bits are compared. Checks latch reset, data bit, mask, enable address and strobe. |
| `check_dependencies.py` | Every tap to every site, multicast, corrupt routes, cyclic launches, unreachable instructions, conditional livelock and DMA conflicts. |
| `prove_events.py` | Arbitrary one-step T/S/F states, WAIT priority, monotone counts during uninterrupted service, serial rank above one bit, unread byte stability and fault on overflow. Proves the handoff and failure cases above on configured production RTL. |
| `prove_memory.py` | Both production islands with unconstrained SRAM response data. Inductive queue capacity and in-flight accounting, order for enqueue/dequeue including simultaneous operations, stalled requests, address increments, bounded service, segment arbitration and decreasing remainder. |
| `rows/prove.py` | The three- and four-client bank arbiters give persistent requests a grant within three and four clocks respectively. Checks row-memory prototype kernels separately. |
| `check_contracts.py` | Actual 12 MHz SPI regression configuration from reset through edge 56. Verifies exactly one TX handshake, one RX delivery, no selected stream fault and both tail tags under the example input schedule. Includes contradictory-environment and missing-finish controls. |
| `prove_progress.py` | Induction across SPI words in the 18 standard phased images. See the [progress assumptions](README.md#verification). |

Use `make temporal-safety` for the first four checks and the SPI deadline,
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

## Compiler and workload coverage

[The compiler pass](dependencies.py) rejects ambiguous bindings, unreachable
PCs and cold-start cycles made solely of unseeded active or pulse dependencies.
It checks every routed input by walking the actual packed switch bytes back
to its source. DMA endpoints, ranges, aliases and same-direction bank conflicts
are checked separately. LUTs, external inputs and reloadable counters may
provide seeds. The cycle check is intentionally incomplete for those graphs.

For a finite actor, `compile_array(actors, goals={'worker': 'finish'})`
requires every control-flow path from entry to reach the named PC assuming
each operation completes. A polling loop needs a more specific external
contract. Ordinary streaming actors are allowed to loop. To reproduce the
bare-image audit, use a new output path with
`python -m architecture.temporal.corpus /path/to/images output --vectors --require-all`.
The 1,354 bare images have no host plans, payload schedules or required
responses. Their static checks cannot establish end-to-end progress.

For a whole-array response deadline, use a compiled GRID12 image and a
[response contract](examples/spi_response.json) with the PEak Python environment.

```sh
.tools/peak39/bin/python -m architecture.temporal.contracts \
  build/switch/regressions/spi_12mhz.mesh_3x4_temporal.hex \
  architecture/temporal/examples/spi_response.json \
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

The [switch kernel](switch.py) owns all fourteen selections and legal turns.
[Structural RTL](grid.v.in) retains configuration latches, boundary masks,
named physical track buffers and the twelve instances. The deterministic mesh
and elastic byte plane remain independent. The original GRID15 selector is
still required by the baseline.

Matched `make temporal-area` runs with SG13 typical 1.20 V at 25 °C gave
445,821.78 µm² before and 446,315.49 µm² after migration, excluding the SRAM
macros. The 493.71 µm² increase is 0.11% of mapped cell area. This comparison
does not include placement or routing.
