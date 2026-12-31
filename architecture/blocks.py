"""Shared inventory for RTL emission and symbolic kernel verification."""

from architecture.crc.island import (
    boundary, integrity_port, integrity_step, local_length, observe, take_byte,
)
from architecture.crc.stream import checksum
from architecture.io.capture import host_capture
from architecture.io.command import param_stage, readback
from architecture.io.datapath import datapath as event
from architecture.io.gpio import flags, gpio_group, pads
from architecture.io.link import descriptor_step, link_step
from architecture.io.packet_policy import header, ingress, verdict
from architecture.io.pads import chip_pads, reset_control
from architecture.logic_pe.tile import paired_step
from architecture.memory.arbiter import access, arbiter
from architecture.memory.channel import reader_ring, reader_step, writer_ring, writer_step
from architecture.memory.descriptors import ownership, packets, reader_event_step
from architecture.memory.dma import page
from architecture.memory.ports import edge_return, receive, route, transmit
from architecture.memory.segments import accounting, arbitrate, segment
from architecture.mesh.feedback import feedback
from architecture.serial_pe.boundary import position, reservation
from architecture.mesh.ports import connections, logic_pins, phase_data, services, temporal_pins
from architecture.mesh.switch import switch
from architecture.programming.links import inject, row_hop, row_return, row_tap, switch_tap
from architecture.programming.loader import loader
from architecture.programming.refill import (delivery, page_address, page_issue, page_port,
                                             page_range, page_request, page_session, page_writer)
from architecture.programming.stage import byte_enable, stage, static_byte
from architecture.serial_pe.datapath import frame_admission, line_step
from architecture.timer_pe.datapath import timer_step
from architecture.sequencer.decode import phase_control
from architecture.sequencer.execute import transition
from architecture.serial_pe.framing import endpoint, payload, publish_byte
from architecture.sequencer.paging import fetch_guard, page_fence, tap_classes

# Keep array muxes for these kernels. Scalar muxes are the default elsewhere.
ARRAY_MUXES = {loader, switch, paired_step, event, arbiter}

KERNEL_NAMES = {
    reader_event_step: "temporal_reader_events",
    loader: "grid12_loader",
    checksum: "temporal_checksum",
    link_step: "temporal_linkstep",
    descriptor_step: "temporal_descriptorstep",
    reader_step: "temporal_reader_channel",
    reader_ring: "temporal_reader_ring",
    writer_ring: "temporal_writer_ring",
    writer_step: "temporal_writer_channel",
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
# individual ports to the combinational contracts in verification/formal/kernels.sv.
BLOCKS = {
    "grid12_loader": (None, [loader]),
    "temporal_pe": ("sequencer/control.v.in", [
        fetch_guard, tap_classes, transition, line_step, timer_step, frame_admission, phase_control,
    ]),
    "temporal_grid": ("mesh/grid.v.in", [switch]),
    "project": ("project.v.in", [access, reset_control, chip_pads]),
    "logic_pe": ("logic_pe/control.v.in", [paired_step]),
    "io_pe": ("io/io.v.in", [event]),
    "stream_bank": ("memory/bank.v.in", [arbiter]),
    "tile_logic": ("logic_pe/tile.v.in", [logic_pins, flags]),
    "edge_io": ("io/edge.v.in", [pads, flags]),
    "packet_policy": ("io/packet_policy.v.in", [verdict]),
    "config_block": ("programming/block.v.in", [byte_enable]),
    "config_store": ("programming/store.v.in", [stage]),
    "page_rx": ("memory/page.v.in", [page]),
    "stream_reader": ("memory/reader.v.in", [reader_step, reader_ring]),
    "stream_writer": ("memory/writer.v.in", [writer_step, writer_ring]),
    "temporal_soc": ("temporal_soc.v.in", [
        payload, publish_byte, host_capture, local_length, take_byte, boundary,
        transmit, receive, route, observe, integrity_port, integrity_step,
        edge_return, ingress, endpoint, ownership, reader_event_step, header, packets,
    ]),
    "host_interface": ("io/host_interface.v.in", [
        delivery, page_address, page_issue, page_port, page_range, page_request, page_session, page_writer,
        link_step, descriptor_step, param_stage, readback,
    ]),
    "temporal_fcs": ("crc/stream.v.in", [checksum]),
    "temporal_memory": ("memory/segments.v.in", [arbitrate, segment, accounting]),
    "temporal_array": ("mesh/array.v.in", [
        inject, row_hop, row_tap, switch_tap, row_return, static_byte, page_fence,
        connections, services, gpio_group, temporal_pins, phase_data, feedback, position, reservation,
    ]),
}


def module(model, output):
    if model is logic_pins or model is temporal_pins:
        return output + "_pins"
    if model in KERNEL_NAMES:
        return KERNEL_NAMES[model]
    if model is flags:
        return "temporal_" + output + "_flags"
    return "temporal_" + model.Py.__name__.lower()
