# Candidate-4 mapped-cell baseline (2026-12-03)

This is a reproducible PDK-typical Yosys mapping screen of the candidate-4
RTL from commit `af6874985e6310f33f6f528d496ac45b1e701261`. That commit's
design RTL matches candidate-4 source commit `94bf5aff3395e177e5595704139729d55a204cea`;
the repair commit changes CI/tool setup. The experiment uses Yosys
`0.67+111` and the IHP SG13G2 typical 1.20 V / 25 C standard-cell liberty.

Mapped standard-cell area is **409,946.4054 um^2**, of which
**101,014.9056 um^2** is sequential. The SRAM macro is read as a black box,
so its area is unknown and excluded. This is a synthesis-mapped baseline,
not placed area, core utilization, congestion, timing, routed area, or
signoff evidence. Do not compare it directly with the older `GROUP=2` 3x6
screen as an apples-to-apples architecture delta: that screen uses a
different mesh RTL and topology. It provides a reproducible candidate-4
baseline for a future candidate-4-native expansion.

The Yosys script and full log are included. `candidate4_base_area.ys` uses
absolute paths for the isolated candidate-4 worktree and PDK liberty; adjust
those paths when replaying elsewhere. The matched source and PDK must be held
fixed when comparing a future expanded candidate.

`source_manifest.json` records hashes of all 34 Verilog inputs and the exact
liberty file used.
