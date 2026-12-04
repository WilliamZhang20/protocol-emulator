# Matched full-chip synthesis proxy for generic FLEX PE

Date: 2026-12-04. This is a logic synthesis comparison, not placement, timing,
routing, or signoff evidence.

## Result

| Variant | Mapped standard-cell area (um²) | Sequential area (um²) |
|---|---:|---:|
| Static 4L/4T control | 416,592.8172 | 97,046.8128 |
| Generic timer/logic FLEX at cell 3 | 435,159.1188 | 99,986.1408 |
| Increase | 18,566.3016 (+4.4567%) | 2,939.3280 |

Both scripts use the same current RTL files, IHP typical Liberty, SRAM blackbox,
Yosys 0.66 (`86f2ddebce7e98ce7cacc27e8a5c14cb53b51b51`), and `check -assert`.
The control mesh is the pre-FLEX static map; the FLEX version adds the
protocol-neutral timer/logic choice at cell 3. The mode byte selects one
primitive per loaded image.

## Reproduction

Run from the repository root:

```sh
apptainer exec --bind /tmp:/tmp --bind /scratch:/scratch \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  yosys -s experiments/generic_flex_pnr_proxy/fullchip_control.ys
apptainer exec --bind /tmp:/tmp --bind /scratch:/scratch \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  yosys -s experiments/generic_flex_pnr_proxy/fullchip_flex.ys
```

The complete Yosys logs are `control.log` and `flex.log`. The exact script,
mesh, and RTL hashes are recorded in `sources.sha256`.

## Limits

The area increase is a proxy only. It does not show that the flex map fits the
Tiny Tapeout area, timing, congestion, routing, or electrical budgets. It also
does not resolve workload preservation: the 4L/4T I3C image is not a
drop-in replacement for the current 3L/5T map, and the compiler still needs to
select the mode and prove that the combined set of current workloads plus I3C
maps correctly. The flex prototype's tested I3C image passes the four pin-level
sequences documented in `../physical_repair/candidate4_3x5_no_regions_control_20261204/i3c_pin_result.md`.

The separate matched compiler screen derives a **33/34 upper bound** by taking
the union of P10 3L/5T and static 4L/4T mapping results: all 30 named standalone
programs and 3/4 concurrent stress mixes, including I3C in logic mode. The
remaining stress mix needs six timers and still fails. This is not a flex-aware
compiler run; it assumes cell 3 can be switched per image. The full per-program
reasons and provenance are in
[`matched_workload_screen_20261204.json`](../physical_repair/candidate4_3x5_no_regions_control_20261204/matched_workload_screen_20261204.json).
The draft workload contract remains unratified, so the named and synthetic
sets are engineering screens rather than final product requirements.

No candidate promotion follows from this synthesis result.
