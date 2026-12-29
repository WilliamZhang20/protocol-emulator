# Host command and register reference

The configuration window is decoded by its high nibble. GRID12 revision 7 requires a contiguous 896-byte image.
Follow the [GRID12 loading sequence](../architecture/programming/README.md)
for hold, clear and release. The register descriptions below include
legacy capabilities. Availability depends on the selected fabric.

```text
host_interface: the host side of the chip. The link is the chip's 12 host
pins: `data` (stable while `strobe` is high), `op`, and
`strobe`, synchronized here; a command is a strobe rise.

Commands (op):
  0  address[7:0]  <= data
  1  address[15:8] <= data
  2  write data at address; address + 1
  3  read at address into read_data (the chip's uo pins); address + 1
  4  host events: data[3:0] for one clock (the mesh's host_ev)
  5  clear the sticky flags (seen)
  6  nibble: data[3:0] is the high nibble of the next command's data,
     and the read view (below) shows read_data[7:4]
  7  bit-bang: data = {mask[3:0], value[3:0]}. Each host-claimed pad
     k = 0-3 (BB_OE[k]) whose mask bit is set takes value[k]; mask 0
     means all four. In the same command read_data takes the chip's
     eight pads as they are now (synchronized, pad k on bit k), so one
     strobe both sets and samples. In nibble mode the mask is the high
     nibble (a command 6 before it), so one strobe sets all claimed pads
     0-3 and the read view shows pads 0-3 (a command 6 then shows 4-7).

Host bit-banging (R2): a pad the host claims (BB_OE) is driven from
BB_VAL, push-pull or open drain (BB_OD), and whatever the mesh would
drive on it is ignored; the mesh still reads it. Pads the host does not
claim stay with the mesh, unchanged and with no added clock of delay.

Nibble mode (CTRL[3], default off): the host link uses data[3:0] only,
and the chip's ui[7:4] and uo[7:4] become protocol pins (project.v,
split pads 4-7). A command's data is {high nibble, data[3:0]}, the high
nibble 0 unless a command 6 set it; every command but 6 clears it and
returns the read view to read_data[3:0]. So a data byte of 16 or more
takes two strobes (6, then the command), and reading a byte takes a
command 3 (low half on uo[3:0]) and a command 6 with data 0 (high half).
With CTRL[3] clear the link is the full byte, as without nibble mode.
A command that arrives while an SRAM access or a configuration write is
in flight waits for it (one is held); the host leaves a few clocks
between strobes anyway.

Address map:
  0x0000-0x07FF  SRAM (bit 10 selects the bank), through mesh_soc's
                 host port
  0x1000-0x1FFF  configuration bytes (config_store: byte b = vector bits
                 [8b, 8b+8)); written only while the mesh is held; read 0
  0x2000-       control registers:
    00 CTRL      [0] run [1] hold (reset 1) [3] nibble mode (reset 0);
                 writing [2]=1 invalidates and arms GRID12 or clears the legacy
                 configuration, only in a write that also sets [1] (the
                 mesh stays held: what the latches feed is quiescent, as
                 for configuration writes). The mesh runs while
                 run && !hold.
    01 STATUS    [7] ready (configuration loaded) [6] reader active
                 [5] reader done (since its start) [4] writer active
                 [3] writer done (since its start)
    02/03 reader base [7:0]/[10:8]  04/05 reader length; write 06: start
    08/09 writer base               0A/0B writer length; write 0C: start
    0D/0E bytes written so far [7:0]/[10:8] (read)
    07 packets (read): [2:0] descriptors queued, [6] overflow, [7] the
       oldest's error bit; write: remove the oldest
    1E/1F the oldest packet's end in the region [7:0]/[10:8] (read)
    10-17 sticky flags seen[8k +: 8] (read), 4 per cell; 26 seen[71:64]:
       the edge io units' (cells 15 and 16 in flag numbering)
    18 parameter cell, 19 parameter register, 1A/1B parameter value;
       writing 1B writes the parameter (mesh param port) a clock later
    1C write: host events data[3:0]   1D write: clear the sticky flags
    20/21 holding registers full (read), one bit per cell: a host-fed
       stream writes its next byte (parameter register 7) when clear
    22/23 receive registers full (read), one bit per cell: a byte from a
       shifter outside the word network waits there
    24/25 receive overrun (read): a byte came while the register was full
       (dropped); cleared when the mesh stops
    28 BB_OE   pads the host claims, bit k = pad k (reset 0: the mesh's)
    29 BB_OD   claimed pad k is open drain (1: driven low for 0,
               released for 1) or push-pull (0)
    2A BB_VAL  claimed pads' values (pads 4-7 are set only here)
    2B PINS    (read) the eight pads now, synchronized
    30+c  cell c's received byte (read); the read empties the register
Second DMA pair control offsets: 40/41 TX base, 42/43 TX length,
44 TX start, 45 status (same stream bits as 01), 48/49 RX base,
4A/4B RX length, 4C RX start, 4D/4E RX byte count.
50/51, 52/53 committed counts for two independent secondary RX pages.
```

## Live instruction refill

See [two-row paging, host registers 0x2060–0x206B and native MLIR examples](../architecture/programming/pages.md).
