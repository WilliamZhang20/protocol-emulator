# Protocol-family coverage

See the [GRID12 randomized trials](blind/README.md) for the follow-up to this pilot.

The 1,354 mapped images measure regression coverage. For generalization,
count distinct new wire protocols once each. Following the
[Nuntius trial](https://github.com/AKLN0401/Nuntius/blob/main/docs/flexibility_trial.md),
freeze RTL before a trial and require independent decoding of actual chip pins.
This pilot used RTL from 14e4b0e and the GRID15 gate netlist from GitHub
run 52025106338. It was an engineering pilot, without a random draw.

## Screening

Run from the repository root with sigrok-cli 0.7.2 and libsigrokdecode
0.5.3 (Debian bookworm).

```sh
python tools/sigrok_coverage.py > /tmp/pool.csv
diff -u experiments/sigrok/pool.csv /tmp/pool.csv
```

[The inventory](pool.csv) lists 60 direct logic decoders out of 111.
The remaining 51 consume other decoders' output. The candidate pool has
29 entries. Required channels are a lower bound, even zero for UART with
optional RX and TX. Screen for four bidirectional pads. The nibble link
adds four split pads with separate inputs and outputs. IEEE-488 needs
more wires for a full parallel transaction. AC97 and LPC exceed the
conservative 10 MHz trial clock budget at 50 MHz. Exclude measurement
tools, processor buses, SPI display commands, and existing coverage
including partial CEC and Qi. Ethernet and I³C already have chip tests
and have no direct decoder in this inventory. USB-PD uses a separate
wire protocol from USB data.

Candidates still require a role, speed, pad direction, transceiver and
buffer review. A digital decoder cannot establish electrical compliance.
For the next trial freeze the CSV, RTL revision, role, payload rules and
test budget before selection. Sample one ID per candidate class using a
published future random seed, with no replacements. Report every draw,
including failures. Require payload and timing checks, a responding peer
for request/response protocols, and the same result at RTL and gates.
Record incomplete stages separately. Never count a pin fit as a pass.

## WS281x transmit pilot

The [test](../../test/cocotb_tests/sigrok_trial.py) reuses the SPI fixture's
serializer with a five-cycle half period. Only MOSI connects to the LED.
Each bit occupies six serial periods. GRB 34 A5 C7 produces RGB #A534C7.
The host pre-encodes symbols. The hardware clocks them from SRAM.
GRID12 inverts both the data and output pad to hold the wire low at idle.
The capture samples uio[6] once per 50 MHz cycle with a pull-down on release.
The grader checks every high pulse, symbol spacing and both reset gaps.

```sh
export SIGROK_CAPTURE="$PWD/build/ws281x.bin"
mkdir -p build
make -C test SIM=verilator COCOTB_TEST_MODULES=cocotb_tests.sigrok_trial
python tools/sigrok_coverage.py --capture "$SIGROK_CAPTURE"
python -m architecture.grid12.compiler.corpus --require-all experiments/grid_fabric/reorg/grid15/compiled_sw build/grid12/compiled_sw
make -C test GRID12=1 SIM=verilator COCOTB_TEST_MODULES=cocotb_tests.sigrok_trial
python tools/sigrok_coverage.py --capture "$SIGROK_CAPTURE"
# GRID15 with the CI netlist in test/gate_level_netlist.v and PDK_ROOT set
make -C test GATES=yes SIM=icarus COCOTB_TEST_MODULES=cocotb_tests.sigrok_trial
python tools/sigrok_coverage.py --capture "$SIGROK_CAPTURE"
```

| Target | Observed result |
|---|---|
| GRID15 RTL and gates | Identical 14,584 samples, decoded #a534c7, 24 timed bits |
| GRID12 RTL | Decoded #a534c7, 24 timed bits. Gate replay pending |

This checks one pixel, one payload and one speed. The captures are generated
from simulation. No physical-device traces were used.
