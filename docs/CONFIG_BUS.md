# GRID12 configuration bus

The [revision 7 loading procedure](../architecture/programming/README.md)
defines the byte sequence, hold interlock and release check.

Each site owns 64 configuration bytes. The 12 site records occupy offsets
0–767. Twelve switch records occupy 768–851. Stream bindings start at 852
and edge I/O starts at 856. See the [byte map](../architecture/programming/address_map.md)
for the additional fields packed into unused site bytes.

The [loader](../architecture/programming/loader.py) checks the cursor.
The [store](../architecture/programming/store.v.in) stages each write.
A [local decoder](../src/config_block.v) opens the selected latches while
the array is held. During RUN the [refill controller](../architecture/programming/pages.md) can update an inactive instruction pair from the host or a reserved SRAM range.
