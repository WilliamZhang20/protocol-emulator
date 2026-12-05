# Host RX poll start-delay sweep

This controlled pin-level RTL experiment sweeps the initial host poll
start-delay after fabric start. It runs the 32-byte RX2/TX1 workload with
`FAST_HOST_RX_POLL=1` on the candidate-4 3x5 contract. Offsets are 0, 20, ...,
140 system clocks (50 MHz); each offset is a separate Verilator simulation.
The program's `FAST` constant is the UART bit period in system clocks, so
`fast14` is 3.571 Mbaud and `fast12` is 4.167 Mbaud. At `fast12`, the 140-cycle
delay sample extends beyond one 120-cycle 8N1 byte time. This is an exploratory
host-start-delay sweep, not a product service contract or gate-level result.

## Results

| Initial poll start-delay (cycles) | 4.167 Mbaud (`fast12`) | 3.571 Mbaud (`fast14`) |
|---:|---|---|
| 0 | Overrun, poll 8 | Pass, 55 polls |
| 20 | Overrun, poll 9 | Pass, 54 polls |
| 40 | Overrun, poll 9 | Pass, 53 polls |
| 60 | Overrun, poll 8 | Pass, 53 polls |
| 80 | Overrun, poll 7 | Pass, 53 polls |
| 100 | Pass, 46 polls | Pass, 53 polls |
| 120 | Pass, 46 polls | Pass, 55 polls |
| 140 | Pass, 46 polls | Pass, 54 polls |

All SRAM traces reported zero waits and zero conflict cycles, including the
five 4.167-Mbaud failures. The FIFO occupancy reached two in the failing
4.167-Mbaud cases; passing offsets drained the stream without overrun. These
results show host-start-delay sensitivity at 4.167 Mbaud for this workload.
They do not establish a general service envelope; the result is tied to this
workload, host schedule, RTL image and sampled delays.

The evidence continues to argue against changing SRAM ports or bandwidth for
this workload. The next service step is a declared required host poll cadence
and a broader workload/phase sweep, followed by confirmation on the exact
candidate-4 physical source and GL pin suite. The 3x6 physical run and current
3x5 phase-sweep build are different physical rows and must not be conflated.

## Reproduction

Run `python experiments/stream_service/phase_sweep/run_phase_sweep.py` for the
3.571-Mbaud (`fast14`) row, or set `PHASE_PROGRAM=streams_rx2_32_fast12` for
4.167 Mbaud.
The runner stores raw logs and JSON per program. `TRACE_HOST_SERVICE` enables
internal SRAM counters only in RTL; the tested assertions and traffic are
through top-level pins. `HOST_RX_START_DELAY_CYCLES` is unset in ordinary RTL
and GL regressions.

The run used Verilator 5.050, Cocotb 2.0.1, candidate-4 3x5 contract
`mesh_3x5_sh4tc5_win`, and dirty worktree based on commit
`12bfff8b905cb0d51f463fbee58d8db3ded53b02`. RTL shifter SHA-256:
`66d023a9bca0e6e2a0137309e3f4ab4ef21c6d2f3022944fd94581c408a5a02e`.
The added phase control is in `test/cocotb_tests/test_chip.py`; with the
experiment variable absent, shared RTL/GL tests retain their existing path.
