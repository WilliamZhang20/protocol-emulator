# GRID15 architecture review — local phase programs on a 3×4 grid

**Historical prototype.** See the [integrated GRID12 implementation](../../../architecture/temporal/README.md)
for the current four-entry, 20-bit program format.

The [measured implementation](PROTOTYPE.md) uses
24-bit local instructions and sweeps one to sixteen entries. Grid selection
was open at that stage. The original two-entry sketches below are historical design notes.

The local branch `baseline/grid15-compact` pins the baseline.
The reference points are the original 465,772 µm² and compact 450,141 µm²
flattened SG13 mappings, excluding SRAM. The compact baseline is at
`159d749`, with physical options at `d2611c0`. Its four logic sites, five
timers, five serializers and one dual site remain available.

[Betz, ICCAD 2026, slides 40–46](https://www.eecg.utoronto.ca/~vaughn/papers/iccad26_dl_and_spatial_keynote.pdf#page=40)
motivates three choices here. Compile the communication topology, make
memory movement explicit, and start work from local events. The buffered
network can follow the dataflow model on slides 42–43. A pin clock or
sample event cannot wait for network credits. Keep those routes static
even across instruction transitions. The mapper should assign operations,
buffers and event routes together, as suggested by slide 46.

## The four exceptions

[The census](census.py) counted the 1,354 `hw/images2` vectors using the
existing [private-clock fusion](../sequencer/fusion.py). For each image
require L ≤ 4 and max(T−dedicated T, 0) + max(S−dedicated S, 0) ≤ F.
Both grids admit 1,350 by this test. A uses both F sites on 646 images.
B uses all four on 527. There is no proof of routability in these counts.

| Image | After fusion T/S | Proposed T/S | Live state and safe reduction |
|---|---:|---:|---|
| 0047 USB device | 6/3 | 5/3 | Keep resynchronizing RX, 198-cycle turnaround, TX, and the continuous 99-cycle SE0 monitor separate. Both EOP counters see the same tick, busy and clear. Use one saturating count, level at 2 and pulse entering 3. |
| 0062 dynamic I²C | 7/2 | 5/2 | Move sampled R/W and latched direction to L. Keep runtime credit, payload, 50-cycle timebase, timeout and 12-cycle setup. |
| 0068 I³C private | 7/2 | 5/2 | Use the same two flags. Keep discovery capture, payload threshold, final-word position, slot and delayed rise. |
| 0069 I³C fast | 7/3 | 5/2 | Same two flags. Replace the three-bit dummy serial operation with a non-queuing delay on L. Keep the delayed-rise counter independent. |

These are **conditional budgets**. Each exception already uses three
logic sites. A fourth L has eight registered LUT4s and four exported bits.
Two flags need two state bits. A three-edge delay needs two count bits
and a registered pulse. That leaves three LUTs before input selection,
gating and packing. Prove the actual paired-LUT assignment and routing
before treating those sites as free. B can also fit 6T/2S after a single
flag move, which is useful if the second flag cannot be packed.

**Evidence.** [semantics.sv](semantics.sv) passed induction against the
production timer for arbitrary simultaneous step, clear, data and enable.
It checks the fixed limit-one event and ones-streak identities, both USB
threshold levels and the third-tick pulse. The threshold-2 output can be derived from the
upper bit of the two-bit saturating state. A clear wins. A busy sample on
a TX tick restarts the zero streak. A gap between ticks holds the count.
The proof excludes live limit changes. In particular the I²C credit starts
at zero and can be set to one, so the fixed-limit proof does not cover it.

[phase_tb.sv](phase_tb.sv) exercised the production shifter with image
0069's frame, step and I/O words (2, 2, 1) and the tile's registered stop.
All 4,096 twelve-edge trigger strings plus four drain edges matched
(65,536 enabled edges). Start at edge n gives active after n and done
after n+3. A trigger at n+1 or n+2 is ignored. A trigger at n+3 restarts
and suppresses done. A downstream synchronous counter consumes that pulse
at n+4. A shift register that delays every request would change behavior.

**Where sharing is unsafe or unproven.** These observations come from
the sibling compiler's `examples/usb_device.spt` and `firmware/{i2c_dynamic_target,
i3c_private_sdr,i3c_sdr_12mhz}.spt`. They are source dependencies, not
whole-program equivalence results.

* USB RX and header consume the same samples concurrently with different CRC
  skip counts. Retain both and the two CRC resources. RX can see a fresh
  D+ edge while a reply is in progress. The turnaround tick restarts both
  CRCs and arms TX even when no reply is sent. A phase merge must preserve
  those events and the no-reply case. No savings from that merge are assumed.
* I²C timeout still counts during DRIVE, but its pulse is only inspected
  during STRETCH. A shared WAIT/DRIVE counter is plausible after proving the
  old timeout dead on entry to DRIVE. Preserve free-running prescaler phase,
  can_ack priority over coincident timeout, the first DRIVE count edge,
  and the host-visible settled pulse. A fresh 10,000-cycle delay on SCL fall
  loses prescaler phase. Keep both counters in the first experiment.
* I³C arm waits for TX completion, changes lead, raises the discovery limit
  to 255, writes the slot and final-word limits and sets private mode.
  The address compare still consumes the capture level. Preserve the
  captured address and test repeated START and maximum 254-byte reads
  before replacing that counter with an explicit capture-disable bit.
  RX can be active during reads even when its host output is gated off.
  The ordinary slot counts falling edges and clears on RX word. The fast
  slot counts delayed rises and clears on phase done. Keep these distinct.

## Historical two-entry sketch (superseded)

Each tile has one active operation, a one-bit PC, two local 16-bit static
words and its existing specialized parameters. Use a local latch array with
a PC mux. No SRAM fetch, scheduler, per-cycle PC increment or context copy.
The selected word remains stable throughout an operation. Entries use
the same statically routed inputs. A programmable repeat counter is a
normal T operation or L state, not an extra counter per instruction.

| Bits | Field | Meaning |
|---|---|---|
| 15–13 | operation | WAIT, PERIOD, COUNT, FRAME. Other encodings reserved. |
| 12–10 | launch | One of six local event inputs, always, or entry |
| 9–7 | exit | Operation completion, one of six event inputs, or never |
| 6–5 | condition | Constant true, routed predicate, inverted predicate, or stream-ready |
| 4, 3 | true PC, false PC | Select either entry on exit. Returning to self rearms. |
| 2–1 | operand | Select a legal local parameter source for this operation |
| 0 | update | Commit a pending parameter at the boundary before reload |

T accepts PERIOD and COUNT, S accepts FRAME, F accepts both classes.
WAIT is common. PERIOD supports finite one-shot or periodic tick and
toggle, COUNT supports event count and streak, FRAME supports full-duplex
shift/sample and framing. Fixed format, phase correction, polarity, stop,
clear, sample and shift roles stay in static descriptors. Their cost is
separate from the instruction. A generic COUNT tap exposes remaining = 1 or saturated, so a limit of
three also exports the second threshold. Two words do not imply two complete sets
of operands. Reuse first/period, count limit, frame length and payload.
Reject an incompatible operand combination. No arbitrary register addressing.

At an edge, sample old registered outputs and inputs, apply reset or abort
first, then explicit clear or live reload, then normal operation. An exit
can emit completion and arm the successor on that edge. Entry launch loads
the successor without consuming its first count or shift. Preserve a
same-edge FRAME restart with word asserted and stop suppressed. Normal
external launches use the routed event at the receiving edge. No combinational
chain of multiple instructions. A selected operation stays armed until launch and a running
operation ignores launches except its defined terminal restart. A host
write to an inactive operand updates it directly. Live counter reloads
retain existing priority. Reject collisions between boundary and live writes
unless their precedence is defined. Do not let a stalled byte stream stall
an externally clocked operation. Pre-arm TX with data or apply the protocol's
defined underrun action. Reserve RX capacity before a non-stallable burst.

**F sharing experiment.** In counter mode reuse the 16-bit serial TX holding
register as remaining count and the RX assembly register as reload storage.
Use one selectable next-state path for hold, parallel load, shift and
decrement. Share terminal detection, event selection and local outputs.
A serial frame still needs independent RX and TX state and an 8-bit private
pacer for fused clocks. A timer-only phase cannot retain a live serial word
in the aliased registers. Require empty pending state or transfer it into the
adapter first. Keep a bidirectional byte adapter outside F. Measure mux delay
and area versus a tied-off T+S pair. If the serial bit position critical
path grows, keep the small index separate.

## Historical mapping sketches

The notation below names operands and events, with descriptors in parentheses.
Each populated entry describes one persistent operation. Separate rows execute concurrently.
An arrow selects the next entry on exit. Self-loops can repeat indefinitely.
These are proposed lowerings, not assembled images.

| Protocol / PE | Entry 0 | Entry 1 |
|---|---|---|
| UART RX T | PERIOD on filtered start (first 31, then 64), exit RX done → 0 | — |
| UART RX S | FRAME on filtered start (8N1, sample and shift on RX tick) → 0 | — |
| UART TX S | FRAME on available byte (8N1, private 64-cycle pace), on done if ready → 0 else 1 | WAIT for TX-ready → 0, with ready held until grant |
| SPI T | PERIOD on busy (toggle every 8), exit done → 0 | — |
| SPI S | FRAME while open (MSB first, sample rise, advance fall), repeat on word → 0 | — |
| SPI tail T | PERIOD on finish (one-shot 8), emit CS release → 1 | PERIOD on registered CS release (one-shot 4), emit gap done → 0 |
| USB T | PERIOD on RX done (one-shot 198), emit turn → 0 | — |
| USB TX S | FRAME on qualified go (NRZI, stuff after six, shift on TX tick), exit packet end → 0 | — |
| USB EOP T | COUNT idle TX ticks (saturate 3, tap 2, clear on turn), exit turn → 0 | — |
| I²C T | COUNT on free-running µs tick (200, clear SCL fall), exit never | — |
| I²C T | COUNT DRIVE cycles (12, clear SCL fall), exit never | — |
| I³C TX S | FRAME discovery (lead 1, shift fall), repeat until arm barrier → 1 | FRAME private (lead 0, start registered request, shift fall), repeat → 1 |
| I³C slot T | COUNT delayed rises (direction streak, clear phase done, limit 255), exit arm → 1 | COUNT same events with limit 7, exit never |

For SPI, the gap operation samples registered CS release one edge after
the previous terminal count. Preserve separately addressable CS release and
gap events by tagging the registered pulse with the retiring PC. For I³C, the arm barrier must be an idle handoff after the final
discovery byte. Lead and limit changes are existing writable parameters.
The fast phase delay starts from the request, even if TX lacks a grant.
Do not substitute TX acceptance. Confirm arm ordering against outstanding
writes before making this transition autonomous.

**Timing contract.** Each event path has a compile-time edge offset and a
bounded physical delay. Pin inputs use the existing synchronizer. The
external clock is not generated by rounding a divider. The fast peer uses
five clocks per address half-bit and two per payload half-bit (4 clocks
per bit, 12.5 MHz at 50 MHz). Also replay 12 MHz with a 25-clock / 6-bit
phase pattern and every sampling alignment. Test the peer's actual rising
and falling edges, output enable, first data bit, final T-bit, repeated
START and abort. Preserve the sequence registered delayed-rise → registered
send → TX acceptance, with phase done three clocks after the request is
sampled. Never insert a ready/valid hop on this path.

## Placement, memory and cost

Two columns per island, two L sites per island. The letters are roles.
Neither program nor PE semantics depends on an absolute site number.

```text
       A                  B
  L T | S L          L T | T L
  S F | F T          S F | F S
  T L | L S          F L | L F
```

A has one more dedicated timer on the left and one more dedicated serial
site on the right. B mirrors the two islands. In either case, check live
ranges of operands, pending bytes, flags and pulses before sharing a PE.
Use a conflict graph for simultaneous or unproved overlaps. Assign roles,
islands and descriptors together, then route events with exact edge offsets.
Reject a placement that requires an extra timing edge, a port collision,
more simultaneous contexts than available PCs, or unbounded buffering. Emit host parameter
and event IDs from the final mapping.

**SRAM.** The compact [bank selector](../sequencer/domain_memory.v) uses
address bit 9. Replaying 84 standard descriptor sets gives 71 crossing
512-byte boundaries, but only four crossing a 1,024-byte boundary. All
four reserve 2,047 bytes. Use bit 10 for the host bank and bits 9–0 for
the row. Preserve logical host addresses, update the host and DMA translation
together, and test both sides of 1023/1024. The 222 local and two remote
endpoints count all 96 images, including the additional UART fixtures.
Both remote endpoints are USB device-IN. New placement can change those
counts. A locally attached stream can still own nonlocal bytes.

Each bank serves its local reader, writer and host through a bounded,
fair single-port arbiter. Try two segments per stream with independent
10-bit base and 10-bit length-minus-one, bank and end bits. Four streams
cost at most 176 descriptor bits, before live pointers and page metadata.
Split 2,047 into 1,024 + 1,023. The other island's local engine performs
the second transfer. Move only tagged beats across the boundary, with
one explicit channel each way, destination credits and no remote address
port. A starting point is 8 data bits, EOP, error, two stream bits, valid
and ready in each direction (28 wires total). Two two-entry receive FIFOs
hold 48 payload/tag bits plus control. A pipelined link can accept one
byte per direction per cycle, while each bank has one access per clock
shared by all clients. Prefetch across boundaries. Prove the worst service
gap against each stream's burst and available queue depth. Reserve space
before launch to break circular waits. Retain transparent arbitration in
the control design until page masks, packet tags, host concurrency, spill
and fan-in tests pass.

**First-order estimates.** Keeping three horizontal and four vertical
tracks per direction cuts directed neighbor segments from 152 to
2×(3×3×3 + 2×4×4) = 118 (−22%). The center cut still has nine event
tracks each way. This does not guarantee routability. Eight programmable
PEs × two 16-bit entries = 256 configuration bits and eight PCs. At the
compact mapping's approximate 27.2 µm² per reset latch and 18.1 per mux,
storage plus 128 bit-select muxes costs about 9,300 µm² before PC, decode,
parameter and routing changes. Adding a second 16-bit literal per site
would add about 3,480 µm² in latches alone. Prefer operand reuse.

For an initial sensitivity estimate use earlier standalone tile measurements
in µm² (L 17,467, T 16,711, wide S 25,640). B minus A is
2×F − 42,351. The break-even F costs 21,176 µm². At a hypothetical
30,000 µm² per F, B costs 17,649 µm² more than A. These are tile deltas,
not whole-chip predictions. At identical mapping settings the compact chip
has 15,631 µm² headroom versus the original. Use the same SG13 library,
flattening, memory exclusions and timing constraints for the next comparison.

## Review gate and reproduction

The follow-up measurements and remaining integration checks are in
[PROTOTYPE.md](PROTOTYPE.md).

From the repository root with the existing toolchain and the mapped corpus:

```sh
mkdir -p build/temporal
d=experiments/transactions/temporal
.venv/bin/python "$d/census.py" "$IMAGES" build/compress/final-chip
(cd "$d" && sby -f -d ../../../build/temporal/proof semantics.sby)
verilator --binary --timing -Wno-PINMISSING -Wno-WIDTHTRUNC -j 4 \
  --Mdir build/temporal/obj --top-module phase_tb "$d/phase_tb.sv" src/{config_bank,shifter_pe}.v
build/temporal/obj/Vphase_tb
```
