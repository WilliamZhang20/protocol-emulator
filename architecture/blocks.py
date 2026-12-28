"""Shared inventory for RTL emission and symbolic kernel verification."""

from architecture.config.stage import stage
from architecture.host.refill import page_request, page_session, page_writer
from architecture.pe.paging import page_fence
from architecture.crc.island import (
    boundary,
    integrity_port,
    integrity_step,
    local_length,
    observe,
    take_byte,
)
from architecture.crc.stream import checksum
from architecture.host.command import command, descriptor, mailbox, readback
from architecture.interconnect.datapath import datapath as event
from architecture.interconnect.ports import connections, flags, pads, phase_data, services, gpio_group, logic_pins, temporal_pins
from architecture.local.memory import receive, route, transmit
from architecture.logic.datapath import datapath as lut
from architecture.memory.arbiter import arbiter
from architecture.memory.dma import page, transfer
from architecture.memory.segments import accounting, arbitrate, segment
from architecture.pe.feedback import feedback
from architecture.soc.policy import verdict
from architecture.soc.streams import edge_return, endpoint, header, ingress, ownership, packets

KERNEL_NAMES = {lut: "logic_lut", event: "io_event", arbiter: "dma_schedule"}

BLOCKS = {
    "logic_pe": ("logic/control.v.in", [lut]),
    "io_pe": ("interconnect/io.v.in", [event]),
    "stream_bank": ("memory/bank.v.in", [arbiter]),
    "tile_logic": ("interconnect/logic.v.in", [logic_pins, flags]),
    "edge_io": ("interconnect/edge.v.in", [pads, flags]),
    "packet_policy": ("soc/policy.v.in", [verdict]),
    "config_store": ("config/store.v.in", [stage]),
    "page_rx": ("memory/page.v.in", [page]),
    "stream_reader": ("memory/reader.v.in", [transfer]),
    "stream_writer": ("memory/writer.v.in", [transfer]),
    "temporal_soc": (
        "soc/integration.v.in",
        [
            local_length,
            take_byte,
            boundary,
            transmit,
            receive,
            route,
            observe,
            integrity_port,
            integrity_step,
            edge_return,
            ingress,
            endpoint,
            ownership,
            header,
            packets,
        ],
    ),
    "host_interface": ("host/interface.v.in", [page_request, page_session, page_writer, command, descriptor, mailbox, readback]),
    "temporal_fcs": ("crc/stream.v.in", [checksum]),
    "temporal_memory": ("memory/segments.v.in", [arbitrate, segment, accounting]),
    "temporal_array": ("pe/array.v.in", [page_fence, connections, services, gpio_group, temporal_pins, phase_data, feedback]),
}


def module(model, output):
    if model is logic_pins or model is temporal_pins:
        return output + "_pins"
    if model in KERNEL_NAMES:
        return KERNEL_NAMES[model]
    if model is integrity_step:
        return "temporal_integrity_step"
    if model is flags:
        return "temporal_" + output + "_flags"
    if model is transfer:
        return "temporal_" + output.removeprefix("stream_") + "_transfer"
    return "temporal_" + model.Py.__name__.lower()
