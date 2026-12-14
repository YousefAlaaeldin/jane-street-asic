"""Reusable protocol models for cocotb testbenches.

Every model talks to the design through small pin-access callables, so the same model works with any direction's
pin mapping and with the gate-level netlist. See bench/README.md.
"""
