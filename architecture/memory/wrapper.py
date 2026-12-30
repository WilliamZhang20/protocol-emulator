"""DMA channel storage and depth-specific pointer widths."""
from architecture.memory.channel import layout, reader_step, writer_step, reader_ring, writer_ring
from architecture.primitives.wrappers import bundle, expand, instance


def depth_choice(pair, ring):
    return str(pair) if pair == ring else f"DEPTH == 2 ? {pair} : {ring}"


def channel(read):
    """The ring ABI widens pointers and counts. Writers have no outstanding reads."""
    pair, ring = layout(True), layout(False)
    names = dict(address="next_addr", head="rd", tail="wr", bank="inflight_bank")
    widths = dict(head="PTR_W", tail="PTR_W", count="COUNT_W", inflight="COUNT_W")
    casts = {"PTR_W": "PW", "COUNT_W": "CW"}
    inputs = {} if read else dict(bank="1'b0", inflight="{CW{1'b0}}")
    writes = []
    for field in pair.widths:
        if field in inputs:
            continue
        name = names.get(field, field)
        width = widths.get(field, pair.widths[field])
        cast = casts.get(width)
        inputs[field] = f"{cast}'({name})" if cast else name
        offset = channel_offset(field, pair, ring)
        index = offset if width == 1 else f"{offset} +: {width}"
        writes.append(f"    {name} <= next_state[{index}];")

    direction = "reader" if read else "writer"
    available = "valid" if read else "accept_ready"
    bindings = dict(depth="CW'(DEPTH)", valid="rvalid" if read else "valid",
                    consume="consume" if read else "1'b0",
                    result=f"{{slot,store,{available},req,next_state}}")
    control = expand("memory/channel.v.in", dict(
        PAIR=instance(reader_step if read else writer_step, f"temporal_{direction}_channel", "control", **bindings),
        RING=instance(reader_ring if read else writer_ring, f"temporal_{direction}_ring", "control", **bindings),
        PW=depth_choice(pair.widths["head"], ring.widths["head"]),
        CW=depth_choice(pair.widths["count"], ring.widths["count"]),
        WIDTH=depth_choice(pair.width, ring.width), CURRENT=bundle(pair, **inputs)))
    return dict(CONTROL=control, WRITES="\n".join(writes))


def channel_offset(field, pair, ring):
    lo, hi = pair.offsets[field], ring.offsets[field]
    if lo == pair.width - 1 and hi == ring.width - 1:
        return "W-1"
    return str(lo) if lo == hi else f"({depth_choice(lo, hi)})"
