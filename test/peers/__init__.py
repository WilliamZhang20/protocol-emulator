"""Built-in peers: simulated devices on the other end of the chip's wires.

A peer is written from the protocol's specification, independently of any
Spatial program, so it can referee the chip: a test fails when the chip
breaks the protocol's rules, not only when the data is wrong.

A peer class takes (bus, dut, name, **args) and provides:
  tasks()       coroutines that watch and drive its pins, run for the test
  write(data)   queue bytes for the peer to send to the chip
  finish()      optional end-of-test observation checks
  received      bytes it has received from the chip, oldest first
  problems      rules the chip broke, as messages
"""

import inspect
from peers.digital import BleSyncProbe, CecHeaderProbe, CecStartProbe, QiEnvelopeProbe, SdCmdProbe, SdFourLaneProbe
from peers.sd_interleaved import SdInterleavedProbe

from peers.ethernet import EthernetLink, EthernetStation

from peers.ps2 import Ps2Keyboard

from peers.swd import SwdTarget

from peers.jtag import JtagTap

from peers.i2c import I2cTarget
from peers.i3c import I3cTarget
from peers.i3c_controller import I3cController
from peers.i2c_controller import I2cController
from peers.spi import SpiDevice
from peers.spi_controller import SpiController
from peers.can import CanProbe
from peers.uart import UartDevice
from peers.serial import SerialDevice
from peers.coded import CodedDevice
from peers.usb import UsbHost


KINDS = {"ble_sync_probe": BleSyncProbe, "cec_header_probe": CecHeaderProbe,
         "cec_start_probe": CecStartProbe, "sd_four_lane_probe": SdFourLaneProbe,
         "qi_envelope_probe": QiEnvelopeProbe, "sd_cmd_probe": SdCmdProbe,
         "can_probe": CanProbe, "sd_interleaved_probe": SdInterleavedProbe, "ethernet_link": EthernetLink, "ethernet_station": EthernetStation, "ps2_keyboard": Ps2Keyboard, "swd_target": SwdTarget, "jtag_tap": JtagTap, "i2c_target": I2cTarget, "i3c_target": I3cTarget, "i2c_controller": I2cController, "i3c_controller": I3cController, "spi_device": SpiDevice, "spi_controller": SpiController, "uart_device": UartDevice, "serial_device": SerialDevice, "coded_device": CodedDevice, "usb_host": UsbHost}


def attach(spec, bus, dut):
    """Construct a peer from its plan entry, or return an error message."""
    kind = KINDS.get(spec["kind"])
    if kind is None:
        return f"there is no built-in peer `{spec['kind']}`; there are: {', '.join(KINDS)}"
    params = {name: p for name, p in inspect.signature(kind).parameters.items() if name not in ("bus", "dut", "name")}
    args = {key: value["pin"] if isinstance(value, dict) else value for key, value in spec["args"].items()}
    required = {name for name, p in params.items() if p.default is inspect.Parameter.empty}
    if not required <= set(args) <= set(params):
        return f"`{spec['kind']}` takes {', '.join(params)}" + (f"; it needs {', '.join(sorted(required - set(args)))}" if required - set(args) else "")
    try:
        return kind(bus=bus, dut=dut, name=spec["name"], **args)
    except ValueError as error:
        return str(error)
