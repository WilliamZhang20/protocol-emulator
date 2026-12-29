"""Shared inventory for RTL emission and symbolic kernel verification."""

from architecture.config.loader import loader
from architecture.config.links import inject, row_hop, row_return, row_tap, switch_tap
from architecture.config.stage import byte_enable, stage, static_byte
from architecture.soc.framing import payload
from architecture.host.capture import host_capture
from architecture.host.refill import delivery, page_port, page_range, page_request, page_session, page_writer
from architecture.interconnect.switch import switch
from architecture.pe.datapath import frame_admission, line_step, timer_step
from architecture.pe.decode import phase_control
from architecture.pe.execute import transition
from architecture.pe.paging import fetch_guard, page_fence
from architecture.crc.island import (
    boundary,
    integrity_port,
    integrity_step,
    local_length,
    observe,
    take_byte,
)
from architecture.crc.stream import checksum
from architecture.host.command import command, descriptor, mailbox, param_stage, readback
from architecture.interconnect.datapath import datapath as event
from architecture.interconnect.ports import (
    connections, flags, gpio_group, logic_pins, pads, phase_data, services, temporal_pins,
)
from architecture.local.memory import receive, route, transmit
from architecture.logic.tile import paired_step
from architecture.memory.arbiter import arbiter
from architecture.memory.dma import page, transfer
from architecture.memory.segments import accounting, arbitrate, segment
from architecture.pe.feedback import feedback
from architecture.soc.chip import access, chip_pads
from architecture.soc.policy import verdict
from architecture.soc.streams import edge_return, endpoint, header, ingress, ownership, packets

# Keep array muxes for these kernels. Scalar muxes are the default elsewhere.
ARRAY_MUXES = {loader, switch, paired_step, event, arbiter}

KERNEL_NAMES = {
    loader: "grid12_loader",
    switch: "temporal_switch_kernel",
    paired_step: "paired_step",
    event: "io_event",
    arbiter: "dma_schedule",
    line_step: "temporal_line_step",
    timer_step: "temporal_timer_step",
    frame_admission: "temporal_frame_admission",
    phase_control: "phase_control",
    integrity_step: "temporal_integrity_step",
}

# The transition inlines its submodules. Standalone copies expose their
# individual ports to the combinational contracts in verification/kernels.sv.
BLOCKS = {
    "grid12_loader": (None, [loader]),
    "temporal_pe": ("pe/control.v.in", [
        fetch_guard, transition, line_step, timer_step, frame_admission, phase_control,
    ]),
    "temporal_grid": ("interconnect/grid.v.in", [switch]),
    "project": ("soc/chip.v.in", [access, chip_pads]),
    "logic_pe": ("logic/control.v.in", [paired_step]),
    "io_pe": ("interconnect/io.v.in", [event]),
    "stream_bank": ("memory/bank.v.in", [arbiter]),
    "tile_logic": ("interconnect/logic.v.in", [logic_pins, flags]),
    "edge_io": ("interconnect/edge.v.in", [pads, flags]),
    "packet_policy": ("soc/policy.v.in", [verdict]),
    "config_block": ("config/block.v.in", [byte_enable]),
    "config_store": ("config/store.v.in", [stage]),
    "page_rx": ("memory/page.v.in", [page]),
    "stream_reader": ("memory/reader.v.in", [transfer]),
    "stream_writer": ("memory/writer.v.in", [transfer]),
    "temporal_soc": (
        "soc/integration.v.in",
        [
            payload,
            host_capture,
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
    "host_interface": ("host/interface.v.in", [
        delivery, page_port, page_range, page_request, page_session, page_writer,
        command, descriptor, mailbox, param_stage, readback,
    ]),
    "temporal_fcs": ("crc/stream.v.in", [checksum]),
    "temporal_memory": ("memory/segments.v.in", [arbitrate, segment, accounting]),
    "temporal_array": ("pe/array.v.in", [
        inject, row_hop, row_tap, switch_tap, row_return, static_byte, page_fence,
        connections, services, gpio_group, temporal_pins, phase_data, feedback,
    ]),
}


def module(model, output):
    if model is logic_pins or model is temporal_pins:
        return output + "_pins"
    if model in KERNEL_NAMES:
        return KERNEL_NAMES[model]
    if model is flags:
        return "temporal_" + output + "_flags"
    if model is transfer:
        return "temporal_" + output.removeprefix("stream_") + "_transfer"
    return "temporal_" + model.Py.__name__.lower()
