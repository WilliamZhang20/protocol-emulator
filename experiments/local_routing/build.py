"""Emit only structural wiring and registers around PEak kernels."""

import argparse
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from architecture.mesh.fabric import STEP, TILES, linked
from architecture.memory import ports as memory
from architecture.temporal_pe.framing import payload
from experiments.local_routing.kernels import (
    hop,
    lane_model,
    pad_select,
    switch_model,
)
from experiments.local_routing.layout import Layout
from architecture.peak_lower import lower

HERE = Path(__file__).parent


def models(layout):
    return {
        **memory.MODELS,
        "local_hop": hop,
        "local_pad": pad_select,
        "local_payload": payload,
        f"local_pick_{layout.fanin}": lane_model(layout.fanin),
        "local_small": lane_model(8),
    }


def switches(layout):
    return {"local_switch": switch_model(layout, False), "local_corner": switch_model(layout, True)}


def bus(items):
    return "{" + ",".join(reversed(items)) + "}"


def pool(name, indices):
    return bus(["1'b0" if i is None else "1'b1" if i == -1 else f"{name}[{i}]" for i in indices])


def sinks(layout):
    bits = layout.fanin.bit_length() - 1
    count = layout.shared or 9
    yield """module sink_mux #(parameter SINKS=9, USED=SINKS)(
    input wire [(SINKS>8 ? 54 : 48)-1:0] sel, input wire narrow,
    input wire [59:0] source, output wire [SINKS-1:0] sinks);
  wire [8:0] selected;"""
    for j in range(count):
        if j == 8:
            yield "  if (SINKS>8) begin: ninth"
        yield f"  local_pick_{layout.fanin} pick{j}({pool('source', layout.sink(j))},sel[{j * bits} +: {bits}],selected[{j}]);"
        if j == 8:
            yield "  end"
    if layout.shared:
        # Constants and up to six shared inputs. Four-input variants add feedback.
        extra = ",source[1:0]" if count == 4 else ""
        yield f"""  for (genvar i=0;i<SINKS;i=i+1) begin: distribute
    local_small pick({{selected[{count - 1}:0]{extra},2'b10}},sel[{bits * count}+3*i+:3],sinks[i]);
  end"""
    else:
        yield "  assign sinks=selected[SINKS-1:0];"
    yield "endmodule"


def wiring(layout):
    for path in layout.paths:
        prev = None
        for p in path:
            packet = "{cfg_addr,cfg_data}" if prev is None else f"packet[{prev}]"
            valid = "cfg_strobe" if prev is None else f"valid[{prev}]"
            yield f"""  local_hop hop{p}(cfg_reset_n,run,{valid},{packet},packet[{p}],4'd{p},valid[{p}],
    {{next_write[{p}],next_valid[{p}],next_packet[{p}]}});"""
            prev = p
    for p, q, i in layout.edges():
        yield f"  assign arrival[{q}][{i}]=link[{p}][{i}];"
    for p, role in enumerate(TILES):
        owner = layout.owner(p)
        adjacent = [f"taps[{4 * (p + STEP[d])}]" if linked(p, d) else "1'b0" for d in range(4)]
        extra = bus(adjacent + ["12'b0"]) if layout.neighbor else "16'b0"
        if p == 0:
            extra = "io_events"
        # Only edge sites receive DMA status. Interior taps retain the four
        # host pulses. Paired mode shares the switch of the right-hand pair.
        if p == 0:
            local = "io_events"
        elif p % 4 in (0, 3):
            local = f"service[{16 * (p % 4 == 3)}+:16]"
        else:
            local = "{12'b0,service[3:0]}"
        yield f"  assign src[{p}]={{{extra},{local},arrival[{owner}],taps[{4 * p}+:4]}};"
        if layout.paired:
            yield f"  assign injection[{p}]={{taps[{4 * (p ^ 1)}+:4],src[{p}]}};"
        else:
            yield f"  assign injection[{p}]={{4'b0,src[{p}]}};"
        for i in range(24):
            if not any(
                i in layout.lanes(d) and layout.neighbor_site(p, d ^ 1) is not None
                for d in range(4)
            ):
                value = "1'b0"
                for side, col in enumerate((0, 3)):
                    if p % 4 == col and i in layout.lanes(side):
                        k = i - layout.lanes(side).start
                        if k < 4:
                            value = f"memory_in[{side * 12 + 4 * (p // 4) + k}]"
                yield f"  assign arrival[{p}][{i}]={value};"
        module = "local_switch" if p else "local_corner"
        yield f"  {module} switch_{p}(injection[{p}],routes[{p}],drive[{p}]);"
        for d in range(4):
            if layout.neighbor_site(p, d) is None:
                continue
            for k, i in enumerate(layout.lanes(d)):
                bank = "arrival" if layout.straight(p, d, k) else "drive"
                yield f"  switch_track_buf track_{p}_{i}({bank}[{p}][{i}],link[{p}][{i}]);"
        # Route fields occupy unused bytes in each existing 64-byte page.
        for offset, base in enumerate((0, 30) if role == "L" else (10, 16)):
            mask = (layout.mask(p) >> (48 * offset)) & ((1 << 48) - 1)
            yield f"""  config_block #(.BASE({base}),.BYTES(6),.MASK(48'h{mask:012x})) route_cfg_{p}_{offset}(
    write[{p}],{{5'b0,packet[{p}][13:8]}},packet[{p}][7:0],cfg_rn,routes[{p}][{48 * offset}+:48]);"""
    for side, col in enumerate((0, 3)):
        for row in range(3):
            site = 4 * row + col
            owner = layout.owner(site)
            port = side * 3 + row
            # Expose the local tap bank plus the first two arrivals per side.
            inputs = [f"taps[{4 * site}+:4]"]
            for d in range(4):
                inputs.append(f"arrival[{owner}][{layout.lanes(d).start}+:2]")
            inputs.append(f"memory_in[{4 * port + 2}+:2]")
            yield f"  local_route mem_{site}({bus(inputs)},mem_cfg[{12 * port}+:12],memory_out[{3 * port}+:3]);"
    # Incoming westbound and northbound tracks at the pad corner.
    pins = [f"arrival[0][{i}]" for d in (1, 2) for i in layout.lanes(d)]
    pins = (pins + ["1'b0"] * 10)[:10]
    yield "  assign edge_pool=" + bus(["taps[3:0]"] + pins) + ";"


def build(layout, out):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    parts = ["`default_nettype none", *sinks(layout)]
    parts.append(
        (HERE / "array.v.in")
        .read_text()
        .replace("@ROLES@", TILES)
        .replace("@WIRING@", "\n".join(wiring(layout)))
    )
    parts.append("`default_nettype wire")
    parts.extend(kernels(layout.fanin))
    parts.extend(emit(switches(layout)))
    out.write_text("\n".join(parts))


@lru_cache(maxsize=3)
def kernels(fanin):
    return emit(models(Layout(fanin=fanin)))


def emit(blocks):
    parts = []
    with TemporaryDirectory() as tmp:
        for name, model in blocks.items():
            path = Path(tmp) / name
            lower(model, name, path, scalar=True)
            parts.append(path.with_suffix(".v").read_text())
    return parts


def options(parser):
    for key, default in vars(Layout()).items():
        parser.add_argument(
            "--" + key, default=default, type=int if isinstance(default, int) else str
        )
    return parser


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="build/local/fabric.v")
    args = vars(options(parser).parse_args())
    output = args.pop("output")
    build(Layout(**args), output)
