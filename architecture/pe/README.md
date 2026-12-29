# Timer and serial PEs

Start in [TemporalPE](execute.py). Instantiate it once per site. On every
call the input ports supply the current four 20-bit rows, constants, events
and stream handshakes. The instance retains its [registers](registers.py).
See [check_cycles](../verification/check_cycles.py) for a running example.

## One edge

1. `_fetch` selects the row at the current PC, applies the [page fence](paging.py)
   and [decodes](decode.py) the [instruction](isa.py). A parked PE sees WAIT
   with its launch input tied low.
2. `__call__` sets defaults and handles reset, clear, live parameters and WAIT.
   All reads use the same snapshot of the previous state.
3. `_serial` handles SHIFT and XFER on S sites. It samples the old shift word
   before a simultaneous reload. `_time` handles DELAY, COUNT, STREAK, CLOCK
   and TIMEOUT on both roles. Only T accepts external phase correction.
   Timing and shifting share the 16-bit work register.
4. Conditional writes to the same field take priority in source order.
   One assignment commits the complete next state. The returned pins describe
   the cycle before that edge. Inspect `pe.registers` for the new state.

## Physical boundary

The `transition` adapter supplies arbitrary register contents to the same PE
for Magma and SMT. [Control wiring](control.v.in) connects the clock, the
instruction and operand latches, and named observation wires for proofs.
The [array](../mesh/array.v.in) connects each site to its switch. [Feedback](feedback.py)
tracks completion outside the PE.

[Refill transport](../config/refill.py) · [Page format](../config/pages.md) ·
[Logic PE](../logic/tile.py) · [Architecture index](../README.md)
