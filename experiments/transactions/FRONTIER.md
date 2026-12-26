# General-purpose fabric experiments

The strongest measured result is a selectable **byte transmitter at timer
site 5** and **four host receive entries at shifter 9**. Keep the old timer
mode. Use the alternate only when mapping fails for lack of a shifter.
These are experiments. Production RTL and compiler defaults are unchanged.

## Workload and area tradeoff

| Design | Successful mappings of 1,376 | New pin passes of 11 | Existing pin passes | Whole-chip mapped µm² |
| --- | ---: | ---: | ---: | ---: |
| Production | 1,354 | 0 mapped | baseline | 457,273 |
| Permanently exchange T5 for a TX site | 835 | — | — | — |
| Selectable T5 | 1,365 | 10 | 52 regular + 28 split | 459,877 (+0.57%) |
| Selectable T5 and deeper queue | 1,365 | 11 | 52 regular + 28 split | 461,934 (+1.02%) |

The selectable counts are the union of two compiler runs. Keep every
existing image and use the fallback for 11 triple full-duplex serial
programs. The permanent exchange loses 529 capacity cases and one route.
Eleven frontend lowering failures remain. All 1,354 production vectors
leave the new mode byte and insertion field clear. Only the listed
regression subsets were simulated. The precommit runner skips
ethernet_tx_coded, i3c_sdr_target and streams_rx2_32_fast12.

The alternate uses reader 2, the existing shift tick sink and four local
outputs. It supports LSB-first bytes, independent start and end bits, idle
polarity, and optional even or odd parity. Raw mode works without framing.
The original timer stays in silicon. The overlay multiplexes its outputs,
without sharing its counter storage. There is no extra DMA, arbitrary RX,
CRC chaining, burst mode or shifter parameter interface. Timer seen flags
remain timer-specific. The offline adapter supports only the two observed
frame shapes. A production mapper would need explicit capability checks,
DMA assignment and status semantics.

At 16 clocks per bit on all three ports, individual tests passed but
simultaneous traffic overran the two-byte host queue. Changing the RX
stream order and skipping empty-poll overrun reads each failed. Four
entries on site 9 passed the unchanged four-byte burst. This covers a
service gap. Sustained traffic still needs enough host bandwidth. Give the
mapper a queue-depth constraint rather than tying it to any protocol.

Whole-chip numbers use the same flattened GRID15 Yosys/ABC mapping and
SG13CMOS5L typical library, jobs 3218113, 3218106 and 3218117 respectively.
Area deltas include remapping noise and omit SRAM macro area, routing,
clock trees and physical timing. The lane alone maps to 1,999 µm².

## Record checks

[record_guard](frontier.sv) combines a masked first byte, optional equal
or inverted nibbles on the second, inclusive length bounds up to 127 and
sticky per-record errors. It advances on accepted beats and rejects at
accepted end. The two versions passed the same 4,746 checks including all
256 second-byte values, masked headers, stalls, overflow and restart.
Dedicated settings cost 2,404 µm². Reusing the word comparator's value and
mask costs 1,956 µm² before routing, saving 448 µm² but preventing independent
settings. The probes include configuration latches with a local base of
zero, not an allocated chip address.

Keep this as an optional stream predicate. A single profile cannot replace
the USB policy's simultaneous PID-dependent lengths, line checks, CRC
selection and replay. There is no measured workload recovery yet.

## Logic packing

[packing.py](packing.py) removes constant and duplicate LUT inputs by
cofactor comparison. It matches equal-enable functions with at most three
distinct inputs in their union, so the two halves of a LUT4 can produce
both results. This still needs two registers and a second output path.
Wide controller tiles are excluded.

| Corpus | Images | Occupied ordinary LUTs | Ideal pairs | Adjacent pairs | XOR 2 | XOR 4 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Generated combos | 1,289 | 2,377 | 785 | 259 | 93 | 224 |
| Other | 65 | 197 | 48 | 18 | 8 | 9 |

The fixed pairs use physical register indices differing by XOR 1, 2 or 4.
They preserve existing input and register assignments, skip mirrored tiles
and require the union to fit address banks A/B/C at either member.
Adjacent pairs win on both groups. Treat 277 as candidates, not saved
LUTs. No one has demonstrated that the vacated truth store can drive a
useful third destination. Try mapper repacking and output reachability
before buying more muxes.

## Timing recovery

[phase_vote](frontier.sv) aligns on the first high and samples one clock
after predicted center. A programmable number of consecutive unambiguous
early or late transitions moves the next prediction one clock. Zero
disables tracking. The period input allows 4–14 clocks. The intended
signal has regular transitions. Long transition-free data needs a different
observation rule. Area is 1,587 µm² excluding configuration and routing.

Complete Manchester bit strings matched out of 16 seeds (16–31), five
samples per bit, 60 random bytes plus preamble, SFD and FCS. Jitter is
uniform per half-bit before quantization. This measures decoded bits only.

| Jitter bound | Period error ppm | Fixed | 4 votes | 7 votes |
| --- | ---: | ---: | ---: | ---: |
| 0 ns | ±20,000 | 0 each | 16 each | 0 each |
| 8 ns | 0 | 16 | 13 | 15 |
| 8 ns | −1,000 | 0 | 12 | 2 |
| 8 ns | +1,000 | 0 | 16 | 16 |
| 12 ns | 0 | 9 | 6 | 13 |
| 12 ns | −1,000 | 0 | 1 | 0 |
| 12 ns | +1,000 | 0 | 6 | 4 |

Keep fixed timing available. Four votes help clean drift, seven can
suppress noise, and mixed stress is asymmetric. No universal setting or
end-to-end Ethernet improvement is established.

## Reproduction

Run from this directory with the chip tool environment active.

```sh
tmp=$(mktemp -d)
for top in guard serial queue; do
  iverilog -g2012 -s "${top}_tb" -o "$tmp/$top" frontier.sv "${top}_tb.sv" \
    ../../src/config_block.v ../../src/config_latch.v && vvp "$tmp/$top"
done
python3 phase_sweep.py --vote  # jitter, ppm, thresholds 0 through 7
python3 packing.py "$PROOF_DIR"
python3 - "$LIBERTY" <<'PY'
from area import HERE, measure
for top in ('serial_lane', 'phase_vote', 'record_guard'):
    files = f'config_block.v config_latch.v {HERE}/frontier.sv'
    measure(top, files)
measure('record_guard', files, 'SHARED 1')
PY
```

Generate PROOF_DIR with the production compiler's
experiments/arch_study/grid15_census.py --proof-dir option. In a disposable
compiler copy apply sixth.patch then flex.patch with patch -p1 and rebuild
the native mapper. Repeat the census. Materialize the 11 capacity failures
from grid15_census.workloads() in CASES and build each using the alternate
CLI so CASES/target holds its artifacts. Use absolute paths below.

```sh
python3 flex_overlay.py "$tmp/chip" "$CASES" --deep
make -C "$tmp/chip/test" SIM=verilator sim_build/rtl_grid15_cascade/Vtop
CHIP_COMPILED="$tmp/chip/compiled" python3 "$tmp/chip/tools/precommit_sim.py" --jobs 6
```

Omit --deep in a fresh destination for the two-entry control. Repeat the
last command with each production compiled directory. For the whole-chip
measurement use experiments/switch_grid/pe_area/feedback.py map_chip with
ROOT set to the overlay and WORK set to a writable scratch directory.
