# Historical area proxy — superseded

This earlier report used an outdated P10 scratch source snapshot and a separate upper-bound flex implementation. It is retained for history only. The matched synthesis comparison using the current branch RTL and static 4L/4T control is in [`../generic_flex_pnr_proxy/README.md`](../generic_flex_pnr_proxy/README.md).

The old figures and claims below do not describe the current flex RTL.

---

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
| `tile_timer` | 19,479.5874 | 2,939.3280 |
| `tile_logic` | 31,915.9008 | 1,077.7536 |
| `tile_flex` (both + mode/output mux) | 51,065.6454 | 4,017.0816 |

Against one timer tile, the isolated flex proxy adds 31,586.0580 um2
(+162.1% of that tile). A matched full-chip synthesis used the exact archived
P10 source and the same Yosys 0.66 script for control and flex maps: P10 control
is 410,738.2020 um2; P10 with PE 3 as `tile_flex` is 437,370.2676 um2, an
increase of 26,632.0656 um2 (+6.48%). Both runs passed hierarchy and
`check -assert`. This is a stronger synthesis comparison, but still has no
placement, timing, route, or area-budget fit evidence. It also does not verify
that the compiler writes mode byte 30 or that the PE passes functional tests.
The flex run changed only the cell-3 kind and added the muxed flex module to the
P10 mesh. Exact P10 mesh SHA-256 is
`9e30c5239b2c29bf135665e6c677def539df1a9b790524fac93ed4beadd90063`; flex
mesh SHA-256 is `9ec30e7d07a1fd1a08b8833790e1d6740093366729e443015a24dfee39839194`;
`tile_flex.v` SHA-256 is
`031dc63d47ef1dc4993029b326ef8938840093284477a35c4221728c61c96aa3`.

## Reproduction and provenance

From the repository root:

```sh
apptainer exec --bind /scratch /scratch/wzhang20/eda/librelane-3.1.0.dev3 yosys -s experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/role_switch_area_proxy.ys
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

Full-chip scripts are preserved as `role_switch_fullchip_control.ys` and
`role_switch_fullchip_flex.ys`; the flex P10 mesh is preserved as
`role_switch_fullchip_mesh.v`. They use the P10 source snapshot at
`/scratch/wzhang20/eda/candidate4_3x5_current_preflight3/src`, the root
`tools/blackbox`, and the IHP Liberty path recorded above. Run both from the
repository root in the same Yosys container to reproduce the matched area pair.

Full-chip script SHA-256: control
`5157e7f061b25cccb506867b32383f49c0a43975f08b29f401ee12d85a021525`, flex
`d8a333678d7be30de334ddfce1e736c9aa4a4ab6a5ac549191cc2d506c575da7`.
Re-running both scripts from the repository root reproduced the reported
410,738.2020 and 437,370.2676 um2 areas.


A top-level RTL pin trial of this flex prototype compiled I3C using the 4L/4T
profile, set cell 3's generic mode byte, and passed ENTDAA, private write/read,
and repeated-START read. It failed the unrelated-address NACK test. The run log
and exact image hashes are in `i3c_pin_result.md`; this behavioral mismatch
blocks promotion despite the area comparison and compiler coverage upper bound.
