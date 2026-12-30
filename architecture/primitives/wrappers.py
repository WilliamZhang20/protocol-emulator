"""Emit register declarations and clock edges from the models' LSB-first layouts."""
from pathlib import Path
import re

from architecture.crc.stream import STREAM
from architecture.io.command import BOX, DESCRIPTOR, LINK, SYNC
from architecture.memory.channel import layout
from architecture.mesh.fabric import TILES
from architecture.mesh.pins import SERVICES
from architecture.sequencer.registers import STATE


def expand(template, fields):
    text = (Path(__file__).resolve().parents[1] / template).read_text().rstrip()
    markers = re.compile(r"@(\w+)@")
    mismatch = set(markers.findall(text)) ^ fields.keys()
    if mismatch:
        raise ValueError(f"{template}: unmatched template fields {sorted(mismatch)}")
    return markers.sub(lambda match: fields[match[1]], text)


def bundle(layout, **aliases):
    unknown = aliases.keys() - layout.widths.keys()
    if unknown:
        raise ValueError(f"unknown register fields: {unknown}")
    return "{" + ",".join(aliases.get(k, k) for k in reversed(layout.widths)) + "}"


def registers(layout, *, ports=(), d="next_state", **aliases):
    lines = []
    for field, width in layout.widths.items():
        if field not in ports:
            size = f"[{width-1}:0] " if width > 1 else ""
            lines.append(f"  reg {size}{aliases.get(field, field)};")
    q = bundle(layout, **aliases)
    lines += [f"  wire [{layout.width-1}:0] current = {q};",
              f"  wire [{layout.width-1}:0] next_state;"]
    return {"REGISTERS": "\n".join(lines), "COMMIT": f"  always @(posedge clk) {q} <= {d};"}


def sequencer():
    ports = ("active", "level", "pulse", "rx_data", "rx_valid", "fault")
    lo = STATE.offsets["bits_left"]
    hi = lo + STATE.widths["bits_left"]
    # The counter alone uses a technology-specific reset mask after lowering.
    d = f"{{next_state[{STATE.width-1}:{hi}],frame_count,next_state[{lo-1}:0]}}"
    fields = registers(STATE, ports=ports, d=d, fmt="format")
    fields.update(COUNT_LO=str(lo), COUNT_HI=str(hi-1), COUNT_WIDTH=str(hi-lo))
    return fields


def host():
    descriptors, writes = [], []
    for name, address in (("rd", 0x06), ("wr", 0x0c), ("rd2", 0x44), ("wr2", 0x4c)):
        q = bundle(DESCRIPTOR, **{k: f"{name}_{k}" for k in DESCRIPTOR.widths})
        enable = "ctl_wr && !rd_locked" if name == "rd" else "ctl_wr"
        descriptors += [
            f"  wire [{DESCRIPTOR.width-1}:0] next_{name};",
            f"  temporal_descriptorstep {name}_step(rst_n,{enable},reg_a,c_data,",
            f"    {q},{name}_done,8'h{address:02x},next_{name});"]
        writes.append(f"    {q} <= next_{name};")
    return dict(
        DESCRIPTORS="\n".join(descriptors), DESCRIPTOR_WRITES="\n".join(writes),
        LINK=bundle(LINK, req="mem_req", we="mem_we", wait="mem_wait",
                    mem_data="mem_wdata", view="view_hi", pads="bb_val"),
        BOX=bundle(BOX, pending="pend", op="p_op", data="p_data", commit="param_we",
                   cell="param_cell", index="param_addr", value="param_data", oe="bb_oe", od="bb_od"),
        SYNC=bundle(SYNC, first="s1", second="s2", previous="s_prev", sample="pin_s1", pins="pin_s2"),
        LINK_MSB=str(LINK.width-1), BOX_MSB=str(BOX.width-1), SYNC_MSB=str(SYNC.width-1),
        HOST_MSB=str(LINK.width + BOX.width + SYNC.width - 1))


def depth_choice(pair, ring):
    return str(pair) if pair == ring else f"DEPTH == 2 ? {pair} : {ring}"


def channel(direction, handshake, available):
    """The ring ABI widens pointers and counts. Writers have no outstanding reads."""
    pair, ring = layout(True), layout(False)
    names = dict(address="next_addr", head="rd", tail="wr", bank="inflight_bank")
    widths = dict(head="PTR_W", tail="PTR_W", count="COUNT_W", inflight="COUNT_W")
    casts = {"PTR_W": "PW", "COUNT_W": "CW"}
    inputs = {} if direction == "reader" else dict(bank="1'b0", inflight="{CW{1'b0}}")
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

    control = expand("memory/channel.v.in", dict(
        DIRECTION=direction, HANDSHAKE=handshake, AVAILABLE=available,
        PW=depth_choice(pair.widths["head"], ring.widths["head"]),
        CW=depth_choice(pair.widths["count"], ring.widths["count"]),
        WIDTH=depth_choice(pair.width, ring.width), CURRENT=bundle(pair, **inputs)))
    return dict(CONTROL=control, WRITES="\n".join(writes))


def channel_offset(field, pair, ring):
    lo, hi = pair.offsets[field], ring.offsets[field]
    if lo == pair.width - 1 and hi == ring.width - 1:
        return "W-1"
    return str(lo) if lo == hi else f"({depth_choice(lo, hi)})"


def array():
    fields = dict(ROLES=TILES)
    for name, (a, b) in SERVICES.items():
        # Short banks repeat their four inputs. Their high select bit is masked.
        wires = a + b * (8 // len(b))
        fields[name] = "{" + ",".join(f"events[{x-20}]" for x in reversed(wires)) + "}"
    return fields


WRAPPERS = {
    "mesh/array.v.in": array,
    "temporal_soc.v.in": lambda: dict(ROLES=TILES),
    "sequencer/control.v.in": sequencer,
    "crc/stream.v.in": lambda: registers(STREAM, crc="state"),
    "io/host_interface.v.in": host,
    "memory/reader.v.in": lambda: channel("reader", "rvalid,consume", "valid"),
    "memory/writer.v.in": lambda: channel("writer", "valid,1'b0", "accept_ready"),
}


def wrapper(template):
    return expand(template, WRAPPERS.get(template, dict)())
