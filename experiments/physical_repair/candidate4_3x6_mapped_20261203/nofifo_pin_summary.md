# Candidate-4-native 3x6 without RX FIFO: pin regression (2026-12-03)

The no-FIFO RTL uses the exact `src/tile_shifter.v` SHA recorded in
`rate_sweep_summary.md`, matching physical run 3008462. Tests ran against
contract `mesh_3x6_sh4tc7_io3_abi_win_T2` using top-level chip pins.

- 27 selected non-rate programs passed; two additional fast functional images
  (`memory_bandwidth_fast`, `protocol_control_extended_actor_fast`) passed.
- The 32-byte RX2/TX1 rate A/B results are in `rate_sweep_summary.md`: both
  variants pass fast14/16/20 and overrun at fast12.
- I3C fails in the no-FIFO variant too: all four ENTDAA-dependent scenarios
  return `12 34 56 78 9A FF FF FF` rather than `12 34 56 78 9A BC 07 44`,
  with ACKs `[true,true,true,false]`. The result matches the FIFO variant; the
  additional generic PEs and RX FIFO do not close this I3C behavior gap.

Per-program simulator logs are archived beside this summary. This is RTL pin
simulation evidence; it is not gate-level or silicon validation.
