# Isolated physical repair experiments

These are separate single-change experiments from the `bdd424d` post-CTS
checkpoint, not candidate-4 signoff. The explicit run tags (`antenna`, `slew`,
`clock`) completed full routed/GDS flows and have separate final metrics,
antenna reports, and global-routing logs in each subdirectory. The previous
`--last-run` attempts are invalid and are not used here.

| Variant | Antenna nets/pins | Max slew violations | Max fanout violations | GRT overflow | Setup WNS (slow) | Routed DRC | KLayout DRC | LVS | Magic overlap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Antenna repair | 0 / 0 | 18 | 138 | 88 | +0.748 ns | 0 | 0 | 0 | 48 (waived) |
| Slew repair | 0 / 0 | 0 | 136 | 88 | +1.806 ns | 0 | 0 | 0 | 48 (waived) |
| Clock repair | 2 / 2 | 0 | 2 | 99 | +0.152 ns | 0 | 0 | 0 | 44 (waived) |

All have positive hold slack and zero setup/hold violation counts. The table
shows isolated fixes only: antenna and slew can be cleared independently, but
fanout remains high; the clock-tree experiment reduces reported fanout to 2,
but antenna fails, overflow rises by 11 units versus the 88-unit baseline, and
slow-corner setup margin falls to 0.152 ns. None is a combined repair.

These flows report KLayout DRC and LVS clear, and the route DRC count is zero.
Magic DRC was skipped (`magic__drc_error__count` is absent), so this is not a
zero-exception manufacturing signoff. Magic reports 44–48 SRAM LEF overlaps;
the flow waives them because the SRAM LEF obstruction geometry is absent from
GDS. PSM emits 1,001 `PSM-0038` and 4 `PSM-0039` findings, under the configured
nonfatal PDN check. Treat them as documented waivers, not clean checks.

The experiments use the `bdd424d` starting design and do not measure candidate
4, the expanded 3x6 fabric, or generic I3C hardware. See the candidate-4 CI link
in `docs/next_Steps.md` for the separate physical build currently underway.
