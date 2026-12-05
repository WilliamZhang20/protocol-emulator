# Candidate-4-native 3x6 mapped-area screen (2026-12-03)

This maps the experimental 3x6 RTL in `/tmp/protocol-emulator-fabric3x6` with the same Yosys 0.67+111 and IHP SG13C5L typical 1.20 V / 25 C Liberty flow used for the candidate-4 3x5 baseline. The SRAM macros are blackboxed and excluded.

| Variant | Mapped stdcell area | Sequential area | Delta to candidate 4 |
|---|---:|---:|---:|
| Candidate 4 3x5 | 409,946.4054 um^2 | 101,014.9056 um^2 | baseline |
| Candidate-4-native 3x6 | 460,919.8188 um^2 | 106,942.5504 um^2 | +12.43% stdcell |

This is pre-placement synthesis evidence only. It does not include SRAM macro area and does not establish floorplan fit, congestion, timing, routing, DRC/LVS, electrical checks, or signoff. The 3x6 implementation passes local lint, structural synthesis, and standard synthesis; its I3C pin regression still fails at 5/8 ENTDAA identity bytes.

The exact Yosys script, complete log and input hashes are archived here. `source_manifest.json` marks the experimental RTL worktree as dirty; reproduce from the recorded file hashes, not a presumed commit.
