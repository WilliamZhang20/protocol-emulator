# GRID12 verification

Run `make formal` for the [PEak and array properties](../architecture/grid12/SAFETY.md)
and SymbiYosys tasks. Run `make -C formal all` for just the SRAM wrapper
and stream reader. The reader scoreboard checks outstanding reads, buffering
and byte order under stalls. The wrapper checks the registered SRAM interface.

Use `make temporal-regression` for pin-level protocol scoreboards.
The [fault-injection trials](../experiments/sigrok/blind/) compare RTL and
mapped waveforms with independent digital peers.
