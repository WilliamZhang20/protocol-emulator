# Candidate-4-native 3x6 rate sweep (2026-12-03)

Top-level pin tests use the same 32-byte, two-RX/one-TX workload with fast
host polling and contract `mesh_3x6_sh4tc7_io3_abi_win_T2`. Separate simulator
logs are archived beside this file. The two runs differ in `src/tile_shifter.v`
only: RX FIFO (SHA256 `ba0a3c5be4fc66f495a6b82d80511932215888a96cd55a7c5eac3378499b6f4d`)
and no-FIFO (`67f8fa0b7822e7e7b75f206c56c45030cfcb899d6f5efd3eeb95dd6cac043fcc`).
The no-FIFO source hash matches the active physical experiment source.

| Program | `FAST` clocks/bit | Line rate at 50 MHz | 3x6 + FIFO | 3x6 no FIFO |
|---|---:|---:|---|---|
| `streams_rx2_32_fast20` | 20 | 2.500 Mbaud | PASS at 187.16 µs | PASS at 187.16 µs |
| `streams_rx2_32_fast16` | 16 | 3.125 Mbaud | PASS at 160.76 µs | PASS at 160.76 µs |
| `streams_rx2_32_fast14` | 14 | 3.571 Mbaud | PASS at 148.76 µs | PASS at 148.76 µs |
| `streams_rx2_32_fast12` | 12 | 4.167 Mbaud | FAIL: RX overrun at 46.58 µs | FAIL: RX overrun at 32.18 µs |

Rate is `50 MHz / FAST`; each `.spt` also passes `FAST` as the external serial
peer's bit period. The previous table reversed the `fast12`/`fast20` rate
labels. The corrected outcomes are monotonic over these four deterministic
points: both variants pass through 3.571 Mbaud and overrun at 4.167 Mbaud; the
no-FIFO variant overruns sooner. This is not a maximum-rate characterization
or silicon-throughput claim. No randomized phase/service envelope or
gate-level rate sweep is included. SRAM traces remain at zero bank
waits/conflicts and do not support an SRAM bandwidth change.
