# Anneal0-LR matched physical placement trial

This is a controlled placement-only comparison against P10 replay job 3013299.
It uses the P10 FIFO RTL, CTS_SINK_CLUSTERING_SIZE=6, config, constraints,
plugins, and PDK. The only functional RTL delta is the protocol-neutral PE
kind map in `src/mesh.v`: one timer site at cell 2 becomes a shifter; cell 7
is the CRC/word-port PE, with its adjacent shifter at cell 6. The total PE
resource multiset is unchanged.

Slurm job `3013545` completed exit 0. Its first detailed-route pass converged
to zero reported violations at 2,059,596 µm wire / 288,505 vias. The
post-route antenna check found 35 violating nets and 36 violating pins;
antenna repair inserted 40 diodes and restarted detailed routing. The
post-antenna route then converged to zero detailed-route violations at
2,059,449 µm / 288,598 vias. Final KLayout DRC and LVS checkers passed, but
the candidate is still infeasible: antenna checking reports 3 violating nets
and 3 pins, slow-corner setup violations remain, and Magic's illegal-overlap
checker reports 20 findings. PDN connectivity warnings remain (including
PSM-0069), global-route overflow is 22, and IR-drop lacks `VSRC_LOC_FILES`.
The configured run also warns that SRAM parasitics were unavailable at the
timing corners. These findings make Anneal0-LR an improved but rejected
intermediate point; it does not meet the zero-violation gate. See
`experiment_manifest.json` for source hashes and the convergence record for
the P10 baseline disposition.

The final metrics report 65 slow-corner setup violations (`-3.1366 ns` WNS,
`-98.5306 ns` TNS), one max-fanout violation, zero hold/slew/cap violations,
zero detailed-route DRC errors, and 549,847 µm² standard-cell area plus
98,838.5 µm² SRAM macro area. The flow's final KLayout-streamout GDS hash is
`f78e9d89e6ed81f661f44e5aea19a3d1be3b2ed8dc4942e5b16e318d80155330`; the
metrics JSON and run log hashes and scratch locations are recorded in the
experiment manifest. KLayout's configured check and LVS both passed for that
run; neither overrides the remaining antenna, timing, overlap, PDN, congestion,
and signoff-input failures.

## Matched global-route checkpoint

The global-route stage is complete for both variants. The archived raw
OpenROAD logs and `state_out.json` files are in `reports/`, with a compact
comparison in `global_route_comparison.json`. Against P10, Anneal0-LR has 22
overflow units (M2 3, M3 17, M4 2) versus 28 (M2 5, M3 18, M4 5), a 21.4%
reduction. Estimated GRT wirelength is 2,760,991 µm versus 2,767,629 µm
(-0.24%); GRT vias are 284,660 versus 284,065 (+0.21%); standard-cell area is
544,708 µm² versus 545,900 µm² (-0.22%). This is a provisional improvement
in congestion, estimated wirelength, and area, with a small via-count cost.
It does not establish detailed-route closure, timing, antenna, fanout, DRC,
LVS, or physical locality. Keep the result as an intermediate Pareto point
until the matched detailed-route and signoff checks finish.
