# SPDX-FileCopyrightText: © 2026 Yousef Alaaeldin
# SPDX-License-Identifier: Apache-2.0
#
# D2 pru prototype tests, mirroring D1's (explore/pio/test/test.py) so the numbers line up. Only the top-level pins
# are touched (L2); every program also runs on the reference model in pruasm.py and the pin traces must match clock
# for clock, and hand-computed widths guard against the model and the RTL sharing a mistake. Helpers are copied from
# D1's tests on purpose (D1's files are frozen).

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from bench.protocols.pins import in_bit, out_bit
from bench.protocols.spi import SpiMaster

import pruasm as pa
from pruasm import ldi, addi, pin_set, bra, djnz, delay, nop, ZERO, NONZERO

CLK_PERIOD_PS = 16_666  # ~60 MHz


async def reset(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_PS, unit="ps").start())
    dut.ena.value = 1
    dut.ui_in.value = 0b100  # CS_N high
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)
    return SpiMaster(dut.clk, in_bit(dut, "ui_in", 0), in_bit(dut, "ui_in", 1), in_bit(dut, "ui_in", 2),
                     out_bit(dut, "uo_out", 0), mode=0, half_period=4)


def pins(dut):
    return int(dut.uio_out.value), int(dut.uio_oe.value)


async def load(host, program):
    await host.transfer(pa.write_reg(0, 0))  # stop
    await host.transfer(pa.write_imem(program))


async def start(host):
    await host.transfer(pa.write_reg(0, 1))


async def capture(dut, cycles):
    out = []
    for _ in range(cycles):
        await FallingEdge(dut.clk)
        out.append(pins(dut))
    return out


def first_change(trace):
    i = next((i for i, t in enumerate(trace) if t != trace[0]), None)
    assert i is not None, "pins never changed: the program's first instruction must change a pin"
    return i


async def run_and_compare(dut, host, program, cycles):
    await load(host, program)
    before = pins(dut)
    cap = cocotb.start_soon(capture(dut, cycles + 200))
    await start(host)
    rtl = await cap
    core = pa.Core(program)
    core.pins_out, core.pins_oe = before
    ref = [before] + core.trace(cycles + 200)
    r0, m0 = first_change(rtl), first_change(ref)
    assert r0 < 200, f"pins never changed within 200 clocks of the start frame ({r0})"
    n = min(len(rtl) - r0, len(ref) - m0, cycles)
    for i in range(n):
        assert rtl[r0 + i] == ref[m0 + i], (
            f"clock {i} after first pin change: RTL out/oe {rtl[r0 + i]} != model {ref[m0 + i]}")
    return rtl[r0:r0 + n]


def widths(trace, bit=0):
    runs = []
    for out, _ in trace:
        v = (out >> bit) & 1
        if runs and runs[-1][0] == v:
            runs[-1][1] += 1
        else:
            runs.append([v, 1])
    return [tuple(r) for r in runs]


@cocotb.test()
async def test_idle_after_reset(dut):
    """After reset, with no program running, every pin is an undriven input."""
    await reset(dut)
    await ClockCycles(dut.clk, 50)
    assert pins(dut) == (0, 0)


@cocotb.test()
async def test_square_wave_exact(dut):
    """Every instruction is 1 clock and DELAY n is 1 + n: 10 clocks high, 10 low, every period (reserved = no-op)."""
    host = await reset(dut)
    prog = [
        pin_set(0, 1, direction=True),
        pin_set(0, 1),          # 1
        delay(8),               # 9
        pin_set(0, 0),          # 1
        delay(6),               # 7
        nop(),                  # 1
        bra(1),                 # 1
    ]
    tr = await run_and_compare(dut, host, prog, 400)
    assert all(oe == 0x01 for _, oe in tr)
    full = widths(tr)[1:-1]
    assert len(full) >= 30 and all(n == 10 for _, n in full), f"widths {full}"


@cocotb.test()
async def test_loop_counts(dut):
    """DJNZ r, N loops N times; BRA on a zero / non-zero register; ADDI with a negative value."""
    host = await reset(dut)
    prog = [
        pin_set(0, 1, direction=True),
        pin_set(1, 1, direction=True),
        ldi(1, 5),
        pin_set(0, 1),          # 3: loop
        pin_set(0, 0),
        djnz(1, 3),             # 5 pulses
        ldi(2, 3),
        addi(2, -3),            # r2 = 0
        bra(11, NONZERO, rs=2),  # not taken
        bra(12, ZERO, rs=2),     # taken
        pin_set(1, 1),          # 10: skipped
        pin_set(1, 1),          # 11: skipped
        pin_set(1, 1),          # 12: marker on pin 1
        bra(13),                # 13: park
    ]
    tr = await run_and_compare(dut, host, prog, 100)
    pulses = sum(1 for lvl, _ in widths(tr, 0) if lvl == 1)
    assert pulses == 5, f"expected 5 pulses, got {pulses}"
    assert (tr[-1][0] >> 1) & 1 == 1, "pin 1 marker missing"


@cocotb.test()
async def test_long_wait_3000(dut):
    """A pin high for exactly 3000 clocks (the WS2812 reset at 60 MHz) with one DELAY."""
    host = await reset(dut)
    prog = [
        pin_set(0, 1, direction=True),
        pin_set(0, 1),          # 1 clock
        delay(2998),            # 2999 clocks
        pin_set(0, 0),
        bra(4),                 # 4: park
    ]
    tr = await run_and_compare(dut, host, prog, 3200)
    w = widths(tr)
    assert w[1] == (1, 3000), f"high time {w[1]}"


@cocotb.test()
async def test_stop_reload_restart(dut):
    """Stopping freezes the pins; a new program loaded while stopped runs from PC 0."""
    host = await reset(dut)
    prog_a = [pin_set(0, 1, direction=True), pin_set(0, 1), delay(3), pin_set(0, 0), delay(2), bra(1)]
    await load(host, prog_a)
    await start(host)
    await ClockCycles(dut.clk, 40)
    await host.transfer(pa.write_reg(0, 0))
    frozen = pins(dut)
    held = await capture(dut, 50)
    assert all(p == frozen for p in held), "pins changed while stopped"
    prog_b = [pin_set(3, 1, direction=True), pin_set(3, 1), delay(5), pin_set(3, 0), delay(5), bra(1)]
    tr = await run_and_compare(dut, host, prog_b, 200)
    assert {(o >> 3) & 1 for o, _ in tr[1:]} == {0, 1}
    assert all(oe & 0x08 for _, oe in tr)
