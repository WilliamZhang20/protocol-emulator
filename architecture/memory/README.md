# SRAM and DMA

Each SRAM bank has a local [arbiter](arbiter.py), a reader and a writer.
[Channel control](channel.py) tracks FIFO state and outstanding reads.
[Port selection](ports.py) connects the serial sites on each edge.
[Segment control](segments.py) handles a transfer across the bank boundary.
[Descriptor control](descriptors.py) retains ownership during retries and records
completed packets.

All four serial-capable PEs sit on the two outer columns. The west byte
port reaches sites 4 and 8. The east port reaches 7 and 11. Each port
uses local ready/valid bytes for codecs and multi-bit transfers. The
second east receive page has an independent two-way selection. West
trailer and active status use a two-site selector. Interior sites have
no DMA byte binding. Direct bit transfers continue through switches 4
and 7 without consuming a serial PE. The compiler checks site ownership
for both directions and both pages.

Each island contains a reader, writer and round-robin host port. A command
crossing row 1023 becomes two sequential segments. Each segment owns its
reader or writer until the local FIFO drains. A remote endpoint transfers
ready/valid bytes with the owning island. No SRAM address crosses per beat.
The allocator places concurrent readers in distinct banks and does the same
for writers. The runtime must honor the allocated ranges to guarantee
forward progress with indefinitely stalled streams.

## Receive path

The primary receive stream can compare each accepted byte before a one-entry
gate. Bytes 290–293 hold the value, mask, gate tap and capture tap. The latter
two bytes use bit 6 to enable the function and bits 0–5 to select a PE output.
Selectors 50 and 51 carry registered match and mismatch events. An optional
second page endpoint occupies the upper nibble of byte 855. The two pages
reserve the last 512 bytes of bank 1.

See the [byte map](../programming/address_map.md) and [island checks](../verification/check_islands.py).
The separate [row-memory experiment](../../experiments/row_memory/README.md)
compares alternative SRAM connections.
