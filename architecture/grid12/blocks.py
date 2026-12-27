"""Shared inventory for RTL emission and symbolic kernel verification."""

from architecture.grid12.config.stage import stage
from architecture.grid12.crc.stream import checksum
from architecture.grid12.host.command import command, mailbox, descriptor, readback
from architecture.grid12.interconnect.ports import flags, pads, sink
from architecture.grid12.memory.dma import transfer, page
from architecture.grid12.memory.segments import accounting, arbitrate, segment
from architecture.grid12.pe.feedback import feedback
from architecture.grid12.soc.policy import verdict
from architecture.grid12.soc.streams import ingress, endpoint, ownership, header, packets

BLOCKS = {
    "tile_logic": ("interconnect/logic.v.in", [flags]),
    "sink_mux": ("interconnect/sink.v.in", [sink]),
    "edge_io": ("interconnect/edge.v.in", [pads, flags]),
    "packet_policy": ("soc/policy.v.in", [verdict]),
    "config_store": ("config/store.v.in", [stage]),
    "page_rx": ("memory/page.v.in", [page]),
    "stream_reader": ("memory/reader.v.in", [transfer]),
    "stream_writer": ("memory/writer.v.in", [transfer]),
    "temporal_soc": ("soc/integration.v.in", [ingress, endpoint, ownership, header, packets]),
    "host_interface": ("host/interface.v.in", [command, descriptor, mailbox, readback]),
    "temporal_fcs": ("crc/stream.v.in", [checksum]),
    "temporal_memory": ("memory/segments.v.in", [arbitrate, segment, accounting]),
    "temporal_array": ("pe/array.v.in", [feedback]),
}


def module(model, output):
    if model is flags:
        return "temporal_" + output + "_flags"
    if model is transfer:
        return "temporal_" + output.removeprefix("stream_") + "_transfer"
    return "temporal_" + model.Py.__name__.lower()
