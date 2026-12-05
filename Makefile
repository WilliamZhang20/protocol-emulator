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
	src/host_interface.v \
	src/config_store.v \
	src/config_latch.v \
	src/mesh_soc.v \
	src/mesh.v \
	src/tile_io.v \
	src/tile_timer.v \
	src/tile_shifter.v \
	src/tile_crc.v \
	src/tile_logic.v \
	src/cell_config.v \
	src/sink_mux.v \
	src/io_pe.v \
	src/timer_pe.v \
	src/shifter_pe.v \
	src/crc_pe.v \
	src/logic_pe.v \
	src/word_network.v \
	src/config_bank.v \
	src/stream_reader.v \
	src/stream_writer.v \
	src/stream_memory.v \
	src/stream_bank.v \
	src/sram_wrapper.v \
	src/sram_pin_ff.v \
	src/sram_pin_dly.v \
	src/sram_pin_buf.v

SRAM_MODELS := \
	test/models/RM_IHPSG13_1P_core_behavioral_bm_bist.v \
	test/models/RM_IHPSG13_1P_1024x8_c2_bm_bist.v

SRAM_BLACKBOX := src/RM_IHPSG13_1P_1024x8_c2_bm_bist.v
# Every kept IHP cell the RTL instantiates under SYNTHESIS has a stub here.
CELL_BLACKBOX := $(sort $(wildcard tools/blackbox/*.v))

.PHONY: help precommit install-hooks verify lint dead-check synth-check chip-synth-check gds-config-check pdn-def-check pdn-extract-check sim i3c-peer-test word-network-capture-test gl-local memory-test stream-test formal clean

help:
	@echo "make precommit         lint and the chip regression (the pre-commit hook)"
	@echo "make verify            every local check below except formal and gl-local"
	@echo "make lint              Verilator lint plus the part-select and pure-function checks"
	@echo "make sim               the chip regression: every compiled program at the chip's pins"
	@echo "make i3c-peer-test     standalone I3C ENTDAA and private-write peer regression"
	@echo "make word-network-capture-test generic dynamic compare capture primitive"
	@echo "make stream-test       unit tests of the SRAM stream reader, writer and banks"
	@echo "make memory-test       exercise the foundry SRAM model through sram_wrapper"
	@echo "make synth-check       yosys synthesis with both SRAM macros in place"
	@echo "make chip-synth-check  LibreLane's synthesis checks (no loop, no undriven wire)"
	@echo "make dead-check        fail on unused signals or constant flops"
	@echo "make gds-config-check  check the SRAM macro and PDN configuration"
	@echo "make pdn-def-check DEF=...       check SRAM power nets in a final DEF"
	@echo "make pdn-extract-check SPICE=... check Magic's SRAM power binding"
	@echo "make gl-local NETLIST=... PDK_ROOT=...  gate-level regression on a CI netlist"
	@echo "make formal            every SymbiYosys proof (formal/)"
	@echo "make install-hooks     install the pre-commit hook"

precommit: lint sim
	$(MAKE) i3c-peer-test
	$(MAKE) word-network-capture-test

install-hooks:
	git config core.hooksPath .githooks

verify: lint synth-check gds-config-check chip-synth-check memory-test stream-test sim
	$(MAKE) i3c-peer-test
	$(MAKE) word-network-capture-test

# LibreLane's synthesis checks: no undriven or multiply driven wire, and no
# combinational loop.
chip-synth-check:
	$(PYTHON) tools/check_chip_synth.py $(ROUTING_YOSYS)

lint:
	$(VERILATOR) --lint-only --timing -DFUNCTIONAL \
		--top-module tb test/tb.v $(RTL_SOURCES) $(SRAM_MODELS)
	$(PYTHON) tools/check_part_selects.py $(RTL_SOURCES)
	$(PYTHON) tools/check_pure_functions.py $(RTL_SOURCES)

dead-check:
	$(PYTHON) tools/dead_rtl_check.py $(VERILATOR) $(EDA_BIN)/yosys tt_um_protocol_emulator \
		$(RTL_SOURCES) $(SRAM_BLACKBOX)

synth-check:
	$(YOSYS) -Q -p 'read_verilog $(RTL_SOURCES) $(SRAM_BLACKBOX) $(CELL_BLACKBOX); hierarchy -check -top tt_um_protocol_emulator; synth -top tt_um_protocol_emulator -flatten; check -assert; select -assert-count 2 t:RM_IHPSG13_1P_1024x8_c2_bm_bist;  select -assert-count 1 tt_um_protocol_emulator/fabric.memory.bank0.ram.sram; select -assert-count 1 tt_um_protocol_emulator/fabric.memory.bank1.ram.sram'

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

i3c-peer-test:
	$(MAKE) -C test -f Makefile.i3c

word-network-capture-test:
	mkdir -p test/sim_build
	$(EDA_BIN)/iverilog -g2012 -s word_network_capture_tb -o test/sim_build/word_network_capture.vvp src/word_network.v test/word_network_capture_tb.v
	$(EDA_BIN)/vvp test/sim_build/word_network_capture.vvp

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

memory-test:
	mkdir -p $(BUILD_DIR)/verilator/sram_wrapper
	$(VERILATOR) --binary --timing -Wno-fatal -DFUNCTIONAL \
		--top-module sram_wrapper_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/sram_wrapper) \
		test/sram_wrapper_tb.sv src/sram_wrapper.v src/sram_pin_ff.v src/sram_pin_dly.v src/sram_pin_buf.v $(SRAM_MODELS) \
		-MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/sram_wrapper/Vsram_wrapper_tb

stream-test:
	mkdir -p $(BUILD_DIR)/verilator/stream $(BUILD_DIR)/verilator/arbiter_bound \
		$(BUILD_DIR)/verilator/credit_latency $(BUILD_DIR)/verilator/bank_order \
		$(BUILD_DIR)/verilator/cross_bank $(BUILD_DIR)/verilator/multi_reader \
		$(BUILD_DIR)/verilator/credit_mutation
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DFUNCTIONAL -DGRID_STREAM_ASSERT --top-module stream_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/stream) \
		test/stream/stream_tb.sv src/stream_reader.v src/stream_writer.v src/stream_memory.v src/stream_bank.v src/sram_wrapper.v src/sram_pin_ff.v src/sram_pin_dly.v src/sram_pin_buf.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/stream/Vstream_tb
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DFUNCTIONAL --top-module arbiter_bound_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/arbiter_bound) \
		test/stream/arbiter_bound_tb.sv src/stream_memory.v src/stream_bank.v src/sram_wrapper.v src/sram_pin_ff.v src/sram_pin_dly.v src/sram_pin_buf.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/arbiter_bound/Varbiter_bound_tb
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DGRID_STREAM_ASSERT --top-module credit_latency_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/credit_latency) \
		test/stream/credit_latency_tb.sv src/stream_reader.v src/stream_writer.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/credit_latency/Vcredit_latency_tb
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DGRID_STREAM_ASSERT --top-module bank_order_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/bank_order) \
		test/stream/bank_order_tb.sv src/stream_reader.v src/stream_writer.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/bank_order/Vbank_order_tb
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DFUNCTIONAL -DGRID_STREAM_ASSERT --top-module cross_bank_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/cross_bank) \
		test/stream/cross_bank_tb.sv src/stream_reader.v src/stream_writer.v src/stream_memory.v src/stream_bank.v src/sram_wrapper.v src/sram_pin_ff.v src/sram_pin_dly.v src/sram_pin_buf.v $(SRAM_MODELS) -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/cross_bank/Vcross_bank_tb
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DGRID_STREAM_ASSERT --top-module multi_reader_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/multi_reader) \
		test/stream/multi_reader_tb.sv src/stream_reader.v src/stream_writer.v -MAKEFLAGS -j1
	$(BUILD_DIR)/verilator/multi_reader/Vmulti_reader_tb
	mkdir -p $(BUILD_DIR)/stream_mutation
	sed 's/used < DEPTH/count < DEPTH/' src/stream_reader.v > $(BUILD_DIR)/stream_mutation/stream_reader_bad.v
	@! cmp -s src/stream_reader.v $(BUILD_DIR)/stream_mutation/stream_reader_bad.v || \
		(echo 'ERROR: credit mutation did not change the reader'; exit 1)
	$(VERILATOR) --binary --assert --timing -Wno-fatal -DGRID_STREAM_ASSERT --top-module credit_latency_tb \
		--Mdir $(abspath $(BUILD_DIR)/verilator/credit_mutation) \
		test/stream/credit_latency_tb.sv $(BUILD_DIR)/stream_mutation/stream_reader_bad.v src/stream_writer.v -MAKEFLAGS -j1
	@if $(BUILD_DIR)/verilator/credit_mutation/Vcredit_latency_tb > $(BUILD_DIR)/stream_mutation/result.log 2>&1; then \
		echo 'ERROR: missing read-credit reservation escaped assertions'; exit 1; \
	elif grep -Eq "Assertion failed in (TOP\.)?credit_latency_tb\.reader" $(BUILD_DIR)/stream_mutation/result.log; then \
		echo 'PASS: credit assertion rejects missing response reservation'; \
	else cat $(BUILD_DIR)/stream_mutation/result.log; echo 'ERROR: mutation failed for an unexpected reason'; exit 1; fi


formal:
	$(MAKE) -C formal BUILD_DIR=$(abspath $(BUILD_DIR)/formal)

clean:
	$(MAKE) -C test clean
	$(MAKE) -C formal BUILD_DIR=$(abspath $(BUILD_DIR)/formal) clean
