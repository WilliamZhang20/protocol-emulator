BUILD_DIR ?= build
VENV_BIN := $(CURDIR)/.venv/bin
EDA_BIN := $(CURDIR)/.tools/oss-cad-suite/bin
export PATH := $(VENV_BIN):$(EDA_BIN):$(PATH)
VERILATOR ?= verilator
PYTHON ?= python3
YOSYS ?= $(if $(wildcard $(EDA_BIN)/yosys),$(EDA_BIN)/yosys,yosys)
ROUTING_YOSYS ?= $(YOSYS)
unexport VERILATOR_ROOT
SIM ?= verilator

RTL_SOURCES := $(addprefix src/,$(shell $(PYTHON) architecture/sources.py))
SRAM_MODELS := \
	test/models/RM_IHPSG13_1P_core_behavioral_bm_bist.v \
	test/models/RM_IHPSG13_1P_1024x8_c2_bm_bist.v

SRAM_BLACKBOX := src/RM_IHPSG13_1P_1024x8_c2_bm_bist.v
# Every kept IHP cell the RTL instantiates under SYNTHESIS has a stub here.
CELL_BLACKBOX := $(sort $(wildcard tools/blackbox/*.v))

PEAK_PYTHON ?= $(CURDIR)/.tools/peak39/bin/python
.PHONY: help precommit verify lint sim synth-check formal install-hooks
help:
	@echo "GRID12 targets: temporal-rtl lint sim temporal-full temporal-check temporal-synth-check temporal-area"
precommit: lint pe-branches temporal-regression
verify: temporal-check temporal-synth-check gds-config-check temporal-full temporal-coverage
lint: temporal-lint
sim: temporal-full
synth-check: temporal-synth-check
formal: temporal-prove
	$(MAKE) -C formal all
install-hooks:
	git config core.hooksPath .githooks

gds-config-check:
	$(PYTHON) test/check_gds_config.py

pdn-def-check:
	@test -n "$(DEF)" || (echo "usage: make pdn-def-check DEF=path/to/design.def" >&2; exit 1)
	$(PYTHON) test/check_pdn_def.py $(DEF)

pdn-extract-check:
	@test -n "$(SPICE)" || (echo "usage: make pdn-extract-check SPICE=path/to/design.spice" >&2; exit 1)
	$(PYTHON) test/check_pdn_extract.py $(SPICE)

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

.PHONY: temporal-prove temporal-rtl-proof
temporal-rtl-proof:
	$(YOSYS) -Q -p 'read_verilog -sv src/temporal_pe.v architecture/verification/formal/kernels.sv; prep -top temporal_contract -flatten; sat -verify -prove ok 1 -show-inputs'

temporal-prove: temporal-rtl-proof temporal-safety
	$(PEAK_PYTHON) -m architecture.verification.formal.prove --yosys "$(YOSYS)"

.PHONY: temporal-rtl temporal-check temporal-generated-check temporal-migration-check
temporal-rtl:
	$(PEAK_PYTHON) architecture/generate.py

temporal-migration-check:
	$(PYTHON) -m architecture.verification.formal.prove_migration --yosys "$(YOSYS)" --controllers-from ed6d111
	$(PYTHON) -m architecture.verification.formal.prove_migration --yosys "$(YOSYS)"

temporal-generated-check:
	$(PEAK_PYTHON) architecture/generate.py --check

temporal-check: temporal-generated-check
	$(PEAK_PYTHON) architecture/verification/check_model.py
	$(PYTHON) -m architecture.verification.check_array
	$(PYTHON) -m architecture.verification.fixtures
	$(PYTHON) -m architecture.verification.check_physical
	$(VERILATOR) --lint-only -DGRID12 -DLUT_CASCADE --top-module temporal_array \
		$(RTL_SOURCES)

.PHONY: temporal-memory-test temporal-synth-check temporal-lint
temporal-check: temporal-memory-test temporal-lint temporal-prove
temporal-lint:
	$(VERILATOR) --lint-only -DFUNCTIONAL -DGRID12 -DLUT_CASCADE --top-module tt_um_protocol_emulator $(RTL_SOURCES) $(SRAM_MODELS)
temporal-memory-test:
	mkdir -p $(BUILD_DIR)/grid12
	$(EDA_BIN)/iverilog -g2012 -DFUNCTIONAL -s memory_tb -o $(BUILD_DIR)/grid12/mem architecture/verification/rtl/memory_tb.sv $(RTL_SOURCES) $(SRAM_MODELS)
	$(EDA_BIN)/vvp $(BUILD_DIR)/grid12/mem
temporal-synth-check:
	$(YOSYS) -Q -p 'read_verilog -sv -DGRID12 -DLUT_CASCADE $(RTL_SOURCES) $(SRAM_BLACKBOX) $(CELL_BLACKBOX); hierarchy -check -top tt_um_protocol_emulator; synth -top tt_um_protocol_emulator -flatten; check -assert; scc -expect 0; select -assert-count 2 t:RM_IHPSG13_1P_1024x8_c2_bm_bist; select -assert-count 118 c:*switch_track_cell; select -assert-count 20 c:*serial_count*mask'

.PHONY: temporal-area temporal-loader-area
temporal-loader-area:
	YOSYS="$(YOSYS)" PEAK_PYTHON="$(PEAK_PYTHON)" LIBERTY="$(LIBERTY)" bash experiments/loader/area.sh

# Keep the trial netlist on the production mapping recipe.
AREA_SOURCES = $(foreach file,$(RTL_SOURCES),$(if $(filter $(file),$(AREA_REPLACE)),$(BUILD_DIR)/$(notdir $(file)),$(file)))
temporal-area:
	test -f "$(LIBERTY)"
	mkdir -p $(BUILD_DIR)/grid12
	$(YOSYS) -Q -p 'read_liberty -lib -ignore_miss_func $(LIBERTY); read_verilog -sv -DSYNTHESIS -DGRID12 -DLUT_CASCADE $(AREA_SOURCES) $(SRAM_BLACKBOX); hierarchy -check -top tt_um_protocol_emulator; synth -top tt_um_protocol_emulator -flatten -noabc; dfflibmap -liberty $(LIBERTY); abc -liberty $(LIBERTY); clean; check -assert; stat -liberty $(LIBERTY); write_verilog -noattr -noexpr $(BUILD_DIR)/grid12/mapped.v'

.PHONY: temporal-regression temporal-full
temporal-full: TEMPORAL_SIM_ARGS := --skip=
temporal-full: temporal-regression
temporal-regression:
	$(MAKE) -C test SIM=verilator sim_build/rtl_grid12/Vtop
	$(PYTHON) tools/precommit_sim.py --jobs 8 --include-experimental $(TEMPORAL_SIM_ARGS)

.PHONY: temporal-i3c
temporal-i3c:
	$(MAKE) -C test GRID12=1 SIM=verilator sim_build/rtl_grid12/Vtop
	$(PYTHON) -m architecture.verification.images architecture/verification/examples $(BUILD_DIR)/grid12/private
	GRID12=1 CHIP_CONTRACT=mesh_3x4_temporal $(PYTHON) experiments/transactions/temporal/fractional.py . $(BUILD_DIR)/grid12/private $(BUILD_DIR)/grid12/offsets


.PHONY: temporal-coverage
temporal-coverage:
	CHIP_COMPILED="$(CURDIR)/architecture/verification/vectors/regressions" COCOTB_TEST_FILTER=chip_compiled_programs $(MAKE) -C test SIM=$(SIM)

.PHONY: temporal-progress rows-prove rows-test rows-area
temporal-progress:
	$(PEAK_PYTHON) -m architecture.verification.formal.prove_progress --yosys "$(YOSYS)"

rows-prove:
	$(PEAK_PYTHON) -m experiments.row_memory.generate --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m experiments.row_memory.check_crc
	$(PEAK_PYTHON) -m architecture.verification.check_streams
	$(PEAK_PYTHON) -m experiments.row_memory.prove --yosys "$(YOSYS)"

rows-test: rows-prove
	bash experiments/row_memory/test.sh

rows-area: rows-prove
	YOSYS="$(YOSYS)" LIBERTY="$(LIBERTY)" bash experiments/row_memory/area.sh

.PHONY: prove-reader-events
prove-reader-events:
	YOSYS="$(YOSYS)" $(PYTHON) formal/reader_events/check.py

.PHONY: temporal-safety
temporal-safety:
	YOSYS="$(YOSYS)" $(PYTHON) -m architecture.verification.check_lowering
	$(PEAK_PYTHON) -m architecture.verification.check_interfaces
	$(PEAK_PYTHON) -m architecture.verification.check_cycles
	$(PEAK_PYTHON) -m architecture.verification.check_controllers
	$(PEAK_PYTHON) -m architecture.verification.check_packing
	$(PEAK_PYTHON) -m architecture.verification.check_logic
	$(PEAK_PYTHON) -m architecture.verification.formal.prove_logic --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.verification.check_paging
	$(PYTHON) -m architecture.verification.check_bitstream --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.verification.check_boundary
	$(PEAK_PYTHON) -m architecture.verification.formal.prove_blocks --yosys "$(YOSYS)"
	$(PYTHON) -m architecture.verification.check_dependencies
	$(PEAK_PYTHON) -m architecture.verification.formal.prove_loader --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.verification.check_outputs
	$(PEAK_PYTHON) -m architecture.verification.formal.prove_switch --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.verification.formal.prove_events --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.verification.formal.prove_parallel --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.verification.formal.prove_memory --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.verification.check_contracts --yosys "$(YOSYS)"

.PHONY: stream-test
stream-test:
	@set -eu; out=$$(mktemp); trap 'unlink "$$out"' EXIT; \
	for f in test/stream/*_tb.sv; do \
		iverilog -g2012 -DFUNCTIONAL -s "$$(basename "$$f" .sv)" -o "$$out" "$$f" $(RTL_SOURCES) $(SRAM_MODELS); \
		vvp "$$out"; \
	done

# Keep the new image ABI separate until the compiler can emit it.
LOCAL_RTL = $(BUILD_DIR)/local/fabric.v $(filter-out src/temporal_grid.v,$(RTL_SOURCES))
LOCAL_OPTIONS ?= --topology column --sparse 1
LOCAL_FLAGS = -DGRID12 -DLUT_CASCADE -DGRID12_LOCAL
.PHONY: local-rtl local-check local-area local-sweep
local-rtl:
	$(PEAK_PYTHON) -m experiments.local_routing.build --output $(BUILD_DIR)/local/fabric.v $(LOCAL_OPTIONS)
local-check: local-rtl
	$(PEAK_PYTHON) -m experiments.local_routing.check --yosys "$(YOSYS)" --build $(BUILD_DIR)/local $(LOCAL_OPTIONS)
	$(YOSYS) -Q -p 'read_verilog -sv -DSYNTHESIS $(LOCAL_FLAGS) $(LOCAL_RTL) $(SRAM_BLACKBOX) $(CELL_BLACKBOX); hierarchy -check -top tt_um_protocol_emulator; synth -top tt_um_protocol_emulator -flatten -noabc; check -assert; scc -expect 0'
local-area: local-rtl
	test -f "$(LIBERTY)"
	$(YOSYS) -Q -p 'read_liberty -lib -ignore_miss_func $(LIBERTY); read_verilog -sv -DSYNTHESIS $(LOCAL_FLAGS) $(LOCAL_RTL) $(SRAM_BLACKBOX); hierarchy -check -top tt_um_protocol_emulator; synth -top tt_um_protocol_emulator -flatten -noabc; dfflibmap -liberty $(LIBERTY); abc -liberty $(LIBERTY); clean; check -assert; stat -liberty $(LIBERTY)'
local-sweep:
	$(PYTHON) -m experiments.local_routing.sweep --directory $(BUILD_DIR)/local-sweep --liberty "$(LIBERTY)" $(CASES)
.PHONY: local-matrix
local-matrix:
	$(PEAK_PYTHON) -m experiments.local_routing.check --matrix --yosys "$(YOSYS)" --build $(BUILD_DIR)/local-matrix

.PHONY: temporal-islands
temporal-check: temporal-islands
temporal-islands:
	$(PEAK_PYTHON) -m architecture.verification.check_islands

.PHONY: temporal-capacity
temporal-capacity:
	$(PEAK_PYTHON) -m experiments.instruction_store.capacity --yosys "$(YOSYS)" $(if $(LIBERTY),--liberty "$(LIBERTY)")

.PHONY: refill-cocotb
refill-cocotb:
	@set -eu; mkdir -p "$(BUILD_DIR)"; \
	out=$$(mktemp -d "$(abspath $(BUILD_DIR))/refill-coverage.XXXXXX"); \
	echo "Coverage reports in $$out"; \
	REFILL_COVERAGE_DIR="$$out" $(MAKE) -C test SIM=$(SIM) COCOTB_TEST_MODULES=cocotb_tests.test_refill; \
	$(PYTHON) test/cocotb_tests/refill_coverage.py "$$out"

# Keep the instrumented model separate from the fast RTL and gate regressions.
COVERAGE_DIR = $(abspath $(BUILD_DIR)/coverage)
COVERAGE_PROGRAMS = spi crc_link_trace dma2_tx dma2_rx usb_device_in ethernet_rx uart streams_rx2 combo_spi0h8_srx16_srx64
.PHONY: rtl-coverage rtl-coverage-report
rtl-coverage:
	@mkdir -p "$(COVERAGE_DIR)"
	@set -eu; out="$(COVERAGE_DIR)"; \
	run_case() { \
	  name=$$1; shift; \
	  rm -f "$$out/$$name.dat"; \
	  $(MAKE) -C test SIM=verilator RTL_COVERAGE=1 \
	    COCOTB_RESULTS_FILE="$$out/$$name.xml" COVERAGE_FILE="$$out/$$name.dat" "$$@"; \
	  test -s "$$out/$$name.dat"; \
	}; \
	run_case survey CHIP_COMPILED="$(CURDIR)/architecture/verification/vectors/regressions" \
	  SCENARIO_COVERAGE="$$out/survey.jsonl" COCOTB_TEST_FILTER='chip_compiled_programs\|refill\|chip_configuration_interlock'; \
	run_case pads COCOTB_TEST_FILTER='chip_eight_outputs\|chip_bitbang_registers\|sram_address_scoreboard\|dma_descriptor_scoreboard\|phase_data_scoreboard\|logic_output_scoreboard\|branch_scoreboard\|serial_boundary_scoreboard\|reset_isolation'; \
	for program in $(COVERAGE_PROGRAMS); do \
	  run_case "$$program" CHIP_PROGRAM="$$program" CHIP_COMPILED="$(CURDIR)/architecture/verification/vectors/compiled_sw" \
	    COCOTB_TEST_FILTER=chip_compiled_programs; \
	done; \
	run_case split CHIP_PROGRAM=spi CHIP_COMPILED="$(CURDIR)/architecture/verification/vectors/compiled_nibble_sw" \
	  COCOTB_TEST_FILTER=chip_compiled_programs
	$(MAKE) rtl-coverage-report

rtl-coverage-report:
	cd "$(COVERAGE_DIR)" && \
	verilator_coverage --write merged.dat survey.dat pads.dat split.dat $(addsuffix .dat,$(COVERAGE_PROGRAMS)) && \
	verilator_coverage --write-info rtl.info merged.dat
	$(PYTHON) test/cocotb_tests/scenario_coverage.py regressions "$(COVERAGE_DIR)/survey.jsonl" > "$(COVERAGE_DIR)/summary.md"
	$(PYTHON) tools/rtl_coverage.py "$(COVERAGE_DIR)/merged.dat" >> "$(COVERAGE_DIR)/summary.md"
	@cat "$(COVERAGE_DIR)/summary.md"

PE_SEED ?= 0x51a7
.PHONY: pe-branches
pe-branches:
	@set -eu; for role in 0 1; do \
	  dir="$(abspath $(BUILD_DIR))/verilator/pe_$$role"; mkdir -p "$$dir"; \
	  $(VERILATOR) --cc --exe --build -j 3 --top-module temporal_pe -GROLE=$$role \
	    --Mdir "$$dir" src/temporal_pe.v src/config_block.v src/config_latch.v \
	    "$(CURDIR)/test/pe/branches.cpp"; \
	  "$$dir/Vtemporal_pe" $$role $(PE_SEED); \
	done
