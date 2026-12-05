# P10 post-CTS fanout endpoint

Source: stage-51 nominal-corner `checks.rpt` and the exact ODB referenced by
stage-51 `state_out.json` (`50-openroad-repairantennas/1-openroad-diodeinsertion/tt_um_protocol_emulator.odb`).

The report identifies `fanout4062/X` with fanout 10 against the configured
limit of 8. Direct ODB inspection (`inspect_fanout.tcl`) identifies the cell as
`sg13cmos5l_buf_1` and its output net as `net4062`. That net connects to two
antenna-diode A pins and eight staged configuration-latch D pins: PE cells 1,
2, and 7, plus host-store bytes 22, 23, and 24. The buffer's input net
`net4064` also feeds staged configuration latches, consistent with this being
the generic configuration-data distribution tree.

`trace_fanout.tcl` follows the driver chain upstream. The `net4062` branch
traces through the `fanout4062`, `wire4064`, `fanout4063`, `wire4066`,
`fanout4065`, `wire4103`, and `fanout4100` buffers to the Q output of the
staged configuration latch at `fabric.cells[0].logic.tile.config_.byte_q[10]`
bit 3. This is a buffered configuration distribution path, not a protocol
engine datapath. Both scripts run against the exact ODB above.

This confirms the stage-51 endpoint and its function. It is not the final
detailed-route result; recheck the final routed ODB before choosing or claiming
a repair. Any repair belongs in generic configuration distribution or the
physical flow and must be compared with a matched run.

The installed LibreLane 3.1.0.dev3 `Classic` flow orders
`RepairDesignPostGRT` before `DiodesOnPorts`, `HeuristicDiodeInsertion`, and
`RepairAntennas`; `ResizerTimingPostGRT` follows those diode steps. Its Tcl
script calls `repair_timing`, not `repair_design`. The two diode pins on this
branch therefore explain why the final stage-51 fanout can exceed the limit
after the earlier design-repair pass. If the final routed ODB retains this
violation, test a generic post-antenna fanout-repair step or equivalent fanout
headroom setting in a matched run.
