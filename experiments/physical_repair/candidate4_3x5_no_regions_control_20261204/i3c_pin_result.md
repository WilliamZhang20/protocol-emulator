# 3x5 I3C pin regression (2026-12-04)

- Candidate contract: `mesh_3x5_sh4tc5_win`.
- RTL: current workspace `src/` sources, Verilator; top-level chip-pin test
  `cocotb_tests.test_chip.chip_i3c_sdr_target`.
- Compiled image: `experiments/grid_fabric/reorg/compiled/i3c_sdr_target.mesh_3x5_sh4tc5_win.*`.
- Initial result: **5/8 ENTDAA bytes**, followed by NACK. A pad-edge trace found
  the peer released SDA and raised SCL in the same simulator time. This could
  spuriously assert the target program's `sda.rise && scl` START/STOP detector.
  The test peer was corrected to preserve its full 40-cycle low phase: it now
  waits `half - hold` cycles after releasing SDA before raising SCL. At the
  declared 50 MHz clock and `half=40`, the intended SCL rate remains 625 kHz.
- With that peer timing correction, the RTL-only trace shows all eight queued
  identity bytes (`12 34 56 78 9A BC 07 44`) transferred from `tx_cell=13`.
  The functional sequence still fails after ENTDAA: when the controller sends
  assigned address byte `0x44` (dynamic address `0x22`), the target NACKs it
  (`ctl.received=[1]`, expected ACK status 0). Private reads/writes therefore
  remain unproved, and gate-level behavior remains untested. The current likely
  boundary is dynamic address capture/compare in the workload/compiler path;
  no root cause is established yet.
- The focused capture trace was run with Verilator and an RTL-only temporary
  Cocotb module. It reported capture/take events and learned values exactly as
  above; the harness caught and logged the functional failure, so its Cocotb
  PASS status is not a functional pass.
- The earlier temporary internal trace also showed that, in the invalid-timing run,
  TX requests stopped after byte `0x9A` with two words queued. That observation
  belongs only to the flawed peer waveform and is not evidence of a fabric
  start/request defect. The internal-hierarchy trace is diagnostic only and is
  not suitable for the shared RTL/gate test module; its cocotb `PASS` status
  only means the trace caught/logged the functional failure.
- Invocation:

  ```sh
  PATH=/home/wzhang20/Documents/protocol-emulator/.venv/bin:$PATH \
  CHIP_PROGRAM=i3c_sdr_target \
  make -C test SIM=verilator \
    SIM_BUILD=/tmp/protocol_emulator_i3c_3x5_sim
  ```

- This is RTL-only evidence. Gate-level I3C pin behavior is unverified. The
  older RTL-only internal trace in the 3x6 resource-screen archive is from a
  different candidate and does not identify this 3x5 failure's cause.
- No I3C-specific RTL was added. The next step is to specify capture/compare update semantics and a generic
  event-qualified capture control, then correct the workload to capture only
  the intended phase. Any fix must preserve static compare and general event
  routing, then pass pin and gate-level tests.
