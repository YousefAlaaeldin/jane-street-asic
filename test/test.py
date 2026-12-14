# SPDX-FileCopyrightText: © 2026 Yousef Alaaeldin
# SPDX-License-Identifier: Apache-2.0
#
# Tests only touch the top-level pins, so the same file runs against the RTL
# and against the gate-level netlist (make GATES=yes).

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

CLK_PERIOD_PS = 16_666  # ~60 MHz, the demo-board clock
CLKS_PER_BIT = 521      # must match project.v


def tx(dut):
    return int(dut.uo_out.value) & 1


def busy(dut):
    return (int(dut.uo_out.value) >> 1) & 1


async def reset(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_PS, unit="ps").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)


async def send(dut, byte):
    dut.ui_in.value = byte
    dut.uio_in.value = 1
    await ClockCycles(dut.clk, 4)
    dut.uio_in.value = 0


async def receive(dut):
    """Software UART receiver: find the start bit, sample each bit mid-way."""
    while tx(dut) == 1:
        await FallingEdge(dut.clk)
    await ClockCycles(dut.clk, CLKS_PER_BIT // 2)
    assert tx(dut) == 0, "start bit glitch"
    value = 0
    for i in range(8):
        await ClockCycles(dut.clk, CLKS_PER_BIT)
        value |= tx(dut) << i
    await ClockCycles(dut.clk, CLKS_PER_BIT)
    assert tx(dut) == 1, "missing stop bit"
    return value


@cocotb.test()
async def test_idle_after_reset(dut):
    await reset(dut)
    await ClockCycles(dut.clk, 100)
    assert tx(dut) == 1, "TX must idle high"
    assert busy(dut) == 0
    assert int(dut.uio_oe.value) == 0


@cocotb.test()
async def test_send_bytes(dut):
    await reset(dut)
    for byte in [0x55, 0xA3, 0x00, 0xFF]:
        rx = cocotb.start_soon(receive(dut))
        await send(dut, byte)
        got = await rx
        dut._log.info(f"sent 0x{byte:02X}, received 0x{got:02X}")
        assert got == byte
        while busy(dut):
            await RisingEdge(dut.clk)
        assert tx(dut) == 1


@cocotb.test()
async def test_send_ignored_while_busy(dut):
    await reset(dut)
    rx = cocotb.start_soon(receive(dut))
    await send(dut, 0x3C)
    await ClockCycles(dut.clk, 3 * CLKS_PER_BIT)
    await send(dut, 0xFF)  # mid-frame: must not corrupt the byte in flight
    assert await rx == 0x3C
