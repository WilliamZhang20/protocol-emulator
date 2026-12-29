# GRID12 verification

Run `make formal` for the [PEak and array properties](../architecture/SAFETY.md)
and SymbiYosys tasks. `make -C formal all` runs the SRAM wrapper,
stream reader and manual refill checks. The reader scoreboard checks outstanding reads, buffering
and byte order under stalls. The wrapper checks the registered SRAM interface.

Use `make temporal-regression` for pin-level protocol scoreboards.
The [fault-injection trials](../experiments/sigrok/blind/) compare RTL and
mapped waveforms with independent digital peers.

## Refill properties

`make -C formal refill` connects the generated page writer and fence
for one enabled site. A step represents a transaction opportunity.
The harness checks address isolation, byte ordering, half ownership,
the full flag and parking. The cover task must produce witnesses within
20 steps for prefetch, a partial page while parked, both ownership
transfers, rejection while full and recovery after a fault.

CI saves the six VCD witnesses in `refill-cover-witnesses`. This model
abstracts branch execution and link latency. The pin-level
[DV tests](../test/README.md#instruction-refill) exercise the actual
transport and SRAM playback.
