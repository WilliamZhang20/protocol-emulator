# Cocotb RTL and gate-level regression

# Tiny Tapeout's gate-level action installs Icarus. The repository-level
# Makefile still selects Verilator explicitly for the local regression.
SIM ?= icarus
LUT_CASCADE ?= $(if $(filter 1,$(COMPACT_LOGIC) $(WINDOW_FABRIC)),0,1)
GRID15 ?= $(if $(filter 1,$(GRID12)),0,$(LUT_CASCADE))
FST ?= -fst
TOPLEVEL_LANG ?= verilog
SRC_DIR = $(CURDIR)/../src
COCOTB_CONFIG := $(if $(wildcard $(CURDIR)/../.venv/bin/cocotb-config),$(CURDIR)/../.venv/bin/cocotb-config,cocotb-config)
export PYTHONPATH := $(CURDIR):$(PYTHONPATH)

ifeq ($(SIM),verilator)
COMPILE_ARGS += --timing --assert -DGRID_STREAM_ASSERT -Wno-fatal
endif
PROJECT_SOURCES = project.v host_interface.v config_store.v config_latch.v mesh_soc.v mesh.v packet_policy.v edge_io.v tile_timer.v tile_shifter.v tile_crc.v tile_logic.v cell_config.v sink_mux.v io_pe.v timer_pe.v shifter_pe.v crc_pe.v crc_aux.v logic_pe.v word_network.v config_bank.v stream_reader.v stream_writer.v page_rx.v stream_memory.v stream_bank.v sram_wrapper.v sram_pin_ff.v sram_pin_dly.v sram_pin_buf.v switch_track_buf.v grid_track.v fabric_tap.v config_block.v

ifeq ($(GRID12),1)
ifneq ($(GRID15):$(LUT_CASCADE),0:1)
$(error GRID12 requires paired LUTs and a distinct GRID12 image)
endif
PROJECT_SOURCES += grid12_loader.v temporal_pe.v temporal_grid.v temporal_array.v temporal_soc.v temporal_memory.v temporal_fcs.v
endif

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

# The switch grid (mesh.v SWITCH_GRID) is this branch's fabric, run on the
# programs translated by experiments/switch_grid/translate.py.
# WINDOW_FABRIC=1: the window fabric instead, in its own build directory
# (CHIP_CONTRACT=mesh_3x5_edgeio_d CHIP_COMPILED=.../reorg/compiled).
ifeq ($(GRID12),1)
COMPILE_ARGS += -DGRID12
SIM_BUILD := $(SIM_BUILD)_grid12
export CHIP_CONTRACT = mesh_3x4_temporal
CHIP_COMPILED ?= $(abspath $(CURDIR)/../build/grid12/compiled_sw)
export CHIP_COMPILED
endif
ifeq ($(GRID15),1)
ifneq ($(filter 1,$(WINDOW_FABRIC)),)
$(error GRID15 requires the switch fabric)
endif
COMPILE_ARGS += -DGRID15
SIM_BUILD := $(SIM_BUILD)_grid15
export CHIP_CONTRACT = mesh_3x5_edgeio_d_grid15_dual
CHIP_COMPILED ?= $(abspath $(CURDIR)/../$(if $(filter 1,$(LUT_CASCADE)),experiments/grid_fabric/reorg/grid15,build/grid15/current)/compiled_sw)
export CHIP_COMPILED
endif
ifeq ($(LUT_CASCADE),1)
ifeq ($(COMPACT_LOGIC),1)
$(error Select only one logic format)
endif
export LUT_CASCADE
CHIP_COMPILED ?= $(abspath $(CURDIR)/../experiments/grid_fabric/reorg/cascade/compiled_sw)
export CHIP_COMPILED
COMPILE_ARGS += -DLUT_CASCADE
SIM_BUILD := $(SIM_BUILD)_cascade
endif
ifeq ($(MIXED_TIMERS),1)
COMPILE_ARGS += -DMIXED_TIMERS
SIM_BUILD := $(SIM_BUILD)_mixed
endif
ifeq ($(COMPACT_LOGIC),1)
export COMPACT_LOGIC
COMPILE_ARGS += -DCOMPACT_LOGIC
SIM_BUILD := $(SIM_BUILD)_compact
endif
ifeq ($(WINDOW_FABRIC),1)
COMPILE_ARGS += -DWINDOW_FABRIC
SIM_BUILD := $(SIM_BUILD)_win
endif

VERILOG_SOURCES += models/RM_IHPSG13_1P_core_behavioral_bm_bist.v models/RM_IHPSG13_1P_1024x8_c2_bm_bist.v
COMPILE_ARGS += -I$(SRC_DIR)
VERILOG_SOURCES += $(CURDIR)/tb.v
TOPLEVEL = tb
COCOTB_TEST_MODULES = cocotb_tests.test_chip

include $(shell $(COCOTB_CONFIG) --makefiles)/Makefile.sim

# Pin-only tests need VPI access to tb. Keeping every internal wire public
# prevents Verilator from splitting the independent directional links.
ifeq ($(filter 1,$(GRID15) $(GRID12)):$(SIM),1:verilator)
COMPILE_ARGS := $(filter-out --public-flat-rw,$(COMPILE_ARGS)) --public-depth 1
endif

.PHONY: grid15-images
grid15-images:
	python3 ../tools/grid15_images.py
