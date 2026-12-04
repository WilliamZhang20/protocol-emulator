# Generic logic/timer PE area proxy (2026-12-04)

This isolated synthesis screen prices a generic PE that can run either the
logic tile or timer tile for one loaded image. It keeps both tiles and their
configuration latches, adds a mode latch at the otherwise unused byte 30, gates
execution/parameter writes by mode, and muxes the visible locals/seen outputs.
The two independent `cell_config` instances preserve separate values for the
overlapping timer and logic fields. This is an area upper-bound architecture
proxy, not integrated or behaviorally verified mesh RTL.

## Result

| Top | Mapped area (um2) | Sequential area (um2) |
|---|---:|---:|
| `tile_timer` | 19,479.5874 | see Yosys log |
| `tile_logic` | 31,915.9008 | see Yosys log |
| `tile_flex` (both + mode/output mux) | 51,065.6454 | 4,017.0816 |

Against one timer tile, the flex proxy adds 31,586.0580 um2 (+162.1% of that
tile). The rough ratio to the archived 428,168 um2 P10 mapped-chip baseline is
7.38%, but the chip baseline used a different Yosys version; do not treat that
ratio as a matched PPA result or area-fit claim. SRAM is absent from these tile
figures. No placement, timing, routing, pin behavior, or signoff is represented.

## Reproduction and provenance

From the repository root:

```sh
apptainer exec --bind /scratch . /scratch/wzhang20/eda/librelane-3.1.0.dev3/bin/yosys -s experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/role_switch_area_proxy.ys
```

The run used Yosys 0.66 (`86f2ddebce7e98ce7cacc27e8a5c14cb53b51b51`) and the
IHP typical Liberty SHA-256
`34163f3e7de9f854afac57332ba06f1739b78e7ac35660a8a5ddd39c570124ad`. The
fabric tile sources match the P10 preflight snapshot at
`/scratch/wzhang20/eda/candidate4_3x5_current_preflight3/src`; their hashes
are in the adjacent `role_switch_area_proxy_sources.sha256` file. The trial
completed `hierarchy -check` and `check -assert` with no errors.

The compiler upper bound says this resource can recover the I3C named mapping
without changing the 3x5 geometry, with the per-image selection fixed for the
program. Before it can count as support, the real mesh must implement the mode
ABI, map compiler images to it, pass top-level and gate-level protocol tests,
and complete matched PNR/signoff. The exact P10 route baseline is still open.
