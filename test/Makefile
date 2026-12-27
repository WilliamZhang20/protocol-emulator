# Cocotb RTL and gate-level regression

# Tiny Tapeout's gate-level action installs Icarus. The repository-level
# Makefile still selects Verilator explicitly for the local regression.
SIM ?= icarus
FST ?= -fst
TOPLEVEL_LANG ?= verilog
SRC_DIR = $(CURDIR)/../src
COCOTB_CONFIG := $(if $(wildcard $(CURDIR)/../.venv/bin/cocotb-config),$(CURDIR)/../.venv/bin/cocotb-config,cocotb-config)
export PYTHONPATH := $(CURDIR):$(PYTHONPATH)

ifeq ($(SIM),verilator)
COMPILE_ARGS += --timing --assert -DGRID_STREAM_ASSERT -Wno-fatal
endif
PROJECT_SOURCES = project.v host_interface.v grid12_loader.v config_store.v config_latch.v config_block.v packet_policy.v temporal_soc.v temporal_memory.v temporal_fcs.v temporal_pe.v temporal_array.v temporal_grid.v fabric_tap.v switch_track_buf.v edge_io.v io_pe.v tile_logic.v logic_pe.v cell_config.v sink_mux.v page_rx.v stream_reader.v stream_writer.v stream_bank.v sram_wrapper.v sram_pin_buf.v sram_pin_ff.v sram_pin_dly.v

ifneq ($(GATES),yes)
SIM_BUILD = sim_build/rtl
COMPILE_ARGS += -DFUNCTIONAL
VERILOG_SOURCES += $(addprefix $(SRC_DIR)/,$(PROJECT_SOURCES))
else
SIM_BUILD = sim_build/gl
# Lets long real-time cases skip themselves under gate-level simulation.
export GATES
COMPILE_ARGS += -DGL_TEST -DFUNCTIONAL -DSIM
VERILOG_SOURCES += $(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_io/verilog/sg13cmos5l_io.v
VERILOG_SOURCES += $(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l_udp.v
VERILOG_SOURCES += $(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l_stdcell.v
VERILOG_SOURCES += $(PWD)/gate_level_netlist.v
endif

COMPILE_ARGS += -DGRID12 -DLUT_CASCADE
SIM_BUILD := $(SIM_BUILD)_grid12
export CHIP_CONTRACT = mesh_3x4_temporal
export LUT_CASCADE = 1
export CHIP_COMPILED ?= $(abspath $(CURDIR)/../architecture/grid12/fixtures/compiled_sw)
export PYTHONPATH := $(CURDIR)/..:$(PYTHONPATH)

VERILOG_SOURCES += models/RM_IHPSG13_1P_core_behavioral_bm_bist.v models/RM_IHPSG13_1P_1024x8_c2_bm_bist.v
COMPILE_ARGS += -I$(SRC_DIR)
VERILOG_SOURCES += $(CURDIR)/tb.v
TOPLEVEL = tb
COCOTB_TEST_MODULES = cocotb_tests.test_chip

include $(shell $(COCOTB_CONFIG) --makefiles)/Makefile.sim

# Pin-only tests need VPI access to tb. Keeping every internal wire public
# prevents Verilator from splitting the independent directional links.
ifeq ($(SIM),verilator)
COMPILE_ARGS := $(filter-out --public-flat-rw,$(COMPILE_ARGS)) --public-depth 1
endif
