import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge

from peers.i3c import I3cTarget
from peers.i3c_controller import I3cController


class Bus:
    def __init__(self):
        self.drive = {}
        self.trace = []

    def level(self, pin):
        return min([1, *(v for (p, _), v in self.drive.items() if p == pin)])

    async def trace_bus(self, dut):
        previous = None
        while True:
            await RisingEdge(dut.clk)
            state = (self.level(0), self.level(1))
            if state != previous:
                self.trace.append(state)
                previous = state


async def start_peers(dut, pid=0x123456789ABC, bcr=0x07, dcr=0x44):
    bus = Bus()
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    target = I3cTarget(bus, dut, "target", 0, 1, pid=pid, bcr=bcr, dcr=dcr)
    controller = I3cController(bus, dut, "controller", 0, 1, half=12, hold=2,
                               assigned_address=0x22)
    for task in target.tasks() + controller.tasks():
        cocotb.start_soon(task)
    cocotb.start_soon(bus.trace_bus(dut))
    await ClockCycles(dut.clk, 3)
    return target, controller


@cocotb.test()
async def entdaa_and_private_write(dut):
    target, controller = await start_peers(dut)
    identity = await controller.entdaa()
    expected_identity = [0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC, 0x07, 0x44]
    assert identity == expected_identity, f"ENTDAA identity {identity!r}; events={target.events!r}"
    assert controller.acknowledgements == [True, True, True, True], (
        f"expected ACK for broadcast, ENTDAA, broadcast read, and assigned address; "
        f"got {controller.acknowledgements!r}; events={target.events!r}"
    )
    assert target.dynamic_address == 0x22, target.dynamic_address
    assert not target.daa, "target remained in ENTDAA after address assignment"
    controller.write([0x44, 0xA5, 0x5A])
    await ClockCycles(dut.clk, 1000)
    assert controller.received == [0, 0, 0], controller.received
    assert target.received == [0xA5, 0x5A], f"private write bytes {target.received!r}; events={target.events!r}"
    assert not target.problems, target.problems


@cocotb.test()
async def rejects_bad_assignment_parity(dut):
    target, controller = await start_peers(dut)
    identity = await controller.entdaa(bad_address_parity=True)
    assert identity == target.identity, f"identity mismatch: {identity!r}"
    assert controller.acknowledgements[-1] is False, (
        f"target should NACK malformed address byte: {controller.acknowledgements!r}"
    )
    assert target.dynamic_address is None, target.dynamic_address
    assert target.problems and "invalid ENTDAA address byte" in target.problems[0], target.problems


@cocotb.test()
async def stops_after_premature_identity_nack(dut):
    target, controller = await start_peers(dut)
    identity = await controller.entdaa(nack_identity_at=2)
    assert len(identity) == 3, f"controller read past its NACK: {identity!r}"
    assert target.dynamic_address is None, target.dynamic_address
    assert not target.received, target.received


@cocotb.test()
async def queues_private_writes_with_repeated_start(dut):
    target, controller = await start_peers(dut)
    await controller.entdaa()
    controller.write([0x44, 0xA5])
    controller.write([0x44, 0x5A])
    await ClockCycles(dut.clk, 1000)
    assert controller.repeated_starts >= 1, controller.repeated_starts
    assert target.received == [0xA5, 0x5A], target.received
    assert not target.problems, target.problems
