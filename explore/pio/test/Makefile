# D1 pio prototype tests. Run in WSL from the repo root:  bash loop/test.sh explore/pio/test
# See https://docs.cocotb.org/en/stable/quickstart.html for more info

# defaults
SIM ?= icarus
FST ?= -fst # Use more efficient FST format
TOPLEVEL_LANG ?= verilog
SRC_DIR = $(PWD)/../src
PROJECT_SOURCES = project.v host_spi.v pio_engine.v

ifneq ($(GATES),yes)

# RTL simulation:
SIM_BUILD				= sim_build/rtl
VERILOG_SOURCES += $(addprefix $(SRC_DIR)/,$(PROJECT_SOURCES))

else

# Gate level simulation:
SIM_BUILD				= sim_build/gl
COMPILE_ARGS    += -DGL_TEST
COMPILE_ARGS    += -DFUNCTIONAL
COMPILE_ARGS    += -DSIM
# Cell models for the PDK in $(PDK) (ihp-sg13cmos5l or ihp-sg13g2), e.g. sg13cmos5l_stdcell.v
PDK ?= ihp-sg13cmos5l
PDK_CELL_PREFIX = $(patsubst ihp-%,%,$(PDK))
PDK_LIBS_REF = $(PDK_ROOT)/$(PDK)/libs.ref
VERILOG_SOURCES += $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_io/verilog/$(PDK_CELL_PREFIX)_io.v
# Newer PDK versions ship the UDP (user-defined primitive) models in a separate file
VERILOG_SOURCES += $(wildcard $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_stdcell/verilog/$(PDK_CELL_PREFIX)_udp.v)
VERILOG_SOURCES += $(PDK_LIBS_REF)/$(PDK_CELL_PREFIX)_stdcell/verilog/$(PDK_CELL_PREFIX)_stdcell.v

# this gets copied in by the GDS action workflow
VERILOG_SOURCES += $(PWD)/gate_level_netlist.v

endif

# R097 (V1): the gate-level run (GATES=yes, as the gds_explore GL job runs it) takes only this subset, one fast
# model-exact test per program class (the whole suite is about 10 minutes at RTL, hours at gate level). RTL runs are
# unchanged. `make GL_SUBSET=yes` runs the same subset at RTL, to check the selection.
# (A comma-separated name list, not a regex: cocotb's make rules put the value on a shell command line unquoted.)
GL_TESTS = test_square_wave_exact,test_input_latency_loopback,test_uart_tx_exact,test_uart_rx_exact,test_spi_master_modes,test_spi_slave_modes,test_i2c_master_nack,test_ws2812_heldout,test_manchester_tx_encoded,test_jtag_heldout,test_dmx_heldout_exact,test_can_heldout_exact,test_mdio_heldout_exact,test_i2s_heldout_exact
ifeq ($(GATES),yes)
COCOTB_TESTCASE ?= $(GL_TESTS)
endif
ifeq ($(GL_SUBSET),yes)
COCOTB_TESTCASE = $(GL_TESTS)
endif

# Allow sharing configuration between design and testbench via `include`:
COMPILE_ARGS 		+= -I$(SRC_DIR)

# Include the testbench sources:
VERILOG_SOURCES += $(PWD)/tb.v
TOPLEVEL = tb

# List test modules to run, separated by commas and without the .py suffix:
COCOTB_TEST_MODULES = test

# Make the shared protocol models in bench/ importable from the tests:
export PYTHONPATH := $(PWD)/../../..:$(PWD):$(PYTHONPATH)

# include cocotb's make rules to take care of the simulator setup
include $(shell cocotb-config --makefiles)/Makefile.sim
