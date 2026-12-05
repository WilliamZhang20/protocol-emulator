# Candidate-4-native 3x6 mapped-area screen (2026-12-03)

This maps the experimental 3x6 RTL in `/tmp/protocol-emulator-fabric3x6` with the same Yosys 0.67+111 and IHP SG13C5L typical 1.20 V / 25 C Liberty flow used for the candidate-4 3x5 baseline. The The 3x6 candidate includes the two-byte RX FIFO also present in the candidate-4 RTL baseline; SRAM macros are blackboxed and excluded.

| Variant | Mapped stdcell area | Sequential area | Delta to candidate 4 |
|---|---:|---:|---:|
| Candidate 4 3x5 | 409,946.4054 um^2 | 101,014.9056 um^2 | baseline |
| Candidate-4-native 3x6 + two-byte RX FIFO | 460,919.8188 um^2 | 106,942.5504 um^2 | +12.43% stdcell |

This is pre-placement synthesis evidence only. It does not include SRAM macro area and does not establish floorplan fit, congestion, timing, routing, DRC/LVS, electrical checks, or signoff. The 3x6 implementation passes local lint, structural synthesis, and standard synthesis; its I3C pin regression still fails at 5/8 ENTDAA identity bytes.

The exact Yosys script, complete log and input hashes are archived here. `compiler_build.log` records all 30 standalone workloads compiling with zero failures. `chip_pin_results.xml` records the passing 28-program RTL chip-pin compatibility regression (I3C and fast12 remain excluded as explicitly experimental); `i3c_pin_result.md` records the separate still-failing ENTDAA pin result. `combined_physical_manifest.json` identifies the matched fabric+FIFO PNR setup (job 3008422); `fabric_only_physical_manifest.json` records the no-FIFO comparison (job 3008462). Archive final reports here as both runs complete. `source_manifest.json` marks the experimental RTL worktree as dirty; reproduce from the recorded file hashes, not a presumed commit.
