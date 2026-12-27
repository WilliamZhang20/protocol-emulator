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

RTL_SOURCES := src/project.v src/host_interface.v src/config_store.v src/config_latch.v src/config_block.v src/packet_policy.v src/fabric_tap.v src/switch_track_buf.v src/edge_io.v src/io_pe.v src/tile_logic.v src/logic_pe.v src/cell_config.v src/sink_mux.v src/page_rx.v src/stream_reader.v src/stream_writer.v src/stream_bank.v src/sram_wrapper.v src/sram_pin_buf.v src/sram_pin_ff.v src/sram_pin_dly.v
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
precommit: lint temporal-regression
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
	$(YOSYS) -Q -p 'read_verilog -sv src/temporal_pe.v architecture/grid12/verification/kernels.sv; prep -top temporal_contract -flatten; sat -verify -prove ok 1 -show-inputs'

temporal-prove: temporal-rtl-proof temporal-safety
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove --yosys "$(YOSYS)"

.PHONY: temporal-rtl temporal-check temporal-generated-check temporal-migration-check
temporal-rtl:
	$(PEAK_PYTHON) architecture/grid12/generate.py

temporal-migration-check:
	$(PYTHON) -m architecture.grid12.verification.prove_migration --yosys "$(YOSYS)"

SHARED_PEAK := dma logic io
.PHONY: peak-rtl
peak-rtl: temporal-rtl
	@set -e; for block in $(SHARED_PEAK); do $(PEAK_PYTHON) architecture/$$block/generate.py; done

temporal-generated-check:
	@set -e; for block in $(SHARED_PEAK); do $(PEAK_PYTHON) architecture/$$block/generate.py --check; done
	$(PEAK_PYTHON) architecture/grid12/generate.py --check

temporal-check: temporal-generated-check
	$(PEAK_PYTHON) architecture/grid12/verification/check_model.py
	$(PYTHON) -m architecture.grid12.verification.check_array
	$(PYTHON) -m architecture.grid12.verification.check_packing
	$(PYTHON) -m architecture.grid12.verification.check_phases
	$(PYTHON) -m architecture.grid12.verification.check_physical
	$(VERILATOR) --lint-only -DGRID12 -DLUT_CASCADE --top-module temporal_array \
		src/temporal_array.v src/temporal_grid.v src/temporal_pe.v $(RTL_SOURCES)

TEMPORAL_RTL := src/grid12_loader.v src/temporal_soc.v src/temporal_memory.v src/temporal_fcs.v src/temporal_pe.v src/temporal_grid.v src/temporal_array.v
TEMPORAL_SOURCES := $(TEMPORAL_RTL) $(RTL_SOURCES)
.PHONY: temporal-memory-test temporal-synth-check temporal-lint
temporal-check: temporal-memory-test temporal-lint temporal-prove
temporal-lint:
	$(VERILATOR) --lint-only -DFUNCTIONAL -DGRID12 -DLUT_CASCADE --top-module tt_um_protocol_emulator $(TEMPORAL_SOURCES) $(SRAM_MODELS)
temporal-memory-test:
	mkdir -p $(BUILD_DIR)/grid12
	$(EDA_BIN)/iverilog -g2012 -DFUNCTIONAL -s memory_tb -o $(BUILD_DIR)/grid12/mem architecture/grid12/verification/memory_tb.sv $(TEMPORAL_SOURCES) $(SRAM_MODELS)
	$(EDA_BIN)/vvp $(BUILD_DIR)/grid12/mem
temporal-synth-check:
	$(YOSYS) -Q -p 'read_verilog -sv -DGRID12 -DLUT_CASCADE $(TEMPORAL_SOURCES) $(SRAM_BLACKBOX) $(CELL_BLACKBOX); hierarchy -check -top tt_um_protocol_emulator; synth -top tt_um_protocol_emulator -flatten; check -assert; select -assert-count 2 t:RM_IHPSG13_1P_1024x8_c2_bm_bist; select -assert-count 118 c:*switch_track_cell'

.PHONY: temporal-area temporal-loader-area
temporal-loader-area:
	YOSYS="$(YOSYS)" PEAK_PYTHON="$(PEAK_PYTHON)" LIBERTY="$(LIBERTY)" bash architecture/grid12/config/area.sh

# Keep the trial netlist on the production mapping recipe.
AREA_SOURCES = $(foreach file,$(TEMPORAL_SOURCES),$(if $(filter $(file),$(AREA_REPLACE)),$(BUILD_DIR)/$(notdir $(file)),$(file)))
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
SPATIAL ?= spatial
temporal-i3c:
	$(MAKE) -C test GRID12=1 SIM=verilator sim_build/rtl_grid12/Vtop
	$(PYTHON) -m architecture.grid12.compiler.lower --frontend "$(SPATIAL)" $(BUILD_DIR)/grid12/private architecture/grid12/examples/i3c_sdr_12mhz.spt
	GRID12=1 CHIP_CONTRACT=mesh_3x4_temporal $(PYTHON) experiments/transactions/temporal/fractional.py . $(BUILD_DIR)/grid12/private $(BUILD_DIR)/grid12/offsets


.PHONY: temporal-coverage
temporal-coverage:
	CHIP_COMPILED="$(CURDIR)/architecture/grid12/fixtures/regressions" COCOTB_TEST_FILTER=chip_compiled_programs $(MAKE) -C test SIM=$(SIM)

.PHONY: temporal-progress rows-prove rows-test rows-area
temporal-progress:
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove_progress --yosys "$(YOSYS)"

rows-prove:
	$(PEAK_PYTHON) -m architecture.grid12.memory.generate --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.grid12.verification.check_streams
	$(PEAK_PYTHON) -m architecture.grid12.memory.prove --yosys "$(YOSYS)"

rows-test: rows-prove
	$(PYTHON) -m architecture.grid12.memory.survey architecture/grid12/fixtures build/rows/plans.json
	$(PYTHON) -m architecture.grid12.memory.survey architecture/grid12/fixtures/regressions build/rows/extra.json
	$(if $(ROW_IMAGES),$(PYTHON) -m architecture.grid12.memory.survey --check-profiles "$(ROW_IMAGES)" build/rows/images.json)
	PYTHON="$(PYTHON)" bash architecture/grid12/memory/test.sh build/rows/plans.json build/rows/extra.json $(if $(ROW_IMAGES),build/rows/images.json,architecture/grid12/memory/profiles.json)

rows-area: rows-prove
	YOSYS="$(YOSYS)" LIBERTY="$(LIBERTY)" bash architecture/grid12/memory/area.sh

.PHONY: temporal-safety
temporal-safety:
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove_blocks --yosys "$(YOSYS)"
	$(PYTHON) -m architecture.grid12.verification.check_dependencies
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove_loader --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.grid12.verification.check_outputs
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove_switch --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove_events --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove_memory --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.grid12.verification.check_contracts --yosys "$(YOSYS)"
