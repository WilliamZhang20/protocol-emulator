.DEFAULT_GOAL := all
PROJECT_ROOT := $(abspath ..)
EDA_BIN := $(PROJECT_ROOT)/.tools/oss-cad-suite/bin
export PATH := $(EDA_BIN):$(PROJECT_ROOT)/.venv/bin:$(PATH)
PYTHON ?= $(if $(wildcard $(PROJECT_ROOT)/.venv/bin/python),$(PROJECT_ROOT)/.venv/bin/python,python3)
SBY ?= $(if $(wildcard $(EDA_BIN)/sby),$(EDA_BIN)/sby,sby)
YOSYS ?= $(if $(wildcard $(EDA_BIN)/yosys),$(EDA_BIN)/yosys,yosys)
BUILD_DIR ?= $(PROJECT_ROOT)/build/formal
TARGETS := sram_wrapper shifter_pe crc_pe timer_pe word_network transactions
sram_wrapper_TASKS := bmc prove cover
shifter_pe_TASKS := bmc cover coder_bmc coder_cover manch_bmc manch_cover link_bmc link_cover
crc_pe_TASKS := bmc prove cover add_prove add_cover
timer_pe_TASKS := prove cover counter_prove counter_cover
word_network_TASKS := prove cover slim_prove slim_cover
transactions_TASKS := prove cover reader_prove reader_cover deadline_prove deadline_cover tile_prove tile_cover

.PHONY: transactions-mutations
transactions: transactions-mutations
transactions-mutations:
	$(PYTHON) transactions/mutations.py $(SBY)

.PHONY: all modules timer_pe-mutations crc_pe-mutations shifter_pe-mutations $(TARGETS) mutation-check clean list

all: $(TARGETS) mutation-check
all: page-rx

.PHONY: page-rx
page-rx:
	mkdir -p $(BUILD_DIR)/page-rx
	cd ../experiments/transactions/memory && $(SBY) -f -d $(abspath $(BUILD_DIR))/page-rx/pair memory.sby pair

list:
	@printf '%s\n' $(TARGETS)

$(TARGETS):
	mkdir -p $(BUILD_DIR)/$@
	cd $@ && for task in $($@_TASKS); do \
		$(SBY) -f -d $(BUILD_DIR)/$@/$$task $@.sby $$task || exit $$?; \
	done

mutation-check:
	python3 mutation_check.py

timer_pe-mutations:
	$(PYTHON) timer_pe/mutations.py $(SBY) $(BUILD_DIR)/timer_pe_mutations

crc_pe-mutations:
	$(PYTHON) crc_pe/additive_mutations.py $(SBY) $(BUILD_DIR)/crc_pe_mutations

shifter_pe-mutations:
	$(PYTHON) shifter_pe/link_mutations.py $(SBY) $(BUILD_DIR)/shifter_pe_mutations

clean:
	if [ -d "$(BUILD_DIR)" ]; then find "$(BUILD_DIR)" -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +; fi
