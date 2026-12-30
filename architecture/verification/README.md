# GRID12 verification

| Location | Purpose |
|---|---|
| [formal](formal/) | Yosys SAT, SMT equivalence and induction |
| [rtl](rtl/) | Standalone SystemVerilog testbenches |
| [vectors](vectors/) | Frozen images, host interfaces, plans and routing cases |
| [examples](examples/) | Protocol timing inputs and expected responses |
| [Cocotb](../../test/cocotb_tests/) | Pin-level RTL and gate-level regressions |

[fixtures.py](fixtures.py) verifies frozen images and their interfaces.
[host_load.py](host_load.py) wraps existing bytes in host transactions.
[images.py](images.py) writes test artifacts. Protocol compilation lives
in the sibling protocol-emulator-compiler repository.

From the repository root run the following with the virtual environment
active.

```sh
make temporal-check temporal-synth-check
python3 -m architecture.verification.images architecture/verification/vectors/compiled_sw build/grid12/compiled_sw
CHIP_PROGRAM=uart make -C test GRID12=1 SIM=verilator
```

Run `python -m architecture.verification.fixtures` to verify all 98 compiled images and interfaces.
Run `make temporal-regression` to build and replay both host formats.
The regression fails on any rejected input and runs the two experimental
programs alongside the ordinary tests. Use `make temporal-full` to include
the long real-time Ethernet TX sessions in both host formats. The loader
checks the layout string in both metadata files. Regenerate older images
when the site order changes.

## Proof boundaries

See [event delivery and progress](../SAFETY.md) for proof boundaries, compiler
contracts and counterexamples. The entire 14-output switch function is one
PEak closure with twelve physical instances.

Run `python3 -m architecture.verification.formal.prove_migration --controllers-from ed6d111`
with Yosys and Z3 on PATH to compare the host link, stream CRC and both DMA directions
against the design before the controller refactor. The check compares outputs
and next state from arbitrary shared register values at FIFO depths 1, 2, 3,
4 and 8. It requires the reference commit in your Git history.

`make temporal-progress` specializes the production array for all 18 standard
phased SPI images and checks an inductive word boundary, including a symbolic
16-bit remaining count, TX stalls, RX sampling, CS release and the return to
idle. The proof starts at the edge I/O event outputs. It requires legal host
start and finish sequencing and room for a previous unread byte by the next
completion. The waiting state is stable indefinitely if finish never arrives.
These checks cover the routed SPI phases, excluding host and pad timing.

Following [Donovick et al., §§3.3–3.4](https://theory.stanford.edu/~barrett/pubs/DMD%2B26.pdf),
the same PEak family closures run as Python functions, produce SMT formulas
and lower through Magma/CIRCT. For the PEs, generated Verilog connects the state registers to the PEak transition.
The proofs cover the following boundaries.

- `make temporal-prove` compares the three PE execution kernels with independent
  Z3 equations and the actual emitted Verilog via Yosys SMT2. It also checks
  instruction selection at all PCs, clock updates outside ordinary expiry,
  sync priority on expiry, serial polarity, stuffing state, reset and
  coincident launch/completion at the register boundary. Configuration
  outputs are free inputs to these one-step proofs.
- `make temporal-rtl-proof` runs the independent SAT checks on the emitted
  kernels without the Python PEak environment.
- `make temporal-check` adds regeneration, concrete PEak tests, reference
  traces, placement rules, memory stalls and the array traversal.


The [loader proof](formal/prove_loader.py) covers contiguous writes and release.
These properties leave arbitrary sequences of host
transactions and whole-protocol timing to the chip tests. They do not
establish equivalence of the entire chip for arbitrary programs.

## Offset bursts and fractional clocks

Run `make temporal-i3c` to replay the checked-in GRID12 image. The peer sweeps all twelve starting
offsets of a 25-cycle, six-bit clock pattern at 50 MHz. The tests observe the
pins at the sampling edge and again during the high interval. Discovery uses
the slower clock in the source program.

An externally clocked serial descriptor with bit 5 set holds the first bit
through the launch edge, registers subsequent output transitions and repeats
on a ready word. With an internal pace, bit 5 selects the first interval in P2.
P2 bit 15 independently enables a continuous burst until clear. Byte 294
selects the external packet boundary in bits 0–3 and enables it in bit 4.

The example starts with ordinary eight-bit discovery frames. Its arm function
writes a nine-bit burst descriptor and enables the receiver guard on the
same LUT PE that samples direction. TX appends the stream's more-data bit
to each byte. The queued byte count determines when TX stops. The n argument
remains for source compatibility. This example models single-target discovery
and private SDR transfers. It does not check write parity or implement HDR.
