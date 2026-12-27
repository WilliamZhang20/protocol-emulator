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

RTL_SOURCES := \
	src/project.v \
	src/host_interface.v \
	src/config_store.v \
	src/config_latch.v \
	src/mesh_soc.v \
	src/mesh.v \
	src/packet_policy.v \
	src/edge_io.v \
	src/tile_timer.v \
	src/tile_shifter.v \
	src/tile_crc.v \
	src/tile_logic.v \
	src/cell_config.v \
	src/sink_mux.v \
	src/io_pe.v \
	src/timer_pe.v \
	src/shifter_pe.v \
	src/crc_aux.v \
	src/crc_pe.v \
	src/logic_pe.v \
	src/word_network.v \
	src/config_bank.v \
	src/stream_reader.v \
	src/page_rx.v \
	src/stream_writer.v \
	src/stream_memory.v \
	src/stream_bank.v \
	src/sram_wrapper.v \
	src/sram_pin_ff.v \
	src/sram_pin_dly.v \
	src/sram_pin_buf.v \
	src/switch_track_buf.v \
	src/grid_track.v \
	src/fabric_tap.v \
	src/config_block.v

SRAM_MODELS := \
	test/models/RM_IHPSG13_1P_core_behavioral_bm_bist.v \
	test/models/RM_IHPSG13_1P_1024x8_c2_bm_bist.v

SRAM_BLACKBOX := src/RM_IHPSG13_1P_1024x8_c2_bm_bist.v
# Every kept IHP cell the RTL instantiates under SYNTHESIS has a stub here.
CELL_BLACKBOX := $(sort $(wildcard tools/blackbox/*.v))

.PHONY: help precommit sim-parallel install-hooks verify lint dead-check synth-check chip-synth-check gds-config-check pdn-def-check pdn-extract-check sim gl-local memory-test stream-test formal clean

help:
	@echo "make timer-rtl         generate the timer/counter and event decoder"
	@echo "make timer-check       verify all timer capabilities and live modes"
	@echo "make timer-differential compare generated registers with the Python model"
	@echo "make timer-profile     sync mixed timer locations and compiler capabilities"
	@echo "make crc-rtl           generate the CRC and checksum PE with PEak"
	@echo "make crc-check         check the model, generated RTL and equivalence"
	@echo "make cascade-check     fast whole-chip structural check with Yosys and Slang"
	@echo "make aha-rtl           regenerate PEs, GRID15 tracks and the SRAM scheduler"
	@echo "make aha-check         check models, generated RTL and equivalence"
	@echo "make shifter-rtl       regenerate the PEak shifter with Python 3.9"
	@echo "make shifter-check     regenerate, compare and prove the shifter tile"
	@echo "make precommit         lint and the chip regression (the pre-commit hook)"
	@echo "make verify            every local check below except formal and gl-local"
	@echo "make lint              Verilator lint plus the part-select and pure-function checks"
	@echo "make sim               the chip regression: every compiled program at the chip's pins"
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

# The commit gate: lint, then every compiled program at the chip's pins, one
# Verilator process per program in parallel on one shared build (minutes
# instead of the serial `sim`'s ~40). CI's test job still runs `sim`
# serially, including the long Ethernet program the parallel run skips.
precommit: lint sim-parallel

sim-parallel:
	$(MAKE) -C test clean
	$(MAKE) -C test SIM=verilator sim_build/rtl_grid15_cascade/Vtop
	$(PYTHON) tools/precommit_sim.py --sim verilator

install-hooks:
	git config core.hooksPath .githooks

verify: lint synth-check gds-config-check chip-synth-check memory-test stream-test sim

# LibreLane's synthesis checks: no undriven or multiply driven wire, and no
# combinational loop.
chip-synth-check:
	$(PYTHON) tools/check_chip_synth.py $(ROUTING_YOSYS)

lint:
	$(VERILATOR) --lint-only --timing -DFUNCTIONAL -DGRID15 -DLUT_CASCADE \
		--top-module tb test/tb.v $(RTL_SOURCES) $(SRAM_MODELS)
	$(PYTHON) tools/check_part_selects.py $(RTL_SOURCES)
	$(PYTHON) tools/check_pure_functions.py $(RTL_SOURCES)

dead-check:
	$(PYTHON) tools/dead_rtl_check.py $(VERILATOR) $(EDA_BIN)/yosys tt_um_protocol_emulator \
		$(RTL_SOURCES) $(SRAM_BLACKBOX)

synth-check:
	$(YOSYS) -Q -p 'read_verilog -sv -DGRID15 -DLUT_CASCADE $(RTL_SOURCES) $(SRAM_BLACKBOX) $(CELL_BLACKBOX); hierarchy -check -top tt_um_protocol_emulator; synth -top tt_um_protocol_emulator -flatten; check -assert; select -assert-count 2 t:RM_IHPSG13_1P_1024x8_c2_bm_bist;  select -assert-count 1 tt_um_protocol_emulator/fabric.memory.bank0.ram.sram; select -assert-count 1 tt_um_protocol_emulator/fabric.memory.bank1.ram.sram'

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

# Fast structural check for the cascade chip. Empty SRAM and IHP library
# stubs must stay black boxes so their outputs are treated as driven.
.PHONY: cascade-check
cascade-check:
	$(ROUTING_YOSYS) -m slang -p 'read_slang --empty-blackboxes --top tt_um_protocol_emulator -D__librelane__ -DGRID15 -DLUT_CASCADE $(if $(filter 1,$(MIXED_TIMERS)),-DMIXED_TIMERS) $(RTL_SOURCES) $(SRAM_BLACKBOX) $(CELL_BLACKBOX); hierarchy -check -top tt_um_protocol_emulator; proc; flatten; opt_clean; check -assert; select -assert-count 2 t:RM_IHPSG13_1P_1024x8_c2_bm_bist'

# All generated chip RTL uses the same component targets. The peak-* names
# remain aliases for existing developer scripts.
PEAK_PYTHON ?= $(CURDIR)/.tools/peak39/bin/python
AHA_COMPONENTS := timer shifter crc logic io dma grid
AHA_RTL := $(addsuffix -rtl,$(AHA_COMPONENTS))
AHA_CHECKS := $(addsuffix -check,$(AHA_COMPONENTS))
.PHONY: aha-rtl aha-check peak-rtl peak-check $(AHA_RTL) $(AHA_CHECKS)
.PHONY: $(addsuffix -equiv,$(AHA_COMPONENTS))
aha-rtl peak-rtl: $(AHA_RTL) chip-rtl temporal-rtl
aha-check peak-check: $(AHA_CHECKS) peak-prove chip-check temporal-generated-check

$(AHA_RTL): %-rtl:
	$(PEAK_PYTHON) architecture/$*/generate.py

$(AHA_CHECKS): %-check: %-equiv
	$(PEAK_PYTHON) architecture/$*/check_model.py
	$(PEAK_PYTHON) architecture/$*/generate.py --check

.PHONY: timer-differential timer-profile timer-audit stream-state-check
timer-check: timer-audit
timer-audit:
	$(PYTHON) architecture/timer/sync_profile.py --check
	$(PYTHON) architecture/timer/audit.py

timer-profile:
	$(PYTHON) architecture/timer/sync_profile.py

timer-differential:
	$(PEAK_PYTHON) architecture/timer/check_rtl.py

dma-check: stream-state-check
stream-state-check:
	YOSYS="$(YOSYS)" $(PYTHON) experiments/switch_grid/dma_placement/check_state.py

grid-equiv:
	$(YOSYS) -Q -s architecture/grid/equiv.ys

dma-equiv:
	$(PYTHON) formal/stream_bank/equivalence.py $(YOSYS)

shifter-equiv timer-equiv: %-equiv:
	$(PYTHON) formal/$*_pe/equivalence.py $(YOSYS)

io-equiv logic-equiv: %-equiv:
	YOSYS="$(YOSYS)" bash architecture/check_pe.sh $*

crc-equiv:
	$(PYTHON) formal/crc_pe/equivalence.py $(YOSYS)

.PHONY: crc-window-test
crc-check: crc-window-test
crc-window-test:
	@mkdir -p $(BUILD_DIR)
	iverilog -g2012 -s feedback_tb -o $(BUILD_DIR)/feedback.vvp src/crc_pe.v experiments/switch_grid/pe_area/feedback_tb.sv
	vvp $(BUILD_DIR)/feedback.vvp

.PHONY: shifter-fifo-check
shifter-check: shifter-fifo-check
shifter-fifo-check:
	$(PYTHON) formal/shifter_pe/host_fifo.py $(YOSYS)

.PHONY: peak-prove temporal-prove temporal-rtl-proof
temporal-rtl-proof:
	$(YOSYS) -Q -p 'read_verilog -sv src/temporal_pe.v architecture/grid12/verification/kernels.sv; prep -top temporal_contract -flatten; sat -verify -prove ok 1 -show-inputs'

temporal-prove: temporal-rtl-proof temporal-safety
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove --yosys "$(YOSYS)"

peak-prove: temporal-prove
	$(PEAK_PYTHON) architecture/prove_steps.py
	$(PEAK_PYTHON) architecture/logic/prove.py --yosys "$(YOSYS)" $(PROOF_IMAGES)

.PHONY: chip-rtl chip-check
chip-rtl:
	$(PYTHON) -m architecture.chip $(if $(COMPILER_DIR),--compiler "$(COMPILER_DIR)")

chip-check:
	$(PYTHON) -m architecture.chip --check $(if $(COMPILER_DIR),--compiler "$(COMPILER_DIR)")
	YOSYS="$(YOSYS)" $(PEAK_PYTHON) -m architecture.check_chip

.PHONY: temporal-rtl temporal-check temporal-generated-check temporal-migration-check
temporal-rtl:
	$(PEAK_PYTHON) architecture/grid12/generate.py

temporal-migration-check:
	$(PYTHON) -m architecture.grid12.verification.prove_migration --yosys "$(YOSYS)"

temporal-generated-check:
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
	$(MAKE) -C test GRID12=1 SIM=verilator sim_build/rtl_grid12_cascade/Vtop
	@set -eu; mkdir -p $(BUILD_DIR)/grid12; \
	out=$$(mktemp -d "$(abspath $(BUILD_DIR))/grid12/regression.XXXXXX"); \
	echo "GRID12 reports in $$out"; \
	for suite in compiled_sw compiled_nibble_sw; do \
	  $(PYTHON) -m architecture.grid12.compiler.corpus --require-all experiments/grid_fabric/reorg/grid15/$$suite "$$out/$$suite"; \
	  GRID12=1 CHIP_CONTRACT=mesh_3x4_temporal CHIP_COMPILED="$$out/$$suite" \
	    $(PYTHON) tools/precommit_sim.py --jobs 8 --include-experimental $(TEMPORAL_SIM_ARGS) >"$$out/$$suite/run.log" 2>&1 || \
	    { cat "$$out/$$suite/run.log"; exit 1; }; \
	  cat "$$out/$$suite/run.log"; \
	done

.PHONY: temporal-i3c
SPATIAL ?= spatial
temporal-i3c:
	$(MAKE) -C test GRID12=1 SIM=verilator sim_build/rtl_grid12_cascade/Vtop
	$(PYTHON) -m architecture.grid12.compiler.lower --frontend "$(SPATIAL)" $(BUILD_DIR)/grid12/private architecture/grid12/examples/i3c_sdr_12mhz.spt
	GRID12=1 CHIP_CONTRACT=mesh_3x4_temporal $(PYTHON) experiments/transactions/temporal/fractional.py . $(BUILD_DIR)/grid12/private $(BUILD_DIR)/grid12/offsets

# Replay the native survey exceptions through the same top-level host and pins.
.PHONY: temporal-coverage
temporal-coverage:
	@set -eu; mkdir -p $(BUILD_DIR)/grid12; \
	out=$$(mktemp -d "$(abspath $(BUILD_DIR))/grid12/coverage.XXXXXX"); \
	$(PYTHON) -m architecture.grid12.compiler.corpus --require-all architecture/grid12/regressions "$$out/images"; \
	test "$$(find "$$out/images" -name '*.plan.json' | wc -l)" -eq 14; \
	CHIP_COMPILED="$$out/images" COCOTB_TEST_FILTER=chip_compiled_programs \
	  $(MAKE) -C test GRID12=1 SIM=$(or $(SIM),verilator) COCOTB_RESULTS_FILE="$$out/results.xml"; \
	test -s "$$out/results.xml" && ! grep -q '<failure' "$$out/results.xml"

# Experimental PEak byte plane. Keep it outside the production file lists.
.PHONY: temporal-progress rows-prove rows-test rows-area
temporal-progress:
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove_progress --yosys "$(YOSYS)"

rows-prove:
	$(PEAK_PYTHON) -m architecture.grid12.memory.generate --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.grid12.verification.check_streams
	$(PEAK_PYTHON) -m architecture.grid12.memory.prove --yosys "$(YOSYS)"

rows-test: rows-prove
	$(PYTHON) -m architecture.grid12.memory.survey experiments/grid_fabric/reorg/grid15 build/rows/plans.json
	$(PYTHON) -m architecture.grid12.memory.survey architecture/grid12/regressions build/rows/extra.json
	$(if $(ROW_IMAGES),$(PYTHON) -m architecture.grid12.memory.survey --check-profiles "$(ROW_IMAGES)" build/rows/images.json)
	PYTHON="$(PYTHON)" bash architecture/grid12/memory/test.sh build/rows/plans.json build/rows/extra.json $(if $(ROW_IMAGES),build/rows/images.json,architecture/grid12/memory/profiles.json)

rows-area: rows-prove
	YOSYS="$(YOSYS)" LIBERTY="$(LIBERTY)" bash architecture/grid12/memory/area.sh

.PHONY: temporal-safety
temporal-safety:
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove_blocks --yosys "$(YOSYS)"
	$(PYTHON) -m architecture.grid12.verification.check_dependencies
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove_loader --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove_switch --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove_events --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.grid12.verification.prove_memory --yosys "$(YOSYS)"
	$(PEAK_PYTHON) -m architecture.grid12.verification.check_contracts --yosys "$(YOSYS)"
