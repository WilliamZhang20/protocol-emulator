# GRID12 configuration bus

The [revision 3 loading procedure](../architecture/grid12/config/README.md)
defines the byte sequence, hold interlock and release check.

Each site owns 64 configuration bytes. The 12 site records occupy offsets
0–767. Twelve switch records occupy 768–851. Stream bindings start at 852
and edge I/O starts at 856. See the [byte map](../architecture/grid12/README.md#physical-addresses)
for the additional fields packed into unused site bytes.

The [loader](../architecture/grid12/config/loader.py) checks the cursor.
The [store](../architecture/grid12/config/store.v.in) stages each write.
A [local decoder](../src/config_block.v) opens the selected latches while
the array is held. Neither SRAM stores instructions.
