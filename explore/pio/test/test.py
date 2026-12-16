# SPDX-FileCopyrightText: © 2026 Yousef Alaaeldin
# SPDX-License-Identifier: Apache-2.0
#
# D1 pio prototype tests. They touch only the top-level pins (L2): programs and registers go in through the host SPI
# port, results are read from uio_out / uio_oe. Each program is also run on the reference model in pioasm.py and the
# pin traces must match clock for clock; hand-computed widths guard against the model and the RTL sharing a mistake.

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from bench.protocols.pins import in_bit, out_bit
from bench.protocols.spi import SpiMaster

import pioasm as pa
from pioasm import jmp, set_, nop, pull, out, PINS, PINDIRS, X, Y, NULL, X_DEC, Y_DEC, X_ZERO, Y_ZERO
from bench.protocols.uart import UartSink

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
    host = SpiMaster(dut.clk, in_bit(dut, "ui_in", 0), in_bit(dut, "ui_in", 1), in_bit(dut, "ui_in", 2),
                     out_bit(dut, "uo_out", 0), mode=0, half_period=4)
    return host


def pins(dut):
    return int(dut.uio_out.value), int(dut.uio_oe.value)


async def load(host, program, base=0, count=8, out_base=0, out_count=8, shift_right=True, fifo=()):
    await host.transfer(pa.write_reg(0, 0))  # stop
    await host.transfer(pa.write_imem(program))
    await host.transfer(pa.write_reg(1, pa.setcfg(base, count), pa.setcfg(out_base, out_count), int(shift_right)))
    if fifo:
        await host.transfer(pa.write_fifo(*fifo))


async def status(host):
    return (await host.transfer([0x00]))[0]


async def start(host):
    await host.transfer(pa.write_reg(0, 1))


async def capture(dut, cycles):
    out = []
    for _ in range(cycles):
        await FallingEdge(dut.clk)
        out.append(pins(dut))
    return out


def first_change(trace):
    return next(i for i, t in enumerate(trace) if t != trace[0])


async def run_and_compare(dut, host, program, cycles, base=0, count=8, **cfg):
    """Load and start `program`, capture `cycles` clocks of pins, check them against the reference model.

    The capture starts before the run bit is written; RTL and model are aligned on their first pin change, so every
    program must change a pin with its first instruction.
    """
    await load(host, program, base, count, **cfg)
    before = pins(dut)
    cap = cocotb.start_soon(capture(dut, cycles + 200))
    await start(host)
    rtl = await cap
    eng = pa.Engine(program, base, count, **cfg)
    eng.pins_out, eng.pins_oe = before
    ref = [before] + eng.trace(cycles + 200)
    r0, m0 = first_change(rtl), first_change(ref)
    assert r0 < 200, f"pins never changed within 200 clocks of the start frame ({r0})"
    n = min(len(rtl) - r0, len(ref) - m0, cycles)
    for i in range(n):
        assert rtl[r0 + i] == ref[m0 + i], (
            f"clock {i} after first pin change: RTL out/oe {rtl[r0 + i]} != model {ref[m0 + i]}")
    return rtl[r0:r0 + n]


def widths(trace, bit=0):
    """Run lengths of pin `bit` in a (out, oe) trace: list of (level, clocks)."""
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
    """After reset, with no program running, every engine pin is an undriven input."""
    await reset(dut)
    await ClockCycles(dut.clk, 50)
    assert pins(dut) == (0, 0)
    assert int(dut.uo_out.value) == 0


@cocotb.test()
async def test_square_wave_exact(dut):
    """SET + delay + JMP give exact edge timing: 10 clocks high, 10 low, every period (reserved op = no-op)."""
    host = await reset(dut)
    prog = [
        set_(PINDIRS, 0x01),
        set_(PINS, 1, delay=9),   # 10 clocks
        set_(PINS, 0, delay=7),   # 8 clocks
        nop(),                    # 1 clock (reserved opcode)
        jmp(1),                   # 1 clock
    ]
    tr = await run_and_compare(dut, host, prog, 400)
    assert all(oe == 0x01 for _, oe in tr), "pin 0 must be driven, others released"
    full = widths(tr)[1:-1]
    assert len(full) >= 30
    assert all(n == 10 for _, n in full), f"widths {full}"


@cocotb.test()
async def test_loop_counts(dut):
    """JMP X-- loops X+1 times; X==0 / Y==0 jumps test the counters without changing them."""
    host = await reset(dut)
    prog = [
        set_(PINDIRS, 0x03),
        set_(X, 4),
        set_(PINS, 1, delay=2),    # 2: loop
        set_(PINS, 0, delay=1),
        jmp(2, X_DEC),
        jmp(7, X_ZERO),            # X wrapped to 0xFFFF: not taken
        set_(PINS, 2),             # marker on pin 1 (must appear)
        jmp(9, Y_ZERO),            # 7: Y is 0: taken
        set_(PINS, 0),             # skipped
        jmp(9),                    # 9: park
    ]
    tr = await run_and_compare(dut, host, prog, 200)
    pulses = sum(1 for lvl, _ in widths(tr, 0) if lvl == 1)
    assert pulses == 5, f"expected 5 pulses for X=4, got {pulses}"
    assert (tr[-1][0] >> 1) & 1 == 1, "pin 1 marker missing: X==0 jump taken after X wrapped?"


@cocotb.test()
async def test_long_wait_3000(dut):
    """Nested loops hold a pin high for exactly 3000 clocks (the WS2812 reset time at 60 MHz)."""
    host = await reset(dut)
    prog = [
        set_(PINDIRS, 0x01),
        set_(PINS, 1),             # 1 clock
        set_(Y, 9, delay=8),       # 9 clocks
        set_(X, 98),               # 3: outer, 1 clock
        jmp(4, X_DEC, delay=2),    # 4: 99 x 3 clocks
        jmp(3, Y_DEC),             # 1 clock, outer runs 10 times
        set_(PINS, 0),
        jmp(7),                    # 7: park
    ]
    tr = await run_and_compare(dut, host, prog, 3200)
    w = widths(tr)
    assert w[1] == (1, 3000), f"high time {w[1]} (runs {w[:3]})"


@cocotb.test()
async def test_set_window_wraps(dut):
    """SET pins writes only the configured window, wrapping past pin 7: base 6, count 3 -> pins 6, 7, 0."""
    host = await reset(dut)
    prog = [
        set_(PINDIRS, 0x7),          # pins 6, 7, 0 driven
        set_(PINS, 0xFF),            # extra value bits beyond count are ignored
        set_(PINS, 0b010, delay=3),  # only pin 7 high
        jmp(3),
    ]
    await run_and_compare(dut, host, prog, 50, base=6, count=3)
    seen = set()
    for _ in range(20):
        await FallingEdge(dut.clk)
        seen.add(pins(dut))
    assert seen == {(0x80, 0xC1)}, f"pins {seen}"


@cocotb.test()
async def test_stop_reload_restart(dut):
    """Stopping freezes the pins and the program; a new program loaded while stopped runs from PC 0."""
    host = await reset(dut)
    prog_a = [set_(PINDIRS, 0x01), set_(PINS, 1, delay=4), set_(PINS, 0, delay=3), jmp(1)]
    await load(host, prog_a)
    await start(host)
    await ClockCycles(dut.clk, 40)
    await host.transfer(pa.write_reg(0, 0))
    frozen = pins(dut)
    held = await capture(dut, 50)
    assert all(p == frozen for p in held), "pins changed while stopped"
    prog_b = [set_(PINDIRS, 0x0F), set_(PINS, 0x5, delay=6), set_(PINS, 0xA, delay=6), jmp(1)]
    tr = await run_and_compare(dut, host, prog_b, 200)
    assert {out & 0xF for out, _ in tr[1:]} == {0x5, 0xA}
    assert all(oe == 0x0F for _, oe in tr)


# ---- R008: OUT / PULL / TX FIFO / status ----

@cocotb.test()
async def test_status_and_fifo_full(dut):
    """Status byte on MISO tracks the TX FIFO level; a 5th word while full is dropped."""
    host = await reset(dut)
    assert await status(host) == 0x02, "after reset: empty, level 0, stopped"
    await host.transfer(pa.write_fifo(0x11, 0x22))
    assert await status(host) == (2 << 2), "level 2"
    await host.transfer(pa.write_fifo(0x33, 0x44, 0x55))
    assert await status(host) == (4 << 2) | 0x01, "level 4 and full"
    prog = [set_(PINDIRS, 0xFF), pull(), out(PINS, 8, delay=9), jmp(1)]
    await load(host, prog)
    cap = cocotb.start_soon(capture(dut, 400))
    await start(host)
    tr = await cap
    seq = []
    for o, _ in tr:
        if not seq or seq[-1] != o:
            seq.append(o)
    assert seq == [0, 0x11, 0x22, 0x33, 0x44], f"pin values {[hex(v) for v in seq]} (0x55 must be dropped)"
    assert await status(host) == 0x80 | 0x02, "empty again, engine running"


@cocotb.test()
async def test_out_shift_directions(dut):
    """OUT takes bits from the LSB end when shifting right and from the MSB end when shifting left."""
    host = await reset(dut)
    prog = [set_(PINDIRS, 0x0F), set_(PINS, 0), pull(), set_(X, 7),
            out(PINS, 4, delay=4),          # 4
            jmp(4, X_DEC),
            out(NULL, 32), jmp(7)]          # 7: park
    word = 0x12345678
    for right, expect in ((True, [8, 7, 6, 5, 4, 3, 2, 1]), (False, [1, 2, 3, 4, 5, 6, 7, 8])):
        tr = await run_and_compare(dut, host, prog, 120, out_count=4, shift_right=right, fifo=[word])
        seq = []
        for o, _ in tr:
            if not seq or seq[-1] != (o & 0xF):
                seq.append(o & 0xF)
        seq = [v for v in seq if v]  # drop the pins' starting value (0 after SET PINS 0); no expected nibble is 0
        assert seq == expect, f"shift_right={right}: nibbles {seq}"
        await host.transfer(pa.write_reg(0, 0))


def uart_tx_program(cpb: int = 521):
    """8N1 UART TX on pin 0, LSB first, `cpb` clocks per bit (521 at 115200 baud and 60 MHz). 13 instructions."""
    a, b = 256, 256
    rest = cpb - a - b          # clocks left for the third instruction of each bit
    assert 1 <= rest <= 256
    return [
        set_(PINDIRS, 1),
        set_(PINS, 1),                      # idle high
        pull(),                             # 2: wait for a byte
        set_(X, 7),
        set_(PINS, 0, delay=a - 1),         # start bit
        nop(delay=b - 1),
        nop(delay=rest - 1),
        out(PINS, 1, delay=a - 1),          # 7: data bits, LSB first
        nop(delay=b - 1),
        jmp(7, X_DEC, delay=rest - 1),
        set_(PINS, 1, delay=a - 1),         # stop bit; PULL + SET X complete it
        nop(delay=b - 1),
        jmp(2, delay=rest - 3),
    ]


@cocotb.test()
async def test_uart_tx_exact(dut):
    """UART TX from a program: 4 bytes match the reference model clock for clock, every bit is 521 clocks, and the
    benchmark UART model decodes them."""
    host = await reset(dut)
    data = [0x55, 0x00, 0xFF, 0xA3]
    sink = UartSink(dut.clk, out_bit(dut, "uio_out", 0), 521)

    async def rx():
        while not out_bit(dut, "uio_out", 0)():  # the pin reads 0 until the program drives the idle level
            await FallingEdge(dut.clk)
        return [await sink.receive(timeout_cycles=30_000) for _ in data]

    rxt = cocotb.start_soon(rx())
    tr = await run_and_compare(dut, host, uart_tx_program(), 4 * 10 * 521 + 100, out_count=1, fifo=data)
    got = await rxt
    assert got == data, f"UART received {[hex(v) for v in got]}"
    # Every bit time is a multiple of 521 clocks (runs of equal bits merge); skip the pin-direction clock, the short
    # idle before the first start bit, and the idle tail.
    w = widths(tr)
    assert w[1] == (1, 3), f"idle before the first start bit {w[1]}"
    w = w[2:-1]
    assert all(n % 521 == 0 for _, n in w), f"bit runs {w}"


@cocotb.test()
async def test_uart_tx_flow_control(dut):
    """The host keeps the 4-word FIFO topped up by polling status; 12 bytes arrive in order with no gaps lost."""
    host = await reset(dut)
    data = [(i * 37 + 11) & 0xFF for i in range(12)]
    await load(host, uart_tx_program(), out_count=1)
    sink = UartSink(dut.clk, out_bit(dut, "uio_out", 0), 521)

    async def rx():
        while not out_bit(dut, "uio_out", 0)():  # the pin reads 0 until the program drives the idle level
            await FallingEdge(dut.clk)
        return [await sink.receive(timeout_cycles=60_000) for _ in data]

    rxt = cocotb.start_soon(rx())
    await start(host)
    pending = list(data)
    while pending:
        if not (await status(host)) & 0x01:
            await host.transfer(pa.write_fifo(pending.pop(0)))
        else:
            await ClockCycles(dut.clk, 500)
    got = await rxt
    assert got == data, f"UART received {[hex(v) for v in got]}"


@cocotb.test()
async def test_out_to_counters(dut):
    """OUT X/Y load loop counts from host data (16 bits, and 32 bits keeping the low 16): the host can set a bit time
    or a repeat count without changing the program."""
    host = await reset(dut)
    prog = [
        set_(PINDIRS, 0x01), pull(),
        out(X, 16),                    # X = 5 (low half of the first word)
        out(Y, 16),                    # Y = 2 (high half)
        set_(PINS, 1, delay=1),        # 4: X+1 = 6 pulses
        set_(PINS, 0, delay=1),
        jmp(4, X_DEC),
        set_(PINS, 0, delay=19),       # 7: gap of 20, then Y+1 = 3 more pulses
        set_(PINS, 1, delay=2),        # 8
        set_(PINS, 0, delay=2),
        jmp(8, Y_DEC),
        pull(), out(X, 32),            # 11: X = 0x0004 from 0xABCD0004 (32-bit count, encoded as 0)
        set_(PINS, 0, delay=19),
        set_(PINS, 1, delay=3),        # 14: 5 pulses of 4
        set_(PINS, 0, delay=3),
        jmp(14, X_DEC),
        jmp(17),                       # 17: park
    ]
    tr = await run_and_compare(dut, host, prog, 400, fifo=[0x0002_0005, 0xABCD_0004])
    highs = [n for lvl, n in widths(tr) if lvl == 1]
    assert highs == [2] * 6 + [3] * 3 + [4] * 5, f"high runs {highs}"
