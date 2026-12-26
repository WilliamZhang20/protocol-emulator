# Where to spend the next gates

See [pin routing](pads/README.md) for output selection, SRAM integration and repaired timing.

See [shared SRAM experiments](memory/README.md) for measured service limits, buffering and host compatibility.

See [general-purpose fabric experiments](FRONTIER.md) for selectable TX, host buffering, record checks, LUT sharing and phase tracking.

See [USB and Ethernet hardware tradeoffs](LINKS.md) for fault reporting,
packet replay and clock recovery measurements.

Replay and the two paired LUT options are integrated. The random-access
reply path and sixth shifter remain experiments. The next measurement is
the remaining pin-to-pin budget for SRAM replies.

## Relative costs

Isolated Yosys/ABC cell area in µm² using IHP SG13CMOS5L typical 1.20 V,
25 °C. Each boundary tile gets the same 24 wired sources. These numbers
exclude placement, external muxes, wiring, clock trees and timing closure.

| Change | Area | What it buys |
|---|---:|---|
| Reserve a FIFO head until commit | 114 | One busy bit. Retry leaves the byte available again. |
| Alternative enable pair | +205 per logic tile (1.2%) | One shared bit substitutes sinks 6 and 7 for 4 and 5 on the enable muxes. |
| Third choice per logic output | +325 per logic tile (1.9%) | 46 instead of 16 distinct sets of four registers visible at fixed LUT placement. |
| One-key SRAM reply including reader and replay | 4,214 | First launch in 4–8 clocks under the bank contract below. |
| Additional byte shifter | 23,795 | Potential third full-duplex channel. A wide shifter costs 25,305. |

The logic reference costs 16,769. Together the options cost 17,001 (+1.4%).
Mapping optimizations make the isolated deltas non-additive. The byte
shifter including replay mode selection grew from 23,450 to 23,795.
The standalone replay control excludes that mode selection. Normal data already reaches all eight sinks
through restricted banks. The output option adds Q[(k+1) mod 4] to Q[k] and
Q[k+4]. Neither experiment adds fabric tracks or a fifth output. The count
is a combinatorial opportunity. A compiler packing win remains unmeasured.

## Transaction boundary

The PEak step in architecture/shifter/reservation.py decides issue, consume and next busy.
The reader owns the byte. A retry wins over commit and launch. In the experimental lookup, cancellation
disarms the reader, discards the transaction and drains a late response.
A caller must hold an offer until accepted and stop offering after acceptance.
The example handles one key at a time. It does not rewind a packet.

The independent scoreboard checks arbitrary keys and returning bytes with
unbounded memory stalls. A separate proof connects the generated five-client
arbiter, registered SRAM wrapper and formal memory model. One existing client
is dedicated to the lookup, the bank stays enabled, TX is ready and there is
no retry or cancellation. Four arbitrary competitors can contend every cycle.
From acceptance at edge 0, grant occurs at 1–5, return at 3–7 and issue at
4–8. Both endpoints have witnesses. At 50 MHz that is 80–160 ns. A ten-cycle
turnaround budget leaves two clocks worst case for everything outside this
boundary, including key delivery and output setup. No pin-level speed guarantee
follows. Sharing a live client would need separate arbitration and proof.

The reader proof separately checks two-slot ordering, credit, bank exclusion
and disarm. Memory only returns previously accepted reads in order. The
deadline proof excludes macro-only cover goals for partial writes because
the bank always writes whole bytes. The SRAM suite owns those covers.
Mutation checks require actual failing traces for early pop, ignored retry,
premature acceptance, overlapping banks and a seven-clock deadline.

## Shifter capacity

The same 1,376 compiler inputs ran twice. Replacing T5 with S5 recovered
all 11 three-channel cases, but successes fell from 1,350 to 831.
529 mappings needed a seventh timer or counter, including the dynamic I²C
target and two I3C programs. USB device IN failed routing in that variant.
The same 15 inputs failed lowering in both. The baseline had no standalone
routing failures. Widening the fabric has little supporting evidence here.

For reproduction, apply sixth.patch to a disposable copy of the compiler,
rebuild the native mapper from clean objects and run the following in each
compiler checkout with its corresponding CLI. This is a placement and routing
proxy only. Never load those images onto production hardware.

    python3 experiments/arch_study/grid15_census.py census.json --cli "$CLI" --jobs 8

## Timer margin

The 16-bit timer costs 10,241 with no correction, 13,409 with unlimited
correction and 17,001 with bounded correction available. The existing mixed
profile would save roughly 24,300 across seven isolated timers. That is close
to a byte tile, but provides neither a new site nor its interconnect. It also
restricts valid timer placements and needs image compatibility checks.

The RTL sweep starts centered at 32 of 64 clocks. One observed sync edge every
ten sender bits alternates two clocks early and late. Counts below are sender
bits with zero or multiple samples out of 120. Each column is one trace.

| Correction | 62 clocks | 63 | 64 | 65 | 66 |
|---|---:|---:|---:|---:|---:|
| Off | 4 | 2 | 0 | 2 | 4 |
| 4 clocks | 4 | 2 | 0 | 1 | 4 |
| 16 clocks | 2 | 0 | 0 | 0 | 2 |
| Unlimited | 0 | 0 | 0 | 0 | 0 |

Unlimited correction still missed center by up to 21 clocks. At matched rates
it followed jitter by two clocks while free running stayed centered. A four-clock
jump cannot keep up with ten clocks of accumulated drift. These are synthetic
timer inputs, without line noise, metastability, stuffing or protocol-specific
edge qualification. They do not establish CAN compliance.

## Reproduce from the ASIC root

    make shifter-check logic-check
    make -C formal transactions timer_pe
    python3 experiments/transactions/area.py "$LIBERTY"
    iverilog -g2012 -s phase -o /tmp/phase src/timer_pe.v experiments/transactions/phase.sv
    vvp /tmp/phase

Run `make shifter-rtl` after editing the reservation model. The AHA check
compares its generated RTL byte for byte.
