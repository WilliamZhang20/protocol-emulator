"""Checksum state and byte-stream interface."""
from architecture.crc.stream import STREAM, checksum
from architecture.primitives.wrappers import instance, registers


def stream():
    outputs = "{failed,checking,tail_byte,tail_valid,packed_width,consume,serial,next_state}"
    return dict(registers(STREAM, crc="state"),
                STEP=instance(checksum, "temporal_checksum", "step", result=outputs))
