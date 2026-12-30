# Instruction refill on GRID12 revision 7

The boot image is still 896 bytes. Bit 0 of byte 16 of each temporal
site enables paging independently. Zero selects four resident words.
Logic PEs do not implement paging. GPIO, routes, event bindings, row DIN,
line coding, tap assignments and constants remain resident. P3 retains
its separate live write port.

## Page execution

A page contains two little-endian 20-bit words. Page zero starts at PC 0
in bytes 0–4 of the site. The controller treats PC 2–3 as empty until
the first refill. Pages alternate between bytes 5–9 and bytes 0–4. Each
branch target's low bit selects the row. A change of the high bit consumes
the next complete page. Loops within a pair can repeat indefinitely.

Only the inactive pair accepts writes. A complete waiting pair blocks
further writes until consumed. If a branch arrives early, its source retires
once and the destination executes WAIT never until all five bytes arrive.
The parked PC is visible at the destination. Host flags and DMA handshakes
remain live, but short events are not queued for a parked PE. A clear
input still resets the physical PC to zero and does not rewind the reader.
Keep clear inactive when a stream cannot tolerate that transfer.

Use page transitions at protocol idle boundaries. An interrupted clock,
bit or pulse can violate a peer's timing. The assembler requires an explicit
idle assertion and rejects a CLOCK exit to another page. It does not prove
that a peer permits idle time. Keep uninterrupted loops resident. A refill
costs five writes plus staging, and SRAM adds five arbitrated reads. Neither
path promises a new word every cycle. After modifying any page, stopping
RUN or entering hold requires a complete boot reload before restarting.

## Physical delivery

```
                    host commands
                  /               \
    west SRAM → cursor 0        cursor 1 ← east SRAM
                  ↓   ↑           ↓   ↑
                P0   P1         P2   P3
                  ↓   ↑           ↓   ↑
                P4   P5         P6   P7
                  ↓   ↑           ↓   ↑
                P8   P9        P10  P11
```

Each downward arrow is a register boundary. A byte stops at its target row.
Only the addressed PE gets a write pulse. Each upward arrow carries four
status bits for the selected site. The two lower rows register their replies.
The controller sends the three site-select bits to the row decoders in its
own island. No live instruction byte drives every PE.

Count the top register load as edge 0. The selected row loads at edge 0,
1 or 2, opens its latch one edge later and closes it on the following edge.
The writer holds off the next launch for three cycles. After the fifth SRAM
byte it also waits through edge 6 for the bottom row's status to return.
Two local countdowns enforce these intervals. A new store restarts the
three-cycle guard. Only a final SRAM byte restarts the six-cycle guard.
Host reads can observe status in transit. Poll for the required state.

## Host commands

With RUN active, the byte and nibble host links both reach two refill
cursors. Each bank can serve one site at a time. West covers columns 0–1
and east covers 2–3. A completed page remains at its PE when the cursor
moves. The cursors share one SRAM return path. Each has its own write link.
At most one read is outstanding. Contending cursors alternate by accepted
byte. The selected cursor feeds one address calculator for both slot formats.
Incoming and queued pin commands, configuration busy and outstanding read
responses block issue. When an SRAM transaction wins while a refill is
pending, one priority bit reserves the next eligible contested transfer for
refill. The reservation survives backpressure and clears on grant, reset or
withdrawal of demand. The host retains its address, data and write enable
across a refill. The pin interface still holds only one queued command.

| Register | Operation |
|---|---|
| 0x2060 write | Select a site, abort its bank's partial transfer or sequence, acknowledge fault and clear repeat settings |
| 0x2060 read | Focused bank status. Bits 0 through 7 indicate enabled, upper half owned, next page full, parked, playback active, outstanding read, fault and armed |
| 0x2061–65 | Write five bytes in order to the selected site |
| 0x2066 | Set the first SRAM slot |
| 0x2067 | Set the last aligned slot, inclusive, and start |
| 0x2068 | Set additional passes over the prefix, 0–255 |
| 0x2069 | Write a site number to focus its bank without changing that bank's selected site or aborting playback |
| 0x206A | Set the last compact slot, inclusive, and start |
| 0x206B | Set the inclusive last slot of the prefix to repeat |

For manual delivery, focus the bank and wait for playback and outstanding
reads to clear. Select the site, check enabled and wait for space. Write all
five bytes. Fault and armed must both clear. Reselect and start at byte zero
after an out-of-order write or a write to a full half. Repeat for each page.
The host can keep feeding pages indefinitely.

## SRAM layout and replay

| Format | Slots | Byte address | Capacity per bank |
|---|---|---|---|
| Aligned | West 0–127, east 128–255 | 8 × slot | 128 pages, three padding bytes per page |
| Compact | 0–203 in either bank | bank base + 4 + 5 × slot | 204 pages, first four bytes free |

A full compact bank adds 408 instructions to the two boot rows. Stage
ascending, bank-local records before playback and keep them immutable.
The same bank also holds payload data. Reserve disjoint byte ranges.
A full 1 KiB payload leaves no room for instructions.

Select, write the first slot, optionally set the repeat boundary and count,
then start with the appropriate last-slot register. A repeated prefix must
contain an even number of pages so each pass starts in the same physical
half. The branch retains its low PC bit when the first record replaces the
exit record. That row must exist on both pages.
After the extra passes the cursor continues through the remaining records.
There is no arbitrary SRAM jump. A local branch inside a pair can loop
without consuming a record.

## Native compiler and verification

From the compiler checkout, build the C++ MLIR tool as described in
`src/fabric/README.md`. For example, run

```sh
mkdir -p build
build/protocol-opt tests/grid12/programs/pages/pages.mlir --pages build/host
build/protocol-opt tests/grid12/programs/pages/replay.mlir --pages build/replay
bash tests/grid12/test-stream.sh
```

`grid12.auto_pages` keeps up to four rows resident. Longer sequences are
partitioned in order into one- or two-row groups using explicit idle exits.
A backedge must stay within a group. The compiler cannot infer when an
external peer permits a pause. `grid12.sram` selects playback and
`grid12.compact` selects five-byte records. `grid12.loop_pages` and
`grid12.repeats` require an even prefix followed by an exit page.
When extending a base image, supply the bank's payload high-water mark in
`grid12.payload_bytes`. Use `grid12.export_tags` to opt in to tag observations.

The hardware checkout replays fixed artifacts with `bash test/stream/run.sh`.
The [driver](../../test/stream/Program.h) shows host transactions and
[the cocotb scoreboards](../../test/cocotb_tests/test_refill.py) check
arbitration, faults and recovery through the pins.

## Refill timing and verification boundary

The [host and delivery proofs](../verification/formal/prove_refill.py) run with
`python -m architecture.verification.formal.prove_loader` in the PEak environment.
The flattened host RTL checks launch order, abort, cooldown and exclusive
SRAM response ownership. The PEak link proof starts with empty valid bits,
a valid destination, a free inactive half and an uninterrupted run.
It checks the target, byte, strobe, publication and parked fetch. With stable
selection, returned status is zero, one or two clocks old by row.
These separate proofs do not establish status freshness across an arbitrary
site change, a reset in flight or a clear that redirects the PC.

For a running cursor the three quiet cycles between launches put the first
five possible launch edges at 0, 4, 8, 12 and 16. Adding the last byte's
latch close gives the following **earliest possible** completion edges.

| Row | Close edge | At 50 MHz |
|---|---:|---:|
| Top | 18 | 360 ns |
| Middle | 19 | 380 ns |
| Bottom | 20 | 400 ns |

These are lower bounds from the first launch. They exclude startup, host
traffic, SRAM request and response delays, and subsequent status polling.
The [memory proof](../verification/formal/prove_memory.py) shows a persistent
request to one bank gets service within three clocks despite DMA contention.
An accepted read returns exactly two edges later. This bound starts at the
bank interface. Command traffic and changes of selection can still delay
issue upstream, so it is unsafe to use this bound as a page deadline.

Keep uninterrupted sampling loops resident. For a paged phase, require a
peer that permits a pause or a separately established worst-case refill
budget. A single sticky pending bit can retain one wakeup. It merges repeated
edges and cannot reconstruct sampled data or timing. A FIFO would need to
capture the required data and timing with a bounded stall and an overflow
policy. Reserving SRAM service could bound one source of delay at the cost
of host and payload bandwidth. An extra two-row buffer costs 40 data bits
per site plus control and only absorbs finite bursts.
