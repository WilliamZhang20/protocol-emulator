PROJECT_ROOT := $(abspath ..)
EDA_BIN := $(PROJECT_ROOT)/.tools/oss-cad-suite/bin
export PATH := $(EDA_BIN):$(PROJECT_ROOT)/.venv/bin:$(PATH)
PYTHON ?= $(if $(wildcard $(PROJECT_ROOT)/.venv/bin/python),$(PROJECT_ROOT)/.venv/bin/python,python3)
SBY ?= $(if $(wildcard $(EDA_BIN)/sby),$(EDA_BIN)/sby,sby)
YOSYS ?= $(if $(wildcard $(EDA_BIN)/yosys),$(EDA_BIN)/yosys,yosys)
BUILD_DIR ?= $(PROJECT_ROOT)/build/formal
TARGETS := program_memory fabric_shifter fabric_counter fabric_crc \
	lane_controller grid_timer grid_lane_core
program_memory_TASKS := bmc prove cover
fabric_shifter_TASKS := bmc cover coder_bmc coder_cover manch_bmc manch_cover link_bmc link_cover
fabric_counter_TASKS := bmc prove cover
fabric_crc_TASKS := bmc prove cover add_prove add_cover
lane_controller_TASKS := prove cover
grid_timer_TASKS := prove cover counter_prove counter_cover
grid_lane_core_TASKS := prove cover

.PHONY: all modules lane_controller-mutations grid_timer-mutations fabric_crc-mutations grid_lane_core-mutations fabric_shifter-mutations $(TARGETS) mutation-check clean list

all: $(TARGETS) mutation-check

list:
	@printf '%s\n' $(TARGETS)

$(TARGETS):
	mkdir -p $(BUILD_DIR)/$@
	cd $@ && for task in $($@_TASKS); do \
		$(SBY) -f -d $(BUILD_DIR)/$@/$$task $@.sby $$task || exit $$?; \
	done

mutation-check:
	python3 mutation_check.py

lane_controller-mutations:
	$(PYTHON) lane_controller/mutations.py $(SBY) $(BUILD_DIR)/lane_controller_mutations

grid_timer-mutations:
	$(PYTHON) grid_timer/mutations.py $(SBY) $(BUILD_DIR)/grid_timer_mutations

fabric_crc-mutations:
	$(PYTHON) fabric_crc/additive_mutations.py $(SBY) $(BUILD_DIR)/fabric_crc_mutations

grid_lane_core-mutations:
	$(PYTHON) grid_lane_core/mutations.py $(SBY) $(BUILD_DIR)/grid_lane_core_mutations

fabric_shifter-mutations:
	$(PYTHON) fabric_shifter/link_mutations.py $(SBY) $(BUILD_DIR)/fabric_shifter_mutations

clean:
	if [ -d "$(BUILD_DIR)" ]; then find "$(BUILD_DIR)" -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +; fi
