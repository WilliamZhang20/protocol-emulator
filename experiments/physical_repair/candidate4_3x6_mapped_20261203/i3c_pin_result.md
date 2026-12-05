# 3x6 I3C pin test (2026-12-03)

- Contract: `mesh_3x6_sh4tc7_io3_abi_win_T2`.
- Compiler: `i3c_sdr_target.spt` placed successfully; 20 track segments, maximum route length 2 hops. All 30 standalone compiler regression programs built without failure.
- Simulation: top-level chip pin regression, Verilator RTL, `CHIP_PROGRAM=i3c_sdr_target`.
- Result: **fail**. ENTDAA returned `12 34 56 78 9A FF FF FF` instead of `12 34 56 78 9A BC 07 44`; ACKs were `[true, true, true, false]`. Private transfers therefore did not run successfully.
- Conclusion: the generic 3x6 resource expansion improves compile capacity but does not close I3C's pin-level behavior. Do not count I3C as supported based on mapping or generic compare/capture availability.
