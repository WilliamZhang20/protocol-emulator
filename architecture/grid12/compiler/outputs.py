"""Optional output qualification on a spare GRID12 logic site."""

from architecture.grid12.compiler.mapping import Actor
from architecture.logic.isa import assemble, encode, truth_table


def qualify(actors, pads, io, requested, resolve):
    """Change an open-drain output only after two equal samples."""
    if not isinstance(requested, list) or any(
        type(p) is not int or p not in range(8) for p in requested
    ):
        raise ValueError("invalid output pad list")
    pending = set(requested)
    if len(pending) != len(requested):
        raise ValueError("invalid or repeated pad")
    majority = truth_table(lambda now, _, held, prev: now if now == prev else held)
    program = assemble(
        [
            encode(majority, pins=("in1", "in2", "q0", "q1"), initial=1),
            # LUT1 rotates its D input onto physical input 1.
            encode(0xFF00, initial=1),
        ]
    )
    result = []
    for pos, cell, index in pads:
        slot, field = divmod(pos, 80)
        cfg = (io >> (80 * slot + 40 + 6 * ((field - 52) // 12))) & 63
        pad = (cfg >> 1) & 7
        if pad in pending and field in (52, 64):
            if cfg != 1 + 2 * pad or (io >> (pos + 6)) & 63 != 1:
                raise ValueError(
                    "qualification requires an always-enabled open-drain pad"
                )
            source = resolve((str(cell), index))
            cell, index = f"qualify{pad}", 0
            actors.append(
                Actor(cell, "L", events=(("unused", 0), ("input", source)), lut=program)
            )
            pending.remove(pad)
        result.append((pos, cell, index))
    if pending:
        raise ValueError(f"missing output driver for pads {sorted(pending)}")
    return result
