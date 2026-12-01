BUILD_DIR ?= build
VENV_BIN := $(CURDIR)/.venv/bin
EDA_BIN := $(CURDIR)/.tools/oss-cad-suite/bin
export PATH := $(VENV_BIN):$(EDA_BIN):$(PATH)
VERILATOR ?= verilator
PYTHON ?= python3
YOSYS ?= yosys
ROUTING_YOSYS ?= $(EDA_BIN)/yosys
unexport VERILATOR_ROOT
SIM ?= verilator

RTL_SOURCES := \
	src/project.v \
	src/mesh_host.v \
	src/mesh_cfg.v \
	src/mesh_soc.v \
	src/mesh.v \
	src/ctx_switch.v \
	src/io_tile.v \
	src/wnet.v \
	src/grid_timer.v \
	src/fabric_shifter.v \
	src/fabric_crc.v \
	src/fabric_counter.v \
	src/config_bank.v \
	src/grid_stream_tiles.v \
	src/grid_stream_memory.v \
	src/memory_tiles.v \
	src/program_memory.v

SRAM_MODELS := \
	test/models/RM_IHPSG13_1P_core_behavioral_bm_bist.v \
	test/models/RM_IHPSG13_1P_1024x8_c2_bm_bist.v

SRAM_BLACKBOX := src/RM_IHPSG13_1P_1024x8_c2_bm_bist.v
# Every kept IHP cell the RTL instantiates under SYNTHESIS has a stub here.
CELL_BLACKBOX := $(sort $(wildcard tools/blackbox/*.v))

.PHONY: chip-synth-check help verify precommit sim-parallel install-hooks lint gl-local dead-check synth-check gds-config-check grid-contract-check interconnect-scaling grid-sequencer-test reorg-proto-test reorg-compiled-test reorg-contention-test pdn-def-check pdn-extract-check sim memory-test routing-experiment tile-spi-experiment tile-route-latency-probe tile-shift-pair-experiment tile-fabric-v2-experiment grid-fabric-experiment grid-stream-test grid-coder-reuse-test lane-core-test grid-stream-coder-test grid-coded-abort-test tile-circt-image-test tile-control-image-test control-fabric-image-test tile-memory-experiment tile-memory-spi-image-test tile-memory-lint tile-memory-assertion-mutation tile-memory-synth formal clean

help:
	@echo "make grid-fabric-experiment  Run the SRAM-backed spatial grid SPI/UART test"
	@echo "make grid-stream-test  Test credit-based reader/writer and shared-bank arbitration"
	@echo "make grid-contract-check  Check grid contract against elaborated RTL and prove switch selectors"
	@echo "make grid-sequencer-test  Test the programmable temporal sequencer"
	@echo "make grid-coder-reuse-test  Validate the earlier packet coder against USB/Ethernet references"
	@echo "make synth-check  Check flattened SRAM hierarchy for LibreLane"
	@echo "make gds-config-check  Check SRAM macro and PDN configuration"
	@echo "make pdn-def-check DEF=...  Check SRAM power nets in a final DEF"
	@echo "make pdn-extract-check SPICE=...  Check Magics SRAM power binding"
	@echo "make lint         Lint the complete RTL hierarchy"
	@echo "make dead-check   Fail on unused signals or constant/never-active flops"
	@echo "make sim          Run the cocotb regression"
	@echo "make memory-test  Exercise the foundry SRAM model"
	@echo "make routing-experiment  Compare selector and registered local-route proxies"
	@echo "make tile-spi-experiment  Simulate the experimental connected SPI tiles"
	@echo "make tile-route-latency-probe  Test route pipeline and synchronized input latency"
	@echo "make tile-shift-pair-experiment  Compare separate and combined shift controls"
	@echo "make tile-fabric-v2-experiment  Test configurable SPI/UART tiles and SRAM wrapper"
	@echo "make tile-circt-image-test IMAGE=...  Exercise a compiler-produced image"
	@echo "make tile-control-image-test IMAGE=...  Exercise a compiled protocol control table"
	@echo "make control-fabric-image-test IMAGE=...  Exercise a complete restricted-program image"
	@echo "make tile-memory-experiment  Test distributed memory and a 12-bit transfer"
	@echo "make tile-memory-spi-image-test  Test the routed memory/SPI fabric"
	@echo "make tile-memory-lint        Lint both memory-bank implementations"
	@echo "make tile-memory-assertion-mutation  Check fairness assertion catches a broken arbiter"
	@echo "make tile-memory-synth       Synthesize with two SRAM macro black boxes"
	@echo "make formal       Run every SymbiYosys target"
	@echo "make verify       Run all verification layers"
	@echo "make precommit    Run lint and the functional regression"
	@echo "make install-hooks Install the local pre-commit hook"

# The commit hook: lint, then every compiled chip program at the pins, one
# process per program in parallel (tools/precommit_sim.py; it skips
# ethernet_tx_coded's real-time 16 ms link sessions, which CI's test job
# runs). `make sim` is the full serial regression CI runs.
PRECOMMIT_JOBS ?= 16
precommit: lint sim-parallel

sim-parallel:
	$(MAKE) -C test clean
	$(MAKE) -s -C test SIM=$(SIM) sim_build/rtl/Vtop
	$(PYTHON) tools/precommit_sim.py --jobs $(PRECOMMIT_JOBS) --sim $(SIM)

install-hooks:
	git config core.hooksPath .githooks

verify: lint synth-check gds-config-check chip-synth-check grid-contract-check memory-test sim tile-memory-lint tile-memory-experiment tile-memory-spi-image-test tile-memory-assertion-mutation tile-memory-synth

# The chip's synthesis checks, as LibreLane runs them: no undriven or
# multiply driven wire, and no combinational loop (the control actors
# register their outputs, src/mesh.v ACTOR=2).
chip-synth-check:
	$(PYTHON) tools/check_chip_synth.py $(ROUTING_YOSYS)

grid-contract-check:
	$(PYTHON) tools/check_grid_contract.py --yosys $(ROUTING_YOSYS)
	$(PYTHON) tools/test_grid_contract.py $(ROUTING_YOSYS)

# Mesh against signal-space interconnect area by lane count. Needs an IHP
# liberty (from a GDS CI artifact): make interconnect-scaling LIBERTY=<lib>
interconnect-scaling:
	@test -n "$(LIBERTY)" || { echo "set LIBERTY=<path to the IHP .lib>"; exit 2; }
	$(PYTHON) tools/interconnect_scaling.py --yosys $(ROUTING_YOSYS) --liberty $(LIBERTY) --lanes 1,3,5,8

# Reorganisation step 2 prototype: two-event sequencer running the I2C
# target, and the word-network stages (experiments/grid_fabric/FABRIC_REORG.md).
# SWEEP=1 for the full sequencer timing sweep.
reorg-proto-test:
	experiments/grid_fabric/reorg/run_seq2.sh $(BUILD_DIR)/seq2 $(if $(SWEEP),--sweep)
	mkdir -p $(BUILD_DIR)/reorg
	$(EDA_BIN)/iverilog -g2012 -o $(BUILD_DIR)/reorg/wnet experiments/grid_fabric/reorg/wnet_tb.sv src/wnet.v
	timeout 60 $(EDA_BIN)/vvp -N $(BUILD_DIR)/reorg/wnet | grep -q '^PASS word network'
	@echo "word network: every configuration and refusal passed"
	experiments/grid_fabric/reorg/run_slice.sh $(BUILD_DIR)/slice $(if $(SWEEP),--sweep)
	experiments/grid_fabric/reorg/run_mesh.sh $(BUILD_DIR)/mesh $(if $(SWEEP),--sweep)

# Programs compiled from .spt source (protocol-emulator-compiler
# circt_lab/fabric_build.py) run their own source tests at the mesh's pins,
# with their streams through the real SRAM reader, writer and banks.
REORG_COMPILED := $(patsubst %.plan.json,%,$(wildcard $(CURDIR)/experiments/grid_fabric/reorg/compiled/*.plan.json))
reorg-compiled-test:
	@mkdir -p $(BUILD_DIR)
	@set -e; for m in $(REORG_COMPILED); do \
		env PATH="$(EDA_BIN):$(subst $(VENV_BIN):,,$(PATH))" timeout 1800 $(MAKE) -s -C test -f Makefile.mesh SIM=icarus \
			COCOTB_CONFIG=$(EDA_BIN)/cocotb-config MESH=$$m > $(BUILD_DIR)/mesh-$$(basename $$m).log 2>&1 \
			|| { tail -30 $(BUILD_DIR)/mesh-$$(basename $$m).log; exit 1; }; \
		grep -E 'test ".*" passed' $(BUILD_DIR)/mesh-$$(basename $$m).log | sed 's/.*cocotb.mesh_soc *//'; \
	done

# Two protocols at once, each through its own SRAM stream (roadmap 2), under
# memory contention: a host storm reading SRAM, alone and with the receive
# region in the send bank (one single-port bank for reader, writer and host).
reorg-contention-test:
	@mkdir -p $(BUILD_DIR)
	@set -e; for v in "MESH_STORM=1" "MESH_STORM=1 MESH_RX_BASE=512"; do \
		env PATH="$(EDA_BIN):$(subst $(VENV_BIN):,,$(PATH))" $$v timeout 2400 $(MAKE) -s -C test -f Makefile.mesh SIM=icarus \
			COCOTB_CONFIG=$(EDA_BIN)/cocotb-config MESH=$(CURDIR)/experiments/grid_fabric/reorg/compiled/i2c_uart_tx.test_3x5c \
			> $(BUILD_DIR)/contention.log 2>&1 || { tail -30 $(BUILD_DIR)/contention.log; exit 1; }; \
		echo "$$v:"; grep -E 'contention|test ".*" passed' $(BUILD_DIR)/contention.log | sed 's/.*cocotb.mesh_soc *//'; \
	done

grid-sequencer-test:
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DGRID_SEQUENCER_ASSERT --top-module sequencer_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/grid_sequencer) \
		experiments/grid_fabric/sequencer_tb.sv src/grid_sequencer.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/grid_sequencer/Vsequencer_tb

lint:
	$(VERILATOR) --lint-only --timing -DFUNCTIONAL \
		--top-module tb test/tb.v $(RTL_SOURCES) $(SRAM_MODELS)
	$(PYTHON) tools/check_part_selects.py $(RTL_SOURCES)
	$(PYTHON) tools/check_pure_functions.py $(RTL_SOURCES)

dead-check:
	$(PYTHON) tools/dead_rtl_check.py $(VERILATOR) $(EDA_BIN)/yosys tt_um_protocol_emulator \
		$(RTL_SOURCES) $(SRAM_BLACKBOX)

synth-check:
	$(YOSYS) -Q -p 'read_verilog $(RTL_SOURCES) $(SRAM_BLACKBOX) $(CELL_BLACKBOX); hierarchy -check -top tt_um_protocol_emulator; synth -top tt_um_protocol_emulator -flatten; check -assert; select -assert-count 2 t:RM_IHPSG13_1P_1024x8_c2_bm_bist;  select -assert-count 1 tt_um_protocol_emulator/fabric.memory.row2_col0.bank.macro_bank.memory.sram; select -assert-count 1 tt_um_protocol_emulator/fabric.memory.row2_col2.bank.macro_bank.memory.sram'

gds-config-check:
	$(PYTHON) test/check_gds_config.py

pdn-def-check:
	@test -n "$(DEF)" || (echo "usage: make pdn-def-check DEF=path/to/design.def" >&2; exit 1)
	$(PYTHON) test/check_pdn_def.py $(DEF)

pdn-extract-check:
	@test -n "$(SPICE)" || (echo "usage: make pdn-extract-check SPICE=path/to/design.spice" >&2; exit 1)
	$(PYTHON) test/check_pdn_extract.py $(SPICE)

sim:
	$(MAKE) -C test clean
	$(MAKE) -C test SIM=$(SIM)

# Gate-level cocotb run on a CI netlist (the tt_submission artifact's
# tt_um_protocol_emulator.v) with the public IHP cell models, e.g.
#   make gl-local NETLIST=.../tt_um_protocol_emulator.v PDK_ROOT=<dir with ihp-sg13cmos5l/>
# Optional TESTS=module[,module] and FILTER=regex narrow the run.
# Icarus with the oss-cad-suite cocotb (the venv cocotb is for Verilator).
gl-local:
	@test -n "$(NETLIST)" -a -n "$(PDK_ROOT)" || { echo 'set NETLIST and PDK_ROOT'; exit 1; }
	mkdir -p test/sim_build/gl-local
	cp -f $(NETLIST) test/sim_build/gl-local/gate_level_netlist.v
	env PATH="$(EDA_BIN):$(subst $(VENV_BIN):,,$(PATH))" $(MAKE) -C test GATES=yes SIM=icarus COCOTB_CONFIG=$(EDA_BIN)/cocotb-config PDK_ROOT=$(abspath $(PDK_ROOT)) PWD=$(CURDIR)/test/sim_build/gl-local \
		SIM_BUILD=$(CURDIR)/test/sim_build/gl-local/build \
		$(if $(TESTS),COCOTB_TEST_MODULES=$(TESTS)) $(if $(FILTER),COCOTB_TEST_FILTER=$(FILTER))

routing-experiment:
	mkdir -p $(BUILD_DIR)/verilator/routing_experiment
	$(VERILATOR) --binary --timing --top-module selector_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/routing_experiment) \
		experiments/routing/selector_tb.v experiments/routing/selector_candidates.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/routing_experiment/Vselector_tb
	YOSYS=$(ROUTING_YOSYS) $(PYTHON) experiments/routing/compare.py

tile-route-latency-probe:
	mkdir -p $(BUILD_DIR)/verilator/tile_route_latency
	$(VERILATOR) --binary --timing -Wno-TIMESCALEMOD --top-module route_latency_probe_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/tile_route_latency) \
		experiments/tile_fabric/route_latency_probe_tb.sv src/spi_tiles.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/tile_route_latency/Vroute_latency_probe_tb

tile-shift-pair-experiment:
	mkdir -p $(BUILD_DIR)/verilator/tile_shift_pair
	$(VERILATOR) --binary --timing -Wno-TIMESCALEMOD --top-module compare_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/tile_shift_pair) \
		experiments/shift_pair/compare_tb.sv experiments/shift_pair/candidates.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/tile_shift_pair/Vcompare_tb
	YOSYS=$(ROUTING_YOSYS) $(PYTHON) experiments/shift_pair/compare.py

tile-fabric-v2-experiment:
	mkdir -p $(BUILD_DIR)/verilator/fabric_v2_tiles $(BUILD_DIR)/verilator/fabric_v2 $(BUILD_DIR)/verilator/fabric_v2_memory $(BUILD_DIR)/verilator/fabric_v2_uart_stream $(BUILD_DIR)/verilator/fabric_v2_unified
	$(VERILATOR) --binary --timing -Wno-fatal --top-module tiles_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/fabric_v2_tiles) \
		experiments/fabric_v2/tiles_tb.sv src/fabric_v2_tiles.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/fabric_v2_tiles/Vtiles_tb
	mkdir -p $(BUILD_DIR)/verilator/grid_timer
	$(VERILATOR) --binary --timing -Wno-fatal --top-module timer_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/grid_timer) \
		experiments/fabric_v2/timer_tb.sv src/grid_timer.v src/fabric_v2_tiles.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/grid_timer/Vtimer_tb
	mkdir -p $(BUILD_DIR)/verilator/coder_loopback
	$(VERILATOR) --binary --timing -Wno-fatal --top-module coder_loopback_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/coder_loopback) \
		experiments/fabric_v2/coder_loopback_tb.sv src/fabric_shifter.v src/config_bank.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/coder_loopback/Vcoder_loopback_tb
	mkdir -p $(BUILD_DIR)/verilator/crc_additive
	$(VERILATOR) --binary --timing -Wno-fatal --top-module crc_additive_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/crc_additive) \
		experiments/fabric_v2/crc_additive_tb.sv src/fabric_crc.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/crc_additive/Vcrc_additive_tb
	$(VERILATOR) --binary --timing -Wno-fatal --top-module fabric_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/fabric_v2) \
		experiments/fabric_v2/fabric_tb.sv src/fabric_v2.v src/fabric_v2_tiles.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/fabric_v2/Vfabric_tb
	$(VERILATOR) --binary --timing -Wno-fatal -DFUNCTIONAL --top-module memory_fabric_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/fabric_v2_memory) \
		experiments/fabric_v2/memory_fabric_tb.sv experiments/fabric_v2/memory_fabric.v \
		src/fabric_v2.v src/fabric_v2_tiles.v src/memory_tiles.v src/program_memory.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/fabric_v2_memory/Vmemory_fabric_tb $(if $(V2_SPI_IMAGE),+SPI_IMAGE=$(abspath $(V2_SPI_IMAGE))) $(if $(V2_UART_IMAGE),+UART_IMAGE=$(abspath $(V2_UART_IMAGE)))
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DFUNCTIONAL -DFABRIC_V2_ASSERT --top-module uart_stream_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/fabric_v2_uart_stream) \
		experiments/fabric_v2/uart_stream_tb.sv experiments/fabric_v2/uart_stream.v \
		src/fabric_v2.v src/fabric_v2_tiles.v src/memory_tiles.v src/program_memory.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/fabric_v2_uart_stream/Vuart_stream_tb $(if $(V2_UART_IMAGE),+UART_IMAGE=$(abspath $(V2_UART_IMAGE)))
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DFUNCTIONAL -DFABRIC_V2_ASSERT --top-module unified_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/fabric_v2_unified) \
		experiments/fabric_v2/unified_tb.sv src/fabric_v2_unified.v src/fabric_v2.v src/fabric_v2_tiles.v \
		src/memory_tiles.v src/program_memory.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/fabric_v2_unified/Vunified_tb +SPI_IMAGE=$(abspath $(if $(V2_UNIFIED_SPI_IMAGE),$(V2_UNIFIED_SPI_IMAGE),test/data/v2-unified-spi.mem)) +UART_IMAGE=$(abspath $(if $(V2_UNIFIED_UART_IMAGE),$(V2_UNIFIED_UART_IMAGE),test/data/v2-unified-uart.mem))
	$(ROUTING_YOSYS) -Q -T -p 'read_verilog -lib $(SRAM_BLACKBOX) $(CELL_BLACKBOX); read_verilog src/fabric_v2_tiles.v src/fabric_v2.v experiments/fabric_v2/memory_fabric.v src/memory_tiles.v src/program_memory.v; hierarchy -top fabric_v2_memory -chparam USE_MACRO 1; synth -top fabric_v2_memory -flatten; check -assert; select -assert-count 2 t:RM_IHPSG13_1P_1024x8_c2_bm_bist; stat'
	$(ROUTING_YOSYS) -Q -T -p 'read_verilog -lib $(SRAM_BLACKBOX) $(CELL_BLACKBOX); read_verilog src/fabric_v2_tiles.v src/fabric_v2.v experiments/fabric_v2/uart_stream.v src/memory_tiles.v src/program_memory.v; hierarchy -top fabric_v2_uart_stream -chparam USE_MACRO 1; synth -top fabric_v2_uart_stream -flatten; check -assert; select -assert-count 2 t:RM_IHPSG13_1P_1024x8_c2_bm_bist; stat'
	$(ROUTING_YOSYS) -Q -T -p 'read_verilog -lib $(SRAM_BLACKBOX) $(CELL_BLACKBOX); read_verilog src/fabric_v2_tiles.v src/fabric_v2.v src/fabric_v2_unified.v src/memory_tiles.v src/program_memory.v; hierarchy -top fabric_v2_unified -chparam USE_MACRO 1; synth -top fabric_v2_unified -flatten; check -assert; select -assert-count 2 t:RM_IHPSG13_1P_1024x8_c2_bm_bist; stat'

grid-fabric-experiment:
	$(VERILATOR) --binary --assert --timing -Wno-fatal --top-module crc_reuse_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/grid_crc_reuse) \
		experiments/grid_fabric/reuse/crc_reuse_tb.sv src/fabric_crc.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/grid_crc_reuse/Vcrc_reuse_tb
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DFUNCTIONAL -DGRID_STREAM_ASSERT --top-module grid_stream_fabric_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/grid_stream_fabric) \
		experiments/grid_stream/grid_stream_fabric_tb.sv src/grid_stream_fabric.v src/grid_stream_tiles.v src/grid_stream_memory.v src/grid_core.v src/grid_sequencer.v src/grid_lane_controller.v src/grid_lane_core.v src/grid_timer.v src/grid_switch.v \
		src/fabric_v2_tiles.v src/fabric_crc.v src/fabric_shifter.v src/config_bank.v src/memory_tiles.v src/program_memory.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/grid_stream_fabric/Vgrid_stream_fabric_tb +SPI_IMAGE=$(abspath $(if $(GRID_SPI_IMAGE),$(GRID_SPI_IMAGE),test/data/grid-spi.mem)) +UART_IMAGE=$(abspath $(if $(GRID_UART_IMAGE),$(GRID_UART_IMAGE),test/data/grid-uart.mem))
	$(ROUTING_YOSYS) -Q -T -p 'read_verilog -lib $(SRAM_BLACKBOX) $(CELL_BLACKBOX); read_verilog src/grid_stream_fabric.v src/grid_stream_tiles.v src/grid_stream_memory.v src/grid_core.v src/grid_sequencer.v src/grid_lane_controller.v src/grid_lane_core.v src/grid_timer.v src/grid_switch.v src/fabric_v2_tiles.v src/fabric_crc.v src/fabric_shifter.v src/config_bank.v src/memory_tiles.v src/program_memory.v; hierarchy -top grid_stream_fabric -chparam USE_MACRO 1; synth -top grid_stream_fabric -flatten; check -assert; select -assert-count 2 t:RM_IHPSG13_1P_1024x8_c2_bm_bist; stat'

grid-stream-test:
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DFUNCTIONAL -DGRID_STREAM_ASSERT --top-module stream_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/grid_stream) \
		experiments/grid_stream/stream_tb.sv src/grid_stream_tiles.v src/grid_stream_memory.v src/memory_tiles.v src/program_memory.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/grid_stream/Vstream_tb
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DFUNCTIONAL --top-module arbiter_bound_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/grid_arbiter_bound) \
		experiments/grid_stream/arbiter_bound_tb.sv src/grid_stream_memory.v src/memory_tiles.v src/program_memory.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/grid_arbiter_bound/Varbiter_bound_tb
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DGRID_STREAM_ASSERT --top-module credit_latency_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/grid_credit_latency) \
		experiments/grid_stream/credit_latency_tb.sv src/grid_stream_tiles.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/grid_credit_latency/Vcredit_latency_tb
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DGRID_STREAM_ASSERT --top-module bank_order_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/grid_bank_order) \
		experiments/grid_stream/bank_order_tb.sv src/grid_stream_tiles.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/grid_bank_order/Vbank_order_tb
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DFUNCTIONAL -DGRID_STREAM_ASSERT --top-module cross_bank_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/grid_cross_bank) \
		experiments/grid_stream/cross_bank_tb.sv src/grid_stream_tiles.v src/grid_stream_memory.v src/memory_tiles.v src/program_memory.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/grid_cross_bank/Vcross_bank_tb
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DGRID_STREAM_ASSERT --top-module multi_reader_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/grid_multi_reader) \
		experiments/grid_stream/multi_reader_tb.sv src/grid_stream_tiles.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/grid_multi_reader/Vmulti_reader_tb
	mkdir -p $(BUILD_DIR)/grid_stream_mutation
	sed 's/used<DEPTH/count<DEPTH/' src/grid_stream_tiles.v > $(BUILD_DIR)/grid_stream_mutation/stream_tiles_bad.v
	@! cmp -s src/grid_stream_tiles.v $(BUILD_DIR)/grid_stream_mutation/stream_tiles_bad.v || \
		(echo 'ERROR: credit mutation did not change the reader'; exit 1)
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DGRID_STREAM_ASSERT --top-module credit_latency_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/grid_credit_mutation) \
		experiments/grid_stream/credit_latency_tb.sv $(BUILD_DIR)/grid_stream_mutation/stream_tiles_bad.v -MAKEFLAGS -j1
	@if $(BUILD_DIR)/verilator/grid_credit_mutation/Vcredit_latency_tb > $(BUILD_DIR)/grid_stream_mutation/result.log 2>&1; then \
		echo 'ERROR: missing read-credit reservation escaped assertions'; exit 1; \
	elif grep -Eq "Assertion failed in (TOP\.)?credit_latency_tb\.reader" $(BUILD_DIR)/grid_stream_mutation/result.log; then \
		echo 'PASS: credit assertion rejects missing response reservation'; \
	else cat $(BUILD_DIR)/grid_stream_mutation/result.log; echo 'ERROR: mutation failed for an unexpected reason'; exit 1; fi
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DGRID_STREAM_ASSERT --top-module branch_prefetch_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/grid_branch_prefetch) \
		experiments/grid_stream/branch_prefetch_tb.sv experiments/grid_stream/branch_prefetch.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/grid_branch_prefetch/Vbranch_prefetch_tb

grid-coded-abort-test:
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DFUNCTIONAL -DGRID_STREAM_ASSERT --top-module coded_abort_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/coded_abort) \
		experiments/grid_fabric/reuse/coded_abort_tb.sv src/grid_stream_fabric.v src/grid_stream_tiles.v src/grid_stream_memory.v src/grid_core.v src/grid_sequencer.v src/grid_lane_controller.v src/grid_lane_core.v src/grid_timer.v src/grid_switch.v \
		src/fabric_v2_tiles.v src/fabric_crc.v src/fabric_shifter.v src/config_bank.v src/memory_tiles.v src/program_memory.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/coded_abort/Vcoded_abort_tb

grid-stream-coder-test:
	$(MAKE) -C experiments/grid_fabric/reuse -f Makefile.stream SIM=$(SIM) SIM_BUILD=sim_build/stream

grid-coder-reuse-test:
	$(MAKE) -C experiments/grid_fabric/reuse SIM=$(SIM)

# Lane core (step 2.4a), standalone: strict lint, then the cocotb tests
# (UART transmit with auto pull, 8E1 receive with resync at +-5% drift,
# capture, invalid configurations refused).
LANE_CORE_SOURCES := src/grid_lane_core.v src/grid_lane_controller.v src/grid_timer.v \
	src/fabric_shifter.v src/fabric_crc.v src/config_bank.v
# Waived: the shifter's intentionally open `.next()` bank pins, and `abort`
# matching a C++ word (a verilator naming note, not a design issue).
lane-core-test:
	$(VERILATOR) --lint-only -Wall -Wno-PINCONNECTEMPTY -Wno-SYMRSVDWORD \
		--top-module grid_lane_core $(LANE_CORE_SOURCES)
	$(PYTHON) tools/check_pure_functions.py $(LANE_CORE_SOURCES)
	$(PYTHON) tools/check_part_selects.py $(LANE_CORE_SOURCES)
	$(MAKE) -C experiments/grid_fabric/lane_core SIM=$(SIM)

tile-spi-experiment:
	mkdir -p $(BUILD_DIR)/verilator/tile_spi_experiment
	$(VERILATOR) --binary --timing --top-module spi_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/tile_spi_experiment) \
		experiments/tile_fabric/spi_tb.v src/spi_tiles.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/tile_spi_experiment/Vspi_tb
	mkdir -p $(BUILD_DIR)/verilator/tile_spi_equivalence
	$(VERILATOR) --binary --timing --top-module equiv_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/tile_spi_equivalence) \
		experiments/tile_fabric/equiv_tb.v src/spi_tiles.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/tile_spi_equivalence/Vequiv_tb
	YOSYS=$(ROUTING_YOSYS) $(PYTHON) experiments/tile_fabric/compare.py

tile-circt-image-test:
	@test -n "$(IMAGE)" || (echo 'usage: make tile-circt-image-test IMAGE=path/to/image.mem' >&2; exit 1)
	mkdir -p $(BUILD_DIR)/verilator/tile_circt_image
	$(VERILATOR) --binary --timing --top-module circt_image_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/tile_circt_image) \
		experiments/tile_fabric/circt_image_tb.v src/spi_tiles.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/tile_circt_image/Vcirct_image_tb +IMAGE=$(abspath $(IMAGE))

tile-control-image-test:
	@test -n "$(IMAGE)" || (echo 'usage: make tile-control-image-test IMAGE=path/to/control.mem' >&2; exit 1)
	mkdir -p $(BUILD_DIR)/verilator/tile_control_image
	$(VERILATOR) --binary --timing --top-module control_image_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/tile_control_image) \
		experiments/tile_fabric/control_image_tb.v src/spi_tiles.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/tile_control_image/Vcontrol_image_tb +IMAGE=$(abspath $(IMAGE))

control-fabric-image-test:
	@test -n "$(IMAGE)" || (echo 'usage: make control-fabric-image-test IMAGE=path/to/image.mem' >&2; exit 1)
	mkdir -p $(BUILD_DIR)/verilator/control_fabric_image
	$(VERILATOR) --binary --timing --top-module control_fabric_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/control_fabric_image) \
		experiments/tile_fabric/control_fabric_tb.v experiments/tile_fabric/control_fabric.v \
		src/spi_tiles.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/control_fabric_image/Vcontrol_fabric_tb +IMAGE=$(abspath $(IMAGE))

memory-test:
	mkdir -p $(BUILD_DIR)/verilator/program_memory
	$(VERILATOR) --binary --timing -Wno-fatal -DFUNCTIONAL \
		--top-module program_memory_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/program_memory) \
		test/program_memory_tb.sv src/program_memory.v $(SRAM_MODELS) \
		-MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/program_memory/Vprogram_memory_tb

tile-memory-lint:
	$(VERILATOR) --lint-only --timing -Wall -Wno-DECLFILENAME -DFUNCTIONAL \
		--top-module memory_shift_fabric -GUSE_MACRO=0 experiments/tile_fabric/sram_lint.vlt \
		src/memory_shift.v src/memory_tiles.v \
		src/spi_tiles.v src/program_memory.v $(SRAM_MODELS)
	$(VERILATOR) --lint-only --timing -Wall -Wno-DECLFILENAME -DFUNCTIONAL \
		--top-module memory_shift_fabric -GUSE_MACRO=1 experiments/tile_fabric/sram_lint.vlt \
		src/memory_shift.v src/memory_tiles.v \
		src/spi_tiles.v src/program_memory.v $(SRAM_MODELS)
	$(VERILATOR) --lint-only --timing -Wall -Wno-DECLFILENAME -DFUNCTIONAL \
		--top-module memory_spi_fabric -GUSE_MACRO=1 experiments/tile_fabric/sram_lint.vlt \
		src/memory_spi_fabric.v src/memory_tiles.v src/spi_tiles.v src/program_memory.v $(SRAM_MODELS)

tile-memory-experiment:
	mkdir -p $(BUILD_DIR)/verilator/tile_memory $(BUILD_DIR)/verilator/tile_memory_shift $(BUILD_DIR)/verilator/tile_memory_random
	$(VERILATOR) --binary --timing -Wno-fatal -DFUNCTIONAL --top-module memory_tiles_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/tile_memory) \
		experiments/tile_fabric/memory_tiles_tb.sv src/memory_tiles.v \
		src/program_memory.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/tile_memory/Vmemory_tiles_tb
	$(VERILATOR) --binary --timing -Wno-fatal -DFUNCTIONAL --top-module memory_shift_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/tile_memory_shift) \
		experiments/tile_fabric/memory_shift_tb.sv src/memory_shift.v \
		src/memory_tiles.v src/spi_tiles.v \
		src/program_memory.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/tile_memory_shift/Vmemory_shift_tb
	$(VERILATOR) --binary --timing --assert -Wno-fatal -DFUNCTIONAL --top-module memory_random_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/tile_memory_random) \
		experiments/tile_fabric/memory_random_tb.sv experiments/tile_fabric/memory_contract_assertions.sv src/memory_tiles.v \
		src/program_memory.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/tile_memory_random/Vmemory_random_tb +SEED=1
	$(BUILD_DIR)/verilator/tile_memory_random/Vmemory_random_tb +SEED=37
	$(BUILD_DIR)/verilator/tile_memory_random/Vmemory_random_tb +SEED=2026

tile-memory-synth:
	$(ROUTING_YOSYS) -Q -T -p 'read_verilog -lib $(SRAM_BLACKBOX) $(CELL_BLACKBOX); read_verilog src/program_memory.v src/memory_tiles.v src/memory_shift.v src/spi_tiles.v; hierarchy -top memory_shift_fabric -chparam USE_MACRO 1; flatten; synth -top memory_shift_fabric; stat'

tile-memory-spi-image-test:
	mkdir -p $(BUILD_DIR)/verilator/memory_spi
	$(VERILATOR) --binary --timing -Wno-fatal -DFUNCTIONAL --top-module memory_spi_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/memory_spi) \
		experiments/tile_fabric/memory_spi_tb.sv src/memory_spi_fabric.v src/memory_tiles.v \
		src/spi_tiles.v src/program_memory.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/memory_spi/Vmemory_spi_tb +IMAGE=$(abspath $(if $(IMAGE),$(IMAGE),test/data/spi12.mem))

tile-memory-assertion-mutation:
	VERILATOR=$(VERILATOR) experiments/tile_fabric/check_memory_assertions.sh

formal:
	$(MAKE) -C formal BUILD_DIR=$(abspath $(BUILD_DIR)/formal)

clean:
	$(MAKE) -C test clean
	$(MAKE) -C formal BUILD_DIR=$(abspath $(BUILD_DIR)/formal) clean
