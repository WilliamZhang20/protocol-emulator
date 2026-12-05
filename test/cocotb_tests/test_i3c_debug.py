import cocotb
import os
from cocotb.triggers import RisingEdge
from cocotb_tests.test_chip import ChipPort
from cocotb_tests.test_mesh_compiled import Failure, load, run_test
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = os.environ.get('CHIP_CONTRACT', 'mesh_3x5_sh4tc5_win')
COMPILED = Path(os.environ.get(
    'CHIP_COMPILED_DIR', ROOT / 'experiments/grid_fabric/reorg/compiled'))
STEM = COMPILED / f'i3c_sdr_target.{CONTRACT}'

async def trace(dut, mesh, words, reader):
    previous = None
    selected_tile = mesh.cells[8].shifter.tile
    selected_core = selected_tile.core
    while True:
        await RisingEdge(dut.clk)
        local = tuple(int(mesh.local_out[i].value) for i in range(18))
        # The three logic PEs hold the source-level LUT state for this map.
        # Keep this in the explicitly RTL-only debug module; shared RTL/GL
        # tests continue to observe only top-level pins and host status.
        logic_q = tuple(
            int(getattr(mesh.cells[c], 'logic_').tile.core.q.value)
            for c in (0, 15, 17)
        )
        req = int(mesh.tx_req.value)
        tx_cell = int(mesh.tx_cell.value)
        core_state = (int(selected_core.io.value), int(selected_core.auto_pull.value),
                      int(selected_core.start_sel.value), int(selected_core.trigger.value),
                      int(selected_tile.s.value), int(selected_core.start.value),
                      int(selected_core.active_r.value), int(selected_tile.tx_grant.value))
        sample = (local, logic_q, req, tx_cell, int(words.tx_valid.value), int(words.tx_ready.value), core_state)
        if sample != previous:
            dut._log.info('DBG state local=%s logic_q=%s tx_req=%05x tx_cell=%d selected_req=%d tx_valid=%d tx_ready=%d io=%04x auto_pull=%d start_sel=%d trigger=%d sinks=%02x start=%d active=%d grant=%d pins(in,oe,out)=%02x/%02x/%02x',
                local, logic_q, req, tx_cell, (req >> tx_cell) & 1, sample[4], sample[5], *core_state, int(dut.user_project.uio_in.value),
                int(dut.user_project.uio_oe.value), int(dut.user_project.uio_out.value))
            previous = sample
        if int(words.tx_valid.value) and int(words.tx_ready.value):
            dut._log.info('DBG word TX byte=%02x eop=%d reader rem=%d q=%d inflight=%d active=%d tx_req=%05x tx_cell=%d',
                int(words.tx_data.value) & 0xff, (int(words.tx_data.value) >> 8) & 1,
                int(reader.remaining.value), int(reader.queued.value), int(reader.outstanding.value),
                int(reader.active.value), int(mesh.tx_req.value), int(mesh.tx_cell.value))

@cocotb.test()
async def i3c_debug(dut):
    vector, interface, plan = load(str(STEM))
    test = plan['tests'][0]
    port = ChipPort(dut, vector, interface)
    mesh = dut.user_project.fabric.fabric
    words = mesh.words
    reader = dut.user_project.fabric.reader
    watcher = cocotb.start_soon(trace(dut, mesh, words, reader))
    try:
        await run_test(dut, port, interface, plan, test, 0)
    except Failure as e:
        dut._log.error('DBG test failure: %s', e)
    watcher.cancel()
