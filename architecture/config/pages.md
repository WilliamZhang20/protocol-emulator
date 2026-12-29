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

Only the inactive pair accepts writes. The shared staged configuration
bus commits one byte per transaction. A complete waiting pair blocks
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

## Host commands

Use the usual host byte or nibble protocol with RUN active. The single writer
services one target at a time. Completed pages stay with their PE.

| Register | Operation |
|---|---|
| 0x2060 write | Select the zero-based site and abort any partial transfer or automatic sequence. This also acknowledges a fault. |
| 0x2060 read | Bit 0 enabled, 1 upper half owned, 2 full next page, 3 parked, 4 automatic playback, 5 outstanding read, 6 fault, 7 armed. |
| 0x2061–65 | Write all five bytes in order after selection. Reselect for each new host page. |
| 0x2066–67 | Write first and inclusive last absolute SRAM slot. The second write starts autonomous playback. |

For host delivery, wait for automatic and outstanding bits to clear, select
the site, check enabled and wait for full to clear. Send five bytes and
check fault and armed both cleared. An incorrect offset or a write to a
full half faults. Reselect and restart at byte zero. Continue feeding pages
without a hardware program length limit.

SRAM records are eight-byte aligned. Store the five bytes followed by
three reserved zeros. Slot n starts at byte 8n. West sites use slots 0–127,
east sites 128–255. A range must ascend within the target bank. Stage
records before playback and keep them immutable until the reader finishes.
The controller shares the host SRAM port and waits behind active host
accesses. The two payload DMA ports retain their round-robin service.
A 256-byte reservation holds 32 records and leaves 768 bytes of local
payload capacity. Full-bank ping-pong leaves no space for code.

## Native compilation

Build protocol-opt using the [C++ MLIR instructions](../../protocol/README.md).
From the repository root run

```sh
build/protocol-opt protocol/mlir/examples/grid12/pages.mlir --pages build/host
build/protocol-opt protocol/mlir/examples/grid12/prefetch.mlir --pages build/auto
```

The target accepts a module of ordered grid12.row operations. Each takes
a label and opcode. The yes and no labels default to the current row.
Launch (start), step and pred default to always (1), with 0 for never and
2–7 for the six physical event bindings. Param and tag default to zero.
Declare the physical site with grid12.site and up to three 16-bit constants
with grid12.params. Branches may target either row of the same or next
pair. An older page must be supplied as a new record. This explicit
low-level interface does not automatically partition high-level processes.

The compiler emits PREFIX.bin for boot, PREFIX.pages for subsequent
records and JSON with site, page count and byte base. The optional last
argument is a revision 7 base image whose static bindings are retained.
Use an otherwise unused temporal site. With grid12.sram the compiler
reserves records down from the end of the local bank. When supplying a
base image, specify grid12.payload_bytes as the exclusive high-water mark
of all local live payload allocations, including both DMA directions.
The compiler rejects overlap with that reservation. A raw boot image
contains no runtime descriptor lifetimes, so the caller must declare this
bound accurately. Without a base image the default taps expose the four
completion tags.

To combine a native ping-pong stream with pages in one compilation, append
`--pages protocol/mlir/examples/grid12/prefetch.mlir` to the
`--grid12 HZ --ping-pong PREFIX PINS BLOCK_BYTES` command. The compiler
computes the payload high-water mark from the assigned DMA buffers and
rejects a PE occupied by alternating capture. With four records (32 bytes)
and duplex payload, 496 bytes per direction fit in the bank. A 497-byte
block in each direction exceeds capacity. The combined command emits
the same stream header and the page records. The CRC and page options
are separate in this command.

Use [Program.h](../../protocol/mlir/Program.h) with the same bus as
Stream.h. Call stage before RUN and play after RUN for SRAM, or call
refill with each record in host mode. A false return means retry later.

## Length regression

`protocol/mlir/test-stream.sh` assembles and executes a host program with
2,048 refills and an east SRAM program with 128 refills (slots 128–255).
Each pair contains one live instruction and one trap. The live instruction
selects a pseudorandom row of the next pair. A wrong entry stalls permanently.
The test checks host ownership after each pair and a unique terminal tag
through the pins. This exercises 2,049 and 129 live instructions respectively,
including the boot pair. These lengths describe test cases. The host path
can keep supplying more pairs, and the SRAM path shares capacity with data.
