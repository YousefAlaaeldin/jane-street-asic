"""Each protocol model is checked against its partner model through a wire loopback.

A model that is wrong in the same way on both sides would still pass here, so every model also needs at least
one check against hand-computed timing (see test_uart_bit_timing).
"""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from bench.protocols.pins import in_bit, out_bit
from bench.protocols.uart import UartSink, UartSource


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.drive.value = 0xFF
    await ClockCycles(dut.clk, 2)


@cocotb.test()
async def test_uart_loopback(dut):
    await start(dut)
    cpb = 17  # odd on purpose
    src = UartSource(dut.clk, in_bit(dut, "drive", 0), cpb)
    sink = UartSink(dut.clk, out_bit(dut, "sense", 0), cpb)
    rng = random.Random(1)
    for value in [0x00, 0xFF, 0x55, 0xAA] + [rng.randrange(256) for _ in range(20)]:
        rx = cocotb.start_soon(sink.receive(timeout_cycles=10 * cpb))
        await src.send(value)
        assert await rx == value


@cocotb.test()
async def test_uart_bit_timing(dut):
    """Hand-checked waveform: 0x01 at 4 clocks per bit is start(0) 1 0 0 0 0 0 0 0 stop(1)."""
    await start(dut)
    cpb = 4
    src = UartSource(dut.clk, in_bit(dut, "drive", 0), cpb)
    get = out_bit(dut, "sense", 0)
    seen = []
    task = cocotb.start_soon(src.send(0x01))
    for _ in range(10 * cpb):
        await FallingEdge(dut.clk)
        seen.append(get())
    await task
    bits = seen[::cpb]
    assert bits == [0, 1, 0, 0, 0, 0, 0, 0, 0, 1], bits
