# ECO intermediate post-route evidence (job 3008924)

These reports preserve the OpenROAD post-route STA and antenna-check stage
outputs from the ECO continuation. The full flow has since completed; its
terminal KLayout DRC, LVS, metrics, manufacturability report and GDS are in
the parent directory. The values below are unchanged and are repeated in the
terminal metrics.

- Antenna checker: 0 net violations and 0 pin violations after ECO reroute.
- Slow setup: WNS −1.6047697 ns, TNS −39.8102753 ns, 43 setup violators.
- Fast hold: worst slack +0.2137887 ns; the violator list contains no hold
  violations.

The ECO therefore clears the measured OpenROAD antenna ratios but does not
repair the existing slow-corner setup failure. Terminal flow results show
KLayout DRC and LVS clear, while Magic DRC is separately running and overlap
findings remain. The resumed continuation did not report a PDN violation
count.

Critical-path excerpts are also saved here for the candidate-4-native 3x6+FIFO
ECO and the matched 3x5+FIFO control. The 3x6 path starts at
`fabric.rd_active` and ends at `fabric.fabric.words.e_q[1]`; the 3x5 control's
worst path starts at logic cell 2 `pool[9]` and ends at shifter cell 7
`skip_left[2]`. This identifies a changed timing cone for review but does not
by itself prove whether the cause is logic depth, added fanout, placement, or
routing.
