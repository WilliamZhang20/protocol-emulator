"""Direct mesh regression entry point."""
import os
import cocotb
from cocotb_tests.runner import DirectPort, run_program


@cocotb.test()
async def mesh_compiled_program(dut):
    failures = await run_program(dut, os.environ['MESH'], DirectPort)
    assert not failures, failures
