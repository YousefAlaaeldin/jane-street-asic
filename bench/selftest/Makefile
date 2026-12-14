# Self-tests for the protocol models in bench/protocols. Run in WSL from the repo root:
#   bash loop/test.sh bench/selftest
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
VERILOG_SOURCES = $(PWD)/loopback.v
TOPLEVEL = loopback
COCOTB_TEST_MODULES = test_models
export PYTHONPATH := $(PWD)/../..:$(PYTHONPATH)
include $(shell cocotb-config --makefiles)/Makefile.sim
