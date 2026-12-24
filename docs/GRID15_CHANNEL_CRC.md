# GRID15 with a channel-connected CRC and five shifters

**Keep this as an experiment.** The fifth shifter recovered 50 programs
without losing any previous mappings. A shared CRC on existing tracks
works at the chip pins. The byte version adds 7.22% standard-cell area
and misses the ideal-clock timing target by 5.16 ns. Neither die fit nor
post-route timing has been established.

## Where the CRC connects

The owner map still has 15 switches. H6 replaces the CRC tile. The
connection block taps the centre intersection (switch 7, owned by T3)
and four northbound wires on the adjacent channel from switch 11.
The logical drawing shows the taps, not a placement constraint.

```
 L0      L1      T5      T4     H10
 T8      L2      T3      H9     H13
          ↑       ↕
          └─ CRC CB
 H6      H7      T12     T11    T14
```

Five independent input muxes select restart, absorb, emit, data and
gate. The CB can inject match, predicted tail and serial output onto
outgoing tracks. Each shifter can inject its registered serial events
and receive tail and match via ordinary track selectors. No dedicated
CRC-to-shifter wire, extra switch or extra track is instantiated. The
engine has one state and serves one independent CRC stream at a time.

The first centre-only trial lost Ethernet RX, USB device IN and CAN.
Routing only required events and tapping the adjacent channel for
restart recovered Ethernet and CAN. Extending that tap to all five
selectors and allowing H7 to inject events vertically recovered USB.
This matters when three serial events occupy all three horizontal lanes.

The experiment does not establish all-to-all PE connectivity. In
particular T3 has no separate local bypass into or out of the CRC.
Cell 6's former direct word-status pad aliases and CRC host flags are
unavailable. Word status still enters the west boundary. The word
gate has its own configuration field.

## Mapping and hardware cost

Of 1,373 programs, 1,289 mapped compared with 1,239 on production.
The 50 additions are generated combinations. All 35 previously mapped
examples, 11 held-out protocols and 12 firmware workloads still map.
Of the 108 previously blocked by a fifth shifter, 58 now fail cascade
LUT bank assignment. Another 11 need six shifters and 15 have earlier
lowering limitations. There were no remaining routing refusals.

| Program | Original track segments | Channel CRC | Longest new route in hops |
| --- | ---: | ---: | ---: |
| CRC trace | 1 | 10 | 3 |
| Ethernet RX | 5 | 9 | 2 |
| Ethernet TX | 11 | 18 | 2 |
| USB | 38 | 33 | 3 |
| USB device | 38 | 35 | 3 |
| USB device IN | 29 | 40 | 3 |
| CAN | 2 | 7 | 2 |

The most heavily used image occupies 40 of 152 directed segments in
both studies. Placement changes across targets. Total segment counts
can hide congestion at one switch.

| Design | Area µm² | Delta | Chip slack ns | Shifter → CRC ns | CRC → shifter ns |
| --- | ---: | ---: | ---: | ---: | ---: |
| Production, four full shifters | 416,450 | — | −1.041 | 8.572 | 7.730 |
| Channel CRC, four full shifters | 427,481 | +2.65% | −8.764 | 9.364 | −0.635 |
| Channel CRC, five full shifters | 452,786 | +8.73% | −4.409 | 9.209 | 3.155 |
| Channel CRC, one full and four byte | 446,522 | +7.22% | −5.162 | 9.216 | 3.208 |
| Channel CRC, one full and four reduced coders | 432,401 | +3.83% | −1.549 | 9.064 | 4.015 |

The four-shifter control keeps the old word-status endpoint. Its
11,032 µm² increase includes routing muxes and shifter logic no longer
pruned by synthesis. Adding H6 while retiring the endpoint costs a
further 25,304 µm² in the full build. These are differences between
flattened designs, not isolated macro areas.

Yosys/ABC mapped standard cells at IHP typical 1.20 V and 25 °C, excluding
SRAM macro area. OpenSTA used slow cells and SRAM at 1.08 V and 125 °C,
an ideal 20 ns clock, no wire parasitics and no configuration-specific
exceptions. The worst chip path in each five-shifter build starts at
host.hold and ends in shifter state. The last two columns show slack
between register groups, including fabric paths. These estimates do
not predict timing after buffering or placement.

All 1,289 initial write sets fit the byte profile. The reduced coders
reject three current placements (CRC trace, Ethernet RX and USB device).
Pin simulations use the full five-shifter variant. Reduced profiles
have masked-write equivalence checks, not arbitrary host compatibility.

## Pin results

The full design passed 124 standard executions in two host modes,
19 focused executions covering seven programs, and ten forced-port CAN
executions. The focused tests include concurrent traffic on all five
shifters, USB device IN, and a deliberately incorrect Ethernet FCS.
The independent CAN peer checked the transmitted CRC on cells 6, 7,
9, 10 and 13 with and without host delay. The groups overlap.

Both real-time Ethernet transmit tests passed in Slurm job 3198583,
including repeated sessions. That job reported an overall failure
because its test harness had not registered the held-out CAN peer.
After registering the peer, the separate focused and forced-port
runs above passed. The complete long batch was not rerun as a unit.

## Experiment contract

Use isolated copies. The harness retains the GRID15 file suffix and
8,848-bit image size. The encoding is incompatible with production.
The compiler uses virtual node 18, after the three I/O units, for the
shared engine. Host writes address CRC cell 15. The CRC words occupy
unused image bits 240–367 of cell 6. Each shifter's byte 4 selects
return signals and cell 6 byte 8 selects the word gate. Timer 3 bytes
8–11 hold CRC input selectors. Two bits per outgoing channel slot
select the normal driver or one of three injections. These fields
start at byte 0 of each participating cell.

## Reproduction

From the ASIC checkout, use the same tools and library variables as
[the original datapath study](GRID15_DATAPATH.md). Set COMPILER to a
separate compiler checkout at 81bc0d9. The patches are for isolated
experiments. Keep the main checkout and production artifacts separate.

```bash
study="$PWD/experiments/switch_grid/pe_area"
git -C "$COMPILER" apply "$study/channel_compiler.patch"
python3 "$study/channel_crc.py" "$TYPICAL_CELLS" base --control
for p in base byte late
do
  python3 "$study/channel_crc.py" "$TYPICAL_CELLS" "$p"
  CHIP_NETLIST="$PWD/build/edge_study/cb-$p/chip.v" \
    SLOW_CELLS="$SLOW_CELLS" SLOW_SRAM="$SLOW_SRAM" \
    sta -no_init -exit "$study/edge_timing.tcl"
done
```

Rebuild the patched native backend with the compiler's documented CIRCT
environment. Set SPATIAL_WINDOW to that binary. Run the compiler's
`experiments/arch_study/grid15_census.py` with an output JSON path, then
run `channel_pins.sh "$COMPILER"` from the study directory. The script
copies the test harness, checks that each forced CAN image actually uses
the requested shifter, and runs the tests through the chip pins. The
forced probes use a host restart pulse so they can exercise the CRC
independently of a fourth outbound event from the same shifter.

See the [CRC strip placement comparison](GRID15_CRC_PLACEMENT.md) for physical layouts and global routing results.
