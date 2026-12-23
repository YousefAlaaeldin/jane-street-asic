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
from bench.protocols.spi import SpiMaster, SpiSlave

import pioasm as pa
from pioasm import jmp, set_, nop, pull, out, in_, push, PINS, PINDIRS, X, Y, NULL, X_DEC, Y_DEC, X_ZERO, Y_ZERO
from pioasm import SRC_PINS, SRC_X, SRC_Y, SRC_ZEROS, wait, PIN
from bench.protocols.i2c import OpenDrainLine, I2cSlave, design_puller  # raises on an open-drain pin driven high (R064, R078)
from bench.protocols.ws2812 import Ws2812Chain
from bench.protocols.onewire import OneWireSlave, make_rom, crc8
from bench.protocols.uart import UartSink, UartSource
from bench.protocols.nec import NecReceiver
from bench.protocols.ps2 import Ps2Device, odd_parity
from bench.protocols.manchester import ManchesterSource, ManchesterSink, manchester_bits
from bench.protocols.dmx import DmxMonitor
from bench.protocols.mdio import MdioLine, MdioPhy
from bench.protocols.can import CanSender, CanReceiver, crc15 as can_crc15, frame_bits as can_frame_bits, wire_bits as can_wire_bits
from bench.protocols.jtag import JtagTarget, IDCODE_IR, BYPASS_IR, USER_IR
from bench.protocols.swd import SwdLine, SwdTarget, parity as swd_parity, OK as SWD_OK, WAIT as SWD_WAIT, FAULT as SWD_FAULT
from bench.protocols.sent import SentSensor, crc4 as sent_crc4, SYNC_TICKS as SENT_SYNC
from bench.protocols.iso7816 import SmartCard, DEFAULT_ATR as ISO_ATR, parity as iso_parity, ETU as ISO_ETU
from bench.protocols.cec import CecBus, CecInitiator, BROADCAST as CEC_BROADCAST
from bench.protocols.onewire_host import OneWireHost, NOMINAL as OWH_NOMINAL, FAST as OWH_FAST, SLOW as OWH_SLOW
from bench.protocols.hd44780 import Lcd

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


def check_config_line(program, regs):
    """R188: a test that loads the words of a program file must load the registers that file's .config line gives; only
    the clock divider may differ (rate sweeps, scaled time). So the line says what the tests have shown to work."""
    if not check_config_line.known:
        for f in _os.listdir(PROGRAMS_DIR):
            if f.endswith(".pio"):
                text = program_text(f)
                key = tuple(pa.assemble_text(text)[0])
                assert key not in check_config_line.known, f
                check_config_line.known[key] = f, pa.config_registers(text)
    f, want = check_config_line.known.get(tuple(program), (None, None))
    assert f is None or list(regs[:6]) == want[:6], f"{f}: the test loads {regs}, its .config line gives {want}"


check_config_line.known = {}


async def load(host, program, base=0, count=8, out_base=0, out_count=8, shift_right=True, in_base=0, in_right=True,
               side_base=0, side_count=0, side_dirs=False, jmp_pin=0, clkdiv=0, fifo=()):
    regs = [pa.setcfg(base, count), pa.setcfg(out_base, out_count), int(shift_right) | (int(in_right) << 1), in_base,
            pa.sidecfg(side_base, side_count, side_dirs), jmp_pin, clkdiv & 0xFF, clkdiv >> 8]
    check_config_line(program, regs)
    await host.transfer(pa.write_reg(0, 0))  # stop
    await host.transfer(pa.write_imem(program))
    await host.transfer(pa.write_reg(1, *regs))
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
    i = next((i for i, t in enumerate(trace) if t != trace[0]), None)
    assert i is not None, "pins never changed: the program's first instruction must change a pin"
    return i


async def run_and_compare(dut, host, program, cycles, base=0, count=8, pins_in=None, engine=None, **cfg):
    """Load and start `program`, capture `cycles` clocks of pins, check them against the reference model.

    The capture starts before the run bit is written; RTL and model are aligned on their first pin change, so every
    program must change a pin with its first instruction.
    """
    await load(host, program, base, count, **cfg)
    before = pins(dut)
    cap = cocotb.start_soon(capture(dut, cycles + 200))
    await start(host)
    rtl = await cap
    eng = engine or pa.Engine(program, base, count, pins_in=pins_in, **cfg)
    eng.pins_out, eng.pins_oe = before
    ref = [before] + eng.trace(cycles + 200)
    r0, m0 = first_change(rtl), first_change(ref)
    assert r0 < 200, f"pins never changed within 200 clocks of the start frame ({r0})"
    n = min(len(rtl) - r0, len(ref) - m0, cycles)
    for i in range(n):
        assert rtl[r0 + i] == ref[m0 + i], (
            f"clock {i} after first pin change: RTL out/oe {rtl[r0 + i]} != model {ref[m0 + i]}")
    run_and_compare.engine = eng  # lets a test look at the model's RX FIFO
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
async def test_window_count_codes(dut):
    """R179: the count codes outside 1-8 (SET and OUT: 0 and 9-15 mean 8 pins; side-set: 3 means 2), written to the
    registers directly: the RTL equals the model clock for clock, and the pins are the ones the datasheet says."""
    prog = [set_(PINDIRS, 0xFF, side=1), pull(side=2), set_(PINS, 0xA5, side=1), out(PINS, 8, side=2), nop(side=3),
            jmp(5, side=0)]
    for code in (0, 8, 9, 15):
        for side in (0, 2, 3):
            host = await reset(dut)
            await load(host, prog, fifo=[0x3C])
            await host.transfer(pa.write_reg(1, code << 4, code << 4))
            await host.transfer(pa.write_reg(5, side << 4))
            cap = cocotb.start_soon(capture(dut, 260))
            before = pins(dut)
            await start(host)
            rtl = await cap
            eng = pa.Engine(prog, count=code, out_count=code, side_count=side, fifo=[0x3C])
            ref = [before] + eng.trace(60)
            r0, m0 = first_change(rtl), first_change(ref)
            assert rtl[r0:r0 + 40] == ref[m0:m0 + 40], (code, side, rtl[r0:r0 + 8], ref[m0:m0 + 8])
            assert rtl[r0 + 40] == ((0x3C, 0xFF) if side == 0 else (0x3C & ~3, 0xFF)), (code, side, rtl[r0 + 40])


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
    """8N1 UART TX on pin 0, LSB first, `cpb` clocks per bit (521 at 115200 baud and 60 MHz). 13 instructions. The
    pin's value is set before its direction (R059, C22: the other order drives it low for 1 clock at start)."""
    a, b = 256, 256
    rest = cpb - a - b          # clocks left for the third instruction of each bit
    assert 1 <= rest <= 256
    return [
        set_(PINS, 1),                      # idle high, before the pin is driven (C22)
        set_(PINDIRS, 1),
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
    # Every bit time is a multiple of 521 clocks (runs of equal bits merge); skip the short idle before the first start
    # bit (since R059 the value is set 1 clock before the pin is driven, so the trace starts high: 4 clocks, not a
    # 1-clock low and 3 high) and the idle tail.
    w = widths(tr)
    assert w[0] == (1, 4) and tr[0][1] & 1 == 0 and tr[1][1] & 1, f"idle before the first start bit {w[0]}"
    w = w[1:-1]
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


# ---- R010: side-set, IN / PUSH, RX FIFO, host reads ----

async def read_words(host, n):
    return pa.words_from_read(await host.transfer(pa.read_fifo(n)))


@cocotb.test()
async def test_side_set_values_and_dirs(dut):
    """Side-set drives its pins in the clock the instruction takes effect, wins over SET on a shared pin, and can
    drive pin directions instead (the open-drain form)."""
    host = await reset(dut)
    prog = [
        set_(PINDIRS, 0x0F, side=0),
        set_(PINS, 0b0110, delay=2, side=1),   # 1: side pin 0 = 1, SET writes pins 1, 2 (and pin 0, overridden)
        set_(PINS, 0b1001, delay=3, side=0),   # side pin 0 = 0 although SET asks for 1
        jmp(1, side=1, delay=1),
    ]
    tr = await run_and_compare(dut, host, prog, 120, side_base=0, side_count=1)
    vals = {o for o, _ in tr[1:]}
    # 0b1001: the JMP's side-set raises pin 0 while pins 1-3 still hold SET's 0b100x
    assert vals == {0b0111, 0b1000, 0b1001}, f"pin values {sorted(vals)}"
    highs = [n for lvl, n in widths(tr) if lvl == 1][1:-1]
    assert highs and all(n == 5 for n in highs), f"side pin high runs {highs}"
    # Directions: 2 side pins at base 6 drive pin directions; values stay 0 (open drain).
    prog2 = [set_(PINS, 0), nop(side=0b01, delay=4), nop(side=0b10, delay=4), nop(side=0b11, delay=4), jmp(1, side=0)]
    tr2 = await run_and_compare(dut, host, prog2, 120, side_base=6, side_count=2, side_dirs=True)
    oes = []
    for o, oe in tr2:
        assert o & 0xC0 == 0
        if not oes or oes[-1] != oe & 0xC0:
            oes.append(oe & 0xC0)
    assert oes[1:5] == [0x40, 0x80, 0xC0, 0x00], f"side-set directions {[hex(v) for v in oes]}"


@cocotb.test()
async def test_in_push_read(dut):
    """IN shifts pins (rotated by INCFG), X and zeros into the ISR in either direction; PUSH queues it for the host."""
    host = await reset(dut)
    dut.uio_in.value = 0xA5
    prog = [
        set_(PINDIRS, 0x02),       # changes a pin, so RTL and model can be aligned
        set_(X, 0x3C),
        in_(SRC_PINS, 8),          # ISR = 0xA5       (shift left: new bits at the LSB end)
        in_(SRC_X, 8),             # ISR = 0xA53C
        in_(SRC_ZEROS, 4),         # ISR = 0xA53C0
        push(),
        set_(PINS, 0),             # 6: park marker below
        set_(PINDIRS, 0x01),
        jmp(8),
    ]
    await run_and_compare(dut, host, prog, 60, pins_in=lambda t: 0xA5, shift_right=True, in_right=False)
    assert await read_words(host, 1) == [0xA53C0]
    # Shift right with base 4: pins 4..7 come first, entering at the MSB end.
    prog2 = [set_(PINDIRS, 0x03), in_(SRC_PINS, 4), in_(SRC_PINS, 8), push(), jmp(4)]
    await run_and_compare(dut, host, prog2, 60, pins_in=lambda t: 0xA5, in_base=4, in_right=True)
    # 0xA5 rotated right by 4 = 0x5A: low 4 bits 0xA, then 8 bits 0x5A; ISR = 0x5AA00000
    assert await read_words(host, 1) == [0x5AA00000]
    assert run_and_compare.engine.rx == [0x5AA00000]


@cocotb.test()
async def test_rx_fifo_full_stalls_and_reads(dut):
    """PUSH stalls on a full RX FIFO until the host reads; reads that stop at a word boundary lose nothing; a read of
    an empty FIFO returns 0."""
    host = await reset(dut)
    prog = [
        set_(PINDIRS, 0x01),
        set_(X, 9),
        in_(SRC_X, 32),            # 2: loop
        push(),
        jmp(2, X_DEC),
        set_(PINS, 1),             # marker: all 10 words pushed
        jmp(6),
    ]
    await load(host, prog)
    await start(host)
    await ClockCycles(dut.clk, 100)
    st = await status(host)
    assert st & 0x60 == 0x60, f"status {st:#x}: RX FIFO should be full and not empty"
    assert int(dut.uio_out.value) & 1 == 0, "engine must be stalled on PUSH"
    got = await read_words(host, 1)
    got += await read_words(host, 3)
    await ClockCycles(dut.clk, 50)
    got += await read_words(host, 4)
    await ClockCycles(dut.clk, 50)
    got += await read_words(host, 2)
    await ClockCycles(dut.clk, 20)
    assert got == list(range(9, -1, -1)), f"RX words {got}"
    assert int(dut.uio_out.value) & 1 == 1, "marker: engine finished"
    assert (await status(host)) & 0x60 == 0
    assert await read_words(host, 1) == [0]


@cocotb.test()
async def test_input_latency_loopback(dut):
    """A pin the engine drives, looped back to an input, is seen by IN 3 clocks after the SET that drove it: 1 clock to
    reach the pin, 2 in the synchroniser. Programs reading a reply (I2C ACK, SPI MISO) budget for this."""
    host = await reset(dut)

    async def loopback():
        while True:
            await FallingEdge(dut.clk)
            dut.uio_in.value = (int(dut.uio_out.value) & 1) << 1

    lb = cocotb.start_soon(loopback())
    prog = [
        set_(PINDIRS, 0x01),
        set_(PINS, 0, delay=9),
        set_(PINS, 1),             # 2: clock e
        in_(SRC_PINS, 1),          # e+1: old value
        in_(SRC_PINS, 1),          # e+2: old value
        in_(SRC_PINS, 1),          # e+3: new value
        in_(SRC_PINS, 1),          # e+4: new value
        push(),
        jmp(8),
    ]
    hist = []

    def pins_in(t):
        return ((hist[t - 3] & 1) << 1) if t >= 3 else 0

    await load(host, prog, in_base=1, in_right=False)
    eng = pa.Engine(prog, in_base=1, in_right=False, pins_in=pins_in)
    for _ in range(40):
        eng.step()
        hist.append(eng.pins_out)
    await start(host)
    await ClockCycles(dut.clk, 60)
    got = await read_words(host, 1)
    lb.kill()
    assert eng.rx == [0b0011], f"model {eng.rx}"
    assert got == [0b0011], f"RTL saw the looped-back pin as {got[0]:#06b}, expected 0b0011 (3-clock latency)"


# ---- R011: SPI master from a program ----

def spi_master_program(mode: int, half: int, check: bool = True):
    """SPI master, MSB first, one CS frame per 8-bit word. Pins: 0 SCK (side-set), 1 MOSI (OUT), 2 CS (SET window
    covers pins 0-2 so SET can also set their directions), 3 MISO (IN). `half` clocks per SCK half period (>= 3: MISO
    reaches IN 3 clocks after it changes). The host sends each byte in the low 8 bits of a TX word and reads the
    received byte from the low 8 bits of an RX word. 11 instructions. CS high and SCK idle are set before the pins
    are driven (R059, C22: the other order drove CS low for 1 clock at start); each frame ends by jumping back to the
    CS-high instruction, so the direction is set again, 1 clock, harmless."""
    assert mode in (0, 1, 2, 3) and half >= 2 and (half >= 3 or not check)
    cpol, cpha = mode >> 1, mode & 1
    idle, active = cpol, 1 - cpol
    lead_side, trail_side = (idle, active) if cpha == 0 else (active, idle)
    return [
        set_(PINS, 0b100, side=idle),            # 0: CS high, SCK idle, before the pins are driven (C22)
        set_(PINDIRS, 0b111, side=idle),
        pull(side=idle),
        out(NULL, 24, side=idle),                # keep the low byte at the top of the OSR
        set_(X, 7, side=idle),
        set_(PINS, 0b000, delay=half - 1, side=idle),   # CS low, setup time
        # CPHA 0: MOSI changes while SCK is idle, the leading edge samples. CPHA 1: MOSI changes on the leading edge,
        # the trailing edge samples. Either way IN runs on the sampling edge and reads MISO as it was before it.
        out(PINS, 1, delay=half - 1, side=lead_side),   # 6
        in_(SRC_PINS, 1, delay=half - 2, side=trail_side),
        jmp(6, X_DEC, side=trail_side),
        push(delay=half - 1, side=idle),          # SCK idle, hold before CS rises
        jmp(0, side=idle),
    ]


async def spi_run(dut, mode, half, mosi_bytes, miso_bytes, slave_mode=None, check=True, out_delay=0):
    host = await reset(dut)
    slave = SpiSlave(dut.clk, out_bit(dut, "uio_out", 0), out_bit(dut, "uio_out", 1), out_bit(dut, "uio_out", 2),
                     in_bit(dut, "uio_in", 3), mode=mode if slave_mode is None else slave_mode, out_delay=out_delay)

    async def serve():
        # Undriven pins read 0 (CS low) until the program drives CS high: wait for that, as a board pull-up would.
        while not ((int(dut.uio_oe.value) >> 2) & 1 and (int(dut.uio_out.value) >> 2) & 1):
            await FallingEdge(dut.clk)
        got = []
        try:
            for b in miso_bytes:
                got += await slave.transaction([b], timeout_cycles=20_000)
        except (AssertionError, TimeoutError) as e:  # returned, so a negative test can inspect it
            return e
        return got

    await load(host, spi_master_program(mode, half, check), base=0, count=3, out_base=1, out_count=1, shift_right=False,
               in_base=3, in_right=False, side_base=0, side_count=1)
    srv = cocotb.start_soon(serve())
    # Long enough for the start frame, the host's FIFO write (about 70 clocks per byte) and every SPI frame.
    sck = cocotb.start_soon(capture(dut, 3000 + 30 * half * len(mosi_bytes)))
    await start(host)
    await host.transfer(pa.write_fifo(*mosi_bytes))
    got_mosi = await srv
    if isinstance(got_mosi, Exception):
        raise got_mosi
    tr = await sck
    rx = []
    for _ in range(200):
        if len(rx) >= len(miso_bytes):
            break
        if (await status(host)) & 0x20:
            rx += await read_words(host, 1)
        else:
            await ClockCycles(dut.clk, 50)
    return got_mosi, rx, tr


@cocotb.test()
async def test_spi_master_modes(dut):
    """SPI master in all 4 modes from programs only (same hardware, different side-set values): the benchmark SPI
    slave receives the bytes, the host reads back the slave's bytes, and SCK half periods are exact."""
    mosi = [0xA5, 0x3C, 0xFF, 0x00]
    miso = [0x5A, 0xC3, 0x00, 0xFF]
    for mode in (0, 1, 2, 3):
        got_mosi, rx, tr = await spi_run(dut, mode, 4, mosi, miso)
        assert got_mosi == mosi, f"mode {mode}: slave received {[hex(v) for v in got_mosi]}"
        assert [w & 0xFF for w in rx] == miso and all(w >> 8 == 0 for w in rx), (
            f"mode {mode}: host read {[hex(v) for v in rx]}")
        # Inside each frame (CS low) every SCK level lasts exactly `half` clocks.
        cpol = mode >> 1
        runs, cur = [], None
        first_idle = next(i for i, (o, oe) in enumerate(tr) if (oe >> 2) & 1 and (o >> 2) & 1)
        for o, _ in tr[first_idle:]:  # before the program drives CS high, the undriven pins read 0
            if (o >> 2) & 1:          # CS high: frame boundary
                cur = None
                continue
            s = o & 1
            if cur is not None and cur[0] == s:
                cur[1] += 1
            else:
                cur = [s, 1]
                runs.append(cur)
        active = [n for s, n in runs if s != cpol]
        assert len(active) == 8 * len(mosi) and all(n == 4 for n in active), f"mode {mode}: active SCK runs {active}"


@cocotb.test()
async def test_spi_master_slower_clock(dut):
    """The same program at a different SCK rate is only a different delay field: half period 9 in mode 3, and the
    minimum half period 3 in mode 0."""
    for mode, half in ((3, 9), (0, 3)):
        got_mosi, rx, _ = await spi_run(dut, mode, half, [0x81, 0x7E], [0x42, 0x99])
        assert got_mosi == [0x81, 0x7E], f"mode {mode} half {half}: {got_mosi}"
        assert [w & 0xFF for w in rx] == [0x42, 0x99], f"mode {mode} half {half}: {rx}"


@cocotb.test()
async def test_spi_master_negative(dut):
    """The benchmark rejects wrong programs: a mode 0 program talking to a mode 1 slave fails, and a half period of 2
    (below the 3-clock input latency) reads the slave's bytes wrong."""
    try:
        got_mosi, rx, _ = await spi_run(dut, 0, 4, [0xA5, 0x3C], [0x5A, 0xC3], slave_mode=1)
        ok = got_mosi == [0xA5, 0x3C] and [w & 0xFF for w in rx] == [0x5A, 0xC3]
    except (AssertionError, TimeoutError) as e:
        ok = False
        dut._log.info(f"mode mismatch rejected: {e}")
    assert not ok, "a mode 0 program passed against a mode 1 slave"
    got_mosi, rx, _ = await spi_run(dut, 0, 2, [0xA5, 0x3C], [0x5A, 0xC3], check=False)
    assert got_mosi == [0xA5, 0x3C], "MOSI does not depend on input latency"
    assert [w & 0xFF for w in rx] != [0x5A, 0xC3], f"half period 2 read MISO correctly: {rx}"


# ---- R013: WAIT, I2C master ----

class LoopbackEngine(pa.Engine):
    """Reference model with the testbench's loopback: input pin `dst` follows output pin `src`, seen 3 clocks after
    the instruction that drove it (R010)."""

    def __init__(self, program, src=0, dst=1, **kw):
        self.hist, self.src, self.dst = [], src, dst
        super().__init__(program, pins_in=self._lb, **kw)

    def _lb(self, t):
        return (((self.hist[t - 3] >> self.src) & 1) << self.dst) if t >= 3 else 0

    def step(self):
        super().step()
        self.hist.append(self.pins_out)


def start_loopback(dut, src=0, dst=1):
    async def lb():
        while True:
            await FallingEdge(dut.clk)
            dut.uio_in.value = ((int(dut.uio_out.value) >> src) & 1) << dst
    return cocotb.start_soon(lb())


@cocotb.test()
async def test_wait_pin(dut):
    """WAIT stalls until a pin reaches a level, then runs its delay; side-set applies while it stalls."""
    host = await reset(dut)
    lb = start_loopback(dut)
    prog = [
        set_(PINDIRS, 0x0D, side=0),
        set_(PINS, 0, delay=15, side=0),
        set_(PINS, 1, side=0),          # 2: drive pin 0 high (looped back to pin 1)
        wait(1, 0, delay=4, side=1),    # pin in_base+0 = 1; side pin 3 high while waiting; 3 clocks, then 5 more
        set_(PINS, 0b100, side=0),      # pin 2 marker, pin 0 low
        wait(0, 0, side=1),
        set_(PINS, 0, delay=7, side=0),
        jmp(2, side=0),
    ]
    cfg = dict(side_base=3, side_count=1, in_base=1)  # WAIT indices are relative to the IN base
    eng = LoopbackEngine(prog, **cfg)
    tr = await run_and_compare(dut, host, prog, 300, engine=eng, **cfg)
    lb.kill()
    # From pin 0 rising to the pin 2 marker: the WAIT sees the pin 3 clocks after the SET, then 1 + 4 clocks.
    rise = next(i for i, (o, _) in enumerate(tr) if o & 1)
    mark = next(i for i, (o, _) in enumerate(tr) if o & 4)
    assert mark - rise == 3 + 1 + 4, f"pin 0 high at {rise}, marker at {mark}"
    # In clock `rise` the SET (side 0) is still current; the WAIT is current from the next clock on.
    assert (tr[rise][0] >> 3) & 1 == 0
    assert all((o >> 3) & 1 for o, _ in tr[rise + 1:mark]), "side pin 3 must be high while WAIT stalls"


def i2c_master_program(half: int):
    """I2C master. Pins: 0 SDA, 1 SCL, both open drain (values stay 0; a pin direction of 1 pulls the line low).
    SCL is side-set on directions (side 1 = pull low); SDA is OUT/SET on directions; IN reads SDA; WAIT reads SCL, so
    a slave can stretch the clock. One TX word per byte, MSB first:
      [31] START (or repeated START) before the byte, [30:22] 9 bits to put on SDA as pull-low bits (8 data bits
      inverted, then the ACK bit: 0 = release so the slave can ACK, 1 = master ACK), [21] STOP after the byte.
    One RX word per byte: the 9 SDA bits as read, (byte << 1) | ack, ack 0 = acknowledged. 23 instructions."""
    h = half - 1
    return [
        set_(PINDIRS, 0, side=0),            # 0: idle, both lines released
        pull(side=0),                        # 1
        out(X, 1, side=0),                   # START flag
        jmp(6, X_ZERO, side=0),
        wait(1, 1, delay=h, side=0),         # 4: SCL really high
        set_(PINDIRS, 1, delay=h, side=0),   # START: SDA low while SCL high
        set_(Y, 8, side=1),                  # 6: SCL low; 9 bits
        out(PINDIRS, 1, delay=h, side=1),    # 7: SDA changes while SCL is low
        wait(1, 1, delay=h, side=0),         # release SCL, wait for it (stretching), hold
        in_(SRC_PINS, 1, side=0),            # sample SDA while SCL is high
        jmp(7, Y_DEC, side=1),               # 10: SCL low
        push(delay=h, side=1),
        out(X, 1, side=1),                   # STOP flag
        jmp(18, X_ZERO, side=1),
        set_(PINDIRS, 1, delay=h, side=1),   # 14: SDA low while SCL low
        wait(1, 1, delay=h, side=0),
        set_(PINDIRS, 0, delay=h, side=0),   # STOP: SDA released while SCL high
        jmp(1, side=0),
        pull(side=1),                        # 18: next byte, SCL held low meanwhile
        out(X, 1, side=1),
        jmp(6, X_ZERO, side=1),
        set_(PINDIRS, 0, delay=h, side=1),   # repeated START: release SDA while SCL low,
        jmp(4, side=0),                      # then release SCL and go to START
    ]


def i2c_word(byte=None, start=False, stop=False, read=False, master_ack=False):
    """TX word for i2c_master_program: write `byte`, or read a byte (release SDA) and ACK it if master_ack."""
    if read:
        bits = (0x00 << 1) | int(master_ack)
    else:
        bits = ((~byte & 0xFF) << 1) | 0
    return (int(start) << 31) | (bits << 22) | (int(stop) << 21)


async def i2c_run(dut, half, stretch, words, stops):
    host = await reset(dut)
    sda = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 0), out_bit(dut, "uio_oe", 0))],
                        observers=[in_bit(dut, "uio_in", 0)])
    scl = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 1), out_bit(dut, "uio_oe", 1))],
                        observers=[in_bit(dut, "uio_in", 1)])
    lines = [cocotb.start_soon(sda.run()), cocotb.start_soon(scl.run())]
    slave = I2cSlave(dut.clk, sda, scl, address=0x50, stretch=stretch)
    await load(host, i2c_master_program(half), base=0, count=1, out_base=0, out_count=1, shift_right=False,
               in_base=0, in_right=False, side_base=1, side_count=1, side_dirs=True)

    async def serve():
        try:
            return await slave.serve(stops=stops, timeout_cycles=60_000)
        except (AssertionError, TimeoutError) as e:
            return e

    srv = cocotb.start_soon(serve())
    await start(host)
    pending, rx = list(words), []
    for _ in range(4000):
        if not pending and len(rx) >= len(words):
            break
        st = await status(host)
        if st & 0x20:
            rx += await read_words(host, 1)
        elif pending and not st & 0x01:
            await host.transfer(pa.write_fifo(pending.pop(0)))
        else:
            await ClockCycles(dut.clk, 100)
    log = await srv
    sda.stop()
    scl.stop()
    if isinstance(log, Exception):
        raise log
    return log, rx


def acks(rx):
    return [(w & 1) == 0 for w in rx]


def bytes_of(rx):
    return [(w >> 1) & 0xFF for w in rx]


@cocotb.test()
async def test_i2c_master_write_and_read(dut):
    """I2C master from a program against the benchmark slave: a write with pointer, then pointer write + repeated
    START + read of 3 bytes (master ACK, ACK, NACK), with and without clock stretching."""
    for half, stretch in ((5, 0), (5, 9), (3, 0)):
        words = [i2c_word(0xA0, start=True), i2c_word(0x10), i2c_word(0xDE), i2c_word(0xAD), i2c_word(0xBE, stop=True),
                 i2c_word(0xA0, start=True), i2c_word(0x10), i2c_word(0xA1, start=True),
                 i2c_word(read=True, master_ack=True), i2c_word(read=True, master_ack=True),
                 i2c_word(read=True, master_ack=False, stop=True)]
        log, rx = await i2c_run(dut, half, stretch, words, stops=2)
        tag = f"half {half} stretch {stretch}"
        assert log == [
            ("start",), ("addr", 0x50, "W", True), ("write", 0x10), ("write", 0xDE), ("write", 0xAD),
            ("write", 0xBE), ("stop",),
            ("start",), ("addr", 0x50, "W", True), ("write", 0x10), ("restart",), ("addr", 0x50, "R", True),
            ("read", 0xDE, 1), ("read", 0xAD, 1), ("read", 0xBE, 0), ("stop",),
        ], (tag, log)
        assert acks(rx[:8]) == [True] * 8, (tag, [hex(w) for w in rx])
        assert bytes_of(rx[8:]) == [0xDE, 0xAD, 0xBE], (tag, [hex(w) for w in rx])


@cocotb.test()
async def test_i2c_master_nack(dut):
    """A wrong address is NACKed: the host sees ack = 0 in the RX word and the slave logs it."""
    words = [i2c_word(0xA2, start=True, stop=True)]
    log, rx = await i2c_run(dut, 4, 0, words, stops=1)
    assert log == [("start",), ("addr", 0x51, "W", False), ("stop",)], log
    assert acks(rx) == [False] and bytes_of(rx) == [0xA2], [hex(w) for w in rx]


# ---- R014: clock divider, JMP on a pin ----

@cocotb.test()
async def test_clock_divider_exact(dut):
    """With CLKDIV = N every instruction takes (1 + delay) * N clocks; 0 and 1 both mean full speed."""
    prog = [set_(PINDIRS, 0x01), set_(PINS, 1, delay=2), set_(PINS, 0, delay=1), jmp(1)]
    for div, high, low in ((0, 3, 3), (1, 3, 3), (7, 21, 21), (300, 900, 900)):
        host = await reset(dut)
        tr = await run_and_compare(dut, host, prog, 8 * (high + low) + 10, clkdiv=div)
        w = widths(tr)[1:-1]
        assert w and all(n == (high if lvl else low) for lvl, n in w), f"div {div}: runs {w}"


def uart_tx_program_div():
    """8N1 UART TX for CLKDIV = 130: 4 ticks per bit (520 clocks, 0.16 % from 115200 baud). 9 instructions. Value
    before direction (R059, C22)."""
    return [
        set_(PINS, 1),
        set_(PINDIRS, 1),
        pull(),                       # 2
        set_(X, 7),
        set_(PINS, 0, delay=3),       # start bit: 4 ticks
        out(PINS, 1, delay=2),        # 5: 3 ticks
        jmp(5, X_DEC),                # + 1 tick
        set_(PINS, 1),                # stop bit: this + JMP + PULL + SET X = 4 ticks
        jmp(2),
    ]


@cocotb.test()
async def test_uart_tx_with_divider(dut):
    """UART TX in 9 instructions instead of 13 when the divider sets the tick: every bit is 520 clocks."""
    host = await reset(dut)
    data = [0x55, 0x00, 0xFF, 0xA3]
    sink = UartSink(dut.clk, out_bit(dut, "uio_out", 0), 520)

    async def rx():
        while not out_bit(dut, "uio_out", 0)():
            await FallingEdge(dut.clk)
        return [await sink.receive(timeout_cycles=30_000) for _ in data]

    rxt = cocotb.start_soon(rx())
    tr = await run_and_compare(dut, host, uart_tx_program_div(), 4 * 10 * 520 + 200, out_count=1, fifo=data,
                               clkdiv=130)
    assert await rxt == data
    w = widths(tr)[1:-1]   # skip the idle before the first start bit (high from the first clock since R059) and the tail
    assert all(n % 520 == 0 for _, n in w), f"bit runs {w}"


@cocotb.test()
async def test_jmp_pin_and_timeout(dut):
    """JMP cond 5 branches on a pin (IN base + JMPCFG); with a counter it gives a wait with a timeout."""
    host = await reset(dut)
    lb = start_loopback(dut, src=0, dst=2)
    prog = [
        set_(PINDIRS, 0x0B),            # pins 0, 1, 3 driven
        set_(PINS, 0b0001, delay=5),    # drive pin 0 (looped back to pin 2), let it arrive
        jmp(4, PIN),                    # 2: taken: pin 2 is 1
        set_(PINS, 0b1000),             # (skipped)
        set_(PINS, 0b0010, delay=5),    # 4: marker pin 1; pin 0 low now
        jmp(7, PIN),                    # 5: not taken: pin 2 is 0
        set_(PINS, 0b1010),             # 6: marker pin 3
        set_(X, 20),                    # 7: poll pin 2 for 21 rounds: it never rises, so the timeout path runs
        jmp(11, PIN, delay=1),          # 8
        jmp(8, X_DEC),
        set_(PINS, 0b1011),             # 10: timeout marker (pin 0 high again)
        jmp(11),                        # 11: park
    ]
    cfg = dict(in_base=1, jmp_pin=1)    # JMP pin = pin 2
    eng = LoopbackEngine(prog, src=0, dst=2, **cfg)
    tr = await run_and_compare(dut, host, prog, 200, engine=eng, **cfg)
    lb.kill()
    seq = []
    for o, _ in tr:
        if not seq or seq[-1] != o:
            seq.append(o)
    assert seq == [0b0000, 0b0001, 0b0010, 0b1010, 0b1011], f"pin values {[bin(v) for v in seq]}"
    t_marker3 = next(i for i, (o, _) in enumerate(tr) if o == 0b1010)
    t_timeout = next(i for i, (o, _) in enumerate(tr) if o == 0b1011)
    # SET X (1 clock) + 21 rounds of JMP PIN [1] + JMP X-- (3 clocks each) + 1 clock until the marker shows
    assert t_timeout - t_marker3 == 1 + 21 * 3 + 1, f"timeout after {t_timeout - t_marker3} clocks"


# ---- R015: held-out WS2812 (ISA frozen at e1c89ef; no RTL change) ----

def ws2812_program(t_first=24, t_second=24, t_low=26):
    """WS2812 driver on pin 0 at 60 MHz, full speed. One TX word per LED, 0x00GGRRBB; bits go out MSB first.
    Every bit: high for t_first clocks, then the bit value for t_second, then low for t_low + 1 (the loop JMP):
    0 = 24 high / 51 low, 1 = 48 high / 27 low, 75 clocks per bit. 9 instructions."""
    return [
        set_(PINDIRS, 1),
        pull(),                              # 1: next LED; the line stays low while the host is late
        out(NULL, 8),
        set_(X, 23),
        set_(PINS, 1, delay=t_first - 1),    # 4
        out(PINS, 1, delay=t_second - 1),
        set_(PINS, 0, delay=t_low - 1),
        jmp(4, X_DEC),
        jmp(1),
    ]


async def ws2812_run(dut, frames, n, program, mhz=60):
    """Feed `frames` (lists of (r, g, b)) through the FIFO with flow control, waiting past the reset time between
    frames; return what the bench chain latched."""
    host = await reset(dut)
    chain = Ws2812Chain(dut.clk, out_bit(dut, "uio_out", 0), mhz=mhz, n=n)
    await load(host, program, out_count=1, shift_right=False)
    async def serve():
        try:
            return await chain.serve(timeout_cycles=300_000, frames=len(frames))
        except (AssertionError, TimeoutError) as e:  # returned, so a negative test can inspect it
            return e

    srv = cocotb.start_soon(serve())
    await start(host)
    for frame in frames:
        pending = [(g << 16) | (r << 8) | b for r, g, b in frame]
        while pending:
            if not (await status(host)) & 0x01:
                await host.transfer(pa.write_fifo(pending.pop(0)))
            else:
                await ClockCycles(dut.clk, 200)
        while not (await status(host)) & 0x02:   # wait until the engine has taken the last word
            await ClockCycles(dut.clk, 200)
        await ClockCycles(dut.clk, 24 * 80 + 60 * 60)  # the last LED's bits, then 60 us of low line (reset >= 50 us)
    got = await srv
    if isinstance(got, Exception):
        raise got
    return got


@cocotb.test()
async def test_ws2812_heldout(dut):
    """Held-out protocol WS2812 from a program alone: two frames to an 8-LED chain, checked by the bench model's
    datasheet bands (0/1 high times, bit period, low time, reset latch, pixel boundary)."""
    f1 = [(i * 30, 255 - i * 30, (i * 77) & 0xFF) for i in range(8)]
    f2 = [(0, 0, 0), (255, 255, 255), (0x80, 0x01, 0xFE), (1, 2, 3), (0, 0, 0), (0xAA, 0x55, 0xAA), (7, 7, 7),
          (0xFF, 0, 0)]
    got = await ws2812_run(dut, [f1, f2], 8, ws2812_program())
    assert got == [f1, f2], f"latched {got}"


@cocotb.test()
async def test_ws2812_heldout_negative(dut):
    """The bench rejects a bad WS2812 program: a 0 bit held high for 36 clocks (600 ns) is in the forbidden band."""
    try:
        await ws2812_run(dut, [[(1, 2, 3)]], 1, ws2812_program(t_first=36, t_second=12))
        rejected = None
    except AssertionError as e:
        rejected = str(e)
    assert rejected and "ambiguous" in rejected, f"600 ns high time not rejected: {rejected}"


# ---- R016: held-out 1-Wire master (ISA frozen at e1c89ef; no RTL change) ----

def onewire_program(write0_release=65):
    """1-Wire master on pin 0 (open drain: value 0, direction 1 pulls the line low), CLKDIV = 60 so 1 tick = 1 us.
    TX words (LSB first): 1 = reset; (~byte & 0xFF) << 1 = one byte of 8 slots. A read is a write of 0xFF: every slot
    pulls low for 3 us, then releases (bit 1) or keeps pulling (bit 0) until 65 us, sampling the line at 10 us.
    RX words: after a reset, bit 31 = line at 70 us after release (0 = a device answered); after a byte, bits
    [31:24] = the 8 sampled bits. 21 instructions."""
    rel = write0_release
    return [
        set_(PINDIRS, 0),                    # 0: idle, line released
        pull(),                              # 1
        out(X, 1),                           # reset flag
        jmp(12, X_ZERO),
        set_(PINDIRS, 1, delay=255),         # 4: reset: low 256 + 256 = 512 us (R173; 486 before)
        jmp(6, delay=255),
        set_(PINDIRS, 0, delay=69),          # 6: release, sample presence 70 us later
        in_(SRC_PINS, 1),
        jmp(9, delay=255),                   # leave the line alone: 70 + 1 + 256 + 185 = 512 us (R173; 487 before)
        jmp(10, delay=184),
        push(),                              # 10
        jmp(1),
        set_(X, 7),                          # 12: byte
        set_(PINDIRS, 1, delay=2),           # 13: slot: low 3 us
        out(PINDIRS, 1, delay=6),            # bit 1: release; bit 0: keep pulling; until 10 us
        in_(SRC_PINS, 1),                    # sample at 10 us
        jmp(17, delay=rel - 12),             # until the release time (65 us)
        set_(PINDIRS, 0, delay=4),           # 17: release, recovery: slot = 71 us
        jmp(13, X_DEC),
        push(),
        jmp(1),
    ]


OW_RESET = 1


def ow_byte(b):
    return (~b & 0xFF) << 1


async def onewire_run(dut, words, rom=None, program=None, device=True, slave_kw=None, us=60, clkdiv=60):
    host = await reset(dut)
    line = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 0), out_bit(dut, "uio_oe", 0))],
                         observers=[in_bit(dut, "uio_in", 0)])
    lt = cocotb.start_soon(line.run())
    slave = OneWireSlave(dut.clk, line, us=us, rom=rom, **(slave_kw or {})) if device else None
    await load(host, program or onewire_program(), base=0, count=1, out_base=0, out_count=1, shift_right=True,
               in_base=0, in_right=True, clkdiv=clkdiv)

    async def serve():
        try:
            return await slave.serve(timeout_cycles=3_000_000)
        except (AssertionError, TimeoutError) as e:
            return e

    srv = cocotb.start_soon(serve()) if device else None
    await start(host)
    pending, rx = list(words), []
    for _ in range(20_000):
        if not pending and len(rx) >= len(words):
            break
        st = await status(host)
        if st & 0x20:
            rx += await read_words(host, 1)
        elif pending and not st & 0x01:
            await host.transfer(pa.write_fifo(pending.pop(0)))
        else:
            await ClockCycles(dut.clk, 500)
    log = None
    if device:
        log = await srv
        if isinstance(log, Exception):
            line.stop()
            raise log
    line.stop()
    return log, rx


def ow_presence(w):
    return (w >> 31) & 1 == 0


def ow_rx_byte(w):
    return (w >> 24) & 0xFF


@cocotb.test()
async def test_onewire_heldout(dut):
    """Held-out protocol 1-Wire from a program alone: Read ROM (8 bytes, CRC checked), then Skip ROM + Write
    Scratchpad, then Skip ROM + Read Scratchpad (8 bytes + CRC), judged by the bench device's slot timing."""
    rom = make_rom(0x28, 0x0000_00AB_CDEF)
    data = [0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x80, 0x55, 0xAA]
    words = ([OW_RESET, ow_byte(0x33)] + [ow_byte(0xFF)] * 8 +
             [OW_RESET, ow_byte(0xCC), ow_byte(0x4E)] + [ow_byte(b) for b in data] +
             [OW_RESET, ow_byte(0xCC), ow_byte(0xBE)] + [ow_byte(0xFF)] * 9)
    log, rx = await onewire_run(dut, words, rom=rom)
    assert ow_presence(rx[0]), "no presence pulse seen"
    got_rom = [ow_rx_byte(w) for w in rx[2:10]]
    assert got_rom == rom and crc8(got_rom) == 0, f"ROM {[hex(b) for b in got_rom]}"
    assert ow_presence(rx[10])
    i = 10 + 3 + len(data)
    assert ow_presence(rx[i])
    got = [ow_rx_byte(w) for w in rx[i + 3:i + 12]]
    assert got == data + [crc8(data)], f"scratchpad {[hex(b) for b in got]}"
    assert ("rom", 0x33) in log and ("func", 0x4E) in log and ("func", 0xBE) in log, log


@cocotb.test()
async def test_onewire_heldout_negative(dut):
    """No device: the presence bit reads 1. A program that ends write-0 slots at 50 us (inside the forbidden band
    between write 1 and write 0) is rejected by the bench device."""
    _, rx = await onewire_run(dut, [OW_RESET], device=False)
    assert not ow_presence(rx[0]), "presence seen on an empty line"
    try:
        await onewire_run(dut, [OW_RESET, ow_byte(0xCC)], program=onewire_program(write0_release=50))
        rejected = None
    except AssertionError as e:
        rejected = str(e)
    assert rejected and "ambiguous" in rejected, f"50 us write-0 not rejected: {rejected}"


# ---- R027 (B1): UART RX from a program on the frozen ISA (e1c89ef; no RTL change) ----

UART_CPB = 521  # 115200 baud at 60 MHz


def uart_rx_program():
    """8N1 UART receiver on input pin 0 (in_base 0, JMP pin 0, IN shifting right), full clock rate, 521 clocks per bit.
    One RX word per byte: bits [7:0] the data, bit 8 the stop bit as sampled (0 = framing error). 10 instructions.

    WAIT sees the line 2 clocks after it falls (synchroniser); the glitch check samples it 257 clocks after the
    edge (the start bit's middle: back to WAIT if the line is high again); then every data bit and the stop bit are
    sampled 521 clocks apart, the first at 781 (bit 0's middle). After the stop bit's sample the program is back at
    WAIT within 12 clocks, so back-to-back bytes are fine."""
    return [
        wait(0, 0),                   # 0: start edge
        set_(X, 8, delay=255),        # 9 samples: 8 data bits and the stop bit
        jmp(0, PIN, delay=11),        # 2: glitch: line high again in the start bit's middle
        nop(delay=255),               # 3: per bit 256 + 256 + 1 + 8 = 521 clocks
        nop(delay=255),
        in_(SRC_PINS, 1),             # 5: sample (bits enter at the MSB end)
        jmp(3, X_DEC, delay=7),
        in_(SRC_ZEROS, 23),           # right-justify: data in [7:0], stop bit in [8]
        push(),
        jmp(0),
    ]


def uart_line(frames, cpb, gap=0, lead=600):
    """The RX line clock by clock: `frames` are (byte, stop_bit) pairs, 8N1 LSB first, each bit `cpb` clocks,
    `gap` idle clocks between frames. Returns the levels and each frame's start clock."""
    line, starts = [1] * lead, []
    for byte, stop in frames:
        starts.append(len(line))
        for b in [0] + [(byte >> i) & 1 for i in range(8)] + [stop]:
            line += [b] * cpb
        line += [1] * gap
    return line + [1] * (2 * cpb), starts


class SampleEngine(pa.Engine):
    """Reference model that records the clock of every IN from the pins (what the line was at, 2 clocks earlier)."""

    def __init__(self, program, line, **kw):
        self.line, self.samples = line, []
        super().__init__(program, pins_in=lambda t: self.line[t - 2] if 2 <= t < len(self.line) + 2 else 1, **kw)

    def step(self):
        t = self.t
        w = self.imem[self.pc]
        if not self.delay and t % self.div == 0 and w >> 20 == pa.OP_IN and (w >> 5) & 7 == SRC_PINS:
            self.samples.append(t - 2)
        super().step()


def uart_rx_model(frames, cpb, gap=0):
    line, starts = uart_line(frames, cpb, gap)
    eng = SampleEngine(uart_rx_program(), line, in_base=0, jmp_pin=0, in_right=True)
    for _ in range(len(line)):
        eng.step()
        if len(eng.rx) == FIFO_DRAIN:
            eng.rx_all = getattr(eng, "rx_all", []) + eng.rx
            eng.rx = []
    eng.rx_all = getattr(eng, "rx_all", []) + eng.rx
    return eng, starts


FIFO_DRAIN = 4  # the model's host reads the RX FIFO as soon as it is full


def uart_word(byte, stop=1):
    return byte | (stop << 8)


async def uart_rx_run(dut, frames, cpb, gap=0, pause=None):
    """Load the RX program, send `frames` with the bench UartSource (stop bit 1) or by hand (stop bit 0), reading
    the RX FIFO after every 4 frames. Returns the RX words."""
    host = await reset(dut)
    src = UartSource(dut.clk, in_bit(dut, "uio_in", 0), cpb)  # idle high before the program runs (L13)
    await load(host, uart_rx_program(), in_base=0, jmp_pin=0, in_right=True)
    await start(host)
    await ClockCycles(dut.clk, 50)
    got = []
    for i, (byte, stop) in enumerate(frames):
        if stop:
            await src.send(byte)
        else:  # framing error: the stop bit is 0, then the line returns to idle
            for b in [0] + [(byte >> k) & 1 for k in range(8)] + [0]:
                src.set(b)
                await ClockCycles(dut.clk, cpb)
            src.set(1)
            await ClockCycles(dut.clk, cpb)
        if gap:
            await ClockCycles(dut.clk, gap)
        if i % 4 == 3:
            got += await read_words(host, 4)
    await ClockCycles(dut.clk, 2 * cpb)
    st = await status(host)
    while st & 0x20:
        got += await read_words(host, 1)
        st = await status(host)
    return got


@cocotb.test()
async def test_uart_rx_exact(dut):
    """UART RX at 115200 from a program: 8 bytes, back to back (the bench source sends 1 stop bit, no idle), are
    received with the stop bit; the model samples every bit within 1 clock of its middle."""
    data = [0x55, 0x00, 0xFF, 0xA3, 0x01, 0x80, 0x3C, 0xC3]
    frames = [(b, 1) for b in data]
    eng, starts = uart_rx_model(frames, UART_CPB)
    assert eng.rx_all == [uart_word(b) for b in data], f"model {[hex(w) for w in eng.rx_all]}"
    assert len(eng.samples) == 9 * len(data)
    for f, s0 in enumerate(starts):
        for k in range(9):
            mid = s0 + (k + 1) * UART_CPB + UART_CPB // 2
            off = eng.samples[9 * f + k] - mid
            assert abs(off) <= 1, f"frame {f} bit {k} sampled {off} clocks from its middle"
    got = await uart_rx_run(dut, frames, UART_CPB)
    assert got == eng.rx_all, f"RTL {[hex(w) for w in got]} model {[hex(w) for w in eng.rx_all]}"


@cocotb.test()
async def test_uart_rx_baud_tolerance(dut):
    """A sender 3 % slow (537 clocks per bit) or 3 % fast (505), back to back, is still received exactly."""
    data = [0x5A, 0xF0, 0x0F, 0x99]
    for cpb in (537, 505):
        got = await uart_rx_run(dut, [(b, 1) for b in data], cpb)
        assert got == [uart_word(b) for b in data], f"cpb {cpb}: {[hex(w) for w in got]}"


@cocotb.test()
async def test_uart_rx_negative(dut):
    """Checks seen to fail (L7): a 100-clock low glitch gives no word; a frame whose stop bit is 0 is reported with
    bit 8 clear; a sender 8 % slow (563 clocks per bit) is received wrongly."""
    host = await reset(dut)
    line = in_bit(dut, "uio_in", 0)
    line(1)
    await load(host, uart_rx_program(), in_base=0, jmp_pin=0, in_right=True)
    await start(host)
    await ClockCycles(dut.clk, 50)
    line(0)
    await ClockCycles(dut.clk, 100)
    line(1)
    await ClockCycles(dut.clk, 12 * UART_CPB)
    assert (await status(host)) & 0x20 == 0, "a 100-clock glitch was taken for a byte"
    got = await uart_rx_run(dut, [(0xA5, 0), (0x3C, 1)], UART_CPB, gap=UART_CPB)
    assert got == [uart_word(0xA5, 0), uart_word(0x3C)], f"framing: {[hex(w) for w in got]}"
    data = [0x5A, 0xF0, 0x0F, 0x99]
    got = await uart_rx_run(dut, [(b, 1) for b in data], 563)
    assert got != [uart_word(b) for b in data], "8 % slow sender still received exactly: the check is too loose"


# ---- R029 (B1): SPI slave from a program on the frozen ISA (e1c89ef; no RTL change) ----

def spi_slave_program(mode: int):
    """SPI slave, MSB first, 8-bit words. Pins: 0 MOSI (IN base), 1 SCK, 2 CS_N (inputs), 3 MISO (SET and OUT window,
    1 pin). OUT and IN shift left: the host queues each reply byte as byte << 24 in the TX FIFO, one per byte it
    expects to receive; each received byte is one RX word, in [7:0]. The mode is only the WAIT levels and whether
    MISO moves before the leading edge (CPHA 0) or on it (CPHA 1). CS_N is waited for once; after that the program
    follows SCK, so every frame must be a whole number of bytes (as with most SPI peripherals). MISO stays undriven
    from reset until CS_N first falls (R062: before, it was driven from the first clock, which a second slave on the
    bus would fight); it is not released between frames (that needs the host to mark each frame's last byte)."""
    cpol, cpha = mode >> 1, mode & 1
    lead, trail = 1 - cpol, cpol
    if cpha == 0:
        return [
            pull(),                    # 0: first reply byte (queued before the frame, as CPHA 0 needs it anyway)
            wait(0, 2),                # CS_N low
            set_(PINDIRS, 1),          # 2: MISO driven only once selected (R062)
            set_(X, 7),
            out(PINS, 1),              # 4: MISO = next bit, before the leading edge
            wait(lead, 1),
            in_(SRC_PINS, 1),          # 6: sample MOSI just after the leading edge
            wait(trail, 1),
            jmp(4, X_DEC),             # 8
            push(),                    # before the PULL: an empty TX FIFO must not hold back the last byte
            pull(),                    # 10: next byte
            out(PINS, 1),              # its first bit, then 7 more through the loop
            set_(X, 7),                # 12: 1 + 7 more samples
            jmp(5),
        ]
    return [
        wait(0, 2),                    # 0: CS_N low
        set_(PINDIRS, 1),              # MISO driven only once selected (R062)
        pull(),                        # 2
        set_(X, 7),
        wait(lead, 1),                 # 4
        out(PINS, 1),                  # MISO = next bit, just after the leading edge
        wait(trail, 1),                # 6
        in_(SRC_PINS, 1),              # sample MOSI just after the trailing edge
        jmp(4, X_DEC),                 # 8
        push(),
        jmp(2),                        # 10
    ]


async def spi_slave_run(dut, mode, half, frames, replies, master_mode=None):
    """Run the slave program for `mode` against the bench SpiMaster (`master_mode`, default the same) at `half`
    clocks per SCK half period. `frames` are lists of MOSI bytes; `replies` the MISO bytes, one per MOSI byte.
    Returns (MISO bytes the master read, MOSI bytes the program pushed)."""
    host = await reset(dut)
    m = SpiMaster(dut.clk, in_bit(dut, "uio_in", 1), in_bit(dut, "uio_in", 0), in_bit(dut, "uio_in", 2),
                  out_bit(dut, "uio_out", 3), mode=mode if master_mode is None else master_mode, half_period=half)
    await load(host, spi_slave_program(mode), base=3, count=1, out_base=3, out_count=1, shift_right=False,
               in_base=0, in_right=False)
    await start(host)
    await ClockCycles(dut.clk, 20)
    miso, mosi, queued = [], [], 0
    for frame in frames:
        n = len(frame)
        await host.transfer(pa.write_fifo(*[b << 24 for b in replies[queued:queued + n]]))
        queued += n
        await ClockCycles(dut.clk, 10)
        miso += await m.transfer(frame)
        await ClockCycles(dut.clk, 20)
        mosi += [w & 0xFF for w in await read_words(host, n)]
    return miso, mosi


SPI_FRAMES = [[0xA5, 0x3C], [0xFF, 0x00, 0x81], [0x5A]]
SPI_REPLIES = [0xC3, 0x0F, 0x96, 0x01, 0x80, 0x7E]


@cocotb.test()
async def test_spi_slave_modes(dut):
    """SPI slave in all four modes at 8 clocks per SCK half period (3.75 MHz): three frames of 2, 3 and 1 bytes; every
    MOSI byte reaches the RX FIFO and the master reads every queued reply byte."""
    mosi_all = [b for f in SPI_FRAMES for b in f]
    for mode in range(4):
        miso, mosi = await spi_slave_run(dut, mode, 8, SPI_FRAMES, SPI_REPLIES)
        assert mosi == mosi_all, f"mode {mode}: slave received {[hex(b) for b in mosi]}"
        assert miso == SPI_REPLIES, f"mode {mode}: master read {[hex(b) for b in miso]}"


SPI_SLAVE_MIN_HALF = {0: 7, 1: 6, 2: 7, 3: 6}  # measured in R029; CPHA 0 pays for PUSH + PULL + OUT between bytes


@cocotb.test()
async def test_spi_slave_min_half_and_negative(dut):
    """Each mode works at its minimum half period (7 clocks for CPHA 0, 6 for CPHA 1: SCK up to 4.3 / 5 MHz), and
    fails one clock below it (MISO late: L7). A mode 1 program against a mode 0 master, and a mode 0 program against
    a mode 2 master, receive wrong data. (A mode 0 program against a mode 1 master works: it samples MOSI a few clocks
    after the leading edge, which is when a mode 1 master has just changed it, and its MISO holds until the trailing
    edge. That is tolerance, not a check, so it is not used as a negative.)"""
    mosi_all = [b for f in SPI_FRAMES for b in f]
    for mode, half in SPI_SLAVE_MIN_HALF.items():
        miso, mosi = await spi_slave_run(dut, mode, half, SPI_FRAMES, SPI_REPLIES)
        assert (mosi, miso) == (mosi_all, SPI_REPLIES), f"mode {mode} half {half}: {mosi} / {miso}"
        miso, mosi = await spi_slave_run(dut, mode, half - 1, SPI_FRAMES, SPI_REPLIES)
        assert miso != SPI_REPLIES, f"mode {mode}: half {half - 1} still works, so the minimum is wrong"
    for prog_mode, master_mode in ((1, 0), (0, 2)):
        miso, mosi = await spi_slave_run(dut, prog_mode, 8, SPI_FRAMES, SPI_REPLIES, master_mode=master_mode)
        assert mosi != mosi_all or miso != SPI_REPLIES, (
            f"mode {prog_mode} program against a mode {master_mode} master: {mosi} / {miso}")


# ---- R032 (B1): held-out NEC infrared transmitter (ISA frozen at e1c89ef; no RTL change) ----

NEC_DIV = 527  # 1 tick = 527 clocks = 8.783 us at 60 MHz, so the NEC unit (562.5 us) is 64 ticks (562.1 us)
NEC_REPEAT = 1


def nec_program():
    """NEC IR transmitter on pin 0, active high (mark = 1), with CLKDIV = 527. The host sends a control word (bit 0:
    1 = repeat code), then for a frame the 32 bits (address, ~address, command, ~command, LSB first). Durations in
    ticks: leader mark 1024 (8994 us), frame space 512 (4497 us), repeat space 258 (2266 us), bit mark 64, 0 space 64,
    1 space 192, stop mark 64. Y counts the 32 bits; no loop is needed for any wait. 22 instructions."""
    return [
        set_(PINDIRS, 1),
        set_(PINS, 0),               # idle: space
        pull(),                      # 2: control word
        out(X, 1),                   # X = repeat flag
        set_(PINS, 1, delay=255),    # 4: leader mark, 4 x 256 ticks
        nop(delay=255),
        nop(delay=255),
        nop(delay=255),
        set_(PINS, 0, delay=255),    # 8: leader space
        jmp(11, X_ZERO),             # frame
        jmp(19),                     # 10: repeat: space 256 + 1 + 1 = 258 ticks, then the stop mark
        pull(delay=253),             # 11: the frame's 32 bits; space 256 + 1 + 254 + 1 = 512
        set_(Y, 31),
        set_(PINS, 1, delay=62),     # 13: bit mark 63 + 1 (the OUT)
        out(X, 1),
        set_(PINS, 0, delay=61),     # 15: space 62, + 1 (JMP) + 1 (JMP Y--) = 64 for a 0
        jmp(18, X_ZERO),
        nop(delay=127),              # 17: + 128 = 192 for a 1
        jmp(13, Y_DEC),
        set_(PINS, 1, delay=63),     # 19: stop mark
        set_(PINS, 0),
        jmp(2),
    ]


def nec_word(address, command):
    return address | ((~address & 0xFF) << 8) | (command << 16) | ((~command & 0xFF) << 24)


def nec_expected_runs(words):
    """Pin 0 run lengths in ticks, from the first leader mark, hand-computed from the NEC spec (64-tick unit)."""
    runs = []
    for ctrl, data in words:
        if ctrl & NEC_REPEAT:
            runs += [(1, 1024), (0, 258), (1, 64)]
        else:
            runs += [(1, 1024), (0, 512)]
            for i in range(32):
                runs += [(1, 64), (0, 192 if (data >> i) & 1 else 64)]
            runs += [(1, 64)]
        runs.append((0, None))  # idle, any length
    return runs


def run_lengths(levels):
    out_ = []
    for v in levels:
        if out_ and out_[-1][0] == v:
            out_[-1][1] += 1
        else:
            out_.append([v, 1])
    return [tuple(r) for r in out_]


def nec_model_runs(program, fifo, clocks):
    """Run the reference model and return pin 0's run lengths in clocks (streamed, no full trace)."""
    eng = pa.Engine(program, clkdiv=NEC_DIV, fifo=fifo)
    runs, cur, n = [], 0, 0
    for _ in range(clocks):
        eng.step()
        v = eng.pins_out & 1
        if v == cur:
            n += 1
        else:
            runs.append((cur, n))
            cur, n = v, 1
    runs.append((cur, n))
    return runs


async def nec_run(dut, words, program=None, events=None, us=60):
    """Load the NEC program with `words` ((control, data) pairs), decode with the bench NecReceiver at 60 clocks/us.
    Returns (receiver log, RTL pin 0 run lengths in clocks from the start)."""
    program = program or nec_program()
    host = await reset(dut)
    fifo = []
    for ctrl, data in words:
        fifo += [ctrl] if ctrl & NEC_REPEAT else [ctrl, data]
    rcv = NecReceiver(dut.clk, out_bit(dut, "uio_out", 0), us=us, active=1)
    levels = []

    async def record():
        while True:
            await FallingEdge(dut.clk)
            levels.append(int(dut.uio_out.value) & 1)

    rec = cocotb.start_soon(record())
    await load(host, program, clkdiv=NEC_DIV, fifo=fifo)
    serve = cocotb.start_soon(rcv.serve(timeout_cycles=6_000_000, events=events or len(words)))
    await start(host)
    log = await serve
    await ClockCycles(dut.clk, 2000)
    rec.kill()
    return log, run_lengths(levels), fifo


@cocotb.test()
async def test_nec_heldout(dut):
    """Held-out protocol NEC IR from a program alone: a frame (address 0x04, command 0x08: bits of both values) and a
    repeat code, decoded by the bench receiver at 60 MHz; every mark and space is the hand-computed number of ticks,
    and the RTL's run lengths equal the reference model's clock for clock."""
    words = [(0, nec_word(0x04, 0x08)), (NEC_REPEAT, 0)]
    log, runs, fifo = await nec_run(dut, words)
    assert log == [("frame", [0x04, 0xFB, 0x08, 0xF7]), ("repeat",)], log
    body = runs[1:]  # drop the low before the first leader
    exp = nec_expected_runs(words)
    for i, ((lvl, n), (elvl, eticks)) in enumerate(zip(body, exp)):
        assert lvl == elvl, f"run {i}: level {lvl}, expected {elvl}"
        if eticks is not None:
            assert n == eticks * NEC_DIV, f"run {i}: {n} clocks, expected {eticks} ticks = {eticks * NEC_DIV}"
    model = nec_model_runs(nec_program(), fifo, sum(n for _, n in runs[1:-1]) + 20 * NEC_DIV)
    k = len(body) - 1  # every run but the final idle
    diff = [i for i in range(k) if i + 1 >= len(model) or model[i + 1] != body[i]]
    assert not diff, f"RTL and model differ from run {diff[0]}: RTL {body[diff[0]]}, model {model[diff[0] + 1:diff[0] + 2]}"


@cocotb.test()
async def test_nec_heldout_negative(dut):
    """Checks seen to fail (L7): a program whose 1 spaces are 125 ticks (1098 us, between the 0 and 1 bands) is
    rejected as ambiguous at the first 1 bit."""
    prog = nec_program()
    prog[17] = nop(delay=60)
    try:
        await nec_run(dut, [(0, nec_word(0x01, 0x00))], program=prog)
        err = None
    except AssertionError as e:
        err = str(e)
    assert err and "ambiguous" in err, f"short 1 space not rejected: {err}"


# ---- R034 (B1): held-out PS/2 host (ISA frozen at e1c89ef; no RTL change) ----

PS2_RX, PS2_TX = 0, 1


def ps2_program(out_before_wait=True, rts_ticks=120):
    """PS/2 host on pins 0 (CLK) and 1 (DATA), open drain by pin direction, CLKDIV = 60 (1 tick = 1 us). One TX word
    per transaction, and CLK is held low (the device inhibited) between transactions, so no byte is sent while the
    host is not listening.
      receive: word = 0. Releases both lines, reads 11 bits on CLK falling edges, pushes them right-justified (bit 0
               start, 1-8 data LSB first, 9 parity, 10 stop); the host checks parity.
      send:    word bit 0 = 1, bits 1-10 = data LSB first, parity, stop, each inverted (1 pulls DATA low: the host
               sends inverted data, as for I2C and 1-Wire). CLK stays low 121 us, DATA goes low, CLK is released;
               each bit goes out after CLK falls; pushes the device's acknowledge bit (0 = acknowledged).
    26 instructions."""
    bit = [wait(0, 7), out(PINDIRS, 1), wait(1, 7)] if out_before_wait else [wait(0, 7), wait(1, 7), out(PINDIRS, 1)]
    return [
        set_(PINS, 0),
        set_(PINDIRS, 0b01),             # 1: idle: CLK low (inhibit)
        pull(),                          # 2: transaction
        out(X, 1, delay=rts_ticks),      # X = send; CLK has now been low for at least 121 us
        jmp(17, X_ZERO),                 # 4
        set_(PINDIRS, 0b11, delay=5),    # send: DATA low (start bit) while CLK is low
        set_(PINDIRS, 0b10),             # 6: release CLK
        set_(X, 9),                      # 10 bits: 8 data, parity, stop
        *bit,                            # 8, 9, 10: DATA changes while CLK is low
        jmp(8, X_DEC),                   # 11
        wait(0, 7),                      # 12: 11th clock: the device's acknowledge
        in_(SRC_PINS, 1),
        wait(1, 7),                      # 14
        in_(SRC_ZEROS, 10),              # acknowledge bit + 10 = 11 bits, like a received frame
        jmp(23),                         # 16
        set_(PINDIRS, 0),                # 17: receive: release both lines
        set_(X, 10),                     # 11 bits
        wait(0, 7),                      # 19
        in_(SRC_PINS, 1),
        wait(1, 7),                      # 21
        jmp(19, X_DEC),
        in_(SRC_ZEROS, 21),              # 23: right-justify the 11 bits
        push(),
        jmp(1),                          # 25
    ]


def ps2_tx_word(byte):
    bits = [(byte >> i) & 1 for i in range(8)] + [odd_parity(byte), 1]
    return PS2_TX | sum((1 - b) << (1 + i) for i, b in enumerate(bits))


def ps2_rx_byte(word):
    """Check a received frame (start, parity, stop) and return the byte."""
    byte = (word >> 1) & 0xFF
    assert word & 1 == 0 and (word >> 10) & 1 == 1 and (word >> 9) & 1 == odd_parity(byte), f"bad frame {word:#x}"
    return byte


async def ps2_session(dut, dev, script, program=None):
    """Run the PS/2 host program against `dev` (a Ps2Device on CLK = uio 0, DATA = uio 1). `script` is a list of
    transactions ("rx",) or ("tx", byte); they are queued 4 at a time. Returns the RX words, one per transaction."""
    host = await reset(dut)
    clk_line = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 0), out_bit(dut, "uio_oe", 0))],
                             observers=[in_bit(dut, "uio_in", 0)])
    data_line = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 1), out_bit(dut, "uio_oe", 1))],
                              observers=[in_bit(dut, "uio_in", 1)])
    dev.cl, dev.dl = clk_line, data_line
    cocotb.start_soon(clk_line.run())
    cocotb.start_soon(data_line.run())
    await load(host, program or ps2_program(), base=0, count=2, out_base=1, out_count=1, shift_right=True,
               in_base=1, in_right=True, clkdiv=60)
    await start(host)
    await ClockCycles(dut.clk, 200)  # the program holds CLK low before the device runs (L13)

    async def guarded():  # an exception left in a cocotb task would fail the test before we could look at it
        try:
            await dev.run()
            return None
        except AssertionError as e:
            return str(e)

    served = cocotb.start_soon(guarded())
    got = []
    for k in range(0, len(script), 4):
        chunk = script[k:k + 4]
        await host.transfer(pa.write_fifo(*[PS2_RX if t[0] == "rx" else ps2_tx_word(t[1]) for t in chunk]))
        while len(got) < k + len(chunk):
            await ClockCycles(dut.clk, 5000)
            if served.done():
                clk_line.stop()
                data_line.stop()
                raise AssertionError(served.result() or "device stopped")
            if (await status(host)) & 0x20:
                got += await read_words(host, 1)
    dev.stop()
    clk_line.stop()
    data_line.stop()
    return got


def ps2_device(dut):
    return Ps2Device(dut.clk, None, None, us=60)


@cocotb.test()
async def test_ps2_heldout(dut):
    """Held-out protocol PS/2 host from a program alone: reads three scan codes, sets the keyboard LEDs (0xED, 0x02,
    each acknowledged and answered 0xFA), sends echo (0xEE), all judged by the bench keyboard at 60 MHz. While the
    program waits for the host it holds CLK low, so the keyboard sends nothing (checked)."""
    dev = ps2_device(dut)
    dev.send(0x1C, 0xF0, 0x1C)
    script = [("rx",), ("rx",), ("rx",), ("tx", 0xED), ("rx",), ("tx", 0x02), ("rx",), ("tx", 0xEE), ("rx",)]
    got = await ps2_session(dut, dev, script)
    rx = [ps2_rx_byte(w) for t, w in zip(script, got) if t[0] == "rx"]
    acks = [w for t, w in zip(script, got) if t[0] == "tx"]
    assert rx == [0x1C, 0xF0, 0x1C, 0xFA, 0xFA, 0xEE], [hex(b) for b in rx]
    assert acks == [0, 0, 0], f"acknowledge bits {acks}"
    assert dev.leds == 0x02
    assert [e for e in dev.log if e[0] == "rx"] == [("rx", 0xED), ("rx", 0x02), ("rx", 0xEE)], dev.log
    assert not [e for e in dev.log if e[0] == "abort"], f"a byte was cut off: {dev.log}"


@cocotb.test()
async def test_ps2_heldout_inhibit(dut):
    """With no transaction queued the program holds CLK low: a keyboard with a scan code ready sends nothing for 2 ms,
    then sends it once the host asks."""
    dev = ps2_device(dut)
    dev.send(0x2A)
    host = await reset(dut)
    clk_line = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 0), out_bit(dut, "uio_oe", 0))],
                             observers=[in_bit(dut, "uio_in", 0)])
    data_line = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 1), out_bit(dut, "uio_oe", 1))],
                              observers=[in_bit(dut, "uio_in", 1)])
    dev.cl, dev.dl = clk_line, data_line
    cocotb.start_soon(clk_line.run())
    cocotb.start_soon(data_line.run())
    await load(host, ps2_program(), base=0, count=2, out_base=1, out_count=1, in_base=1, in_right=True, clkdiv=60)
    await start(host)
    await ClockCycles(dut.clk, 200)
    served = cocotb.start_soon(dev.run())
    await ClockCycles(dut.clk, 120_000)  # 2 ms
    assert not dev.log and clk_line.level() == 0, f"device sent while inhibited: {dev.log}"
    await host.transfer(pa.write_fifo(PS2_RX))
    await ClockCycles(dut.clk, 120_000)
    assert ps2_rx_byte((await read_words(host, 1))[0]) == 0x2A
    dev.stop()
    await served


@cocotb.test()
async def test_ps2_heldout_negative(dut):
    """Checks seen to fail (L7): a program that changes DATA after CLK rises, and one whose request-to-send holds CLK
    low only about 50 us, are each rejected by the bench keyboard with the right reason."""
    for prog, reason in ((ps2_program(out_before_wait=False), "changed DATA while CLK was high"),
                         (ps2_program(rts_ticks=45), "request-to-send")):
        dev = ps2_device(dut)
        try:
            await ps2_session(dut, dev, [("tx", 0xED)], program=prog)
            err = None
        except AssertionError as e:
            err = str(e)
        assert err and reason in err, f"expected '{reason}', got {err}"


# ---- R037 (B2): held-out Manchester receiver (ISA frozen at e1c89ef; no RTL change) ----

def manchester_rx_program(cpb: int, compensate: bool = False):
    """Manchester receiver (IEEE 802.3: 1 = rising edge at mid-bit) on input pin 0, full clock rate, `cpb` clocks per
    bit. Syncs on the start bit's mid-bit rise, then for every bit: waits to 3/4 of a bit after the last mid-bit edge
    (the next bit's first half), and if the line is high there the bit is a 0: WAIT for the falling mid-bit edge; if
    low, the bit is a 1 or the frame has ended: poll for the rise (JMP PIN, 2 clocks a poll) for half a bit, else back
    to waiting for a frame. Every mid-bit edge re-times the next sample, so the sender's clock is recovered from the
    data. IN reads the level just after the edge: the bit. One RX word per byte. 14 instructions.

    `compensate` (R039): the byte boundary (IN zeros, PUSH, then SET X) gets its own delay, 3 shorter, and jumps
    straight to the sample, so the boundary's sample lands where the others do; 15 instructions. Without it the
    boundary sample is 4 clocks late, which limits the rate to 28 clocks per bit (R037)."""
    d = (3 * cpb) // 4 - 4
    assert 0 <= d < 256 and cpb // 4 < 256 and (not compensate or d >= 3)
    tail = ([in_(SRC_ZEROS, 24), push(), set_(X, 7, delay=d - 3), jmp(3)] if compensate else
            [in_(SRC_ZEROS, 24), push(), jmp(1)])
    return [
        wait(1, 0),                # 0: the start bit's mid-bit rise
        set_(X, 7),                # 1: 8 bits per byte
        nop(delay=d),              # 2: to 3/4 bit after the last mid-bit edge
        jmp(8, PIN),               # first half high: a 0 follows
        set_(Y, cpb // 4),         # 4: first half low: a 1, or the end of the frame
        jmp(9, PIN),               # 5: poll for the rise
        jmp(5, Y_DEC),
        jmp(0),                    # 7: no edge for half a bit: end of frame
        wait(0, 0),                # 8: the falling mid-bit edge of a 0
        in_(SRC_PINS, 1),          # 9: the second half is the bit
        jmp(2, X_DEC),
        *tail,                     # 11: right-justify the byte, push it, start the next
    ]


def manchester_line(frames, cpb, idle_bits=3, lead=200):
    line = [0] * lead
    for f in frames:
        for b in manchester_bits(f):
            line += [1 - b] * (cpb // 2) + [b] * (cpb - cpb // 2)
        line += [0] * (idle_bits * cpb)
    return line + [0] * (2 * cpb)


def manchester_rx_model(frames, cpb, compensate=False):
    line = manchester_line(frames, cpb)
    eng = pa.Engine(manchester_rx_program(cpb, compensate), in_base=0, jmp_pin=0, in_right=True,
                    pins_in=lambda t: line[t - 2] if 2 <= t < len(line) + 2 else 0)
    got = []
    for _ in range(len(line)):
        eng.step()
        got += eng.rx
        eng.rx = []
    return got


async def manchester_rx_run(dut, frames, cpb, cpb_src=None, compensate=False, **src_kw):
    host = await reset(dut)
    src = ManchesterSource(dut.clk, in_bit(dut, "uio_in", 0), cpb_src or cpb, **src_kw)
    await load(host, manchester_rx_program(cpb, compensate), in_base=0, jmp_pin=0, in_right=True)
    await start(host)
    await ClockCycles(dut.clk, 50)
    got = []
    for f in frames:
        await src.send(f)
        while (await status(host)) & 0x20:
            got += await read_words(host, 1)
    return got


MAN_FRAMES = [[0x00, 0xFF, 0xA5], [0x3C], [0x80, 0x01, 0x5A]]


@cocotb.test()
async def test_manchester_rx_heldout(dut):
    """Held-out protocol Manchester from a program alone: three frames at 120 clocks per bit (500 kbit/s), with idle
    gaps of 3 bits between them, decoded exactly and equal to the reference model's words; senders 3 % slow and 3 %
    fast are also decoded exactly (the program re-times on every mid-bit edge)."""
    flat = [b for f in MAN_FRAMES for b in f]
    assert manchester_rx_model(MAN_FRAMES, 120) == flat
    assert await manchester_rx_run(dut, MAN_FRAMES, 120) == flat
    for cpb_src in (123.6, 116.4):
        got = await manchester_rx_run(dut, MAN_FRAMES, 120, cpb_src=cpb_src)
        assert got == flat, f"sender at {cpb_src} clocks per bit: {[hex(b) for b in got]}"


@cocotb.test()
async def test_manchester_rx_heldout_limits_and_negative(dut):
    """The fastest rate measured with senders 3 % off: 28 clocks per bit (2.1 Mbit/s) decodes exactly at the nominal
    rate and 3 % either side. Checks seen to fail (L7): at 20 clocks per bit, and with senders 40 % slow or 30 % fast
    at 120 (the 3/4-bit sample then lands outside the next bit's first half), the words are wrong."""
    flat = [b for f in MAN_FRAMES for b in f]
    for cpb_src in (28, 28 * 1.03, 28 * 0.97):
        got = await manchester_rx_run(dut, MAN_FRAMES, 28, cpb_src=cpb_src)
        assert got == flat, f"28 clocks per bit, sender at {cpb_src}: {[hex(b) for b in got]}"
    assert await manchester_rx_run(dut, MAN_FRAMES, 20) != flat, "20 clocks per bit still works: the limit is wrong"
    for cpb_src in (168, 84):
        got = await manchester_rx_run(dut, MAN_FRAMES, 120, cpb_src=cpb_src)
        assert got != flat, f"a sender at {cpb_src} clocks per bit was decoded exactly: the check is too loose"


@cocotb.test()
async def test_manchester_rx_compensated(dut):
    """R039: with the byte boundary compensated (15 instructions) D1 decodes the same frames at 120 clocks per bit
    (equal to the model), and down to 10 clocks per bit (6 Mbit/s, the shortest the program encodes, like D2's) with
    senders 3 % either side, where the uncompensated program stops at 28."""
    flat = [b for f in MAN_FRAMES for b in f]
    assert manchester_rx_model(MAN_FRAMES, 120, compensate=True) == flat
    assert await manchester_rx_run(dut, MAN_FRAMES, 120, compensate=True) == flat
    for cpb in (20, 10):
        assert manchester_rx_model(MAN_FRAMES, cpb, compensate=True) == flat
        for cpb_src in (cpb, cpb * 1.03, cpb * 0.97):
            got = await manchester_rx_run(dut, MAN_FRAMES, cpb, cpb_src=cpb_src, compensate=True)
            assert got == flat, f"{cpb} clocks per bit, sender at {cpb_src}: {[hex(b) for b in got]}"
    for cpb_src in (168, 84):
        got = await manchester_rx_run(dut, MAN_FRAMES, 120, cpb_src=cpb_src, compensate=True)
        assert got != flat, f"a sender at {cpb_src} clocks per bit was decoded exactly: the check is too loose"


# ---- R040 (B2): held-out Manchester transmitter (ISA frozen at e1c89ef; no RTL change) ----

def manchester_tx_program(cpb: int, zero_first_half_extra: int = 0):
    """Manchester transmitter (IEEE 802.3) on pin 0, `cpb` clocks per bit (even), full clock rate. One TX word per
    byte: [7:0] the byte, bit 8 = 1 for the frame's last byte. Every half bit is exactly cpb/2 clocks on every path:
    the delays absorb the instructions between pin moves, and the 8th bit of a byte has its own copy whose delays
    absorb the byte boundary (flag test, PULL, SET Y). After a frame the line idles low for 2 bits (at most 255 clocks)
    so a receiver sees the frame end. The host queues a frame's words ahead (a PULL that waits would stretch a half
    bit). 29 instructions."""
    h = cpb // 2
    assert cpb % 2 == 0 and 9 <= h <= 256
    return [
        set_(PINDIRS, 1),
        set_(PINS, 0),                                  # idle low
        pull(),                                         # 2: a frame's first byte
        set_(PINS, 0, delay=h - 1),                     # start bit 1: first half low
        set_(PINS, 1, delay=h - 4),                     # 4: second half high (+ SET Y, OUT, JMP)
        set_(Y, 6),                                     # 7 bits through the loop, the 8th below
        out(X, 1),                                      # 6: next bit, LSB first
        jmp(26, X_ZERO),
        set_(PINS, 0, delay=h - 1),                     # 8: a 1: low, then high
        set_(PINS, 1, delay=h - 4),                     # (+ JMP Y--, OUT, JMP)
        jmp(6, Y_DEC),                                  # 10: after 7 bits, falls into the 8th bit's copy
        out(X, 1),                                      # 11: the 8th bit
        jmp(16, X_ZERO),
        set_(PINS, 0, delay=h - 1),                     # 13: a 1
        set_(PINS, 1, delay=h - 9),                     # (+ JMP, OUT, JMP, then PULL, SET, JMP, OUT, JMP or NOP)
        jmp(18),                                        # 15
        set_(PINS, 1, delay=h - 1),                     # 16: a 0
        set_(PINS, 0, delay=h - 8),
        out(X, 1),                                      # 18: the last-byte flag
        jmp(23, X_ZERO),                                # more bytes
        nop(delay=4),                                   # 20: last: the boundary edge after a final 1 comes at h
        set_(PINS, 0, delay=min(255, 2 * cpb)),         # back to idle low for 2 bits, so the frame ends
        jmp(2),                                         # 22
        pull(),                                         # the next byte
        set_(Y, 6),                                     # 24
        jmp(6),
        set_(PINS, 1, delay=h - 1 + zero_first_half_extra),  # 26: a 0 (bits 1-7): high, then low
        set_(PINS, 0, delay=h - 5),                     # (+ JMP, JMP Y--, OUT, JMP)
        jmp(10),                                        # 28
    ]


def man_words(frame):
    return [b | ((i == len(frame) - 1) << 8) for i, b in enumerate(frame)]


async def manchester_tx_run(dut, frames, cpb, program=None, words=None):
    """Load the transmitter with all frames queued (at most 4 words; `words` overrides the one-byte-per-word format,
    R043), decode each frame with the bench sink while comparing the pins with the reference model clock for clock.
    Returns (decoded frames, pin trace)."""
    words = words or [w for f in frames for w in man_words(f)]
    assert len(words) <= 4
    host = await reset(dut)
    sink = ManchesterSink(dut.clk, out_bit(dut, "uio_out", 0), cpb)

    async def rx():  # returns the sink's error instead of leaving it in a task (it would fail the test at once)
        try:
            return [await sink.receive(timeout_cycles=20_000) for _ in frames]
        except AssertionError as e:
            return e

    rxt = cocotb.start_soon(rx())
    n = max(sum(1 + 8 * len(f) for f in frames), 16 * len(words)) * cpb + 40 * cpb
    tr = await run_and_compare(dut, host, program or manchester_tx_program(cpb), n, out_count=1, fifo=words)
    got = await rxt
    if isinstance(got, AssertionError):
        raise got
    return got, tr


@cocotb.test()
async def test_manchester_tx_heldout(dut):
    """Held-out protocol Manchester transmitter from a program alone: frames of 3 and 1 bytes at 40 clocks per bit
    decode exactly in the bench sink, the pins equal the reference model clock for clock, and every run on the wire
    is exactly a half bit or a whole bit."""
    frames = [[0x00, 0xFF, 0xA5], [0x80]]
    got, tr = await manchester_tx_run(dut, frames, 40)
    assert got == frames, got
    runs = widths(tr)[1:-1]  # drop the idle before the first frame and after the last
    idle = [n for lvl, n in runs if n > 40]
    assert len(idle) == 1 and all(lvl == 0 for lvl, n in runs if n > 40), f"one idle gap between frames: {runs}"
    assert all(n in (20, 40) for lvl, n in runs if n <= 40), f"runs that are not a half or a whole bit: {runs}"


@cocotb.test()
async def test_manchester_tx_fast_and_negative(dut):
    """18 clocks per bit (3.3 Mbit/s, the shortest this program encodes) also decodes exactly and equals the model.
    Check seen to fail (L7): a program whose 0 bits start with a 9-clock-long first half (a quarter bit at 36) is
    rejected by the sink."""
    frames = [[0x5A, 0xC3]]
    got, _ = await manchester_tx_run(dut, frames, 18)
    assert got == frames, got
    try:
        await manchester_tx_run(dut, [[0x00, 0x00]], 36, program=manchester_tx_program(36, zero_first_half_extra=9))
        err = None
    except AssertionError as e:
        err = str(e)
    assert err and "mid-bit" in err, f"a stretched half bit was not rejected: {err}"


# ---- R043 (B2): Manchester transmitter with host-encoded half bits (ISA frozen at e1c89ef; no RTL change) ----

def man_encoded_words(frames):
    """Host-side Manchester encoding: every bit (start bit included) becomes two half bits, not-bit then bit; each
    frame is padded with idle-low half bits to a whole 32-bit word (at least 15 bits of idle, so the frame ends), and
    the stream is packed LSB first: 32 half bits, two bytes' worth, per word."""
    words = []
    for f in frames:
        halves = [h for b in manchester_bits(f) for h in (1 - b, b)]
        halves += [0] * (-len(halves) % 32)
        words += [sum(halves[k + i] << i for i in range(32)) for k in range(0, len(halves), 32)]
    return words


def manchester_tx_encoded_program(cpb: int, half_extra: int = 0):
    """Manchester transmitter as a timed serialiser: the host sends half bits (`man_encoded_words`), the program
    shifts one per half bit to pin 0 with OUT, so every half bit is one instruction with its delay. The 32nd half bit
    of a word has its own copy, 3 clocks shorter, which absorbs JMP, PULL and SET X. Idle and frame ends are the
    host's padding; while the TX FIFO is empty PULL waits with the line at the padding's idle low. 8 instructions;
    every half bit exact down to 8 clocks per bit (h = 4: the word boundary needs 4 instructions between two half
    bits, so 6 clocks per bit cannot be reached)."""
    h = cpb // 2
    assert cpb % 2 == 0 and 4 <= h <= 257
    return [
        set_(PINDIRS, 1),
        set_(PINS, 0),                              # idle low
        pull(),                                     # 2: the next word
        set_(X, 30),
        out(PINS, 1, delay=h - 2 + half_extra),     # 4: half bits 1-31 of a word (+ JMP)
        jmp(4, X_DEC),
        out(PINS, 1, delay=h - 4),                  # 6: half bit 32 (+ JMP, PULL, SET X)
        jmp(2),
    ]


@cocotb.test()
async def test_manchester_tx_encoded(dut):
    """The 8-instruction serialiser with host-encoded half bits sends R040's frames at 40 clocks per bit: they decode
    exactly in the bench sink, the pins equal the model clock for clock, and every run is a half or a whole bit,
    with the host's padding as the idle gap between frames."""
    frames = [[0x00, 0xFF, 0xA5], [0x80]]
    words = man_encoded_words(frames)
    got, tr = await manchester_tx_run(dut, frames, 40, program=manchester_tx_encoded_program(40), words=words)
    assert got == frames, got
    runs = widths(tr)[1:-1]
    assert [lvl for lvl, n in runs if n > 40] == [0], f"one idle gap between frames: {runs}"
    assert all(n in (20, 40) for lvl, n in runs if n <= 40), f"runs that are not a half or a whole bit: {runs}"


@cocotb.test()
async def test_manchester_tx_encoded_fast_and_negative(dut):
    """8 clocks per bit (7.5 Mbit/s, the shortest it encodes: a word boundary needs 4 clocks between half bits), two
    frames over 4 words, every run 4 or 8 clocks, equal to the model. Check seen to fail (L7): half bits 9 clocks too
    long at 36 clocks per bit are rejected by the sink."""
    frames = [[0x5A, 0xC3], [0x00, 0xFF, 0x3C]]
    words = man_encoded_words(frames)
    got, tr = await manchester_tx_run(dut, frames, 8, program=manchester_tx_encoded_program(8), words=words)
    assert got == frames, got
    assert all(n in (4, 8) for lvl, n in widths(tr)[1:-1] if n <= 8), widths(tr)
    try:
        await manchester_tx_run(dut, [[0x00, 0x00]], 36, program=manchester_tx_encoded_program(36, half_extra=9),
                                words=man_encoded_words([[0x00, 0x00]]))
        err = None
    except AssertionError as e:
        err = str(e)
    assert err and "mid-bit" in err, f"stretched half bits were not rejected: {err}"


# ---- R047 (B2): held-out SWD host (ISA frozen at e1c89ef; no RTL change) ----

SWD_RAW_MAX = 26  # host-driven bits per raw word


def swd_program(h: int, no_release: bool = False, hold_bug: bool = False):
    """SWD host (debug probe) on pins 0 (SWCLK, side-set values) and 1 (SWDIO: OUT for the value, SET PINDIRS for the
    direction, IN and JMP PIN to read it). Every SWCLK cycle is a low phase (the host changes SWDIO, or samples the
    target's bit at its start) and a high phase (the target samples on the rise); h clocks each, a few longer at the
    branches. Two kinds of TX word, told apart by bit 0:
      raw (bit 0 = 0): bits [5:1] = n - 1, then n <= 26 bits driven LSB first from bit 6 (line reset, idle cycles,
          and the 33 bits of a write's data phase).
      transaction (bit 0 = 1): bits [5:1] = 7, [13:6] the request byte (host-built, parity included), [14] = 1 for a
          read. Program: 8 request bits, release SWDIO, turnaround, 3 ACK bits pushed as one RX word (ACK in [31:29],
          wire order from bit 29). JMP PIN on the first ACK bit decides: a read answered OK reads 32 data bits (one RX
          word) and the parity bit (RX bit 31), then a turnaround; anything else (a write, WAIT, FAULT) ends with the
          turnaround. The host reads the ACK and then sends a write's data and parity as two raw words, so a WAIT or
          FAULT never leaves data queued; SWCLK stays low meanwhile (SWD has no minimum clock rate). ACK 0b111 (no
          target answering) passes the first-bit test like OK: the host sees ACK 7, and a read then returns all ones.
    29 instructions; h >= 3 (6 clocks per SWCLK cycle, 10 MHz at 60 MHz: the target's bit is sampled h clocks after
    the rise, and the input synchroniser needs 3). Negative variants: no_release keeps driving SWDIO into the ACK;
    hold_bug changes SWDIO one clock after SWCLK rises (both 2 instructions longer)."""
    assert h >= 3
    if hold_bug:
        send = [nop(delay=h - 1), nop(side=1), out(PINS, 1, delay=h - 2, side=1), jmp(4, Y_DEC, side=1)]
    else:
        send = [out(PINS, 1, delay=h - 1),             # 4: host bit while SWCLK is low
                jmp(4, Y_DEC, delay=h - 1, side=1)]    # SWCLK high: the target samples on the rise
    k = len(send) - 2
    a1, rd, tail = 13 + k, 21 + k, 27 + k
    prog = [
        pull(),                                        # 0: next word, SWCLK low
        set_(PINDIRS, 0b11),                           # drive SWCLK and SWDIO
        out(X, 1),                                     # 2: X = 1 transaction, 0 raw
        out(Y, 5),                                     # Y = bits - 1
        *send,
        jmp(0, X_ZERO),                                # 6: a raw word is done
        out(X, 1),                                     # X = 1: read
        set_(PINDIRS, 0b11 if no_release else 0b01, delay=h - 3),  # 8: release SWDIO in the turnaround's low phase
        set_(Y, 1, delay=h - 1, side=1),               # turnaround rise; Y = 1: assume ACK OK
        in_(SRC_PINS, 1),                              # 10: ACK bit 0
        jmp(a1, PIN, delay=h - 2),                     # 1: OK (or no reply)
        set_(Y, 0),                                    # 12: WAIT or FAULT
        nop(delay=h - 1, side=1),                      # 13 A1
        in_(SRC_PINS, 1, delay=h - 1),                 # ACK bit 1
        nop(delay=h - 1, side=1),                      # 15
        in_(SRC_PINS, 1),                              # ACK bit 2
        push(delay=h - 2),                             # 17: RX word: ACK in [31:29]
        jmp(tail, Y_ZERO, delay=h - 1, side=1),        # not OK: turnaround
        jmp(tail, X_ZERO),                             # 19: write: turnaround, then the host sends the data
        set_(Y, 31),
        in_(SRC_PINS, 1, delay=h - 1),                 # 21 RD: data bit
        jmp(rd, Y_DEC, delay=h - 1, side=1),
        push(),                                        # 23: RX word: data
        in_(SRC_PINS, 1),                              # parity
        push(delay=h - 3),                             # 25: RX word: parity in bit 31
        nop(delay=h - 1, side=1),
        nop(delay=h - 1),                              # 27 TAIL: turnaround
        jmp(0, delay=h - 1, side=1),
    ]
    assert len(prog) == 29 + k and prog[a1] == nop(delay=h - 1, side=1)
    return prog


SWD_CFG = dict(base=0, count=2, out_base=1, out_count=1, shift_right=True, in_base=1, in_right=True, side_base=0,
               side_count=1, jmp_pin=0)


def swd_request(apndp, rnw, addr):
    a2, a3 = (addr >> 2) & 1, (addr >> 3) & 1
    bits = [1, apndp, rnw, a2, a3, apndp ^ rnw ^ a2 ^ a3, 0, 1]
    return sum(b << i for i, b in enumerate(bits))


def swd_header(apndp, rnw, addr):
    return 1 | (7 << 1) | (swd_request(apndp, rnw, addr) << 6) | (rnw << 14)


def swd_raw_words(bits):
    words = []
    for k in range(0, len(bits), SWD_RAW_MAX):
        chunk = bits[k:k + SWD_RAW_MAX]
        words.append(((len(chunk) - 1) << 1) | sum(b << (6 + i) for i, b in enumerate(chunk)))
    return words


def swd_data_bits(data):
    return [(data >> i) & 1 for i in range(32)] + [swd_parity(data)]


SWD_LINE_RESET = [1] * 52 + [0] * 2  # at least 50 ones, then idle


class SwdProbe:
    """Host-side driver of the SWD program: queues TX words, reads RX words, does WAIT retries; counts the SWCLK
    rises each transaction should take (`rises`) as a hand-computed check against the wire."""

    def __init__(self, dut, host, served):
        self.dut, self.host, self.served = dut, host, served
        self.rises = 0

    async def _rx(self, n):
        got = []
        for _ in range(400):
            if self.served.done():
                raise AssertionError(self.served.result() or "target stopped")
            if len(got) == n:
                return got
            if (await status(self.host)) & 0x20:
                got += await read_words(self.host, 1)
            else:
                await ClockCycles(self.dut.clk, 100)
        raise AssertionError(f"timeout waiting for {n} RX words (got {got})")

    async def raw(self, bits):
        await self.host.transfer(pa.write_fifo(*swd_raw_words(bits)))
        self.rises += len(bits)

    async def xfer(self, apndp, rnw, addr, data=0):
        """One transaction; returns (ack, data or None, parity bit or None)."""
        await self.host.transfer(pa.write_fifo(swd_header(apndp, rnw, addr)))
        ack = (await self._rx(1))[0] >> 29
        if rnw and ack & 1:  # OK, or no reply (0b111)
            value, par = await self._rx(2)
            self.rises += 46
            return ack, value, par >> 31
        self.rises += 13
        if ack == SWD_OK:
            await self.raw(swd_data_bits(data))
        return ack, None, None

    async def retry(self, apndp, rnw, addr, data=0, tries=8):
        for waits in range(tries):
            ack, value, par = await self.xfer(apndp, rnw, addr, data)
            if ack != SWD_WAIT:
                return ack, value, par, waits
        return SWD_WAIT, None, None, tries


async def swd_setup(dut, program, hold=1, out_delay=0):
    """Load the program, connect SWDIO (uio 1) and SWCLK (uio 0) to the bench target; returns (probe, target, line,
    rise counter)."""
    host = await reset(dut)
    line = SwdLine(dut.clk, design_oe=lambda: (int(dut.uio_oe.value) >> 1) & 1,
                   design_out=lambda: (int(dut.uio_out.value) >> 1) & 1, observers=[in_bit(dut, "uio_in", 1)])
    tgt = SwdTarget(dut.clk, out_bit(dut, "uio_out", 0), line, hold=hold, out_delay=out_delay)
    cocotb.start_soon(line.run())
    await load(host, program, **SWD_CFG)

    async def guarded():  # an exception left in a cocotb task would fail the test before we could look at it
        try:
            await tgt.run()
            return None
        except AssertionError as e:
            return str(e)

    counter = {"rises": 0}

    async def count():
        prev = 0
        while True:
            await FallingEdge(dut.clk)
            c = int(dut.uio_out.value) & 1
            counter["rises"] += c and not prev
            prev = c

    served = cocotb.start_soon(guarded())
    cocotb.start_soon(count())
    await start(host)
    return SwdProbe(dut, host, served), tgt, line, counter


async def swd_session(dut, h, out_delay=0):
    """The full script; returns (probe, target, counter, results)."""
    probe, tgt, line, counter = await swd_setup(dut, swd_program(h), out_delay=out_delay)
    r = {}
    r["no_reply"] = await probe.xfer(0, 1, 0x0)        # before any line reset the target does not answer
    await probe.raw(SWD_LINE_RESET)
    r["dpidr"] = await probe.xfer(0, 1, 0x0)
    r["ctrl_w"] = await probe.xfer(0, 0, 0x4, 0x50000000)  # CSYSPWRUPREQ | CDBGPWRUPREQ
    r["ctrl_r"] = await probe.xfer(0, 1, 0x4)
    r["select"] = await probe.xfer(0, 0, 0x8, 0x10)       # AP bank 1
    tgt.acks = [SWD_WAIT, SWD_WAIT]
    r["ap_w"] = await probe.retry(1, 0, 0x4, 0xDEADBEEF)
    r["ap_r"] = await probe.xfer(1, 1, 0x4)               # posted: returns the previous AP read (0)
    r["rdbuff"] = await probe.xfer(0, 1, 0xC)
    tgt.acks = [SWD_FAULT]
    r["fault1"] = await probe.xfer(1, 1, 0x4)
    r["fault2"] = await probe.xfer(1, 1, 0x4)             # sticky
    r["ctrl_sticky"] = await probe.xfer(0, 1, 0x4)
    r["abort"] = await probe.xfer(0, 0, 0x0, 0x4)         # STKERRCLR
    r["ap_r2"] = await probe.xfer(1, 1, 0x4)
    r["rdbuff2"] = await probe.xfer(0, 1, 0xC)
    await probe.raw([0] * 8)                              # idle cycles, so every queued word is on the wire
    for _ in range(100):
        if (await status(probe.host)) & 0x02 and counter["rises"] >= probe.rises:
            break
        await ClockCycles(dut.clk, 100)
    await ClockCycles(dut.clk, 40 * h)
    if probe.served.done():
        raise AssertionError(probe.served.result() or "target stopped")
    tgt.stop()
    line.stop()
    return probe, tgt, counter, r


def swd_check(probe, tgt, counter, r, no_reply=(0b111, 0xFFFFFFFF, 1)):
    ok = lambda v: (SWD_OK, v, swd_parity(v))
    assert r["no_reply"] == no_reply, r["no_reply"]
    assert r["dpidr"] == ok(0x2BA01477), r["dpidr"]
    assert r["ctrl_w"] == (SWD_OK, None, None) and r["select"] == (SWD_OK, None, None)
    assert r["ctrl_r"] == ok(0xF0000000), r["ctrl_r"]
    assert r["ap_w"] == (SWD_OK, None, None, 2), r["ap_w"]
    assert r["ap_r"] == ok(0), r["ap_r"]
    assert r["rdbuff"] == ok(0xDEADBEEF), r["rdbuff"]
    assert r["fault1"] == (SWD_FAULT, None, None) and r["fault2"] == (SWD_FAULT, None, None)
    assert r["ctrl_sticky"] == ok(0xF0000020), r["ctrl_sticky"]
    assert r["abort"] == (SWD_OK, None, None)
    assert r["ap_r2"] == ok(0xDEADBEEF) and r["rdbuff2"] == ok(0xDEADBEEF), (r["ap_r2"], r["rdbuff2"])
    W, F = SWD_WAIT, SWD_FAULT
    assert tgt.log == [
        (1, 0, 0, 0x2BA01477, SWD_OK), (0, 0, 4, 0x50000000, SWD_OK), (1, 0, 4, 0xF0000000, SWD_OK),
        (0, 0, 8, 0x10, SWD_OK), (0, 1, 4, None, W), (0, 1, 4, None, W), (0, 1, 4, 0xDEADBEEF, SWD_OK),
        (1, 1, 4, 0, SWD_OK), (1, 0, 12, 0xDEADBEEF, SWD_OK), (1, 1, 4, None, F), (1, 1, 4, None, F),
        (1, 0, 4, 0xF0000020, SWD_OK), (0, 0, 0, 0x4, SWD_OK), (1, 1, 4, 0xDEADBEEF, SWD_OK),
        (1, 0, 12, 0xDEADBEEF, SWD_OK)], tgt.log
    assert tgt.line_resets == 1, tgt.line_resets
    assert counter["rises"] == probe.rises, f"SWCLK rose {counter['rises']} times, expected {probe.rises}"


@cocotb.test()
async def test_swd_heldout(dut):
    """Held-out protocol SWD host from a program alone (h = 4, 8 clocks per SWCLK cycle, 7.5 MHz), judged by the
    bench debug port: no answer before a line reset (ACK 0b111), line reset, DPIDR, CTRL/STAT power-up write and
    read-back, SELECT, an AP write answered WAIT twice and retried by the host, a posted AP read and RDBUFF, a FAULT
    that stays sticky until ABORT, read parity checked by the host, the target's log of every transaction, and the
    SWCLK rises on the wire equal to the hand count (46 per read or write, 13 per WAIT or FAULT, 1 per raw bit)."""
    swd_check(*(await swd_session(dut, 4)))


@cocotb.test()
async def test_swd_heldout_fast_and_negative(dut):
    """The same script at h = 3 (6 clocks per SWCLK cycle, 10 MHz, the fastest the program allows). Checks seen to
    fail (L7): a program that keeps driving SWDIO into the ACK is caught as contention, and one that changes SWDIO
    one clock after SWCLK rises is caught by the hold check."""
    swd_check(*(await swd_session(dut, 3)))
    for kw, reason in ((dict(no_release=True), "contention"), (dict(hold_bug=True), "hold")):
        probe, tgt, line, counter = await swd_setup(dut, swd_program(4, **kw))
        try:
            await probe.raw(SWD_LINE_RESET)
            await probe.xfer(0, 1, 0x0)
            err = None
        except AssertionError as e:
            err = str(e)
        tgt.stop()
        line.stop()
        assert err and reason in err, f"expected '{reason}', got {err}"


# ---- R050 (B2): held-out JTAG host (ISA frozen at e1c89ef; no RTL change) ----

def jtag_program(h: int, no_exit_tms: bool = False, hold_bug: bool = False):
    """JTAG host on pins 0 (TCK) and 1 (TMS), both on side-set (side value bit 0 = TCK, bit 1 = TMS), 2 (TDI, by OUT)
    and 3 (TDO, by IN). The chip walks the TAP: the host sends one command per scan and the program makes every TMS
    path, including TMS = 1 on the scan's last bit. TX words:
      scan:  bit 0 = 1, bit 1 = 1 for an IR scan (0: DR), bits [6:2] = n - 2 (2 <= n <= 32); then one word with the n
             TDI bits, LSB first. From Run-Test/Idle: Select-DR (and Select-IR), Capture, Shift (n - 1 bits with TMS 0,
             the last with TMS 1), Update, Run-Test/Idle; one RX word with the n TDO bits in its top n bits.
      reset: bit 0 = 0: 5 TCK cycles with TMS 1 (Test-Logic-Reset from anywhere), then Run-Test/Idle.
    Between commands TCK stays low with TMS 0, so the TAP waits in Run-Test/Idle. Every TCK phase is h clocks; TDI
    changes when TCK falls and TDO is read by the instruction that raises TCK, h clocks after the fall: TDO changes
    only after a fall, so it is still this cycle's bit, and the synchroniser's 3 clocks leave a margin of h - 3 clocks
    for the target's output delay (R053; R050 read it exactly 3 clocks after the fall, with no margin). 26
    instructions; h >= 4. Negative variants: no_exit_tms sends the last bit with TMS 0; hold_bug changes
    TDI one clock after TCK rises (2 instructions longer)."""
    assert h >= 4
    lt = 0b00 if no_exit_tms else 0b10    # side value for the last bit's low phase
    if hold_bug:
        loop = [nop(delay=2), in_(SRC_PINS, 1, delay=h - 4), nop(side=0b01), out(PINS, 1, delay=h - 2, side=0b01),
                jmp(13, Y_DEC, side=0b00)]
    else:
        loop = [out(PINS, 1, delay=h - 1),                     # 13 L: TDI, as TCK falls
                in_(SRC_PINS, 1, delay=h - 2, side=0b01),       # rise; TDO, h clocks after the fall
                jmp(13, Y_DEC, side=0b01)]                      # the target shifts on the rise
    k = len(loop) - 3
    rst, t1l = 24 + k, 20 + k
    prog = [
        set_(PINDIRS, 0b111),                                   # 0: drive TCK, TMS, TDI
        pull(),                                                 # 1 IDLE: TCK low, TMS 0 (Run-Test/Idle)
        out(X, 1),                                              # X = 1: scan, 0: reset
        jmp(rst, X_ZERO),
        out(X, 1, side=0b10),                                   # 4: X = 1: IR scan; TMS 1
        out(Y, 5, delay=h - 2, side=0b10),                      # Y = n - 2
        jmp(9, X_ZERO, delay=h - 1, side=0b11),                 # 6: rise: Run-Test/Idle -> Select-DR
        nop(delay=h - 1, side=0b10),
        nop(delay=h - 1, side=0b11),                            # 8: rise: Select-DR -> Select-IR
        pull(delay=h - 1),                                      # 9 DR: the TDI word; TMS 0
        nop(delay=h - 1, side=0b01),                            # rise: -> Capture
        nop(delay=h - 1),
        nop(delay=h - 1, side=0b01),                            # 12: rise: -> Shift
        *loop,
        out(PINS, 1, delay=h - 1, side=lt),                     # last bit, TMS 1
        in_(SRC_PINS, 1, delay=h - 1, side=lt | 1),             # rise: Shift -> Exit1 (shifts the last bit); TDO
        push(side=0b10),                                        # 18: RX word: TDO bits in the top n
        set_(Y, 0, side=0b10),                                  # one more TMS 1 cycle: Exit1 -> Update
        nop(delay=h - 1, side=0b10),                            # 20 T1L
        jmp(t1l, Y_DEC, delay=h - 1, side=0b11),                # rise with TMS 1
        nop(delay=h - 1),
        jmp(1, delay=h - 1, side=0b01),                         # 23: rise with TMS 0: -> Run-Test/Idle
        set_(Y, 4, side=0b10),                                  # 24 RST: 5 cycles of TMS 1
        jmp(t1l, side=0b10),
    ]
    assert len(prog) == 26 + k and prog[t1l] == nop(delay=h - 1, side=0b10) and prog[rst] == set_(Y, 4, side=0b10)
    return prog


JTAG_CFG = dict(base=0, count=3, out_base=2, out_count=1, shift_right=True, in_base=3, in_right=True, side_base=0,
                side_count=2, jmp_pin=0)


def jtag_scan_word(ir: bool, n: int) -> int:
    assert 2 <= n <= 32
    return 1 | (int(ir) << 1) | ((n - 2) << 2)


JTAG_RESET_WORD = 0


async def jtag_setup(dut, program, out_delay=0):
    host = await reset(dut)
    tgt = JtagTarget(dut.clk, out_bit(dut, "uio_out", 0), out_bit(dut, "uio_out", 1), out_bit(dut, "uio_out", 2),
                     in_bit(dut, "uio_in", 3), idcode=0x4BA00477, out_delay=out_delay)
    await load(host, program, **JTAG_CFG)

    async def guarded():  # an exception left in a cocotb task would fail the test before we could look at it
        try:
            await tgt.run()
            return None
        except AssertionError as e:
            return str(e)

    counter = {"rises": 0}

    async def count():
        prev = 0
        while True:
            await FallingEdge(dut.clk)
            c = int(dut.uio_out.value) & 1
            counter["rises"] += c and not prev
            prev = c

    served = cocotb.start_soon(guarded())
    cocotb.start_soon(count())
    await start(host)
    return host, tgt, served, counter


class JtagProbe:
    """Host side: queues commands, reads each scan's TDO word; counts the TCK rises each command should take
    (reset 6, DR scan n + 5, IR scan n + 6)."""

    def __init__(self, dut, host, served):
        self.dut, self.host, self.served = dut, host, served
        self.rises = 0

    async def reset(self):
        await self.host.transfer(pa.write_fifo(JTAG_RESET_WORD))
        self.rises += 6

    async def scan(self, ir, value, n):
        await self.host.transfer(pa.write_fifo(jtag_scan_word(ir, n), value))
        self.rises += n + (6 if ir else 5)
        for _ in range(400):
            if self.served.done():
                raise AssertionError(self.served.result() or "target stopped")
            if (await status(self.host)) & 0x20:
                return (await read_words(self.host, 1))[0] >> (32 - n)
            await ClockCycles(self.dut.clk, 100)
        raise AssertionError("timeout waiting for a scan's TDO word")


async def jtag_session(dut, h, program=None, out_delay=0):
    host, tgt, served, counter = await jtag_setup(dut, program or jtag_program(h), out_delay=out_delay)
    p = JtagProbe(dut, host, served)
    await p.reset()
    got = [await p.scan(False, 0, 32),                 # IDCODE after reset
           await p.scan(True, USER_IR, 4),             # IR capture pattern 0b0001
           await p.scan(False, 0xCAFEF00D, 32),        # USER: old value out, new in
           await p.scan(False, 0x12345678, 32),
           await p.scan(True, BYPASS_IR, 4),
           await p.scan(False, 0b1011, 4)]             # BYPASS: delayed by one bit
    await p.reset()
    got.append(await p.scan(False, 0, 32))
    for _ in range(100):
        if counter["rises"] >= p.rises:
            break
        await ClockCycles(dut.clk, 100)
    await ClockCycles(dut.clk, 20 * h)
    if served.done():
        raise AssertionError(served.result() or "target stopped")
    tgt.stop()
    return p, tgt, counter, got


def jtag_check(p, tgt, counter, got):
    assert got == [0x4BA00477, 0b0001, 0, 0xCAFEF00D, 0b0001, 0b0110, 0x4BA00477], [hex(g) for g in got]
    assert tgt.log == [("dr", IDCODE_IR, 32, 0), ("ir", USER_IR), ("dr", USER_IR, 32, 0xCAFEF00D),
                       ("dr", USER_IR, 32, 0x12345678), ("ir", BYPASS_IR), ("dr", BYPASS_IR, 4, 1), ("tlr",),
                       ("dr", IDCODE_IR, 32, 0)], tgt.log
    assert tgt.user == 0x12345678 and tgt.state == 1, (hex(tgt.user), tgt.state)  # 1 = Run-Test/Idle
    assert counter["rises"] == p.rises, f"TCK rose {counter['rises']} times, expected {p.rises}"


@cocotb.test()
async def test_jtag_heldout(dut):
    """Held-out protocol JTAG host from a program alone (h = 5: 10 clocks per TCK cycle, 6 MHz), judged by the bench
    TAP: reset, IDCODE, an IR scan (capture pattern 0b0001), USER written twice (old value out each time), BYPASS
    delaying TDI by one bit, a second reset from Run-Test/Idle and IDCODE again; the TAP's log of every update, its
    final state (Run-Test/Idle) and the TCK rises equal to the hand count (6 per reset, n + 5 per DR scan, n + 6 per
    IR scan)."""
    jtag_check(*(await jtag_session(dut, 5)))


@cocotb.test()
async def test_jtag_heldout_fast_and_negative(dut):
    """The same at h = 4 (8 clocks per TCK cycle, 7.5 MHz, the fastest this program allows). Checks seen to fail
    (L7): a program that changes TDI one clock after TCK rises is caught by the TAP's hold check, and one that sends
    a scan's last bit with TMS 0 leaves the TAP in the wrong states, seen in its log."""
    jtag_check(*(await jtag_session(dut, 4)))
    try:
        await jtag_session(dut, 5, jtag_program(5, hold_bug=True))
        err = None
    except AssertionError as e:
        err = str(e)
    assert err and "hold" in err, f"expected 'hold', got {err}"
    try:
        jtag_check(*(await jtag_session(dut, 5, jtag_program(5, no_exit_tms=True))))
        err = None
    except AssertionError as e:
        err = str(e)
    assert err, "a program without TMS 1 on the last bit passed"


# ---- R052 (B2): D1 under D2's split (L22): SWD and JTAG as bit engines, the host deciding (ISA frozen; no RTL
# change). Not new held-out protocols: the same two, measured with the split D2 needed (R049, R051).

def swd_bit_program(h: int):
    """SWD bit engine, D2's split (R049): TX word bit 0 = 1: release SWDIO and read n bits (pushed in the top n of an
    RX word), 0: drive n bits from bit 6; bits [5:1] = n - 1 (reads up to 32, writes up to 26). Pins as
    `swd_program`. 13 instructions; h >= 3."""
    assert h >= 3
    return [
        pull(),                                    # 0 IDLE
        out(X, 1),                                 # X = 1: read
        out(Y, 5),                                 # Y = n - 1
        jmp(9, X_ZERO),
        set_(PINDIRS, 0b01),                       # 4: release SWDIO
        in_(SRC_PINS, 1, delay=h - 1),             # 5 R: sample, h clocks after the last rise
        jmp(5, Y_DEC, delay=h - 1, side=1),
        push(),                                    # 7
        jmp(0),
        set_(PINDIRS, 0b11),                       # 9 W: drive SWDIO
        out(PINS, 1, delay=h - 1),                 # 10
        jmp(10, Y_DEC, delay=h - 1, side=1),
        jmp(0),                                    # 12
    ]


def swdb_write_words(bits):
    return [((len(c) - 1) << 1) | sum(b << (6 + i) for i, b in enumerate(c))
            for c in (bits[k:k + SWD_RAW_MAX] for k in range(0, len(bits), SWD_RAW_MAX))]


def swdb_read_word(n):
    assert 1 <= n <= 32
    return 1 | ((n - 1) << 1)


class SwdBitProbe(SwdProbe):
    """Host side of the bit engine, as D2's `Swd2Probe` (R049): request, turnaround + ACK, then data or a turnaround."""

    async def write(self, bits):
        await self.host.transfer(pa.write_fifo(*swdb_write_words(bits)))
        self.rises += len(bits)

    async def read(self, n):
        await self.host.transfer(pa.write_fifo(swdb_read_word(n)))
        self.rises += n
        w = (await self._rx(1))[0]
        return [(w >> (32 - n + i)) & 1 for i in range(n)]

    async def raw(self, bits):
        await self.write(bits)

    async def xfer(self, apndp, rnw, addr, data=0):
        a2, a3 = (addr >> 2) & 1, (addr >> 3) & 1
        await self.write([1, apndp, rnw, a2, a3, apndp ^ rnw ^ a2 ^ a3, 0, 1])
        b = await self.read(4)
        ack = b[1] | (b[2] << 1) | (b[3] << 2)
        if ack == SWD_OK and rnw:
            b = await self.read(32) + await self.read(2)
            return ack, sum(v << i for i, v in enumerate(b[:32])), b[32]
        await self.read(1)
        if ack == SWD_OK:
            await self.write(swd_data_bits(data))
        return ack, None, None


async def swd_bit_session(dut, h, out_delay=0):
    """R052's script for the SWD bit engine; returns (probe, target, counter, results)."""
    probe, tgt, line, counter = await swd_setup(dut, swd_bit_program(h), out_delay=out_delay)
    probe = SwdBitProbe(dut, probe.host, probe.served)
    r = {}
    r["no_reply"] = await probe.xfer(0, 1, 0x0)
    await probe.write(SWD_LINE_RESET)
    r["dpidr"] = await probe.xfer(0, 1, 0x0)
    r["ctrl_w"] = await probe.xfer(0, 0, 0x4, 0x50000000)
    r["ctrl_r"] = await probe.xfer(0, 1, 0x4)
    r["select"] = await probe.xfer(0, 0, 0x8, 0x10)
    tgt.acks = [SWD_WAIT, SWD_WAIT]
    r["ap_w"] = await probe.retry(1, 0, 0x4, 0xDEADBEEF)
    r["ap_r"] = await probe.xfer(1, 1, 0x4)
    r["rdbuff"] = await probe.xfer(0, 1, 0xC)
    tgt.acks = [SWD_FAULT]
    r["fault1"] = await probe.xfer(1, 1, 0x4)
    r["fault2"] = await probe.xfer(1, 1, 0x4)
    r["ctrl_sticky"] = await probe.xfer(0, 1, 0x4)
    r["abort"] = await probe.xfer(0, 0, 0x0, 0x4)
    r["ap_r2"] = await probe.xfer(1, 1, 0x4)
    r["rdbuff2"] = await probe.xfer(0, 1, 0xC)
    await probe.write([0] * 8)
    for _ in range(100):
        if (await status(probe.host)) & 0x02 and counter["rises"] >= probe.rises:
            break
        await ClockCycles(dut.clk, 100)
    await ClockCycles(dut.clk, 100)
    assert not probe.served.done(), probe.served.result()
    tgt.stop()
    line.stop()
    return probe, tgt, counter, r


@cocotb.test()
async def test_swd_bit_engine(dut):
    """D1 as D2's SWD bit engine (13 instructions, h = 3: 6 clocks per SWCLK cycle) passes D1's SWD script with every
    decision on the host: the same target log, results and hand-counted SWCLK rises as D2's (ACK 0b111 gets only a
    turnaround)."""
    swd_check(*(await swd_bit_session(dut, 3)), no_reply=(0b111, None, None))


def jtag_bit_program(h: int):
    """JTAG bit engine, D2's split (R051): every TX word is 16 TCK cycles of (TMS, TDI) pairs (bits 2i, 2i + 1),
    driven by OUT PINS, 2 on pins 1-2 as TCK falls; TDO (pin 3) is read at the rise, where it has been stable since
    the fall; one RX word of 16 TDO bits ([31:16]) per TX word. TCK on side-set (pin 0). 8 instructions; h >= 4."""
    assert h >= 4
    return [
        set_(PINDIRS, 0b111),                      # 0: drive TCK, TMS, TDI
        pull(),                                    # 1 IDLE
        set_(Y, 15),
        out(PINS, 2, delay=h - 1),                 # 3 L: TMS, TDI as TCK falls
        in_(SRC_PINS, 1, delay=h - 2, side=1),     # rise; TDO
        jmp(3, Y_DEC, side=1),
        push(),                                    # 6: TDO bits in [31:16]
        jmp(1),
    ]


JTAG_BIT_CFG = dict(base=0, count=3, out_base=1, out_count=2, shift_right=True, in_base=3, in_right=True, side_base=0,
                    side_count=1, jmp_pin=0)


def jtag_cycles(op):
    """The TCK cycles (tms, tdi, shifted) of ("reset",) or ("ir" / "dr", value, n), Run-Test/Idle to Run-Test/Idle
    (the host's TAP walk; the same as D2's `jtag2_cycles`)."""
    if op[0] == "reset":
        return [(1, 0, False)] * 5 + [(0, 0, False)]
    kind, value, n = op
    head = [(1, 0, False)] + ([(1, 0, False)] if kind == "ir" else []) + [(0, 0, False), (0, 0, False)]
    return head + [(int(i == n - 1), (value >> i) & 1, True) for i in range(n)] + [(1, 0, False), (0, 0, False)]


async def jtag_bit_session(dut, h, out_delay=0):
    """R052's script for the JTAG bit engine; returns jtag_check's arguments."""
    host = await reset(dut)
    tgt = JtagTarget(dut.clk, out_bit(dut, "uio_out", 0), out_bit(dut, "uio_out", 1), out_bit(dut, "uio_out", 2),
                     in_bit(dut, "uio_in", 3), idcode=0x4BA00477, out_delay=out_delay)
    await load(host, jtag_bit_program(h), **JTAG_BIT_CFG)
    counter = {"rises": 0}

    async def count():
        prev = 0
        while True:
            await FallingEdge(dut.clk)
            c = int(dut.uio_out.value) & 1
            counter["rises"] += c and not prev
            prev = c

    async def guarded():
        try:
            await tgt.run()
            return None
        except AssertionError as e:
            return str(e)

    served = cocotb.start_soon(guarded())
    cocotb.start_soon(count())
    await start(host)
    script = [("reset",), ("dr", 0, 32), ("ir", USER_IR, 4), ("dr", 0xCAFEF00D, 32), ("dr", 0x12345678, 32),
              ("ir", BYPASS_IR, 4), ("dr", 0b1011, 4), ("reset",), ("dr", 0, 32)]
    got, words = [], 0
    for op in script:
        cyc = jtag_cycles(op)
        cyc += [(0, 0, False)] * (-len(cyc) % 16)
        tdo = []
        for k in range(0, len(cyc), 16):
            await host.transfer(pa.write_fifo(sum((tms << (2 * j)) | (tdi << (2 * j + 1))
                                                  for j, (tms, tdi, _) in enumerate(cyc[k:k + 16]))))
            words += 1
            for _ in range(400):
                assert not served.done(), served.result()
                if (await status(host)) & 0x20:
                    w = (await read_words(host, 1))[0]
                    tdo += [(w >> (16 + j)) & 1 for j in range(16)]
                    break
                await ClockCycles(dut.clk, 50)
            else:
                raise AssertionError("timeout waiting for a TDO word")
        if op[0] != "reset":
            got.append(sum(b << i for i, b in enumerate(b for b, c in zip(tdo, cyc) if c[2])))
    await ClockCycles(dut.clk, 100)
    assert not served.done(), served.result()
    tgt.stop()
    return type("P", (), {"rises": 16 * words})(), tgt, counter, got


@cocotb.test()
async def test_jtag_bit_engine(dut):
    """D1 as D2's JTAG bit engine (8 instructions, h = 4: 8 clocks per TCK cycle) passes D1's JTAG script with the host
    walking the TAP: the same TAP log, results and final state; each operation is padded to whole words with TMS 0
    cycles, which keep the TAP in Run-Test/Idle, and the TCK rises equal 16 per word."""
    jtag_check(*(await jtag_bit_session(dut, 4)))


# ---- R055 (B2): held-out DMX512 transmitter (ISA frozen at e1c89ef; no RTL change) ----

def dmx_program(break_iters: int = 22, stop_delay: int = 223):
    """DMX512 transmitter on pin 0 (line high = mark). One TX word per slot: bit 0 = 1 sends a break and a mark after
    break first (the start of a packet), bits [8:1] the slot value. Every bit is one instruction's 240 clocks (4 us at
    60 MHz, no divider): start bit SET PINS 0 [238] + SET Y (1), data bits OUT [238] + JMP (1), stop bits
    SET PINS 1 [255] + JMP [223] (480). Break: 22 x 256 + 2 = 5634 clocks (93.9 us); mark after break 3 x 256 = 768
    (12.8 us). While the TX FIFO is empty the line stays at mark. 17 instructions. Negative variants: break_iters
    = 18 (77 us), stop_delay = 0 (stop bits 257 clocks, about 1 bit)."""
    return [
        set_(PINS, 1),                          # mark first: driving the pin before its value is set would put a
        set_(PINDIRS, 1),                       # 1-clock low on the line, which a receiver takes as a start bit
        pull(),                                 # 2 NEXT: a slot word
        out(X, 1),                              # X = 1: break first
        jmp(11, X_ZERO),                        # 4
        set_(PINS, 0),                          # break
        set_(Y, break_iters - 1),               # 6
        jmp(7, Y_DEC, delay=255),               # 256 clocks per iteration
        set_(PINS, 1, delay=255),               # 8: mark after break
        nop(delay=255),
        nop(delay=255),                         # 10
        set_(PINS, 0, delay=238),               # 11 SLOT: start bit
        set_(Y, 7),                             # 12
        out(PINS, 1, delay=238),                # 13: data bit, LSB first
        jmp(13, Y_DEC),                         # 14
        set_(PINS, 1, delay=255),               # 15: stop bits
        jmp(2, delay=stop_delay),               # 16
    ]


DMX_CFG = dict(base=0, count=1, out_base=0, out_count=1, shift_right=True)


def dmx_words(packets):
    return [(int(k == 0)) | (v << 1) for p in packets for k, v in enumerate(p)]


async def dmx_run(dut, packets, program=None, us=60):
    """Send `packets` (start code first) through the program, one TX word at a time while the FIFO has room; decode the
    line (high when undriven: the RS-485 idle bias) with the bench monitor. Returns (monitor, samples)."""
    host = await reset(dut)
    mon = DmxMonitor(dut.clk, lambda: (int(dut.uio_out.value) & 1) if int(dut.uio_oe.value) & 1 else 1, us=us,
                     cpb=4 * us)
    task = cocotb.start_soon(mon.run())
    await load(host, program or dmx_program(), **DMX_CFG)
    await start(host)
    for w in dmx_words(packets):
        while (await status(host)) & 0x01:     # TX FIFO full: a word sent now would be dropped
            await ClockCycles(dut.clk, 200)
        await host.transfer(pa.write_fifo(w))
    while not (await status(host)) & 0x02:     # until the TX FIFO is empty
        await ClockCycles(dut.clk, 200)
    await ClockCycles(dut.clk, 3000)           # the last slot and some mark
    mon.stop()
    await task
    return mon


@cocotb.test()
async def test_dmx_heldout_exact(dut):
    """The program's pins equal the reference model clock for clock for a 3-slot packet (preloaded FIFO), and the hand
    count holds: break 5634 clocks low, mark after break 768 high, every low run inside the slots a whole number of
    240-clock bits, every high run too, plus 3 clocks (PULL, OUT, JMP: mark between slots) when it ends a slot."""
    host = await reset(dut)
    words = dmx_words([[0x00, 0x0F, 0xA5]])
    tr = await run_and_compare(dut, host, dmx_program(), 15000, fifo=words, **DMX_CFG)
    runs = widths(tr)
    assert runs[1] == (0, 5634) and runs[2] == (1, 768), runs[:4]
    assert all(n % 240 == 0 for v, n in runs[3:-1] if v == 0), runs
    assert all(n % 240 in (0, 3) for v, n in runs[3:-1] if v == 1), runs
    line = []
    for v in (0x00, 0x0F, 0xA5):   # from the slot format alone: start, data LSB first, 2 stop bits, 240 clocks each
        line += [b for b in [0] + [(v >> i) & 1 for i in range(8)] + [1, 1] for _ in range(240)] + [1] * 3
    want = [n for _, n in widths([(b, 0) for b in line])]
    assert [n for _, n in runs[3:-1]] == want[:-1], (runs, want)


@cocotb.test()
async def test_dmx_heldout(dut):
    """Held-out protocol DMX512 from a program alone, judged by the bench monitor: two packets (start code 0x00 with
    24 levels, then start code 0xCC with 5), sent one TX word per slot while the FIFO has room."""
    a = [0x00] + [(17 * i) & 0xFF for i in range(24)]
    b = [0xCC, 0x00, 0xFF, 0x55, 0xAA, 0x01]
    mon = await dmx_run(dut, [a, b])
    assert mon.packets() == [a, b], mon.packets()


@cocotb.test()
async def test_dmx_heldout_negative(dut):
    """Checks seen to fail (L7): a 77 us break and stop bits of about one bit are each rejected by the monitor with the
    right reason."""
    for prog, reason in ((dmx_program(break_iters=18), "shorter than a break"),
                         (dmx_program(stop_delay=0), "stop bits")):
        mon = await dmx_run(dut, [[0x00, 0x00, 0x42, 0x00]], program=prog)
        try:
            mon.packets()
            err = None
        except AssertionError as e:
            err = str(e)
        assert err and reason in err, f"expected '{reason}', got {err}"


# ---- R058 (B3): sample margins with the target's output 1-2 clocks late (bench `out_delay`, R057; C21) ----
# Each test runs a program at its quoted fastest rate against a target whose outputs change 1 clock after the edge it
# saw, then shows the limit: 1 clock more delay breaks it. Every D1 program reads the target's bit on the instruction
# that raises the clock, so its margin is h - 3 clocks (h = clocks per half cycle, 3 = the input synchroniser).

async def expect_fail(coro):
    """Runs a session that should fail; returns its error text (an AssertionError from the target or a check)."""
    try:
        await coro
    except AssertionError as e:
        return str(e) or "check failed"
    return None


async def swd_margin_case(dut, h, d):
    swd_check(*(await swd_session(dut, h, out_delay=d)))


@cocotb.test()
async def test_swd_heldout_margin(dut):
    """SWD host (R047) at h = 4 (8 clocks per SWCLK cycle, 7.5 MHz) passes the whole script with the target 1 clock
    late; with 2 clocks late it fails (margin h - 3 = 1). At h = 3 (6 clocks, R047's fastest) the margin is 0: see
    the limit test."""
    await swd_margin_case(dut, 4, 1)
    err = await expect_fail(swd_margin_case(dut, 4, 2))
    assert err, "SWD at h = 4 passed with the target 2 clocks late: the margin is larger than h - 3"


@cocotb.test()
async def test_swd_heldout_margin_limit(dut):
    """At h = 3, R047's quoted fastest rate (6 clocks per cycle), a target 1 clock late breaks the SWD host: that
    rate has zero margin and is quoted as such."""
    err = await expect_fail(swd_margin_case(dut, 3, 1))
    assert err, "SWD at h = 3 passed with the target 1 clock late"


@cocotb.test()
async def test_jtag_heldout_margin(dut):
    """JTAG host (R053: TDO read at the rise) at h = 4 (8 clocks per TCK cycle) passes with the target 1 clock late
    and fails with 2 (margin h - 3 = 1)."""
    jtag_check(*(await jtag_session(dut, 4, out_delay=1)))

    async def late2():
        jtag_check(*(await jtag_session(dut, 4, out_delay=2)))
    err = await expect_fail(late2())
    assert err, "JTAG at h = 4 passed with the target 2 clocks late"


@cocotb.test()
async def test_swd_bit_engine_margin(dut):
    """The SWD bit engine (R052) at h = 4 passes with the target 1 clock late; at h = 3 (R052's quoted 6 clocks per
    cycle) 1 clock late breaks it (contention: the target's late release meets the engine's next drive), so that
    rate had zero margin."""
    swd_check(*(await swd_bit_session(dut, 4, out_delay=1)), no_reply=(0b111, None, None))

    async def fast():
        swd_check(*(await swd_bit_session(dut, 3, out_delay=1)), no_reply=(0b111, None, None))
    err = await expect_fail(fast())
    assert err, "the SWD bit engine at h = 3 passed with the target 1 clock late"


@cocotb.test()
async def test_jtag_bit_engine_margin(dut):
    """The JTAG bit engine (R052) at h = 4 passes with the target 1 clock late and fails with 2 (margin h - 3)."""
    jtag_check(*(await jtag_bit_session(dut, 4, out_delay=1)))

    async def late2():
        jtag_check(*(await jtag_bit_session(dut, 4, out_delay=2)))
    err = await expect_fail(late2())
    assert err, "the JTAG bit engine at h = 4 passed with the target 2 clocks late"


# ---- R059 (B3): start-up levels (C22). From reset, with no host data, every pin a program drives must be at its
# protocol's idle level from the first clock it is driven: a pin driven before its value is set shows a 1-clock pulse,
# which a receiver of an idle-high line takes as a start bit (UART, DMX) and an SPI slave as a chip select.

STARTUP_CASES = [  # (name, program, load settings, {pin: idle level})
    ("UART TX", uart_tx_program(), dict(out_count=1), {0: 1}),
    ("UART TX with divider", uart_tx_program_div(), dict(out_count=1, clkdiv=130), {0: 1}),
    *[(f"SPI master mode {m}", spi_master_program(m, 4),
       dict(base=0, count=3, out_base=1, out_count=1, shift_right=False, in_base=3, in_right=False, side_base=0,
            side_count=1), {0: m >> 1, 2: 1}) for m in range(4)],
    ("WS2812", ws2812_program(), dict(out_count=1, shift_right=False), {0: 0}),
    ("NEC IR", nec_program(), dict(clkdiv=NEC_DIV), {0: 0}),
    ("JTAG", jtag_program(4), JTAG_CFG, {0: 0}),
    ("JTAG bit engine", jtag_bit_program(4), JTAG_BIT_CFG, {0: 0}),
    ("DMX512", dmx_program(), DMX_CFG, {0: 1}),
]


async def startup_levels(dut, program, cfg, idle, clocks=3000):
    """Reset, load, start with an empty TX FIFO; returns the faults: (clock, pin, level) where a listed pin was driven
    away from its idle level, plus (None, pin, None) for a listed pin never driven (the check would be empty)."""
    host = await reset(dut)
    await load(host, program, **cfg)
    rec = []

    async def record():
        while True:
            await FallingEdge(dut.clk)
            rec.append(pins(dut))

    r = cocotb.start_soon(record())
    await start(host)
    await ClockCycles(dut.clk, clocks)
    r.cancel()
    faults = [(t, p, (o >> p) & 1) for t, (o, e) in enumerate(rec) for p, v in idle.items()
              if (e >> p) & 1 and (o >> p) & 1 != v]
    faults += [(None, p, None) for p in idle if not any((e >> p) & 1 for _, e in rec)]
    return faults


@cocotb.test()
async def test_startup_idle_levels(dut):
    """Every program that drives a line with a defined idle level (UART and DMX high, SPI CS high and SCK at CPOL,
    WS2812, NEC, TCK low) holds it from the first clock the pin is driven, on the RTL from reset (C22)."""
    bad = {}
    for name, program, cfg, idle in STARTUP_CASES:
        faults = await startup_levels(dut, program, cfg, idle)
        if faults:
            bad[name] = faults[:3]
    assert not bad, f"start-up pulses: {bad}"


@cocotb.test()
async def test_startup_check_catches_pulse(dut):
    """The start-up check is seen to fail (L7): UART TX with the pin's direction set before its value shows the pin
    driven low for 1 clock."""
    prog = uart_tx_program()
    prog[0], prog[1] = set_(PINDIRS, 1), set_(PINS, 1)
    faults = await startup_levels(dut, prog, dict(out_count=1), {0: 1})
    assert faults and faults[0][1:] == (0, 0) and len(faults) == 1, faults



# ---- R061 (B3): SPI master sample margin with the slave's MISO 1-2 clocks late (bench `SpiSlave(out_delay)`, R060;
# L24). IN reads MISO on the sampling edge's instruction, as it was 3 clocks before (the synchroniser), so the margin
# is half - 3 clocks: the quoted minimum half period of 3 has none.

async def spi_margin_ok(dut, mode, half, d):
    mosi, miso = [0xA5, 0x3C, 0x81], [0x5A, 0xC3, 0x7E]
    got_mosi, rx, _ = await spi_run(dut, mode, half, mosi, miso, out_delay=d)
    return got_mosi == mosi and [w & 0xFF for w in rx] == miso and all(w >> 8 == 0 for w in rx)


@cocotb.test()
async def test_spi_master_margin(dut):
    """In all 4 modes, half period 4 (7.5 MHz SCK) reads every byte with the slave 1 clock late and fails with 2;
    the quoted minimum half period 3 fails with 1 clock: the fastest SPI master with 1 clock of margin is half 4."""
    for mode in range(4):
        assert await spi_margin_ok(dut, mode, 4, 1), f"mode {mode}: half 4 failed with the slave 1 clock late"
        assert not await spi_margin_ok(dut, mode, 4, 2), f"mode {mode}: half 4 passed with the slave 2 clocks late"
        assert not await spi_margin_ok(dut, mode, 3, 1), f"mode {mode}: half 3 passed with the slave 1 clock late"


# ---- R062 (B3): the SPI slave leaves MISO undriven until it is first selected ----

@cocotb.test()
async def test_spi_slave_miso_released_until_selected(dut):
    """From reset, with CS_N high and a reply byte queued, no mode's slave program drives MISO for 2000 clocks; after
    CS_N falls it does (and the frame then works: test_spi_slave_modes). Before R062 MISO was driven from clock 1."""
    for mode in range(4):
        host = await reset(dut)
        in_bit(dut, "uio_in", 2)(1)   # CS_N high, SCK at CPOL
        in_bit(dut, "uio_in", 1)(mode >> 1)
        await load(host, spi_slave_program(mode), base=3, count=1, out_base=3, out_count=1, shift_right=False,
                   in_base=0, in_right=False, fifo=[0xA5 << 24])
        await start(host)
        driven = 0
        for _ in range(2000):
            await FallingEdge(dut.clk)
            driven |= (int(dut.uio_oe.value) >> 3) & 1
        assert not driven, f"mode {mode}: MISO driven while CS_N was high"
        in_bit(dut, "uio_in", 2)(0)
        await ClockCycles(dut.clk, 20)
        assert (int(dut.uio_oe.value) >> 3) & 1, f"mode {mode}: MISO not driven after CS_N fell"


# ---- R063 (B3): the host port's sustained word rate (C16), measured on the pins. The host port is the same RTL on
# both designs (`host_spi.v`). A 6-instruction program pulses pin 0 once per word it pulls, so with the engine far
# faster than the host the pulse spacing is the rate at which the host port delivers words.

def word_pulse_program():
    """Pin 0 low (value before driver, L25), then per word: PULL, pin high, pin low."""
    return [set_(PINS, 0), set_(PINDIRS, 1), pull(), set_(PINS, 1), set_(PINS, 0), jmp(2)]


async def word_intervals(dut, write_words, words, polled=False):
    """Clocks between successive word pulses while the host sends `words`: in one WRITE_FIFO frame
    (write_words = len(words)) or one word per frame, optionally polling the status byte before each write."""
    host = await reset(dut)
    await load(host, word_pulse_program(), base=0, count=1)
    await start(host)
    rises = []

    async def watch():
        prev, t = 0, 0
        while True:
            await FallingEdge(dut.clk)
            v = int(dut.uio_out.value) & 1
            if v and not prev:
                rises.append(t)
            prev, t = v, t + 1

    w = cocotb.start_soon(watch())
    for k in range(0, len(words), write_words):
        if polled:
            assert not (await status(host)) & 0x01, "TX FIFO full: the engine should never fall behind here"
        await host.transfer(pa.write_fifo(*words[k:k + write_words]))
    await ClockCycles(dut.clk, 100)
    w.cancel()
    assert len(rises) == len(words), (len(rises), len(words))
    return [b - a for a, b in zip(rises, rises[1:])]


@cocotb.test()
async def test_host_port_word_rate(dut):
    """At the host SCK the tests use (clk/8, the port's limit), words streamed in one WRITE_FIFO frame arrive exactly
    one per 256 clocks (32 bits x 8): the port's ceiling, C16. One word per frame costs 5 bytes plus the frame gap
    (332 clocks with the bench host); polling the status byte before each write adds a 1-byte frame (408). These spacings, not the engines, bound every
    sustained transmit rate: bit times per word x clocks per bit must be at least the spacing."""
    words = [0x01020304 * (i + 1) & 0xFFFFFFFF for i in range(12)]
    one_frame = await word_intervals(dut, len(words), words)
    per_word = await word_intervals(dut, 1, words)
    polled = await word_intervals(dut, 1, words, polled=True)
    dut._log.info(f"word spacing: one frame {one_frame}; one word per frame {per_word}; polled {polled}")
    assert one_frame == [256] * 11, one_frame
    assert per_word == [332] * 11, per_word   # 5 bytes x 64 + the bench host's 12-clock frame gap
    assert polled == [408] * 11, polled       # + a 1-byte status frame (64 + 12)


# ---- R064 (B3): open-drain discipline. `design_puller` (the bench's since R078) fails a test if an open-drain pin (I2C, 1-Wire, PS/2)
# is ever driven high; every existing I2C, 1-Wire and PS/2 test now runs with it.

@cocotb.test()
async def test_open_drain_check_catches_high_drive(dut):
    """The check is seen to fail (L7): the word-pulse program drives pin 0 high for 1 clock per word; an open-drain
    line on that pin reports it."""
    host = await reset(dut)
    line = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 0), out_bit(dut, "uio_oe", 0))],
                         observers=[in_bit(dut, "uio_in", 0)])

    async def guarded():
        try:
            await line.run()
            return None
        except AssertionError as e:
            return str(e)

    task = cocotb.start_soon(guarded())
    await load(host, word_pulse_program(), base=0, count=1)
    await start(host)
    await host.transfer(pa.write_fifo(1))
    await ClockCycles(dut.clk, 200)
    line.stop()
    await ClockCycles(dut.clk, 2)
    err = await task
    assert err and "driven high" in err, err


# ---- R067 (B4): held-out CAN 2.0A transmitter (ISA frozen at e1c89ef; no RTL change) ----
# TX on uio pin 0, RX (the bus, from the transceiver) on uio pin 1. CLKDIV = 16: one tick is 16 clocks and a CAN bit
# at 125 kbit/s (480 clocks) is 30 ticks. The host computes the CRC (allowed by the counting rule, like 1-Wire's CRC
# and PS/2's parity); the program does the bit stuffing, the bit timing, the ACK read-back and the frame spacing.

CAN_CFG = dict(base=0, count=1, out_base=0, out_count=1, shift_right=True, in_base=1, jmp_pin=0, clkdiv=16)
CAN_CPB = 480


def can_program(stuffing: bool = True, gap: int = 84):
    """CAN 2.0A transmitter, 30 instructions. Two copies of the bit code, one for "the last bit was 1" (b1, from 4) and
    one for "the last bit was 0" (b0, from 19); the bit is driven by OUT PINS and read back from the bus by JMP PIN,
    which picks the next copy, so the last bit's value is the program counter and Y alone counts the run (Y = 3 after
    a change: the 5th equal bit falls through JMP Y-- into a stuff bit). X counts the bits left in the TX word.
    Every path from one bit's edge to the next is 30 ticks (written next to each instruction), the stuff bits and the
    word boundary included, so every bit is exactly 480 clocks. A stuff bit after the last CRC bit comes for free:
    the end of the frame is tested after the stuff decision.
    TX word: [4:0] = n - 1, then n bits (n <= 26, first bit in bit 5), then a flag bit, 1 = last word of the frame.
    After the frame: CRC delimiter, the bus read in the middle of the ACK slot and pushed (bit 31 = 0 means ACKed),
    then recessive until the end of EOF and 3 bits of intermission (`gap` = 84 makes the next SOF come exactly then).
    Negative variants: stuffing=False (never stuffs), gap=54 (the next SOF one bit early, in the 3rd intermission bit)."""
    same_cont = dict(delay=1)   # JMP Y-- on a run of 1s: b = 2 ticks (= c + e)
    return [
        set_(PINS, 1),                          # 0: recessive first, then drive (no dominant glitch at start)
        set_(PINDIRS, 1),                       # 1
        pull(),                                 # 2 START: first word of a frame (the line stays recessive)
        out(X, 5),                              # 3: X = n - 1
        out(PINS, 1, delay=20),                 # 4 B1 (last bit 1): drive the bit, 21
        jmp(7, PIN),                            # 5: bus 1 = same as last, 1
        jmp(12),                                # 6: changed to 0, 1          21+1+1+e1+C6 = 30
        jmp(13, Y_DEC, **same_cont) if stuffing else jmp(13, delay=1),  # 7 SAME1: run not yet 5, 2   21+1+2+C6 = 30
        nop(delay=5),                           # 8: 6 (the stuff bit starts where the next bit would)  21+1+2+6 = 30
        set_(PINS, 0, delay=21),                # 9: stuff 0, 22
        jmp(12),                                # 10: 1                       22+1+e1+C6 = 30
        set_(PINS, 1, delay=22),                # 11 STUFF1: stuff 1, 23      23+e1+C6 = 30
        set_(Y, 3),                             # 12 DIFF: a new run of 1, e = 1
        jmp(23, X_DEC),                         # 13 CONT: more bits in the word, k = 1; C = k + 4 + m = 6
        out(X, 1),                              # 14: word done: last-word flag
        jmp(24, X_DEC),                         # 15: flag 1: end of frame (tail: 1 + 1 + 1 + 3 = C)
        pull(),                                 # 16: next word (the host keeps a whole frame in the FIFO)
        out(X, 5),                              # 17: 4 ticks from 14 to 17, as PAD
        jmp(4, PIN),                            # 18 SEL: m = 1; bus 1 -> B1, else fall into B0
        out(PINS, 1, delay=21),                 # 19 B0 (last bit 0): 22
        jmp(12, PIN),                           # 20: bus 1 = changed, 1      22+1+e1+C6 = 30
        jmp(13, Y_DEC) if stuffing else jmp(13),  # 21: run not yet 5, 1     22+1+1+C6 = 30
        jmp(11, delay=5),                       # 22: 6 -> stuff 1            22+1+1+6 = 30
        jmp(18, delay=3),                       # 23 PAD: 4
        nop(delay=2),                           # 24 TAIL: 3, so the delimiter starts on the bit grid
        set_(PINS, 1, delay=44),                # 25: CRC delimiter and half the ACK slot, 45
        in_(SRC_PINS, 1),                       # 26: the bus in the middle of the ACK slot
        push(delay=255),                        # 27: 256
        nop(delay=gap),                         # 28: ACK delimiter, EOF, intermission: 45+1+256+85+1+1+1 = 390 = 13 bits
        jmp(2),                                 # 29
    ]


def can_words(ident, data=(), rtr=False, dlc=None, crc_xor=0):
    """The host side: SOF through CRC, unstuffed (the CRC computed by the host), packed 26 bits per word."""
    body = can_frame_bits(ident, data, rtr, dlc)
    crc = can_crc15(body) ^ crc_xor
    bits = body + [(crc >> (14 - k)) & 1 for k in range(15)]
    words = []
    for i in range(0, len(bits), 26):
        chunk = bits[i:i + 26]
        last = int(i + 26 >= len(bits))
        w = len(chunk) - 1
        for k, b in enumerate(chunk):
            w |= b << (5 + k)
        words.append(w | (last << (5 + len(chunk))))
    return words


def can_tx(dut):
    """TX as the transceiver sees it: undriven reads recessive (the TXD input's pull-up)."""
    return lambda: (int(dut.uio_out.value) & 1) if int(dut.uio_oe.value) & 1 else 1


class CanEngine(pa.Engine):
    """The reference model with the bus fed back: RX = TX, seen 3 clocks after the clock that drove it (the receiver's
    ACK changes only the pushed word, not the pins, so the pin trace does not depend on it)."""

    def __init__(self, program, **cfg):
        self.hist = []
        super().__init__(program, pins_in=self._rx, **cfg)

    def _rx(self, t):
        if t < 3 or t - 3 >= len(self.hist):
            return 0b10
        out_, oe = self.hist[t - 3]
        return (((out_ & 1) if oe & 1 else 1) << 1)

    def step(self):
        super().step()
        self.hist.append((self.pins_out, self.pins_oe))


async def can_session(dut, frames, program=None, receiver_ack=True, settle_bits=12):
    """Send `frames` ((ident, data, kwargs) each) through the program, a whole frame per TX FIFO write once the FIFO is
    empty; the bench receiver drives RX. Returns (receiver, ACK words read from the RX FIFO)."""
    host = await reset(dut)
    rcv = CanReceiver(dut.clk, can_tx(dut), in_bit(dut, "uio_in", 1), cpb=CAN_CPB, ack=receiver_ack)
    task = cocotb.start_soon(rcv.run())
    await load(host, program or can_program(), **CAN_CFG)
    await ClockCycles(dut.clk, 12 * CAN_CPB)   # the receiver joins the bus (11 recessive bits)
    await start(host)
    acks = []
    for ident, data, kw in frames:
        while not (st := await status(host)) & 0x02:  # until the TX FIFO is empty; meanwhile collect ACK words,
            if st & 0x20:                              # or a full RX FIFO would stall the program's PUSH
                acks += await read_words(host, 1)
            await ClockCycles(dut.clk, 200)
        await host.transfer(pa.write_fifo(*can_words(ident, data, **kw)))
    for _ in range(2000):                       # every frame ends with its ACK word: wait for the last one
        if len(acks) == len(frames):
            break
        if (await status(host)) & 0x20:
            acks += await read_words(host, 1)
        await ClockCycles(dut.clk, 200)
    assert len(acks) == len(frames), f"{len(acks)} ACK words for {len(frames)} frames"
    await ClockCycles(dut.clk, settle_bits * CAN_CPB)
    rcv.stop()
    await task
    return rcv, acks


async def read_words(host, n):
    return pa.words_from_read(await host.transfer(pa.read_fifo(n)))


async def can_exact(dut, ident, data):
    """One frame, preloaded: the pins equal the reference model clock for clock, and the bus equals the bench
    encoder's wire bits, every bit exactly 480 clocks, the receiver's ACK included; the program reports the ACK.
    Returns the wire bits."""
    host = await reset(dut)
    rcv = CanReceiver(dut.clk, can_tx(dut), in_bit(dut, "uio_in", 1), cpb=CAN_CPB)
    task = cocotb.start_soon(rcv.run())
    await ClockCycles(dut.clk, 12 * CAN_CPB)
    words = can_words(ident, data)
    n_bits = len(can_wire_bits(ident, data))
    eng = CanEngine(can_program(), fifo=words, **CAN_CFG)
    tr = await run_and_compare(dut, host, can_program(), (n_bits + 4) * CAN_CPB, engine=eng, fifo=words, **CAN_CFG)
    assert len(tr) >= (n_bits + 3) * CAN_CPB
    await ClockCycles(dut.clk, 6 * CAN_CPB)
    rcv.stop()
    await task
    assert rcv.frames() == [(ident, 0, len(data), list(data))] and rcv.acked == [True]
    wire = can_wire_bits(ident, data)
    wire[-9] = 0                                   # the ACK slot, driven by the receiver
    want = []
    for b in wire:
        if want and want[-1][0] == b:
            want[-1][1] += CAN_CPB
        else:
            want.append([b, CAN_CPB])
    runs = []
    for v in rcv.samples:
        if runs and runs[-1][0] == v:
            runs[-1][1] += 1
        else:
            runs.append([v, 1])
    sof = next(i for i, r in enumerate(runs) if r[0] == 0)
    assert all(r[0] == 1 for r in runs[:sof]), "the bus was dominant before SOF"
    assert runs[sof:sof + len(want) - 1] == want[:-1], (runs[sof:sof + 8], want[:8])
    assert runs[-1][0] == 1 and runs[-1][1] >= want[-1][1]
    ack = await read_words(host, 1)
    assert ack == [0], ack                         # bit 31 = 0: the bus was dominant in the ACK slot
    return wire


@cocotb.test()
async def test_can_heldout_exact(dut):
    """The program's pins equal the reference model clock for clock for one frame with heavy stuffing (ID 0x000, data
    0x00 0xFF), and the bus equals the frame's wire bits from the bench encoder, every bit exactly 480 clocks: SOF
    through the stuffed CRC, the CRC delimiter, the receiver's ACK, then recessive. The program pushes the ACK."""
    await can_exact(dut, 0x000, [0x00, 0xFF])


@cocotb.test()
async def test_can_heldout_exact_stuff_after_crc(dut):
    """R069: the stuff bit after the last CRC bit, clock for clock. ID 0x009, DLC 0 has CRC 0x7C20, whose last 5 bits
    are dominant, so a recessive stuff bit follows them and the CRC delimiter comes 1 bit later; the bus equals the
    encoder's bits (which carry that stuff bit) exactly, so the stuff path into the frame's end is on the grid too."""
    wire = await can_exact(dut, 0x009, [])
    assert wire[-16:-10] == [0, 0, 0, 0, 0, 1], wire[-16:]   # 5 dominant CRC bits, the stuff bit, then the delimiter


@cocotb.test()
async def test_can_heldout(dut):
    """Held-out protocol CAN 2.0A from a program alone, judged by the bench receiver: frames with DLC 0 to 8, all-0 and
    all-1 data (stuffing on almost every 5th bit), a remote frame, ID 0x009 (a stuff bit after the last CRC bit),
    sent back to back; every frame is ACKed by the receiver and the program reports each ACK to the host."""
    frames = [(0x123, [0xDE, 0xAD], {}), (0x7FF, [], {}), (0x000, [0x00] * 8, {}), (0x555, [0xFF] * 8, {}),
              (0x009, [], {}), (0x2AA, [0x01, 0x80, 0x7E, 0x3C, 0x5A], {}), (0x456, [], dict(rtr=True, dlc=4))]
    rcv, acks = await can_session(dut, frames)
    want = [(i, int(kw.get("rtr", False)), kw.get("dlc", len(d)), d) for i, d, kw in frames]
    assert rcv.frames() == want, rcv.frames()
    assert rcv.acked == [True] * len(frames)
    assert acks == [0] * len(frames), [hex(a) for a in acks]


@cocotb.test()
async def test_can_heldout_negative(dut):
    """Checks seen to fail (L7): a program that never stuffs is caught by the receiver ("stuff bit missing"); one that
    starts the next frame too soon by its intermission check; a frame whose CRC the host got wrong is rejected and not
    ACKed, and the program reports the missing ACK (bit 31 = 1); a receiver with ACK off also shows as no ACK."""
    for prog, frames, reason in (
            (can_program(stuffing=False), [(0x000, [0x00], {})], "stuff bit missing"),
            (can_program(gap=54), [(0x123, [0x42], {}), (0x124, [0x43], {})], "intermission bit")):
        rcv, _ = await can_session(dut, frames, program=prog)
        try:
            rcv.frames()
            err = None
        except AssertionError as e:
            err = str(e)
        assert err and reason in err, f"expected '{reason}', got {err}"
    rcv, acks = await can_session(dut, [(0x321, [0x11, 0x22], dict(crc_xor=0x0100))])
    assert rcv.errors and "CRC does not match" in rcv.errors[0], rcv.errors
    assert acks == [1 << 31], [hex(a) for a in acks]
    rcv, acks = await can_session(dut, [(0x321, [0x11, 0x22], {})], receiver_ack=False)
    assert rcv.frames() == [(0x321, 0, 2, [0x11, 0x22])] and acks == [1 << 31], (rcv.frames(), acks)


# ---- R071 (B4, measurement): listen-only CAN 2.0A receiver (ISA frozen at e1c89ef; no RTL change) ----
# Not a held-out pass: the benchmark lists CAN in the transmitter role only (adding a role is a review decision). The
# stimulus is the bench's CanSender; nothing ACKs. It measures what R070 only estimated on paper: the word count of a
# receiver that destuffs on the chip, and the rate tolerance of hard sync on SOF alone (no resync).

CANRX_CFG = dict(base=0, count=1, out_base=0, out_count=1, shift_right=True, in_base=1, in_right=True, jmp_pin=0,
                 clkdiv=16)


def canrx_program(hold: int = 24):
    """Listen-only CAN receiver, 31 instructions, CLKDIV = 16 (30 ticks per bit). WAIT for SOF, then sample every bit
    at its middle by IN PINS (into the ISR, pushed every 32 bits, X counting) and read it again by JMP PIN to pick the
    next copy of the bit code (L1: the last bit was 1, L0: it was 0); Y counts the run. On the 5th equal bit the next
    sample is the stuff bit: not stored; if it equals the run, that is 6 equal bits: after the CRC this happens in the
    recessive delimiter / ACK / EOF, so it ends the frame. END pushes the partial ISR, then X (the partial word holds
    31 - X bits, at the top), and waits for the next SOF. Every path from one sample to the next is 30 ticks; no
    resync after SOF."""
    h = hold
    return [
        set_(X, 31),                            # 0 START
        wait(1, 0),                             # 1: bus recessive
        wait(0, 0, delay=14),                   # 2: SOF edge, then to its middle
        in_(SRC_PINS, 1),                       # 3 L1 (last bit 1): sample
        jmp(25, X_DEC),                         # 4: word not full
        push(),                                 # 5
        set_(X, 31),                            # 6
        jmp(10, PIN),                           # 7 D1: 1 = same
        set_(Y, 3),                             # 8: changed to 0
        jmp(13, delay=h - 1),                   # 9 -> L0          1+1+2+1+1+h = 30
        jmp(3, Y_DEC, delay=h),                 # 10 S1: same, run < 5 -> L1   1+1+2+1+1+h = 30
        jmp(27, PIN),                           # 11: stuff bit (its middle): 1 = 6 recessive: end
        set_(Y, 3, delay=28),                   # 12: stuff 0 ok, a new run of 1 -> L0 (1 + 29 = 30)
        in_(SRC_PINS, 1),                       # 13 L0 (last bit 0): sample
        jmp(26, X_DEC),                         # 14
        push(),                                 # 15
        set_(X, 31),                            # 16
        jmp(23, PIN),                           # 17 D0: 1 = changed
        jmp(13, Y_DEC, delay=h),                # 18: same, run < 5 -> L0
        jmp(21, PIN),                           # 19: stuff bit: 1 = ok
        jmp(27),                                # 20: 6 dominant: end (an error frame; not sent by the bench)
        set_(Y, 3),                             # 21 OK0: a new run of 1
        jmp(3, delay=27),                       # 22 -> L1                 1 + 1 + 28 = 30
        set_(Y, 3),                             # 23 C0: changed to 1
        jmp(3, delay=h - 1),                    # 24 -> L1
        jmp(7, delay=1),                        # 25 P1: as PUSH + SET X (2 ticks)
        jmp(17, delay=1),                       # 26 P0
        push(),                                 # 27 END: the partial word
        in_(SRC_X, 32),                         # 28: ISR = X (32 bits)
        push(),                                 # 29
        jmp(0),                                 # 30
    ]


async def canrx_session(dut, frames, cpb=CAN_CPB, program=None, cfg=None, tail=20, poll=100, stats=None):
    """CanSender drives RX (pin 1); the design listens. Returns the RX words read while the frames were sent.
    `program`, `cfg` and `tail` (idle bits after the last frame) default to R071's receiver; `poll` is the clocks the
    host waits between status reads (R094: 0 = as fast as its port allows); `stats`, a dict, gets "full": whether
    the host ever saw the RX FIFO full (status bit 6: the program may have stalled at PUSH)."""
    host = await reset(dut)
    bus = in_bit(dut, "uio_in", 1)
    snd = CanSender(dut.clk, bus, lambda: (int(dut.uio_in.value) >> 1) & 1, cpb=cpb)
    await load(host, program or canrx_program(), **(cfg or CANRX_CFG))
    await start(host)
    words, driven = [], []

    async def reader():
        while True:
            st = await status(host)
            if st & 0x40 and stats is not None:
                stats["full"] = True
            if st & 0x20:
                words.extend(await read_words(host, 1))
            driven.append(int(dut.uio_oe.value))
            if poll:
                await ClockCycles(dut.clk, poll)

    task = cocotb.start_soon(reader())
    await snd.idle(12)
    for ident, data, kw in frames:
        await snd.send(ident, data, **kw)
        await snd.idle(3)
    await snd.idle(tail)
    task.cancel()
    assert not any(driven), "a listen-only receiver drove a pin"
    return words


def canrx_frames(words, lengths):
    """Split the RX words into frames of known destuffed lengths (from SOF): each frame is full words, then the
    partial word and X. Returns the bit lists (all bits the program stored)."""
    out, k = [], 0
    for n in lengths:
        bits = []
        while True:
            assert k < len(words), f"missing words after {len(out)} frames"
            # a frame's words: floor(stored / 32) full words, then partial and X; stored is n + extra 1s (1-5)
            if k + 1 < len(words) and words[k + 1] <= 31 and len(bits) + (31 - words[k + 1]) >= n:
                part, x = words[k], words[k + 1]
                j = 31 - x
                bits += [(part >> (32 - j + b)) & 1 for b in range(j)]
                k += 2
                break
            bits += [(words[k] >> b) & 1 for b in range(32)]
            k += 1
        out.append(bits)
    assert k == len(words), f"{len(words) - k} spurious words"
    return out


def can_expected_bits(ident, data=(), rtr=False, dlc=None):
    body = can_frame_bits(ident, data, rtr, dlc)
    crc = can_crc15(body)
    return body + [(crc >> (14 - k)) & 1 for k in range(15)]


def canrx_check(got, frames):
    for bits, (ident, data, kw) in zip(got, frames):
        want = can_expected_bits(ident, data, **kw)
        n = len(want)
        assert bits[:n] == want, (hex(ident), bits[:n], want)
        tail = bits[n:]
        assert 1 <= len(tail) <= 5 and all(b == 1 for b in tail), (hex(ident), tail)


CANRX_FRAMES = [(0x123, [0xDE, 0xAD], {}), (0x7FF, [], {}), (0x000, [0x00] * 8, {}), (0x555, [0xFF] * 8, {}),
                (0x009, [], {}), (0x2AA, [0x01, 0x80, 0x7E, 0x3C, 0x5A], {}), (0x456, [], dict(rtr=True, dlc=4))]


@cocotb.test()
async def test_canrx_listen_only(dut):
    """R071 measurement: the listen-only receiver stores exactly SOF..CRC destuffed (then 1-5 recessive bits before it
    sees 6 and ends the frame) for R067's frames sent back to back at 480 clocks per bit, pushes nothing else, and
    never drives a pin."""
    words = await canrx_session(dut, CANRX_FRAMES)
    got = canrx_frames(words, [len(can_expected_bits(i, d, **kw)) for i, d, kw in CANRX_FRAMES])
    canrx_check(got, CANRX_FRAMES)


@cocotb.test()
async def test_canrx_rate_tolerance(dut):
    """R071 measurement: hard sync on SOF only, sampling at the middle, so a sender off by e lands the last sample of
    an n-bit frame n * e bits off the middle. The frame here (8 bytes of 0x55: 98 bits SOF..CRC, no stuff bits, about 103 samples to its end) is
    received from senders 0.5 % slow and fast and lost at 1 % (measured in R071; 0.7 % is logged). CAN allows up to
    1.58 %, so a receiver for real buses needs resync on recessive-to-dominant edges, which this program has no
    counter left for."""
    frame = [(0x2A5, [0x55] * 8, {})]
    n = [len(can_expected_bits(0x2A5, [0x55] * 8))]
    results = {}
    for e in (0.005, -0.005, 0.007, -0.007, 0.01, -0.01):
        words = await canrx_session(dut, frame, cpb=CAN_CPB * (1 + e))
        try:
            canrx_check(canrx_frames(words, n), frame)
            results[e] = True
        except AssertionError:
            results[e] = False
    dut._log.info(f"CAN RX rate tolerance (hard sync only): {results}")
    assert results[0.005] and results[-0.005], results           # measured in R071
    assert not results[0.01] and not results[-0.01], results     # the limit is seen to bite (L7)


# ---- R088 (B6): CAN 2.0A receiver that resynchronises on every recessive-to-dominant edge (ISA frozen at e1c89ef) ----
# Not a held-out pass (the benchmark lists CAN in the transmitter role only). R071's receiver uses all three of D1's
# counters (PC = last bit, Y = run, X = bits per word) and so cannot time out a search for an edge. This one gives up
# on-chip destuffing and the end-of-frame check (the host destuffs, as it already checks the CRC) and spends Y on the
# edge search: in a recessive bit it polls the bus every 2 ticks for a whole bit, and on a falling edge re-centres
# the next sample half a bit after it. It stores every wire bit (stuff bits and idle 1s included), 32 per RX word.

CANRS_T = 60   # ticks per bit: CLKDIV 8 at 480 clocks per bit (a 2-tick poll is 1/30 of a bit)
CANRS_CFG = dict(CANRX_CFG, clkdiv=CAN_CPB // CANRS_T)


def canrx_resync_program(T: int = CANRS_T):
    """Resynchronising CAN receiver, 20 instructions. SMP samples the bus by IN and decides by JMP PIN one tick
    later. A 0 waits one bit for the next sample. A 1 enters the recessive loop: Y polls the bus every 2 ticks from
    tick 6 to tick T - 2; a dominant level seen at poll t means an edge between t - 2 and t, and the next sample (the
    new dominant bit) is placed half a bit after t - 1. No edge in the whole bit: TO stores a 1 for the bit now under
    the sample point (IN Y: Y is 0xFFFF after the timeout) and polls again, so the poll covers every bit of a
    recessive run except 8 ticks per bit (TO and the word handling). Every path keeps sample-to-sample time T."""
    h, N = T // 2, (T - 8) // 2
    assert 8 + 2 * N == T
    return [
        set_(X, 31),                      # 0 START
        wait(1, 0),                       # 1: bus recessive
        wait(0, 0, delay=h - 1),          # 2: SOF edge, then to its middle
        in_(SRC_PINS, 1),                 # 3 SMP (t = 0)
        jmp(10, PIN),                     # 4: 1 -> ONE
        jmp(9, X_DEC),                    # 5: a 0: word not full
        push(),                           # 6
        set_(X, 31),                      # 7
        jmp(3, delay=T - 6),              # 8: next sample at T
        jmp(3, delay=T - 4),              # 9 PZ
        jmp(19, X_DEC),                   # 10 ONE (t = 2): word not full
        push(),                           # 11
        set_(X, 31),                      # 12
        set_(Y, N),                       # 13 (t = 5)
        jmp(16, PIN),                     # 14 POLL (t = 6 + 2k): still recessive
        jmp(3, delay=h - 3),              # 15 EDGE: sample h after the estimated edge (t - 1)
        jmp(14, Y_DEC),                   # 16 CHK
        in_(SRC_Y, 1),                    # 17 TO (t = T): a 1
        jmp(10),                          # 18
        jmp(13, delay=1),                 # 19 P1: as PUSH + SET X
    ]


def canrx_resync_decode(words):
    """Host side: the wire bits (32 per word, first bit at bit 0), then each frame from a dominant bit after idle:
    destuffed, its length from the DLC, SOF..CRC. A stuff violation raises."""
    stream = [(w >> b) & 1 for w in words for b in range(32)]
    frames, k = [], 0
    while True:
        while k < len(stream) and stream[k] == 1:
            k += 1
        if k >= len(stream):
            return frames
        out_, last, run, need = [], None, 0, None
        while need is None or len(out_) < need:
            assert k < len(stream), f"frame {len(frames)} cut short"
            b = stream[k]
            k += 1
            if run == 5:
                assert b != last, f"stuff error in frame {len(frames)}"
                last, run = b, 1
                continue
            out_.append(b)
            run, last = (run + 1 if b == last else 1), b
            if len(out_) == 19:
                dlc = int("".join(map(str, out_[15:19])), 2)
                need = 19 + (0 if out_[12] else 8 * min(dlc, 8)) + 15
        frames.append(out_)
        k += run == 5   # a stuff bit after the last CRC bit


# Six times 5 dominant bits then 5 recessive (stuff bits included): an edge only every 10 bits, the most CAN's
# stuffing allows, so the sample drifts the furthest before a resync (found by a search over frames in R088).
CANRS_GAP10 = (0x329, [0x3E, 0x83, 0xE0, 0xF8, 0x3E, 0x1F, 0x0F, 0x83], {})


def can_edge_gaps(bits):
    """The distances, in bits, between recessive-to-dominant edges (SOF included) in a frame's wire bits."""
    e = [k for k in range(len(bits)) if bits[k] == 0 and (k == 0 or bits[k - 1] == 1)]
    return [b - a for a, b in zip(e, e[1:])]


async def canrx_resync_ok(dut, frames, cpb):
    words = await canrx_session(dut, frames, cpb=cpb, program=canrx_resync_program(), cfg=CANRS_CFG, tail=40)
    try:
        got = canrx_resync_decode(words)
        assert len(got) == len(frames), (len(got), len(frames))
        for bits, (ident, data, kw) in zip(got, frames):
            assert bits == can_expected_bits(ident, data, **kw), hex(ident)
        return True
    except AssertionError:
        return False


@cocotb.test()
async def test_canrx_resync_frames(dut):
    """R088 measurement: the resynchronising receiver (20 instructions) at 480 clocks per bit stores every wire bit
    of R071's 7 frames and the worst-gap frame, sent back to back, and the host's destuffing gives each frame's SOF..CRC
    exactly; no pin is driven (checked by the session)."""
    assert len(canrx_resync_program()) == 20
    gaps = can_edge_gaps(can_wire_bits(CANRS_GAP10[0], CANRS_GAP10[1])[:-10])
    assert max(gaps) == 10 and gaps.count(10) == 6, gaps
    words = await canrx_session(dut, CANRX_FRAMES + [CANRS_GAP10], program=canrx_resync_program(), cfg=CANRS_CFG,
                                tail=40)
    got = canrx_resync_decode(words)
    assert len(got) == 8, len(got)
    for bits, (ident, data, kw) in zip(got, CANRX_FRAMES + [CANRS_GAP10]):
        assert bits == can_expected_bits(ident, data, **kw), hex(ident)


@cocotb.test()
async def test_canrx_resync_rate_tolerance(dut):
    """R088 measurement: senders off-rate against the receiver's exact clock. The offset here is the relative one,
    which CAN bounds by 2 df (Bosch, "The Configuration of the CAN Bit Timing": 2 df x 10 bits within SJW; df at most
    1.58 %), so a receiver for every legal bus must take about +-3.2 %. On the worst-gap frame (an edge every 10 bits)
    and 8 bytes of 0x55 (an edge every 2), it passes at +-3.2 % and +-4.5 % (R071's hard sync: +-0.5 %, lost at 1 %),
    and the worst-gap frame is lost at +-5 % (the limit seen to bite, L7: 10 bits x 5 % is half a bit)."""
    frames = [CANRS_GAP10, (0x2A5, [0x55] * 8, {})]
    results = {}
    for e in (0.032, -0.032, 0.045, -0.045):
        results[e] = await canrx_resync_ok(dut, frames, CAN_CPB * (1 + e))
    for e in (0.05, -0.05):
        results[e] = await canrx_resync_ok(dut, [CANRS_GAP10], CAN_CPB * (1 + e))
    dut._log.info(f"CAN RX rate tolerance (resync on every falling edge): {results}")
    assert all(results[e] for e in (0.032, -0.032, 0.045, -0.045)), results
    assert not results[0.05] and not results[-0.05], results


# ---- R094 (B7): the R088 receiver at real bit rates (CLKDIV 1, so a tick is a clock) ----

async def canrx_ceiling_run(dut, T, e):
    """R088's frames at T clocks per bit, the sender off by e; the host reads as fast as its port allows. Returns
    (frames exact, RX FIFO seen full)."""
    frames = [CANRS_GAP10, (0x2A5, [0x55] * 8, {})]
    stats = {"full": False}
    words = await canrx_session(dut, frames, cpb=T * (1 + e), program=canrx_resync_program(T),
                                cfg=dict(CANRX_CFG, clkdiv=1), tail=40, poll=0, stats=stats)
    try:
        got = canrx_resync_decode(words)
        assert len(got) == len(frames)
        for bits, (ident, data, kw) in zip(got, frames):
            assert bits == can_expected_bits(ident, data, **kw)
        return True, stats["full"]
    except AssertionError:
        return False, stats["full"]


@cocotb.test()
async def test_canrx_resync_rate_ceiling(dut):
    """R094 measurement (B7): the R088 program at CLKDIV 1 and T clocks per bit (60 is CAN's 1 Mbit/s at 60 MHz, 40
    USB low speed's 1.5 Mbit/s), at a relative offset of +-3.2 % (CAN's 2 df) and at the exact rate. It passes at
    +-3.2 % down to 20 clocks per bit; at 16 a sender 3.2 % slow is lost (the limit seen to bite, L7). The RX FIFO is
    never seen full, so the limit is timing, not the host port (two frames, about 8 RX words: the 4-deep FIFO hides
    the host's rate; sustained, the host needs about 400 clocks per word, one word per 32 bits)."""
    res = {}
    for T in (60, 40, 30, 20, 16, 12, 10):
        for e in (0.032, -0.032, 0.0):
            res[(T, e)] = await canrx_ceiling_run(dut, T, e)
    dut._log.info(f"CAN RX resync at T clocks per bit (pass, RX FIFO seen full): {res}")
    assert all(res[(T, e)][0] for T in (60, 40, 30, 20) for e in (0.032, -0.032, 0.0)), res
    assert not res[(16, 0.032)][0], res
    assert not any(full for _, full in res.values()), res

# ---- R098: 64-word program memory (Yousef, 2026-12-18; a new ISA freeze) ----

@cocotb.test()
async def test_imem_64_words(dut):
    """R098: the host writes all 64 words in one WRITE_IMEM frame, a JMP reaches words 32-63 (target bit 5 is operand
    bit 8), and the PC wraps from 63 to 0. Words 2-39 and 43-49 are traps that set pin 1; it never rises. Pins equal the
    model clock for clock. One loop is 28 clocks: pin 0 high 5, low 5, high 15, low 3."""
    trap = set_(PINS, 0x2)
    prog = [set_(PINDIRS, 0x03), jmp(40)] + [trap] * 38 + [
        set_(PINS, 1, delay=4),      # 40: 5 clocks high
        set_(PINS, 0, delay=3),      # 41: 4 clocks low
        jmp(50),                     # 42: 1 more
    ] + [trap] * 7 + [
        set_(PINS, 1, delay=2),      # 50: 3 clocks high
    ] + [nop()] * 12 + [             # 51-62: 12 more
        set_(PINS, 0),               # 63: low, then the PC wraps to 0 (2 more clocks low)
    ]
    assert len(prog) == 64 and pa.DEPTH == 64
    assert jmp(50) & 0x100 and not jmp(31) & 0x100   # bit 8 only for targets >= 32
    host = await reset(dut)
    tr = await run_and_compare(dut, host, prog, 600, count=2)
    assert not any(v & 0x2 for v, _ in tr), "a trap word ran"
    full = [n for _, n in widths(tr)[1:-1]]
    assert len(full) >= 12 and set(full) == {5, 15, 3}, full

# ---- R073 (B4): held-out MDIO station, IEEE 802.3 clause 22 (ISA frozen at e1c89ef; no RTL change) ----
# MDC on uio pin 0 (side-set), MDIO on pin 1 (OUT and SET for its value, SET PINDIRS to release it for a read, IN to
# read it). One TX word per frame, MSB first; one RX word back per frame.

MDIO_CFG = dict(base=0, count=2, out_base=1, out_count=1, shift_right=False, in_base=1, in_right=False,
                side_base=0, side_count=1)


def mdio_program(h: int = 12, preamble: int = 32, release: bool = True):
    """MDIO station, 26 instructions. MDC is `h` clocks low and `h` high (12: 2.5 MHz, the clause 22 maximum); MDIO
    changes as MDC falls (h clocks of setup, h of hold). Preamble: 32 MDC cycles with MDIO 1. Header (ST, OP, PHYAD,
    REGAD: 14 bits) from the word by OUT; then the word's next bit says write (1, which is also TA's first bit) or
    read (0). Write: TA 1, then the word's last 17 bits (TA's 0 and 16 data bits); then MDIO released and an empty
    RX word pushed (the frame is done). Read: MDIO released for TA, then 17 bits read by IN on the instruction that
    raises MDC (TA's second bit, which a PHY drives 0, and 16 data bits), pushed: bit 16 = TA, [15:0] = data.
    Negative variants: preamble (number of MDC cycles), h (half period), release=False (drives MDIO through a read)."""
    s0, s1 = dict(side=0), dict(side=1)
    return [
        set_(PINS, 0b10, **s0),                 # 0: MDIO 1, MDC 0, values first
        set_(PINDIRS, 0b11, **s0),              # 1: then drive both
        pull(**s0),                             # 2 START: one word per frame (MDC low while waiting)
        set_(PINS, 0b10, **s0),                 # 3: MDIO 1 for the preamble
        set_(PINDIRS, 0b11, **s0),              # 4: drive MDIO again (a read released it)
        set_(X, preamble - 1, **s0),            # 5
        nop(delay=h - 1, **s0),                 # 6 PRE: MDC low
        jmp(6, X_DEC, delay=h - 1, **s1),       # 7: MDC high
        set_(X, 13, **s0),                      # 8: 14 header bits
        out(PINS, 1, delay=h - 1, **s0),        # 9 HDR: MDIO = next bit as MDC falls
        jmp(9, X_DEC, delay=h - 1, **s1),       # 10
        out(X, 1, **s0),                        # 11: 1 = write (TA's first bit), 0 = read
        jmp(19, X_ZERO, **s0),                  # 12
        set_(PINS, 0b10, delay=h - 3, **s0),    # 13: write: TA 1 (low phase 1 + 1 + h - 2 = h)
        set_(X, 16, delay=h - 1, **s1),         # 14: 17 more bits
        out(PINS, 1, delay=h - 1, **s0),        # 15 WR: TA's 0, then 16 data bits
        jmp(15, X_DEC, delay=h - 1, **s1),      # 16
        set_(PINDIRS, 0b01, **s0),              # 17: release MDIO (idle)
        jmp(24, **s0),                          # 18: -> push an empty word
        set_(PINDIRS, 0b01 if release else 0b11, delay=h - 3, **s0),  # 19 READ: release MDIO for TA
        set_(X, 16, delay=h - 1, **s1),         # 20: TA's first rise
        nop(delay=h - 1, **s0),                 # 21 RD: MDC low
        in_(SRC_PINS, 1, delay=h - 2, **s1),    # 22: MDC rises; MDIO read (3 clocks old: the PHY's bit)
        jmp(21, X_DEC, **s1),                   # 23
        push(**s0),                             # 24: the frame's RX word
        jmp(2, **s0),                           # 25
    ]


def mdio_word(op, phyad, regad, data=0):
    head = (0b01 << 12) | ((0b10 if op == "read" else 0b01) << 10) | (phyad << 5) | regad
    if op == "read":
        return head << 18
    return (head << 18) | (1 << 17) | (0 << 16) | (data & 0xFFFF)


async def mdio_session(dut, frames, program=None, phy_kw=None):
    """Frames ((op, phyad, regad, data) each) one TX word at a time; one RX word back per frame (L28). Returns
    (phy, RX words)."""
    host = await reset(dut)
    line = MdioLine(dut.clk, design_oe=out_bit(dut, "uio_oe", 1), design_out=out_bit(dut, "uio_out", 1),
                    observers=[in_bit(dut, "uio_in", 1)])
    phy = MdioPhy(dut.clk, lambda: (int(dut.uio_out.value) & 1) if int(dut.uio_oe.value) & 1 else 0, line,
                  **(phy_kw or {}))
    async def guarded():   # the PHY's wire errors are returned, so a negative test can catch them
        try:
            await phy.run()
            return None
        except AssertionError as e:
            return str(e)

    lt, pt = cocotb.start_soon(line.run()), cocotb.start_soon(guarded())
    await load(host, program or mdio_program(), **MDIO_CFG)
    await start(host)
    words = []
    for op, phyad, regad, data in frames:
        while (st := await status(host)) & 0x01:
            if st & 0x20:
                words += await read_words(host, 1)
            await ClockCycles(dut.clk, 200)
        await host.transfer(pa.write_fifo(mdio_word(op, phyad, regad, data)))
    for _ in range(500):
        if len(words) == len(frames) or pt.done():
            break
        if (await status(host)) & 0x20:
            words += await read_words(host, 1)
        await ClockCycles(dut.clk, 200)
    await ClockCycles(dut.clk, 100)
    phy.stop()
    line.stop()
    err = await pt
    if err:
        raise AssertionError(err)
    assert len(words) == len(frames), f"{len(words)} RX words for {len(frames)} frames"
    return phy, words


@cocotb.test()
async def test_mdio_heldout(dut):
    """Held-out protocol MDIO from a program alone, judged by the bench PHY: writes, reads back, the read-only PHY ID,
    an unknown register (0), and a read from an absent address (0xFFFF, TA left at the pull-up: bit 16 = 1)."""
    frames = [("write", 1, 4, 0x01E1), ("read", 1, 4, 0), ("read", 1, 2, 0), ("read", 1, 3, 0),
              ("write", 1, 0, 0x8000 | 0x1200), ("read", 1, 0, 0), ("write", 1, 2, 0xBEEF), ("read", 1, 2, 0),
              ("read", 1, 21, 0), ("read", 5, 1, 0)]
    phy, words = await mdio_session(dut, frames)
    reads = [w for (op, *_), w in zip(frames, words) if op == "read"]
    assert all(w == 0 for (op, *_), w in zip(frames, words) if op == "write"), [hex(w) for w in words]
    assert reads == [0x01E1, 0x0022, 0x1622, 0x9200, 0x0022, 0x0000, 0x1FFFF], [hex(w) for w in reads]
    assert phy.log == [("write", 4, 0x01E1), ("read", 4, 0x01E1), ("read", 2, 0x0022), ("read", 3, 0x1622),
                       ("write", 0, 0x9200), ("read", 0, 0x9200), ("write", 2, 0xBEEF), ("read", 2, 0x0022),
                       ("read", 21, 0)], phy.log


@cocotb.test()
async def test_mdio_heldout_exact(dut):
    """The pins equal the reference model clock for clock for a write frame (MDIO input not used), and the hand count
    holds: 64 MDC rises (32 preamble + 14 header + 2 TA + 16 data), every MDC high phase exactly 12 clocks and every
    low phase at least 12."""
    host = await reset(dut)
    word = mdio_word("write", 1, 4, 0xA5C3)
    tr = await run_and_compare(dut, host, mdio_program(), 64 * 24 + 200, fifo=[word], **MDIO_CFG)
    mdc = widths(tr, 0)
    highs = [n for v, n in mdc if v == 1]
    lows = [n for v, n in mdc[1:-1] if v == 0]
    assert len(highs) == 64 and all(n == 12 for n in highs), highs
    assert all(n >= 12 for n in lows), lows


@cocotb.test()
async def test_mdio_heldout_negative(dut):
    """Checks seen to fail (L7): a preamble of 31 cycles, MDC half periods of 8 clocks, and a program that keeps
    driving MDIO through a read are each caught by the PHY with the right reason."""
    for prog, frames, reason in ((mdio_program(preamble=31), [("write", 1, 4, 1)], "preamble of 31"),
                                 (mdio_program(h=8), [("write", 1, 4, 1)], "minimum 10"),
                                 (mdio_program(release=False), [("read", 1, 2, 0)], "contention")):
        try:
            await mdio_session(dut, frames, program=prog)
            err = None
        except AssertionError as e:
            err = str(e)
        assert err and reason in err, f"expected '{reason}', got {err}"


@cocotb.test()
async def test_mdio_heldout_margin(dut):
    """Read margin for the PHY's output delay (L24), measured in R073: at MDC 2.5 MHz (24 clocks per cycle) a PHY that
    drives its bit up to 21 clocks after it sees MDC rise (350 ns; 802.3 allows 300 ns = 18 clocks) reads right, and
    22 reads wrong (the limit is seen to bite, L7)."""
    _, words = await mdio_session(dut, [("read", 1, 3, 0)], phy_kw=dict(out_delay=21))
    assert words == [0x1622], [hex(w) for w in words]
    _, words = await mdio_session(dut, [("read", 1, 3, 0)], phy_kw=dict(out_delay=22))
    assert words != [0x1622], [hex(w) for w in words]


# ---- R075 (B4 spare): start-up levels (L25) of the programs written after R059 ----

@cocotb.test()
async def test_startup_idle_levels_b4(dut):
    """R059's from-reset check (L25) on the B4 programs, which were written after it: from reset with no host data,
    CAN TX is recessive (1) from the first clock it is driven (a dominant pulse is a start of frame to every node) and
    MDC low (a pulse is a clock edge to the PHY). MDIO is not listed: it is driven only once a frame starts. R080 adds
    I2S: SCK low (no bit clock before there is data)."""
    bad = {}
    for name, program, cfg, idle in (("CAN 2.0A transmit", can_program(), CAN_CFG, {0: 1}),
                                      ("MDIO station", mdio_program(), MDIO_CFG, {0: 0}),
                                      ("I2S controller (R080)", i2s_program(), I2S_CFG, {0: 0})):
        faults = await startup_levels(dut, program, cfg, idle)
        if faults:
            bad[name] = faults[:3]
    assert not bad, f"start-up pulses: {bad}"


# ---- R077 (B4): held-out I2S controller, Philips format (ISA frozen at e1c89ef; no RTL change) ----
# SCK on uio pin 0 and WS on pin 1 (both side-set, so they move in the instruction that shifts data), SD on pin 2
# (OUT). One TX word per stereo frame: (left << 16) | right, sent MSB first.
from bench.protocols.i2s import I2sReceiver

I2S_CFG = dict(base=0, count=3, out_base=2, out_count=1, shift_right=False, side_base=0, side_count=2)


def i2s_program(h: int = 20, left_justified: bool = False):
    """I2S controller, 17 instructions. Every bit clock is 2h clocks: SD changes as SCK falls (an OUT with side-set
    SCK 0), SCK rises h clocks later. WS (side-set bit 1) changes with the LSB of the word before the one it selects,
    so the MSB of each word comes one bit clock after the WS change (Philips). The loop over a word's first 15 bits is
    two instructions; each word's LSB is its own pair, with WS changed; the frame's last high phase is PULL, SET X
    [h-3] and JMP, so the next word is taken after the rise that samples the last bit (a stream that ends leaves the
    last frame complete) and every bit clock is exactly 2h while the host keeps the TX FIFO from running dry; a late
    host stalls PULL with SCK high, a glitch the receiver rejects. Start (R080): the first frame is pulled before any
    SCK edge (SCK idle low, WS 1, while the FIFO is empty), then two lead bit clocks, WS 1 and WS 0, so the first left
    MSB follows a WS change like every other and the clock never starts before there is data (R077's program ran
    its lead first and then stalled, which a host that starts the engine before writing breaks).
    Negative variant: left_justified (WS changes with the MSB)."""
    assert 3 <= h <= 256
    L, R = 7, 11
    ws_l, ws_r = (0b00, 0b10) if left_justified else (0b10, 0b00)    # WS during each word's LSB slot
    return [
        set_(PINS, 0, side=0b10),                         # 0: SD 0, WS 1, SCK 0: values first (L25)
        set_(PINDIRS, 0b111, side=0b10),                  # 1: then drive all three
        pull(side=0b10),                                  # 2: the first frame, before any SCK edge
        nop(delay=h - 1, side=0b10),                      # 3: lead bit clock with WS 1
        nop(delay=h - 1, side=0b11),                      # 4
        nop(delay=h - 1, side=ws_r),                      # 5: lead bit clock with WS 0 (a right LSB's slot)
        set_(X, 14, delay=h - 1, side=ws_r | 1),          # 6
        out(PINS, 1, delay=h - 1, side=0b00),             # 7 L: left bits 15..1, WS 0
        jmp(L, X_DEC, delay=h - 1, side=0b01),            # 8
        out(PINS, 1, delay=h - 1, side=ws_l),             # 9: left LSB; WS 1 (the right word is next)
        set_(X, 14, delay=h - 1, side=ws_l | 1),          # 10
        out(PINS, 1, delay=h - 1, side=0b10),             # 11 R: right bits 15..1, WS 1
        jmp(R, X_DEC, delay=h - 1, side=0b11),            # 12
        out(PINS, 1, delay=h - 1, side=ws_r),             # 13: right LSB; WS 0 (the next left word)
        pull(side=ws_r | 1),                              # 14: SCK up (the LSB is sampled), then the next frame
        set_(X, 14, delay=h - 3, side=ws_r | 1),          # 15: high = 1 + (h - 2) + 1 = h
        jmp(L, side=ws_r | 1),                            # 16
    ]


def i2s_word(left, right):
    return ((left & 0xFFFF) << 16) | (right & 0xFFFF)


I2S_TEST_FRAMES = [(0x0000, 0xFFFF), (0x8000, 0x0001), (0x7FFF, 0x8001), (0x1234, 0xFEDC), (0x8003, 0x4006)] + \
    [((i * 0x9E37 + 0x51) & 0xFFFF, (i * 0x7F4A + 0x1C3) & 0xFFFF) for i in range(15)]


async def i2s_session(dut, frames, h=20, program=None, batch=1, preload=4, **rcv_kw):
    """Streams `frames` one TX word each, topping up the TX FIFO whenever it has room (L26: up to `batch` words per
    WRITE_FIFO frame, 4 preloaded before the start), while the bench receiver checks the wire. Returns (receiver,
    error or None)."""
    host = await reset(dut)
    bit = lambda n: (lambda: (int(dut.uio_out.value) >> n) & 1 if (int(dut.uio_oe.value) >> n) & 1 else 0)
    rcv = I2sReceiver(dut.clk, bit(0), bit(1), bit(2), **rcv_kw)

    async def guarded():
        try:
            await rcv.run()
            return None
        except AssertionError as e:
            return str(e)

    task = cocotb.start_soon(guarded())
    words = [i2s_word(lft, rgt) for lft, rgt in frames]
    await load(host, program or i2s_program(h), fifo=words[:preload], **I2S_CFG)
    words = words[preload:]
    await start(host)
    while words and not task.done():
        st = await status(host)
        room = 4 - ((st >> 2) & 7)
        if room:
            n = min(room, batch, len(words))
            await host.transfer(pa.write_fifo(*words[:n]))
            words = words[n:]
    for _ in range(400):
        if len(rcv.frames) >= len(frames) or task.done():
            break
        await ClockCycles(dut.clk, 100)
    await ClockCycles(dut.clk, 4 * h)
    rcv.stop()
    err = await task
    return rcv, err


@cocotb.test()
async def test_i2s_heldout(dut):
    """Held-out protocol I2S from a program alone, judged by the bench receiver: 20 stereo frames (extremes, sign bits,
    non-palindromic words, arithmetic sequences) streamed by the host at 40 clocks per bit clock (1.5 MHz, 46.9 kHz
    16-bit stereo), every bit clock period exactly 40 (the receiver allows 0 clocks of jitter), no wire errors."""
    rcv, err = await i2s_session(dut, I2S_TEST_FRAMES)
    assert err is None, err
    assert rcv.frames == I2S_TEST_FRAMES, [(hex(a), hex(b)) for a, b in rcv.frames]
    assert rcv.period == 40, rcv.period


@cocotb.test()
async def test_i2s_heldout_exact(dut):
    """The pins equal the reference model clock for clock for 3 preloaded frames, and the hand count holds: after the
    start, every SCK phase is exactly 20 clocks (the first low phase is the start's), 3 x 32 + 2 rises, and WS changes
    only in clocks where SCK falls."""
    host = await reset(dut)
    words = [i2s_word(*f) for f in I2S_TEST_FRAMES[:3]]
    tr = await run_and_compare(dut, host, i2s_program(20), 98 * 40 + 100, fifo=words, **I2S_CFG)
    sck = widths(tr, 0)
    assert all(n == 20 for v, n in sck[1:-1]), sck[:6]
    assert sum(1 for v, n in sck if v == 1) == 98, len(sck)
    for i in range(1, len(tr)):
        if (tr[i][0] ^ tr[i - 1][0]) & 0b10:
            assert (tr[i - 1][0] & 1) and not (tr[i][0] & 1), f"WS changed at clock {i} without SCK falling"


@cocotb.test()
async def test_i2s_heldout_negative(dut):
    """Checks seen to fail (L7): a left-justified variant (WS changes with the MSB) raises nothing on the wire but
    decodes every word wrong; and a host that cannot keep up (the TX FIFO runs dry) stalls PULL with SCK high, which the
    receiver rejects as a stalled stream (h = 3: 384 clocks per frame against the host's
    one word per frame plus a status poll, about 408)."""
    rcv, err = await i2s_session(dut, I2S_TEST_FRAMES[:6], program=i2s_program(20, left_justified=True))
    assert err is None and rcv.frames and rcv.frames != I2S_TEST_FRAMES[:len(rcv.frames)], (err, rcv.frames)
    rcv, err = await i2s_session(dut, I2S_TEST_FRAMES, h=3)
    assert err and "stream stalled" in err, err


@cocotb.test()
async def test_i2s_heldout_host_rate(dut):
    """The fastest gap-free stream is set by the host port (L26), not the program (which runs at h = 3), measured in
    R077 over 40 frames: with one word per WRITE_FIFO frame and a status poll before each, h = 6 (384 clocks per frame,
    5 MHz bit clock, 156 kHz 16-bit stereo) streams with no gap and h = 5 (320) stalls; with up to 4 words per frame,
    h = 5 streams and h = 4 (256 clocks: exactly the port's one 32-bit word per 256 clocks, before any poll) stalls.
    Each limit is seen to bite (L7)."""
    frames = I2S_TEST_FRAMES * 2
    for batch, ok_h, bad_h in ((1, 6, 5), (4, 5, 4)):
        rcv, err = await i2s_session(dut, frames, h=ok_h, batch=batch)
        assert err is None and rcv.frames == frames, (batch, ok_h, err)
        rcv, err = await i2s_session(dut, frames, h=bad_h, batch=batch)
        assert err and "stream stalled" in err, (batch, bad_h, err)



@cocotb.test()
async def test_i2s_heldout_start_empty(dut):
    """R080: the engine started with an empty TX FIFO and the frames written afterwards streams them like a preloaded
    start: the clock waits for the first frame (R077's program ran its 2 lead bit clocks first and stalled, so the
    receiver locked to a 383-clock period and rejected the stream, 0 frames: measured before the fix)."""
    rcv, err = await i2s_session(dut, I2S_TEST_FRAMES, preload=0)
    assert err is None, err
    assert rcv.frames == I2S_TEST_FRAMES and rcv.period == 40, (len(rcv.frames), rcv.period)


# ---- R082 (B5): 1-Wire at the slave's spec corners (no program change) ----

OW_ROM_B5 = make_rom(0x28, 0x0000_00AB_CDEF)


async def ow_read_rom_ok(dut, **slave_kw):
    """Reset + Read ROM against a slave with these timings: (ok, detail). ok = presence seen and the ROM read exactly
    with a valid CRC."""
    words = [OW_RESET, ow_byte(0x33)] + [ow_byte(0xFF)] * 8
    try:
        log, rx = await onewire_run(dut, words, rom=OW_ROM_B5, slave_kw=slave_kw)
    except AssertionError as e:
        return False, str(e)
    got = [ow_rx_byte(w) for w in rx[2:10]]
    ok = ow_presence(rx[0]) and got == OW_ROM_B5 and crc8(got) == 0
    return ok, (ow_presence(rx[0]), [hex(b) for b in got])


@cocotb.test()
async def test_onewire_heldout_corners(dut):
    """B5 (R082): the 1-Wire program, unchanged, against slaves at the corners of the presence timing (the pulse
    starting 15 or 60 us after the reset pulse ends, lasting 60 or 240 us): Read ROM at each, presence seen and the
    ROM exact with a valid CRC. And the read margin, measured (L24): a slave that holds a 0 for 10 us after the
    master's edge reads right, 9 us reads every 0 as 1, so the program samples 9-10 us into the slot, 5 us inside the
    15 us the spec guarantees (the same on both designs; the limit is seen to bite, L7)."""
    for pd in (15, 60):
        for pl in (60, 240):
            ok, d = await ow_read_rom_ok(dut, presence_delay_us=pd, presence_us=pl)
            assert ok, (pd, pl, d)
    ok, d = await ow_read_rom_ok(dut, hold_us=10)
    assert ok, d
    ok, d = await ow_read_rom_ok(dut, hold_us=9)
    assert not ok, "a slave holding a 0 for only 9 us still read right"


# ---- R083 (B5): PS/2 at the keyboard's clock-rate corners (no program change) ----

PS2_CORNER_SCRIPT = [("rx",), ("rx",), ("rx",), ("tx", 0xED), ("rx",), ("tx", 0x02), ("rx",), ("tx", 0xEE), ("rx",)]


async def ps2_corner_session(dut, half_us=40, answer_us=0):
    """test_ps2_heldout's whole session against a keyboard clocking at a half period of `half_us` and answering a
    request-to-send `answer_us` late (R084); returns the session's length in us, so the caller can see the corner
    took effect."""
    from cocotb.utils import get_sim_time
    dev = Ps2Device(dut.clk, None, None, us=60, half_us=half_us, answer_us=answer_us)
    dev.send(0x1C, 0xF0, 0x1C)
    t0 = get_sim_time(unit="us")
    got = await ps2_session(dut, dev, PS2_CORNER_SCRIPT)
    took = get_sim_time(unit="us") - t0
    rx = [ps2_rx_byte(w) for t, w in zip(PS2_CORNER_SCRIPT, got) if t[0] == "rx"]
    acks = [w for t, w in zip(PS2_CORNER_SCRIPT, got) if t[0] == "tx"]
    assert rx == [0x1C, 0xF0, 0x1C, 0xFA, 0xFA, 0xEE], (half_us, [hex(b) for b in rx])
    assert acks == [0, 0, 0], (half_us, acks)
    assert dev.leds == 0x02, half_us
    assert [e for e in dev.log if e[0] == "rx"] == [("rx", 0xED), ("rx", 0x02), ("rx", 0xEE)], (half_us, dev.log)
    assert not [e for e in dev.log if e[0] == "abort"], (half_us, dev.log)
    return took


@cocotb.test()
async def test_ps2_heldout_corners(dut):
    """B5 (R083): the PS/2 program, unchanged, against keyboards at both ends of the spec's clock rate (16.7 kHz,
    a 30 us half period, and 10 kHz, 50 us): the whole held-out session (three scan codes, set LEDs, echo) at each.
    The program follows the device's clock with WAIT on its edges, so the rate should not matter. The model refuses a
    half period outside 30-50 us, so no corner just outside can be tried (L7); instead the session is seen to slow
    down with the clock, so the corner really took effect."""
    fast = await ps2_corner_session(dut, 30)
    slow = await ps2_corner_session(dut, 50)
    dut._log.info(f"PS/2 session: {fast:.0f} us at a 30 us half period, {slow:.0f} us at 50 us")
    assert slow > 1.3 * fast, (fast, slow)


# ---- R085 (B5): I2C at real bus timing against a slave at the longest data valid time (no program change) ----

I2C_SPEC_WORDS = [i2c_word(0xA0, start=True), i2c_word(0x10), i2c_word(0xDE), i2c_word(0xAD), i2c_word(0xBE, stop=True),
                  i2c_word(0xA0, start=True), i2c_word(0x10), i2c_word(0xA1, start=True),
                  i2c_word(read=True, master_ack=True), i2c_word(read=True, master_ack=True),
                  i2c_word(read=True, master_ack=False, stop=True)]
I2C_SPEC_LOG = [("start",), ("addr", 0x50, "W", True), ("write", 0x10), ("write", 0xDE), ("write", 0xAD),
                ("write", 0xBE), ("stop",),
                ("start",), ("addr", 0x50, "W", True), ("write", 0x10), ("restart",), ("addr", 0x50, "R", True),
                ("read", 0xDE, 1), ("read", 0xAD, 1), ("read", 0xBE, 0), ("stop",)]


async def i2c_spec_run(dut, half, clkdiv, **slave_kw):
    """i2c_run's session with the program's CLKDIV set (so `half` is in divided ticks) and the slave's options;
    also returns the shortest SCL low and high phases seen on the bus, in clocks."""
    host = await reset(dut)
    sda = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 0), out_bit(dut, "uio_oe", 0))],
                        observers=[in_bit(dut, "uio_in", 0)])
    scl = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 1), out_bit(dut, "uio_oe", 1))],
                        observers=[in_bit(dut, "uio_in", 1)])
    cocotb.start_soon(sda.run())
    cocotb.start_soon(scl.run())
    slave = I2cSlave(dut.clk, sda, scl, address=0x50, **slave_kw)
    await load(host, i2c_master_program(half), base=0, count=1, out_base=0, out_count=1, shift_right=False,
               in_base=0, in_right=False, side_base=1, side_count=1, side_dirs=True, clkdiv=clkdiv)

    async def serve():
        try:
            return await slave.serve(stops=2, timeout_cycles=3_000_000)
        except (AssertionError, TimeoutError) as e:
            return e

    srv = cocotb.start_soon(serve())
    runs = {0: [], 1: []}

    async def watch():
        prev, n = scl.level(), 0
        while not srv.done():
            await FallingEdge(dut.clk)
            c = scl.level()
            if c == prev:
                n += 1
            else:
                runs[prev].append(n)
                prev, n = c, 1

    cocotb.start_soon(watch())
    await start(host)
    pending, rx = list(I2C_SPEC_WORDS), []
    for _ in range(20_000):  # until every RX word is read (the slave may see the last STOP first), or it fails
        if not (pending or len(rx) < len(I2C_SPEC_WORDS)) or (srv.done() and isinstance(srv.result(), Exception)):
            break
        st = await status(host)
        if st & 0x20:
            rx += await read_words(host, 1)
        elif pending and not st & 0x01:
            await host.transfer(pa.write_fifo(pending.pop(0)))
        else:
            await ClockCycles(dut.clk, 500)
    log = await srv
    sda.stop()
    scl.stop()
    lows, highs = runs[0][1:], runs[1][1:-1]  # drop the idle high before START and the partial runs
    return log, rx, min(lows) if lows else 0, min(highs) if highs else 0


@cocotb.test()
async def test_i2c_master_spec_timing(dut):
    """B5 (R085): the I2C master program, unchanged, at real bus speeds set by CLKDIV alone: standard mode (1 us
    ticks, half = 5) and fast mode (0.25 us ticks, half = 6), against a slave whose data appears only at the spec's
    longest data valid time (t_VD;DAT 3.45 us = 207 clocks, 0.9 us = 54), without and with clock stretching. The bus
    meets the spec's t_LOW (4.7 / 1.3 us) and t_HIGH (4.0 / 0.6 us) and the transfer is exact. A slave slower than
    the master's shortest SCL low is rejected by the bench with its reason, so the corner is seen to bite (L7)."""
    for mode, clkdiv, half, vd, t_low, t_high in (("standard", 60, 5, 207, 4.7, 4.0), ("fast", 15, 6, 54, 1.3, 0.6)):
        for stretch in (0, 600):
            log, rx, low, high = await i2c_spec_run(dut, half, clkdiv, valid_delay=vd, stretch=stretch)
            tag = f"{mode} stretch {stretch}"
            dut._log.info(f"I2C {tag}: shortest SCL low {low} clocks ({low / 60:.2f} us), "
                          f"high {high} ({high / 60:.2f} us)")
            assert not isinstance(log, Exception), (tag, log)
            assert log == I2C_SPEC_LOG, (tag, log)
            assert acks(rx[:8]) == [True] * 8, (tag, [hex(w) for w in rx])
            assert bytes_of(rx[8:]) == [0xDE, 0xAD, 0xBE], (tag, [hex(w) for w in rx])
            assert low >= t_low * 60 and high >= t_high * 60, (tag, low, high)
        log, rx, low, _ = await i2c_spec_run(dut, half, clkdiv, valid_delay=low + 1)
        assert isinstance(log, AssertionError) and "before the slave's data was valid" in str(log), (mode, log)


@cocotb.test()
async def test_ps2_heldout_late_answer(dut):
    """B5 (R086): the PS/2 program, unchanged, against a keyboard that polls for a request-to-send only every 10 ms
    (the spec's longest interval, so its first clock comes up to 10 ms after the program releases CLK): the whole
    held-out session passes, and the bench checks that the program holds DATA low with CLK released all that time.
    The session is seen to take about 30 ms longer (three commands), so the corner took effect; the model refuses a
    poll over 10 ms, so no corner just outside can be tried (L7)."""
    prompt = await ps2_corner_session(dut, answer_us=0)
    late = await ps2_corner_session(dut, answer_us=10_000)
    dut._log.info(f"PS/2 session: {prompt:.0f} us answered at once, {late:.0f} us with a 10 ms poll")
    assert 29_000 <= late - prompt <= 31_000, (prompt, late)


# ---- R100 (V1): random-program differential test, RTL against the reference model ----
# Random legal 64-word programs (every opcode, reserved ones included, random delays, side-set and pin windows,
# clock divider, TX FIFO words) run on the RTL with random input pins; the pins must equal the model clock for clock
# and the RX FIFO must hold the words the model pushed. A coverage tally over all programs checks that the random
# programs reached what matters (every opcode run, every JMP condition taken and not taken, each stall, words
# 32-63, the wrap from 63 to 0), so a passing run cannot be a run of programs that stall at once.
# PIO_RANDOM_PROGRAMS (default 40) and PIO_RANDOM_SEED (default 100) choose the programs.

import os
import random


class CoverEngine(pa.Engine):
    """Reference model that tallies what each executed or stalled instruction did, into `cov` (a shared set)."""

    def __init__(self, program, cov, **kw):
        self.cov = cov
        super().__init__(program, **kw)

    def step(self):
        t, pc, delay = self.t, self.pc, self.delay
        super().step()
        if t % self.div or delay:
            return
        w = self.imem[pc]
        op, arg = w >> 20, w & 0x3FF
        if self.pc == pc and self.delay == 0 and op in (pa.OP_PULL, pa.OP_PUSH, pa.OP_WAIT):
            self.cov.add(("stall", op))
            return
        self.cov.add(("op", min(op, 7)))
        if pc >= 32:
            self.cov.add("high")
        if pc == pa.DEPTH - 1 and self.pc == 0 and not (op == pa.OP_JMP):
            self.cov.add("wrap")
        if op == pa.OP_JMP:
            target = ((arg >> 8) & 1) << 5 | (arg & 0x1F)
            taken = self.pc == target and target != (pc + 1) % pa.DEPTH
            fell = self.pc == (pc + 1) % pa.DEPTH and target != self.pc
            if taken or fell:
                self.cov.add(("jmp", (arg >> 5) & 7, taken))


def random_program(rng):
    """64 random words; word 0 drives every SET pin (so the first pin change aligns RTL and model)."""
    def opt():
        d = rng.choice([0] * 14 + [rng.randrange(1, 8) for _ in range(5)] + [rng.randrange(8, 40)])
        return dict(delay=d, side=rng.randrange(4))

    def word():
        k = rng.randrange(100)
        if k < 22:
            return jmp(rng.randrange(pa.DEPTH), rng.randrange(8), **opt())
        if k < 44:
            return set_(rng.randrange(4), rng.randrange(256), **opt())
        if k < 50:
            return pull(**opt())
        if k < 62:
            return out(rng.randrange(8), rng.randrange(1, 33), **opt())
        if k < 76:
            return in_(rng.randrange(8), rng.randrange(1, 33), **opt())
        if k < 84:
            return push(**opt())
        if k < 94:
            return wait(rng.randrange(2), rng.randrange(8), **opt())
        return nop(op=rng.randrange(7, 16), **opt())

    return [set_(PINDIRS, 0xFF, side=3)] + [word() for _ in range(pa.DEPTH - 1)]


def random_config(rng):
    return dict(base=rng.randrange(8), count=rng.randrange(1, 9), out_base=rng.randrange(8),
                out_count=rng.randrange(1, 9), shift_right=rng.random() < 0.5, in_base=rng.randrange(8),
                in_right=rng.random() < 0.5, side_base=rng.randrange(8), side_count=rng.randrange(3),
                side_dirs=rng.random() < 0.3, jmp_pin=rng.randrange(8), clkdiv=rng.choice([0, 0, 0, 1, 2, 3]),
                fifo=tuple(rng.getrandbits(32) for _ in range(rng.randrange(5))))


def random_stimulus(rng, n):
    """Input pins that hold each random value for 1-24 clocks."""
    s = []
    while len(s) < n:
        s += [rng.randrange(256)] * rng.randrange(1, 25)
    return s[:n]


async def random_differential(dut, host, prog, cfg, stim, cycles, cov):
    """Run one random program on the RTL from a fresh reset, with `stim[i]` on uio_in from falling edge i of the
    capture on. Returns a description of the first mismatch, or None."""
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 3)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)
    await load(host, prog, **cfg)
    before = pins(dut)

    async def drive_and_capture(n):
        tr = []
        for i in range(n):
            await FallingEdge(dut.clk)
            tr.append(pins(dut))
            dut.uio_in.value = stim[i]
        return tr

    cap = cocotb.start_soon(drive_and_capture(cycles + 200))
    await start(host)
    rtl = await cap
    await host.transfer(pa.write_reg(0, 0))  # stop, then read what it pushed
    got = []
    while await status(host) & 0x20:
        got += await read_words(host, 1)
    dut.uio_in.value = 0
    r0 = first_change(rtl)
    if r0 >= 200:
        return f"pins never changed within 200 clocks ({r0})"
    # Word 0 (SET PINDIRS, every SET pin) changes the pins in the model's first step: m0 = 1. A value written at
    # capture falling edge i is seen by the engine 3 clocks later (R010's loopback: 1 to the flop, 2 synchroniser).
    m0 = 1
    eng = CoverEngine(prog, cov, pins_in=lambda t: stim[t + r0 - m0 - 2] if 0 <= t + r0 - m0 - 2 < len(stim) else 0,
                      **cfg)
    eng.pins_out, eng.pins_oe = before
    ref = [before]
    for _ in range(cycles):
        eng.step()
        ref.append((eng.pins_out, eng.pins_oe))
    assert first_change(ref) == m0
    for i in range(cycles):
        if rtl[r0 + i] != ref[m0 + i]:
            return f"clock {i}: RTL out/oe {rtl[r0 + i]} != model {ref[m0 + i]}"
    if got[:len(eng.rx)] != eng.rx:
        return f"RX FIFO: RTL {[hex(w) for w in got]} model {[hex(w) for w in eng.rx]}"
    return None


@cocotb.test()
async def test_random_programs_differential(dut):
    """V1 (R100): random 64-word programs with random configuration and input pins; the RTL equals the model clock
    for clock on every program, the RX FIFO holds what the model pushed, and the programs covered every opcode, every
    JMP condition both ways, the three stalls, words 32-63 and the wrap from 63 to 0."""
    n = int(os.environ.get("PIO_RANDOM_PROGRAMS", "40"))
    seed = int(os.environ.get("PIO_RANDOM_SEED", "100"))
    rng = random.Random(seed)
    host = await reset(dut)
    cov, cycles, bad = set(), 600, []
    for k in range(n):
        prog, cfg = random_program(rng), random_config(rng)
        stim = random_stimulus(rng, cycles + 200)
        err = await random_differential(dut, host, prog, cfg, stim, cycles, cov)
        if err:
            bad.append((k, err))
            dut._log.error(f"seed {seed} program {k}: {err}; cfg {cfg}; program {[hex(w) for w in prog]}")
    need = ({("op", op) for op in range(8)} | {("stall", op) for op in (pa.OP_PULL, pa.OP_PUSH, pa.OP_WAIT)}
            | {("jmp", c, tk) for c in range(6) for tk in (True, False) if not (c == ALWAYS_ and not tk)}
            | {("jmp", c, False) for c in (6, 7)} | {"high", "wrap"})
    dut._log.info(f"{n} random programs (seed {seed}), {len(bad)} mismatches; coverage missing: {need - cov}")
    assert not bad, f"{len(bad)} of {n} programs differ; first: {bad[0]}"
    assert need <= cov, f"coverage missing: {need - cov}"


ALWAYS_ = pa.ALWAYS


def ignored_bits(w):
    """The operand bits of word w that the datasheet calls ignored: JMP [9]; OUT and IN [9:8]; WAIT [9:8] and [6:3];
    all ten of PULL, PUSH and the no-ops; none of SET."""
    op = w >> 20
    return {pa.OP_JMP: 0x200, pa.OP_SET: 0, pa.OP_OUT: 0x300, pa.OP_IN: 0x300, pa.OP_WAIT: 0x378}.get(op, 0x3FF)


@cocotb.test()
async def test_random_ignored_bits(dut):
    """R185: a raw word (.word, or a host that builds words itself) can set operand bits no mnemonic sets. Random
    programs with random values in those bits: the RTL equals the model clock for clock, and the model gives the trace
    and RX words of the same program with the bits at 0, so they really are ignored."""
    rng = random.Random(185)
    host = await reset(dut)
    cov, cycles, hit = set(), 600, set()
    for k in range(20):
        clean, cfg = random_program(rng), random_config(rng)
        raw = [w | (rng.getrandbits(10) & ignored_bits(w)) for w in clean]
        stim = random_stimulus(rng, cycles + 200)
        err = await random_differential(dut, host, raw, cfg, stim, cycles, cov)
        assert err is None, (k, err)
        a, b = (pa.Engine(p, pins_in=lambda t: stim[t] if t < len(stim) else 0, **cfg) for p in (raw, clean))
        for t in range(cycles):
            pc = a.pc
            a.step(), b.step()
            assert (a.pins_out, a.pins_oe, a.rx) == (b.pins_out, b.pins_oe, b.rx), (k, t)
            if raw[pc] != clean[pc]:
                hit.add(raw[pc] >> 20)
    assert {pa.OP_JMP, pa.OP_PULL, pa.OP_OUT, pa.OP_IN, pa.OP_PUSH, pa.OP_WAIT} <= hit, hit


@cocotb.test()
async def test_host_port_shortest_timing(dut):
    """R185: the host-port times the datasheet gives, at their limits: SCK 4 clocks low and 4 high, CS_N low 4 clocks
    before the first SCK rise, high again 4 clocks after the last one, and high for 4 clocks between frames; MISO is
    right 3 clocks after the SCK (or CS_N) edge that changes it. Read a clock earlier, it is seen to be wrong."""
    await reset(dut)
    sck, mosi, cs = (in_bit(dut, "ui_in", i) for i in range(3))
    miso = out_bit(dut, "uo_out", 0)

    async def frame(data, read_after):
        got, bits = [], [(b >> i) & 1 for b in data for i in range(7, -1, -1)]
        cs(0)
        for b in bits:   # the clock is low here, CS_N or SCK having just fallen
            mosi(b)
            await ClockCycles(dut.clk, read_after, rising=False)
            got.append(miso())
            await ClockCycles(dut.clk, 4 - read_after, rising=False)
            sck(1)
            await ClockCycles(dut.clk, 4, rising=False)
            sck(0)
        cs(1)
        await ClockCycles(dut.clk, 4, rising=False)
        return [int("".join(map(str, got[i:i + 8])), 2) for i in range(0, len(got), 8)]

    async def session(read_after):
        words = [0xA5C30F96, 0x5A3CF069, 0x80000001]
        await FallingEdge(dut.clk)
        for f in (pa.write_reg(0, 0), pa.write_imem(ECHO), pa.write_reg(1, 0x80, 0x80, 3, 0, 0, 0, 0, 0), pa.write_reg(0, 1),
                  pa.write_fifo(*words)):
            await frame(f, read_after)
        await ClockCycles(dut.clk, 100, rising=False)
        st = (await frame([0x00], read_after))[0]
        back = await frame(pa.read_fifo(3), read_after)
        return st == 0xA2 and back[0] == 0xA2 and pa.words_from_read(back) == words

    assert await session(3)
    assert not await session(2), "MISO is already right 2 clocks after the edge: the datasheet's 3 is not the limit"


FLUSH = [in_(SRC_ZEROS, 32), pull(), jmp(1)]   # the datasheet's program that empties the TX FIFO and the ISR


async def flush(dut, host):
    """The datasheet's "Emptying the FIFOs without a reset", frame by frame."""
    await host.transfer(pa.write_reg(0, 0))
    await host.transfer(pa.write_reg(5, 0))
    await host.transfer(pa.write_imem(FLUSH))
    await host.transfer(pa.write_reg(0, 1))
    while not await status(host) & 0x02:
        pass
    await host.transfer(pa.write_reg(0, 0))
    while await status(host) & 0x20:
        await read_words(host, 1)


@cocotb.test()
async def test_flush_without_reset(dut):
    """R185: the datasheet's way to empty the FIFOs: a program with side-set stopped with 4 words in each FIFO and bits
    in the ISR; after the flush both FIFOs and the ISR are empty and no pin has moved. Its frames are the ones shown."""
    path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "docs", "info.md")
    with open(path, encoding="utf-8") as f:
        doc = f.read()
    for fr in (pa.write_reg(5, 0), pa.write_imem(FLUSH)):
        assert "`" + " ".join(f"{b:02x}" for b in fr) + "`" in doc
    host = await reset(dut)
    prog = [set_(PINDIRS, 0xFF, side=1), set_(PINS, 0xA4, side=1), pull(side=1), out(X, 16, side=1), in_(SRC_X, 16, side=1),
            push(side=1), jmp(2, side=1)]
    await load(host, prog, side_count=1)
    await start(host)
    for k in range(9):    # 4 end in the RX FIFO, one is held at PUSH in the ISR, 4 stay in the TX FIFO
        await host.transfer(pa.write_fifo(0x1111 * (k + 1)))
        await ClockCycles(dut.clk, 60)
    assert await status(host) == 0x80 | 0x40 | 0x20 | 4 << 2 | 1
    seen, before = set(), pins(dut)
    assert before == (0xA5, 0xFF)

    async def watch():
        while True:
            await FallingEdge(dut.clk)
            seen.add(pins(dut))
    w = cocotb.start_soon(watch())
    await flush(dut, host)
    assert await status(host) == 0x02 and seen == {before}, (hex(await status(host)), seen)
    w.cancel()
    await load(host, [push(), jmp(1)])   # the ISR, seen from outside
    await start(host)
    await ClockCycles(dut.clk, 20)
    assert await status(host) & 0x60 == 0x20 and await read_words(host, 1) == [0]


@cocotb.test()
async def test_uart_rx_from_datasheet_alone(dut):
    """R185: a 9600-baud receiver on pin 3 written, and encoded by hand, by a reader who had only the datasheet. The words
    and registers are theirs, unchanged. It receives every byte from senders 2 % fast to 2 % slow, and each bit is sampled
    where they worked out from the text: the level at the pin 9350 + 6250 k clocks after the start edge, plus 0 to 25."""
    words = [0x100100, 0x600080, 0x67B000, 0x0000A2, 0x1F8207, 0x4F8001, 0x000045, 0x0000A9, 0x000001, 0x400078, 0x500000,
             0x000001]
    regs = [0x13, 0x13, 0x03, 0x03, 0x00, 0x00, 0x19, 0x00]
    for cpb in (6125, 6250, 6375):
        host = await reset(dut)
        src = UartSource(dut.clk, in_bit(dut, "uio_in", 3), cpb)
        for fr in (pa.write_reg(0, 0), pa.write_imem(words), pa.write_reg(1, *regs), pa.write_reg(0, 1)):
            await host.transfer(fr)
        await ClockCycles(dut.clk, 100)
        for b in (0x55, 0x00, 0xFF, 0xC1):
            await src.send(b)
        await ClockCycles(dut.clk, 100)
        assert await read_words(host, 4) == [0x55, 0x00, 0xFF, 0xC1], cpb
    # sample times, on the model (equal to the RTL): the line is 1 only in clock `at` after the start edge at the pin
    for phase in (0, 7, 24):
        for k in (0, 7):
            got = []
            for at in range(9340 + 6250 * k, 9385 + 6250 * k):
                edge = 5000 + phase
                # start bit and data all 0 but for that clock, then the stop bit
                wire = lambda t: 0 if edge <= t < edge + 9 * 6250 and t != edge + at else 8
                eng = pa.Engine(words, base=3, count=1, out_base=3, out_count=1, in_base=3, clkdiv=25, pins_in=lambda t: wire(t - 2))
                for _ in range(edge + 62500):
                    eng.step()
                if eng.rx and eng.rx[0] == 1 << k:
                    got.append(at)
            assert len(got) == 1 and 9350 + 6250 * k <= got[0] <= 9375 + 6250 * k, (phase, k, got)


@cocotb.test()
async def test_info_md_encoding(dut):
    """R185: the datasheet's encoding tables are the encoder's: every code with a name, the ignored bits, and each
    example word (assembled and disassembled)."""
    import re
    path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "docs", "info.md")
    with open(path, encoding="utf-8") as f:
        sec = f.read().split("### Encoding\n", 1)[1].split("\n### ", 1)[0]
    rows = {m[0]: m[1] for m in re.findall(r"^\| (\d) [A-Z]+ \| (.*) \|$", sec, re.M)}
    codes = lambda op: {name: int(c) for c, name in re.findall(r"(\d) `([^`]+)`", rows[str(op)])}
    assert codes(pa.OP_JMP) == {"always": pa.ALWAYS, **pa._JMP_CONDS}
    assert codes(pa.OP_SET) == pa._SET_DESTS
    assert codes(pa.OP_OUT) == pa._OUT_DESTS
    assert codes(pa.OP_IN) == pa._IN_SRCS
    for op in range(7):
        said = 0
        for hi, lo in re.findall(r"\[(\d)(?::(\d))?\]", rows[str(op)].split("ignored:")[1] if "ignored:" in rows[str(op)] else ""):
            lo = int(lo or hi)
            said |= ((1 << (int(hi) - lo + 1)) - 1) << lo
        assert said == ignored_bits(op << 20), (op, hex(said))
    examples = re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{6})` \|", sec, re.M)
    assert len(examples) >= 8 and {int(w, 16) >> 20 for _, w in examples} >= set(range(7)), examples
    for text, word in examples:
        assert pa.assemble_text(text)[0] == [int(word, 16)], (text, word)
        assert pa.assemble_text(pa.disassemble_word(int(word, 16)))[0] == [int(word, 16)]


# ---- V1 (R101): random host-port frame sequences against a transaction-level model ----
# The engine runs an echo program (each TX word goes, unchanged, into the RX FIFO), so the TX FIFO, the engine and
# the RX FIFO form one queue of up to 9 words (4 + 1 held at a stalled PUSH + 4). Frames are random: TX writes
# (also while full, and cut short mid-word), RX reads (also while empty, and cut short mid-word), register writes
# (stop, restart, clock divider), program-memory writes while running, and unknown commands. Every frame's status
# byte, every MISO byte and every RX word must equal the model's. PIO_HOST_FRAMES (default 300) and PIO_HOST_SEED
# (default 101) choose the sequence.

ECHO = [pull(), out(X, 16), in_(SRC_X, 16), out(X, 16), in_(SRC_X, 16), push(), jmp(0)]  # X is 16 bits


class HostPortModel:
    """TX FIFO -> echo engine (holds at most one word, at its stalled PUSH) -> RX FIFO, settled between host bytes:
    the engine moves a word in well under 100 clocks and the host takes about 256 per word."""

    def __init__(self):
        self.tx, self.eng, self.rx, self.running = [], [], [], False

    def settle(self):
        while self.running:
            if self.eng and len(self.rx) < 4:
                self.rx.append(self.eng.pop())
            elif not self.eng and self.tx:
                self.eng.append(self.tx.pop(0))
            else:
                return

    def status(self):
        t, r = len(self.tx), len(self.rx)
        return (int(self.running) << 7) | (int(r == 4) << 6) | (int(r > 0) << 5) | (t << 2) | (int(t == 0) << 1) | int(t == 4)

    def write(self, word, cov):
        if len(self.tx) < 4:
            self.tx.append(word)
        else:
            cov.add("tx dropped while full")
        self.settle()

    def read(self, cov):
        if not self.rx:
            cov.add("rx read while empty")
            return 0
        w = self.rx.pop(0)
        self.settle()
        return w

    def ctrl(self, run, cov):
        if self.running and not run:
            if self.eng:
                cov.add("stop with a word at PUSH")
            self.eng = []  # a restart begins at PC 0 with PULL: the word left in the ISR is lost
        if run and not self.running:
            cov.add("restart")
        self.running = run
        self.settle()


def random_host_frame(rng, m):
    """One random frame: (kind, MOSI bytes, extra) where extra describes what the model must do."""
    k = rng.randrange(100)
    if k < 30:  # TX words, sometimes cut short
        n = rng.randrange(0, 7)
        words = [rng.getrandbits(32) for _ in range(n)]
        b = pa.write_fifo(*words)
        cut = rng.randrange(1, 4) if rng.random() < 0.25 else 0
        if cut:
            b += [rng.randrange(256) for _ in range(cut)]
        return "tx", b, words
    if k < 60:  # RX words, sometimes cut short
        nbytes = 4 * rng.randrange(0, 6) + (rng.randrange(1, 4) if rng.random() < 0.25 else 0)
        return "rx", [0x04] + [rng.randrange(256) for _ in range(nbytes)], nbytes
    if k < 72:  # registers: ctrl, clock divider and the rest (shiftcfg must stay 3 for the echo)
        idx = 0 if rng.random() < 0.4 else rng.randrange(1, 12)
        vals = []
        for i in range(idx, idx + rng.randrange(1 if idx == 0 else 0, 10)):
            vals.append({0: rng.choice([0, 1]), 3: 3, 7: rng.randrange(0, 7), 8: 0}.get(i, rng.randrange(256)))
        return "reg", pa.write_reg(idx, *vals), (idx, vals)
    if k < 84:  # program memory while running: random words at 7-63, or the echo program itself again
        if rng.random() < 0.3:
            b = pa.write_imem(ECHO, 0)
        else:
            a = rng.randrange(len(ECHO), 64)
            n = rng.randrange(0, 64 - a + 1)
            b = pa.write_imem([rng.getrandbits(24) for _ in range(n)], a)
            b[1] |= rng.choice([0, 0x40, 0x80, 0xC0])  # the port keeps the low 6 address bits
        if rng.random() < 0.25:
            b += [rng.randrange(256) for _ in range(rng.randrange(1, 3))]  # a partial word is not written
        return "imem", b, None
    cmd = rng.choice([0x00, 0x05, 0x06, 0x7F, 0x80, 0xFF, rng.randrange(5, 256)])
    return "junk", [cmd] + [rng.randrange(256) for _ in range(rng.randrange(0, 9))], None


def word_bytes(w):
    return [(w >> 24) & 0xFF, (w >> 16) & 0xFF, (w >> 8) & 0xFF, w & 0xFF]


@cocotb.test()
async def test_random_host_frames(dut):
    """V1 (R101): random host-port frame sequences (TX writes while full, RX reads while empty, frames cut mid-word,
    stop and restart, clock divider, program-memory writes while running, unknown commands); every status byte, MISO
    byte and RX word equals a transaction-level model of the port, the FIFOs and an echo program."""
    n = int(os.environ.get("PIO_HOST_FRAMES", "300"))
    seed = int(os.environ.get("PIO_HOST_SEED", "101"))
    rng = random.Random(seed)
    host = await reset(dut)
    m, cov = HostPortModel(), set()
    await load(host, ECHO)
    await start(host)
    m.ctrl(True, cov)
    cov.discard("restart")
    for f in range(n):
        kind, mosi, extra = random_host_frame(rng, m)
        host.half = rng.randrange(4, 7)  # host SCK at clk/8 to clk/12
        st = m.status()
        cov.add(("status", st & 0x41, st & 0x03))
        exp = [st] + [0] * (len(mosi) - 1)
        if kind == "tx":
            for w in extra:
                m.write(w, cov)
            if (len(mosi) - 1) % 4:
                cov.add("tx word cut short")
        elif kind == "rx":
            nbytes = extra
            for i in range(0, nbytes, 4):
                exp[1 + i:1 + min(i + 4, nbytes)] = word_bytes(m.read(cov))[:min(4, nbytes - i)]
            if nbytes % 4:
                cov.add("rx word cut short")
        elif kind == "reg":
            idx, vals = extra
            if idx == 0 and vals:
                m.ctrl(bool(vals[0]), cov)
            if m.running and vals:
                cov.add("reg write while running")
        elif kind == "imem":
            if m.running and len(mosi) >= 5:
                cov.add("imem write while running")
        else:
            cov.add("unknown command")
        got = await host.transfer(mosi)
        assert got == exp, (f"seed {seed} frame {f} ({kind}, {[hex(b) for b in mosi]}): MISO {[hex(b) for b in got]}"
                            f" != model {[hex(b) for b in exp]}")
        await ClockCycles(dut.clk, rng.randrange(100, 160))
    # Drain: restart if stopped, then everything still queued must come out in order.
    if not m.running:
        await start(host)
        m.ctrl(True, cov)
    await ClockCycles(dut.clk, 200)
    left = len(m.tx) + len(m.eng) + len(m.rx)
    got = await read_words(host, left + 1)
    exp = [m.read(cov) for _ in range(left + 1)]
    assert got == exp, f"drain: RTL {[hex(w) for w in got]} model {[hex(w) for w in exp]}"
    need = {"tx dropped while full", "rx read while empty", "tx word cut short", "rx word cut short",
            "stop with a word at PUSH", "restart", "reg write while running", "imem write while running",
            "unknown command", ("status", 0x41, 0x01)}
    dut._log.info(f"{n} random host frames (seed {seed}): all matched; coverage missing: {need - cov}")
    assert need <= cov, f"coverage missing: {need - cov}"


@cocotb.test()
async def test_read_empty_push_race(dut):
    """V1 (R101): a host read that found the RX FIFO empty returns 0 and pops nothing, even when the engine pushes a
    word in the clocks between the load and the host's first SCK edge; the word comes out in the next read. The
    engine's push time is swept across the read frame's first word one clock at a time."""
    host = await reset(dut)
    w = 0xFFFF0000  # IN of X = 0xFFFF after the countdown, shifted right into the ISR
    seen = set()
    for d in range(0, 160):
        prog = [set_(X, d), jmp(1, X_DEC), in_(SRC_X, 16), push(), jmp(4)]
        await load(host, prog)
        while (await status(host)) & 0x20:  # empty the RX FIFO left by the previous run
            await read_words(host, 1)
        await start(host)
        first = await read_words(host, 1)
        await ClockCycles(dut.clk, 400)
        second = await read_words(host, 1)
        got = first + second
        assert sorted(got) == [0, w], f"push after {d}: reads {[hex(v) for v in got]} (the word must come out once)"
        seen.add(tuple(got))
    assert seen == {(w, 0), (0, w)}, f"the sweep must cross the load point: {seen}"


# ---- P1 (R103): full CAN 2.0A receiver on D1 within the frozen ISA (destuff, resync and ACK), 53 of 64 words ----
# R089 counted that a receiver doing all three needs a third counter. This one keeps the timeout counter out: after a
# recessive sample the edge search is an unrolled chain of 7 polls (JMP tests only "pin = 1", so each poll is two
# words: JMP PIN to the next poll, and a fall-through JMP to EDGE). PC = the last bit (code copies Z: last 0, O and the
# chain: last 1), Y = the run (0-copy: SET Y 3 and JMP Y-- as R071; 1-copy: SET Y 4, Y-- per equal 1, Y == 0 = a
# stuff 0 is due), X = the bits left in the chunk (destuffed). Chunks: SOF..DLC is SET X 18; then one TX word per
# chunk, n - 1 (2 <= n <= 32), the first one (8 bits) queued before the frame so the host has 8 bit times to read
# chunk 1 and queue the rest from the DLC; a word 0 after the chunk that ends at the CRC delimiter means "ACK next".
# Each chunk is one RX word, its bits at the top (IN shifts right). The ACK is side-set on pin 0's direction (pin 0
# is TX, open drain: its value stays 0). Not checked: the CRC (no XOR on D1: it ACKs a corrupt frame), error frames
# (6 equal bits jump back to START; the host's queued chunk words are then out of step).
# R103 is the listing and a model check only; R104 runs it on the RTL.

CANFULL_T, CANFULL_S, CANFULL_NP = 60, 8, 7   # ticks per bit (CLKDIV 8 at 480 clocks), poll spacing, polls
CANFULL_CFG = dict(base=0, count=1, out_base=0, out_count=1, shift_right=True, in_base=1, in_right=True, jmp_pin=0,
                   clkdiv=CAN_CPB // CANFULL_T, side_base=0, side_count=1, side_dirs=True)


def assemble(items):
    """Labels (strings) and words (functions of the label map) -> (program, labels)."""
    addr, labels = 0, {}
    for it in items:
        if isinstance(it, str):
            labels[it] = addr
        else:
            addr += 1
    return [it(labels) for it in items if not isinstance(it, str)], labels


def canrx_full_program(idle_ticks: int = 0, err_drain: bool = False, delim_check: bool = False):
    """Full CAN receiver, 53 words. Times in ticks are written relative to the sample of the bit being handled.
    `idle_ticks` > 0 (R106, 57 words): START (PC 0, where a restart and both error paths enter) first waits for the
    bus to stay recessive that long, polling every 3 ticks, so a restart or an error in the middle of a frame cannot
    take a data edge for SOF; the ACK goes to FRAME, after the wait, so back-to-back frames keep their timing.
    `err_drain` (R107, 7 more words; 64 with the idle wait): both error exits (a dominant stuff bit, 6 recessive)
    go to ERR, which pushes the word 1 (IN Y 32 replaces the ISR, so a partial chunk is dropped; with chunks of at
    most 31 bits every chunk word has bit 0 = 0, so the host can tell it apart) and then pulls TX words until the 0
    that ends a frame's list ("ACK next"), so no stale chunk length is left for the next frame; then START.
    `delim_check` (R109, with both above, still 64 words): when the CRC delimiter came by the Z path (after a 0, the
    only path where it can be dominant), ACKZ checks it is recessive before the ACK; a dominant one (a form error)
    falls through into ERR. The word comes from DRAIN's last JMP: DRAIN then ends at address 63 and falls through the
    wrap to START (address 0)."""
    T, S, NP = CANFULL_T, CANFULL_S, CANFULL_NP
    it = []
    a = it.append
    a("START")
    if idle_ticks:
        a(lambda l: set_(X, -(-idle_ticks // 3) - 1))     # (X + 1) polls, 3 ticks apart
        a("IDLE")
        a(lambda l: jmp(l["IDLE2"], PIN))
        a(lambda l: jmp(l["START"]))                      # dominant: count again
        a("IDLE2")
        a(lambda l: jmp(l["IDLE"], X_DEC, delay=1))
    a("FRAME")
    a(lambda l: set_(X, 18))                              # chunk 1: SOF..DLC, 19 bits
    a(lambda l: set_(Y, 4))                               # Y != 0: EDGE takes SOF as data
    a(lambda l: wait(1, 0))                               # bus recessive
    a(lambda l: wait(0, 0, delay=12))                     # SOF seen at w: EDGE at w + 13, as after a poll
    a("EDGE")
    a(lambda l: jmp(l["ST0"], Y_ZERO, delay=16))          # edge estimated 13 ticks ago; sample 30 after it
    a("DATA0")                                            # a data 0 after a 1
    a(lambda l: in_(SRC_PINS, 1))                         # 0: sample
    a(lambda l: set_(Y, 3))                               # 1: a run of 0s begins
    a(lambda l: jmp(l["ZC"], X_DEC))                      # 2: chunk not done
    a(lambda l: push())                                   # 3: chunk done
    a(lambda l: pull())                                   # 4: next chunk length
    a(lambda l: out(X, 32, delay=T - 6))                  # 5: -> Z at T
    a("Z")                                                # a data bit after a 0
    a(lambda l: in_(SRC_PINS, 1))                         # 0
    a(lambda l: jmp(l["ZT"], X_DEC))                      # 1
    a(lambda l: push())                                   # 2
    a(lambda l: pull())                                   # 3
    a(lambda l: out(X, 32))                               # 4
    a(lambda l: jmp(l["ACKZ" if delim_check else "ACK"], X_ZERO))   # 5: that bit was the CRC delimiter
    a("ZD")
    a(lambda l: jmp(l["ZCH"], PIN))                       # 6: 1 = changed
    a(lambda l: jmp(l["Z"], Y_DEC, delay=T - 8))          # 7: run < 5: Z at T; else the stuff bit at T
    a("SF")
    a(lambda l: jmp(l["OK1"], PIN))                       # 0: stuff bit, must be 1
    a(lambda l: jmp(l["ERR" if err_drain else "START"]))  # 6 dominant: error
    a("ZT")
    a(lambda l: jmp(l["ZD"], delay=3))                    # 2: as PUSH, PULL, OUT, JMP: ZD at 6
    a("ZC")
    a(lambda l: jmp(l["Z"], delay=T - 4))                 # 3: Z at T
    a("ZCH")
    a(lambda l: set_(Y, 4))                               # 7: changed to 1, a run of 1s begins
    a(lambda l: jmp(l["C1"], delay=5))                    # 8: C1 at 14
    a("OK1")
    a(lambda l: set_(Y, 4, delay=4))                      # 1: stuff 1 accepted, run 1: C0 at 6
    for k in range(NP):                                   # poll k at 6 + 8k ticks after a recessive sample
        a(f"C{k}")
        if k < NP - 1:
            a(lambda l, k=k: jmp(l[f"C{k + 1}"], PIN, delay=S - 1))
            a(lambda l: jmp(l["EDGE"]))                   # pin low at t_k: EDGE at t_k + 9
        else:
            a(lambda l: jmp(l["NE"], PIN, delay=4))       # 54: still recessive: NE at 59
            a(lambda l: jmp(l["EDGE"], delay=3))          # EDGE at t_k + 9
    a("NE")
    a(lambda l: jmp(l["ERR" if err_drain else "START"], Y_ZERO))   # 59: a stuff 0 was due: 6 recessive, error
    a("O")                                                # a data 1 after a 1
    a(lambda l: in_(SRC_PINS, 1, delay=3))                # 0
    a(lambda l: jmp(l["O"] + 2, Y_DEC))                   # 4: one more equal 1 (to the next word either way)
    a(lambda l: jmp(l["C0"], X_DEC))                      # 5: C0 at 6
    a(lambda l: push())                                   # 6
    a(lambda l: pull())                                   # 7
    a(lambda l: out(X, 32))                               # 8
    a(lambda l: jmp(l["ACK"], X_ZERO))                    # 9: that bit was the CRC delimiter
    a(lambda l: jmp(l["C1"], delay=3))                    # 10: C1 at 14
    a("ST0")                                              # a stuff 0 (resynced), not stored
    a(lambda l: set_(Y, 3))                               # 0
    a(lambda l: jmp(l["Z"], delay=T - 2))                 # 1: Z at T
    a("ACK")                                              # 6 (Z) or 10 (O) ticks after the delimiter's sample
    a(lambda l: jmp(l["ACK"] + 1, delay=21))              # to the delimiter's end
    a(lambda l: jmp(l["FRAME"], delay=T - 1, side=1))     # drive dominant for one bit (side-set: pin 0 driven)
    if delim_check:
        a("ACKZ")                                         # 6 ticks after the delimiter's sample
        a(lambda l: jmp(l["ACK"], PIN))                   # recessive: ACK (7 ticks after); dominant: ERR
    if err_drain:
        a("ERR")
        a(lambda l: set_(Y, 1))
        a(lambda l: in_(SRC_Y, 32))                       # ISR = 1: the error word
        a(lambda l: push())
        a("DRAIN")
        a(lambda l: pull())                               # waits for the host, side-set 0: never drives
        a(lambda l: out(X, 32))
        a(lambda l: jmp(l["DRAIN"], X_DEC))               # not yet the list's 0
        if not delim_check:
            a(lambda l: jmp(l["START"]))
    prog, labels = assemble(it)
    assert not delim_check or (err_drain and len(prog) == 64 and labels["DRAIN"] + 2 == 63), "DRAIN must end at 63"
    return prog


def canfull_chunks(ident, data=(), rtr=False, dlc=None, cap=32, **_):
    """Host: the TX words after chunk 2 (8 bits), from the DLC: n - 1 per chunk (2 <= n <= cap, cap 32, or 31 for
    R107's error word) up to the CRC delimiter, then 0 (ACK next)."""
    rest = (0 if rtr else 8 * len(data)) + 15 + 1 - 8
    words = []
    while rest:
        n = min(cap, rest)
        n -= rest - n == 1                                 # never leave a 1-bit chunk (its word would be 0)
        words.append(n - 1)
        rest -= n
    return words + [0]


def canfull_expected(ident, data=(), rtr=False, dlc=None):
    """SOF..CRC delimiter, destuffed: what the chunks hold."""
    return can_expected_bits(ident, data, rtr, dlc) + [1]


def canfull_decode(words, frames, cap=32):
    """Host: chunk words -> each frame's destuffed bits. Returns (frames' bits, words left over)."""
    out_, k = [], 0
    for ident, data, kw in frames:
        bits = []
        for n in [19, 8] + [w + 1 for w in canfull_chunks(ident, data, cap=cap, **kw)[:-1]]:
            if k >= len(words):
                return out_, []
            bits += [(words[k] >> (32 - n + b)) & 1 for b in range(n)]
            k += 1
        out_.append(bits)
    return out_, words[k:]


def canfull_model_run(frames, e=0.0, host_lat=2000, read_gap=400, program=None, cap=32):
    """The program on the reference model against a sender e off the nominal rate (CAN_CPB * (1 + e) clocks per
    bit); the chip's side-set drive is ANDed into the bus with a 3-clock loop delay. The host reads one RX word per
    `read_gap` clocks at best and, `host_lat` clocks after reading a frame's chunk 1, queues the rest of its chunks
    and the next frame's 7 (the TX FIFO holds 4). Returns (RX words, ACK seen by the sender per frame)."""
    c = CAN_CPB * (1 + e)
    segs, t0 = [], 12 * c
    for ident, data, kw in frames:
        wb = can_wire_bits(ident, data, **kw)
        segs.append((t0, wb))
        t0 += (len(wb) + 3) * c
    end = int(t0 + 20 * c)

    def sender(t):
        for s, wb in segs:
            k = int((t - s) // c)
            if t >= s and k < len(wb):
                return wb[k]
        return 1

    oe = [0] * (end + 1)
    eng = pa.Engine(program or canrx_full_program(), pins_in=lambda t: (sender(t) & (1 - (oe[max(t - 3, 0)] & 1))) << 1,
                    **CANFULL_CFG)
    pend, got, next_read, events, first, fi = [7], [], 0, [], 1, 0
    for t in range(end):
        while pend and len(eng.fifo) < pa.FIFO_DEPTH:
            eng.fifo.append(pend.pop(0))
        eng.step()
        oe[t] = eng.pins_oe
        if eng.rx and t >= next_read:
            got.append(eng.rx.pop(0))
            next_read = t + read_gap
            events.append((t, len(got)))
        while events and events[0][0] + host_lat <= t:
            _, n = events.pop(0)
            if fi < len(frames) and n == first:            # chunk 1 of frame fi: the host has the DLC
                ident, data, kw = frames[fi]
                ch = canfull_chunks(ident, data, cap=cap, **kw)
                pend += ch + [7]
                first += 2 + len(ch) - 1
                fi += 1
    acks = [oe[int(s + (len(wb) - 9 + 0.5) * c)] & 1 == 1 for s, wb in segs]   # the ACK slot is len - 9
    return got + eng.rx, acks


CANFULL_FRAMES = CANRX_FRAMES + [CANRS_GAP10]


def canfull_ok(words, acks, frames, cap=32):
    got, extra = canfull_decode(words, frames, cap)
    return (len(got) == len(frames) and not extra and all(acks)
            and all(g == canfull_expected(i, d, **kw) for g, (i, d, kw) in zip(got, frames)))


@cocotb.test()
async def test_canrx_full_model(dut):
    """P1 (R103): the full receiver is 53 of 64 words and, on the reference model, receives R071's 7 frames and the
    10-bit-gap frame back to back, every bit SOF..CRC delimiter exact and every frame ACKed in its slot, from senders
    0 and +-3.2 % off (two CAN nodes may differ by 2 df, about 3.2 %); 5 % slow is lost (the check can fail)."""
    assert len(canrx_full_program()) == 53
    for e in (0.0, 0.032, -0.032):
        words, acks = canfull_model_run(CANFULL_FRAMES, e)
        assert canfull_ok(words, acks, CANFULL_FRAMES), f"model, sender {e:+.3f}: acks {acks}"
    words, acks = canfull_model_run(CANFULL_FRAMES, 0.05)
    assert not canfull_ok(words, acks, CANFULL_FRAMES), "5 % slow should be lost"


# ---- P1 (R104): the full CAN receiver on the RTL ----
# The bus is one open-drain line (OpenDrainLine): the bench's CanSender pulls it for its dominant bits and the design
# pulls it through pin 0's direction (design_puller also fails the test if pin 0 is ever driven high). The design
# reads the line on pin 1. The host polls the status byte as fast as its port allows, reads every RX word, and as
# soon as it has read a frame's chunk 1 queues the rest of that frame's chunk words and the next frame's 7, one word
# whenever the TX FIFO is not full. No RTL change: `git diff c09d6df -- explore/pio/src` stays empty.

def canfull_chunks_from_word(w, cap=32):
    """Host (R106): the chunk words for a frame from its chunk-1 word alone (SOF..DLC at the top), as a real host
    must: RTR bit, then DLC (over 8 means 8 bytes)."""
    bits = [(w >> (13 + b)) & 1 for b in range(19)]
    rtr, dlc = bits[12], int("".join(map(str, bits[15:19])), 2)
    return canfull_chunks(0, [0] * min(dlc, 8), rtr=bool(rtr), dlc=dlc, cap=cap)


def canfull_frame_bits(ws, cap=32):
    """One frame's chunk words -> its destuffed bits."""
    sizes = [19, 8] + [w + 1 for w in canfull_chunks_from_word(ws[0], cap)[:-1]]
    assert len(ws) == len(sizes), (len(ws), sizes)
    return [b for w, n in zip(ws, sizes) for b in [(w >> (32 - n + k)) & 1 for k in range(n)]]


async def canfull_session(dut, frames, cpb=CAN_CPB, gap=3, host_delay=0, with_host=True, log=None, program=None,
                          late=None, give_up=None, cap=32):
    """Returns (RX words, ACK seen by the sender per frame). `host_delay`: clocks the host waits after reading a
    frame's chunk 1 before it queues that frame's chunk words (R105); `with_host=False`: no host at all, not even the 7
    before the first frame. `log`, a dict, gets "pulls": the clocks (from the first frame's SOF) at which the design
    pulled the line, and "slots": each frame's ACK slot as (first clock, last clock).
    R106: `program` (default R103's), `late` (the frames, counted by chunk 1s read, that `host_delay` applies to;
    None = all) and `give_up` (the safe host: when it finds it is later than `give_up` clocks after reading chunk
    1, it does not write; it stops the engine, discards the RX words, restarts it at PC 0 and queues the 7, and the
    frame is lost). With `give_up`, `log` also gets "frames" (each completed frame's words) and "aborted".
    R107: `cap` 31 (with the err_drain program): the host makes chunks of at most 31 bits, and a word with bit 0 set
    is the error word: it drops the frame's words, and if it had not read the frame's chunk 1 yet (no list queued)
    it queues 0 (the end the engine drains to) and 7; otherwise its list, still queued or on its way, ends in that
    0 and the next 7. `log` also gets "errors"."""
    host = await reset(dut)
    line = OpenDrainLine(dut.clk, pullers=[design_puller(lambda: int(dut.uio_out.value) & 1,
                                                         lambda: int(dut.uio_oe.value) & 1)],
                         observers=[in_bit(dut, "uio_in", 1)])
    lt = cocotb.start_soon(line.run())
    snd = CanSender(dut.clk, lambda b: line.pull("sender", 1 - b), line.level, cpb=cpb)
    await load(host, program or canrx_full_program(), fifo=(7,) if with_host else (), **CANFULL_CFG)
    await start(host)
    words, pend, state = [], [], dict(first=1, fi=0, stray=0, clk=0, due=[])
    pulls, done, cur, aborted, errors = [], [], [], [0], [0]

    async def safehost():
        nchunk1, need, due = 0, 0, None
        while True:
            if due and due[0] <= state["clk"]:
                if due[2]:                                 # too late: recover instead of writing
                    await host.transfer(pa.write_reg(0, 0))
                    while (await status(host)) & 0x20:
                        await read_words(host, 1)
                    await host.transfer(pa.write_reg(0, 1))
                    await host.transfer(pa.write_fifo(7))
                    cur.clear()
                    need, aborted[0] = 0, aborted[0] + 1
                else:
                    pend.extend(due[1])
                due = None
            st = await status(host)
            if st & 0x20:
                w = (await read_words(host, 1))[0]
                words.append(w)
                if cap < 32 and w & 1:                     # R107: the error word
                    errors[0] += 1
                    cur.clear()
                    if need == 0:
                        pend.extend([0, 7])
                    need = 0
                    continue
                cur.append(w)
                if need == 0:                              # chunk 1
                    ch = canfull_chunks_from_word(w, cap)
                    need = 1 + len(ch) - 1
                    d = host_delay if (late is None or nchunk1 in late) else 0
                    due = (state["clk"] + d, ch + [7], d > give_up)
                    nchunk1 += 1
                else:
                    need -= 1
                    if need == 0:
                        done.append(list(cur))
                        cur.clear()
            if pend and not st & 0x01:
                await host.transfer(pa.write_fifo(pend.pop(0)))

    async def hostloop():
        while True:
            st = await status(host)
            if st & 0x20:
                words.extend(await read_words(host, 1))
                if state["fi"] < len(frames) and len(words) == state["first"]:   # chunk 1: the host has the DLC
                    ident, data, kw = frames[state["fi"]]
                    ch = canfull_chunks(ident, data, **kw)
                    state["due"].append((state["clk"] + host_delay, ch + [7]))
                    state["first"] += 2 + len(ch) - 1
                    state["fi"] += 1
            while state["due"] and state["due"][0][0] <= state["clk"]:
                pend.extend(state["due"].pop(0)[1])
            if pend and not st & 0x01:
                await host.transfer(pa.write_fifo(pend.pop(0)))

    async def watch():
        while True:
            await FallingEdge(dut.clk)
            state["clk"] += 1
            oe = int(dut.uio_oe.value)
            if oe & ~1:
                state["stray"] += 1
            if oe & 1:
                pulls.append(state["clk"])

    ht, wt = cocotb.start_soon(safehost() if give_up is not None else hostloop()), cocotb.start_soon(watch())
    if not with_host:
        ht.cancel()
    await snd.idle(12)
    acks, slots, t0 = [], [], state["clk"]
    for ident, data, kw in frames:
        a0 = state["clk"] - t0 + (len(can_wire_bits(ident, data, **kw)) - 9) * cpb
        slots.append((int(a0), int(a0 + cpb)))
        acks.append(await snd.send(ident, data, **kw))
        await snd.idle(gap)
    await snd.idle(20)
    ht.cancel()
    wt.cancel()
    line.stop()
    await FallingEdge(dut.clk)
    assert state["stray"] == 0, "the receiver drove a pin other than pin 0's direction"
    if log is not None:
        log["pulls"], log["slots"] = [c - t0 for c in pulls], slots
        log["frames"], log["aborted"], log["errors"] = done, aborted[0], errors[0]
    while (await status(host)) & 0x20:
        words.extend(await read_words(host, 1))
    return words, acks


@cocotb.test()
async def test_canrx_full(dut):
    """P1 (R104): the 53-word full receiver on the RTL receives R071's 7 frames and the 10-bit-gap frame back to back
    from the bench's CanSender, every bit SOF..CRC delimiter exact (destuffed on the chip), no stray RX word, and
    every frame ACKed in its slot (the sender sees the bus dominant mid-slot), at the nominal rate and from senders
    3.2 % slow and fast (two CAN nodes may differ by 2 df)."""
    for e in (0.0, 0.032, -0.032):
        words, acks = await canfull_session(dut, CANFULL_FRAMES, cpb=CAN_CPB * (1 + e))
        got, extra = canfull_decode(words, CANFULL_FRAMES)
        assert len(got) == len(CANFULL_FRAMES) and not extra, f"sender {e:+.3f}: {len(got)} frames, extra {extra}"
        for g, (i, d, kw) in zip(got, CANFULL_FRAMES):
            assert g == canfull_expected(i, d, **kw), f"sender {e:+.3f}, frame {i:#x}"
        assert all(acks), f"sender {e:+.3f}: acks {acks}"


@cocotb.test()
async def test_canrx_full_limit(dut):
    """P1 (R104): the rate check can fail (L7): a sender 5 % slow is lost on the RTL, as on the model (R103)."""
    words, acks = await canfull_session(dut, CANFULL_FRAMES, cpb=CAN_CPB * 1.05)
    got, extra = canfull_decode(words, CANFULL_FRAMES)
    ok = (len(got) == len(CANFULL_FRAMES) and not extra and all(acks)
          and all(g == canfull_expected(i, d, **kw) for g, (i, d, kw) in zip(got, CANFULL_FRAMES)))
    assert not ok, "5 % slow should be lost"




def canfull_pull_runs(log):
    """The design's pulls as (first clock, length, inside an ACK slot), a pull counted inside if it lies within its
    slot widened by 700 clocks each way (the sender's rate and the receiver's resync move it)."""
    runs, cur = [], None
    for c in log["pulls"]:
        if cur and c == cur[1] + 1:
            cur[1] = c
        else:
            cur = [c, c]
            runs.append(cur)
    return [(r[0], r[1] - r[0] + 1, any(a - 700 <= r[0] and r[1] <= b + 700 for a, b in log["slots"])) for r in runs]


@cocotb.test()
async def test_canrx_full_no_host(dut):
    """P1 (R105, L25): from reset with no host at all (not even the 7 before the first frame), the receiver stores
    frame 1's chunk 1 (SOF..DLC, exact), then waits at PULL for the rest of the 8 frames: it never pulls the bus (no
    ACK, so a node with no host behind it is silent), and pushes nothing else."""
    log = {}
    words, acks = await canfull_session(dut, CANFULL_FRAMES, with_host=False, log=log)
    i, d, kw = CANFULL_FRAMES[0]
    assert len(words) == 1 and [(words[0] >> (13 + b)) & 1 for b in range(19)] == canfull_expected(i, d, **kw)[:19], \
        [hex(w) for w in words]
    assert not any(acks) and not log["pulls"], (acks, canfull_pull_runs(log))


@cocotb.test()
async def test_canrx_full_host_deadline(dut):
    """P1 (R105): the host's deadline. It must queue chunk 3's word before chunk 2 (8 bits, 3840 clocks) ends, less
    its own read time. A host answering 3000 clocks after it has read chunk 1 receives and ACKs all 8 frames; one
    answering 4000 clocks after loses frames (measured in R105: from 3400 clocks on, the engine resumes a bit late
    and its later chunk words come out of step with the frames, every later frame is lost, and most of its ACK
    pulses land outside an ACK slot)."""
    log = {}
    words, acks = await canfull_session(dut, CANFULL_FRAMES, host_delay=3000, log=log)
    assert canfull_ok(words, acks, CANFULL_FRAMES), f"host 3000 clocks late: acks {acks}"
    assert all(inside for _, _, inside in canfull_pull_runs(log)), canfull_pull_runs(log)
    log = {}
    words, acks = await canfull_session(dut, CANFULL_FRAMES, host_delay=4000, log=log)
    assert not canfull_ok(words, acks, CANFULL_FRAMES), "a host past the deadline should lose frames"
    dut._log.info(f"host 4000 clocks late: acks {acks}, pulls {canfull_pull_runs(log)}")




CANFULL_IDLE = 420   # R106: START waits 7 bit times (420 ticks) of recessive bus. Inside SOF..CRC stuffing allows at
# most 5 recessive bits in a row, so 7 is never met mid-frame; and after an ACK slot the bench leaves 11 (delimiter,
# EOF, IFS), so a restart up to the ACK slot still catches the next SOF (11 sender bits are 10.5 receiver bits at
# +4.5 %). Back-to-back frames do not pay it: the ACK goes to FRAME.


def canfull_check_safe(dut, log, acks, n, lost=(), frames=None, cap=32):
    """Every frame except `lost` received exact (in order) and ACKed, the lost ones not ACKed, no pull outside a
    slot."""
    exp = [None if k in lost else canfull_expected(i, d, **kw) for k, (i, d, kw) in enumerate((frames or CANFULL_FRAMES)[:n])]
    got = [canfull_frame_bits(f, cap) for f in log["frames"]]
    assert got == [e for k, e in enumerate(exp) if k not in lost], [exp.index(g) if g in exp else -1 for g in got]
    assert acks == [k not in lost for k in range(n)], acks
    assert all(inside for _, _, inside in canfull_pull_runs(log)), canfull_pull_runs(log)


@cocotb.test()
async def test_canrx_full_idle_start(dut):
    """P1 (R106): the 57-word variant (START waits for 7 recessive bits; the ACK skips the wait) receives the 8
    frames back to back exactly as R103's program does, on the model (0, +-3.2 %, -4.5 % received; +4 % and +5 %
    lost) and on the RTL (0 and +-3.2 %: exact, ACKed, every pull inside an ACK slot)."""
    prog = canrx_full_program(CANFULL_IDLE)
    assert len(prog) == 57
    for e, want in ((0.0, True), (0.032, True), (-0.032, True), (-0.045, True), (0.04, False), (0.05, False)):
        assert canfull_ok(*canfull_model_run(CANFULL_FRAMES, e, program=prog), CANFULL_FRAMES) == want, e
    for e in (0.0, 0.032, -0.032):
        log = {}
        words, acks = await canfull_session(dut, CANFULL_FRAMES, cpb=CAN_CPB * (1 + e), program=prog, give_up=2400,
                                            log=log)
        assert log["aborted"] == 0, e
        canfull_check_safe(dut, log, acks, len(CANFULL_FRAMES))


@cocotb.test()
async def test_canrx_full_safe_host(dut):
    """P1 (R106): a late host fails safe. The host gives up 2400 clocks after reading a frame's chunk 1 (5 bit times;
    R105 measured 3000 as still in time, 3400 as late): it does not write; it stops the engine (waiting at PULL, so
    not pulling the bus), discards the RX words, restarts it and queues the 7. Late on frame 2 by 2600, 3400 or
    12000 clocks (R106 measured 2600-4000 in steps of 200, and 12000): frame 2 lost and not ACKed, the other 7 exact
    and ACKed, no pull outside an ACK slot (R105's host: every later frame lost, pulls outside slots). At 2400 it is
    in time and all 8 come through."""
    prog = canrx_full_program(CANFULL_IDLE)
    for d, lost in ((2400, ()), (2600, (2,)), (3400, (2,)), (12000, (2,))):
        log = {}
        words, acks = await canfull_session(dut, CANFULL_FRAMES, program=prog, host_delay=d, late={2}, give_up=2400,
                                            log=log)
        assert log["aborted"] == len(lost), (d, log["aborted"])
        canfull_check_safe(dut, log, acks, len(CANFULL_FRAMES), lost)


# ---- P1 (R107): the error path fails safe (64 words) ----
# R106 left one hazard: an error exit (a dominant stuff bit, or 6 recessive bits) went to START with the host's chunk
# words for the broken frame still queued (a restart does not clear the TX FIFO), so the next frame took them as its
# chunk lengths: wrong words, and an ACK pulse outside a slot (seen at +5 %). The err_drain program tells the host
# (the word 1) and drains the stale words itself, up to the 0 that ends the frame's list. No RTL change.

CANFULL_ERR_FRAMES = (CANFULL_FRAMES[:2] + [(0x000, (), dict(stuffing=False))]       # 6 dominant in chunk 1: SF exit
                      + CANFULL_FRAMES[2:4] + [(0x555, (0x0F, 0xC1), dict(stuffing=False))]   # 6 recessive, chunk 3
                      + CANFULL_FRAMES[4:6] + [(0x2A5, (0x7E, 0x55), dict(stuffing=False))]   # 6 recessive, chunk 2
                      + CANFULL_FRAMES[6:])
CANFULL_ERR_LOST = (2, 5, 8)


@cocotb.test()
async def test_canrx_full_error_drain(dut):
    """P1 (R107): the 64-word receiver (idle wait and error drain) with the host's chunks capped at 31 bits passes
    as before on the model (0, +-3.2 %); on the RTL, 8 good frames with 3 unstuffed ones among them (one ends at the
    dominant-stuff exit before chunk 1, two at the 6-recessive exit, in chunks 2 and 3): each broken frame gives one
    error word, is not ACKed and leaves nothing stale; every good frame exact and ACKed, no pull outside a slot."""
    prog = canrx_full_program(CANFULL_IDLE, err_drain=True)
    assert len(prog) == 64
    for e in (0.0, 0.032, -0.032):
        assert canfull_ok(*canfull_model_run(CANFULL_FRAMES, e, program=prog, cap=31), CANFULL_FRAMES, 31), e
    for e in (0.0, 0.032, -0.032):
        log = {}
        words, acks = await canfull_session(dut, CANFULL_ERR_FRAMES, cpb=CAN_CPB * (1 + e), program=prog,
                                            give_up=2400, cap=31, log=log)
        assert log["aborted"] == 0 and log["errors"] == len(CANFULL_ERR_LOST), (e, log["aborted"], log["errors"])
        canfull_check_safe(dut, log, acks, len(CANFULL_ERR_FRAMES), CANFULL_ERR_LOST, CANFULL_ERR_FRAMES, cap=31)


@cocotb.test()
async def test_canrx_full_error_rate_limit(dut):
    """P1 (R107): past the rate limit the receiver loses frames, but safely: at +5 % (R106: stale words and a pull
    outside a slot) the 64-word program reports its errors and never pulls the bus outside an ACK slot."""
    prog = canrx_full_program(CANFULL_IDLE, err_drain=True)
    log = {}
    words, acks = await canfull_session(dut, CANFULL_FRAMES, cpb=CAN_CPB * 1.05, program=prog, give_up=2400, cap=31,
                                        log=log)
    runs = canfull_pull_runs(log)
    dut._log.info(f"+5 %: errors {log['errors']}, frames {len(log['frames'])}, acks {acks}, pulls {runs}")
    assert log["errors"] > 0, "the error exit should be taken at +5 %"
    assert all(inside for _, _, inside in runs), runs


# ---- P1 (R109): the spare word checks the CRC delimiter before the ACK ----
# R107's 64 words ACK whatever the Z path sampled as the CRC delimiter; a dominant delimiter is a form error, and a
# frame misread past the rate limit ends its chunk list early on a bit that may be dominant. ACKZ checks it on the Z
# path (the O path only reaches the ACK after a recessive sample), for the word DRAIN's last JMP used to take.

CANFULL_FORM_FRAMES = CANFULL_FRAMES[:3] + [(0x2A5, (0x7E, 0x55), dict(crc_delim=0))] + CANFULL_FRAMES[3:]


@cocotb.test()
async def test_canrx_full_delim_check(dut):
    """P1 (R109): the 64-word receiver with the delimiter check passes R107's checks unchanged (model at 0, +-3.2 %;
    RTL with R107's 3 unstuffed frames at 0 and +-3.2 %: one error word each, the good frames exact and ACKed, no
    pull outside a slot); and a frame whose CRC delimiter is dominant is read to its end but not ACKed: the program
    gives the error word right after its last chunk, and the next frames are exact and ACKed. A dominant delimiter
    after a 1 (it arrives as a data 0, on a path with no ACK check and no word left) is measured, not fixed: that frame
    and the next are lost and not ACKed (the engine takes the ACK slot as one more chunk, then 6 recessive bits as a
    stuff error), the frames after are exact and ACKed, and nothing is pulled outside a slot."""
    prog = canrx_full_program(CANFULL_IDLE, err_drain=True, delim_check=True)
    assert len(prog) == 64
    for e in (0.0, 0.032, -0.032):
        assert canfull_ok(*canfull_model_run(CANFULL_FRAMES, e, program=prog, cap=31), CANFULL_FRAMES, 31), e
    for e in (0.0, 0.032, -0.032):
        log = {}
        words, acks = await canfull_session(dut, CANFULL_ERR_FRAMES, cpb=CAN_CPB * (1 + e), program=prog,
                                            give_up=2400, cap=31, log=log)
        assert log["aborted"] == 0 and log["errors"] == len(CANFULL_ERR_LOST), (e, log["aborted"], log["errors"])
        canfull_check_safe(dut, log, acks, len(CANFULL_ERR_FRAMES), CANFULL_ERR_LOST, CANFULL_ERR_FRAMES, cap=31)
    log = {}
    words, acks = await canfull_session(dut, CANFULL_FORM_FRAMES, program=prog, give_up=2400, cap=31, log=log)
    bad = 3
    exp = [canfull_expected(i, d, **{k: v for k, v in kw.items() if k != "crc_delim"})
           for i, d, kw in CANFULL_FORM_FRAMES]
    exp[bad] = exp[bad][:-1] + [0]                         # the frame as sent: its delimiter dominant
    got = [canfull_frame_bits(f, 31) for f in log["frames"]]
    assert got == exp, "frames differ: " + str([(k, len(g), len(x), [b for b in range(min(len(g), len(x)))
                                                                   if g[b] != x[b]]) for k, (g, x) in enumerate(zip(got, exp)) if g != x])
    assert acks == [k != bad for k in range(len(CANFULL_FORM_FRAMES))], acks
    assert log["errors"] == 1, log["errors"]
    k = sum(len(f) for f in log["frames"][:bad + 1])      # the error word follows the bad frame's last chunk
    assert words[k] == 1, [hex(w) for w in words[k - 2:k + 2]]
    assert all(inside for _, _, inside in canfull_pull_runs(log)), canfull_pull_runs(log)
    i, d, kw = CANFULL_FRAMES[1]                           # its last bit before the delimiter is a 1
    assert can_wire_bits(i, d, **kw)[-11] == 1
    frames = CANFULL_FRAMES[:2] + [(i, d, dict(kw, crc_delim=0))] + CANFULL_FRAMES[2:5]
    log = {}
    words, acks = await canfull_session(dut, frames, program=prog, give_up=2400, cap=31, log=log)
    exp = [canfull_expected(i, d, **kw) for i, d, kw in CANFULL_FRAMES[:5]]
    got = [canfull_frame_bits(f, 31) for f in log["frames"]]
    assert acks == [True, True, False, False, True, True] and log["errors"] == 1, (acks, log["errors"])
    assert got[:2] == exp[:2] and got[-2:] == exp[3:5], len(got)
    assert all(inside for _, _, inside in canfull_pull_runs(log)), canfull_pull_runs(log)


# ---- R111 (C0): the text assembler ----

import os as _os

# R112: D1's example programs as text (`programs/`, next to `src/` and `test/`, before and after promotion).
PROGRAMS_DIR = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "programs")


def program_text(name):
    with open(_os.path.join(PROGRAMS_DIR, name), encoding="utf-8") as f:
        return f.read()


CANRX_FULL_TEXT = program_text("can_rx_full.pio")   # R111 kept it here as a string; R112 moved it to the file


# R154: the 59 words of the ISO 7816-3 reader that passed in R151-R153, written out before the text moved to
# programs/iso7816_reader.pio: the ISO tests load that file, so it is checked against this list, not against itself.
ISO_READER_WORDS = [
    0x100000, 0x100506, 0x200000, 0x300442, 0x000036, 0x000446, 0x000034, 0x000448,
    0x00003B, 0x10060A, 0x300021, 0x1007B8, 0xF00000, 0xF00400, 0xF00000, 0xF00400,
    0x00008D, 0x00044A, 0x400001, 0x00050B, 0x100400, 0x000016, 0x300450, 0xF00000,
    0x000457, 0x100004, 0x000402, 0x300450, 0x0001A0, 0x10060A, 0x10035B, 0x000507,
    0x00045C, 0x400030, 0x00050B, 0x400001, 0x0005B1, 0x1003B8, 0xF00400, 0xF00000,
    0xF00400, 0x000186, 0x000543, 0x100106, 0x500400, 0xF00000, 0x000402, 0x400001,
    0x0005A5, 0x1003B8, 0xF00400, 0xF00000, 0xF00400, 0x000192, 0x00054F, 0x100107,
    0x100600, 0x1003B8, 0x000507,
]


# R161: the 43 words of the HDMI CEC initiator that passed in R160, written out before the text moved to
# programs/cec_initiator.pio: the CEC tests load that file, so it is checked against this list, not against itself.
CEC_WORDS = [
    0x100000, 0x200000, 0x300050, 0x0000A6, 0x1002FF, 0x000003, 0x003043, 0x1FF101,
    0xF71000, 0x14D100, 0x200000, 0x100308, 0x139101, 0x300041, 0x000036, 0x12C100,
    0x0000B5, 0x000093, 0x00001F, 0x300041, 0x000011, 0x084018, 0xF59000, 0x158100,
    0x00008C, 0x13B101, 0x12B100, 0x300061, 0x0001A3, 0x000164, 0x182300, 0x000127,
    0x400040, 0x500000, 0x000001, 0x00007E, 0x08202A, 0x100301, 0x000100, 0x200000,
    0x300088, 0x300041, 0x00001F,
]


# R165: the 41 words of the HD44780 controller that passed in R163-R164, as CEC_WORDS.
LCD_WORDS = [
    0x100000, 0x100170, 0x200000, 0x300041, 0x300070, 0x00002B, 0x10017F, 0x03F087,
    0x307004, 0xF1D800, 0x01D002, 0x100170, 0x107400, 0xF1BC00, 0x000CBC, 0xF21400,
    0xF1DC00, 0x31F441, 0x000434, 0x100410, 0x303441, 0x000522, 0xF1BC00, 0x400C04,
    0xF21400, 0xF1BC00, 0x400C04, 0x01F500, 0xF21400, 0xF1DC00, 0x02048D, 0x400440,
    0x500400, 0x000002, 0x10017F, 0x30B004, 0xF1D800, 0xF14000, 0x30B004, 0xF1D800,
    0x01D002,
]


# R171: the 24 words of the 1-Wire device that passed in R169-R170, as CEC_WORDS.
OWD_WORDS = [
    0x100000, 0x100100, 0x200000, 0x100307, 0x600000, 0x377021, 0x400001, 0x100100,
    0x000073, 0x1002FF, 0x0000B7, 0x00004A, 0x400020, 0x500000, 0x677080, 0x1FF101,
    0xFDF000, 0x100100, 0x000002, 0x500000, 0x200000, 0x100308, 0x000009, 0x000084,
]


def iso_reader_words(yb: int = 184):
    """The frozen words with another YB: the operand of the four `set y, YB` (addresses 11, 37, 49, 57)."""
    words = list(ISO_READER_WORDS)
    for i in (11, 37, 49, 57):
        assert words[i] & 0x3FF == pa.Y << 8 | 184, i
        words[i] = words[i] & ~0xFF | yb
    return words


def asm_builder_programs():
    """Every program builder in this suite, with the parameters the tests use (name -> words)."""
    progs = {
        "uart_tx": uart_tx_program(), "uart_tx_div": uart_tx_program_div(), "uart_rx": uart_rx_program(),
        "i2c_master_4": i2c_master_program(4), "ws2812": ws2812_program(), "onewire": onewire_program(),
        "nec": nec_program(), "ps2": ps2_program(), "ps2_late_out": ps2_program(out_before_wait=False),
        "ps2_rts45": ps2_program(rts_ticks=45), "manchester_rx": manchester_rx_program(120),
        "manchester_rx_comp": manchester_rx_program(120, True), "manchester_tx": manchester_tx_program(40),
        "manchester_tx_extra": manchester_tx_program(36, zero_first_half_extra=9),
        "manchester_tx_enc": manchester_tx_encoded_program(40), "manchester_tx_enc8": manchester_tx_encoded_program(8),
        "manchester_tx_enc_extra": manchester_tx_encoded_program(36, half_extra=9),
        "swd": swd_program(4), "jtag": jtag_program(4), "jtag_hold_bug": jtag_program(5, hold_bug=True),
        "jtag_no_exit": jtag_program(5, no_exit_tms=True), "swd_bit": swd_bit_program(4),
        "jtag_bit": jtag_bit_program(4), "dmx": dmx_program(), "word_pulse": word_pulse_program(),
        "can_tx": can_program(), "can_tx_nostuff": can_program(stuffing=False), "canrx": canrx_program(),
        "canrx_resync": canrx_resync_program(), "mdio": mdio_program(), "i2s": i2s_program(),
        "i2s_lj": i2s_program(left_justified=True), "canrx_full": canrx_full_program(),
        "canrx_full_idle": canrx_full_program(CANFULL_IDLE),
        "canrx_full_drain": canrx_full_program(CANFULL_IDLE, err_drain=True),
        "canrx_full_delim": canrx_full_program(CANFULL_IDLE, err_drain=True, delim_check=True),
        "modbus_rx": modbus_rx_program(), "modbus_rx_r134": modbus_rx_program(209, early=0),
        "hdlc_rx": hdlc_rx_program(),
        "iso7816_reader": iso_reader_words(),
        "cec_initiator": list(CEC_WORDS), "hd44780": list(LCD_WORDS),
        "onewire_device": list(OWD_WORDS), "uart_duplex": list(DUPLEX_WORDS),
    }
    for m in range(4):
        progs[f"spi_master_{m}"] = spi_master_program(m, 4)
        progs[f"spi_slave_{m}"] = spi_slave_program(m)
    return progs


@cocotb.test()
async def test_asm_text(dut):
    """R111: the text assembler. (1) The canonical 64-word CAN receiver, written as text, assembles to exactly the
    builder's words (labels past 31 use JMP's target bit 5). (2) disassemble -> assemble gives back every builder
    program, 2000 random 64-word programs (V1's generator) and 50000 random 24-bit words exactly; the disassembler
    decodes the bits itself, as Engine.step does, so this does not only compare the encoders with themselves.
    (3) Bad input is refused with the line number."""
    import random
    words, labels = pa.assemble_text(CANRX_FULL_TEXT)
    ref = canrx_full_program(CANFULL_IDLE, err_drain=True, delim_check=True)
    assert len(words) == 64 and words == ref, [i for i, (a, b) in enumerate(zip(words, ref)) if a != b]
    assert labels["DRAIN"] == 61 and labels["START"] == 0
    assert any(w >> 20 == pa.OP_JMP and (w >> 8) & 1 for w in words), "no JMP reaches past 31"

    named = total = 0
    for name, prog in asm_builder_programs().items():
        text = pa.disassemble(prog)
        assert pa.assemble_text(text)[0] == prog, name
        assert ".word" not in text, f"{name}: a builder word has no text form"
        total += len(prog)
    rng = random.Random(111)
    for _ in range(2000):
        prog = random_program(rng)
        text = pa.disassemble(prog)
        assert pa.assemble_text(text)[0] == prog
        named += sum(".word" not in ln for ln in text.splitlines())
    rw = [rng.randrange(1 << 24) for _ in range(50000)]
    for i in range(0, len(rw), 64):
        assert pa.assemble_text(pa.disassemble(rw[i:i + 64]))[0] == rw[i:i + 64]
    dut._log.info(f"builders: {total} words, all named; random programs: {named} of {2000 * 64} words named")
    assert named > 0.75 * 2000 * 64   # V1 draws unnamed fields on purpose (OUT 5-7, IN 4-7, JMP 6-7, ops 7-14): ~22 %

    # syntax details
    assert pa.assemble_text("out x, 32\nin null, 32\nnop side 3 [255]\nwait 1 pin 7 [2] side 1")[0] == \
        [out(X, 32), in_(SRC_ZEROS, 32), nop(delay=255, side=3), wait(1, 7, delay=2, side=1)]
    assert pa.assemble_text("A: B: JMP X--, b\nb: .word 0x7FFFFF ; c\n  // d\nset x, 521 // 256 [7 // 2]")[0] == \
        [jmp(1, X_DEC), 0x7FFFFF, set_(X, 2, delay=3)]
    for bad, why in [("jmp nowhere", "unknown name"), ("set x, 256", "out of range"), ("nop [256]", "out of range"),
                     ("out x, 33", "out of range"), ("out sp, 1", "unknown destination"), ("a:\na: nop", "twice"),
                     ("mov x, y", "unknown mnemonic"), ("push 1", "operand"), ("nop\n" * 65, "holds 64"),
                     ("nop [1] side 1 [2]", "must end"), ("\n\njmp 1 + ", "line 3")]:
        try:
            pa.assemble_text(bad)
        except pa.AsmError as e:
            assert why in str(e), (bad, str(e))
        else:
            assert False, f"accepted {bad!r}"


# ---- R112 (C0): the example programs as text files ----

I2C_TARGET_WORDS = [   # R193: the words that passed
    0x100000, 0x100100, 0x1003F0, 0x0000A5, 0x000002, 0x000083, 0x600000, 0x600001,
    0x212400, 0x300445, 0x30F421, 0x600081, 0x400001, 0x1003F0, 0x0000B3, 0x400401,
    0x01244A, 0x500400, 0x000408, 0x00008E, 0x400050, 0x40006C, 0x500000, 0x000006,
]

PROGRAM_FILE_CASES = [
    # (file, defines, the builder words with the same parameters); every .pio file in programs/ must appear
    ("uart_tx.pio", {}, lambda: uart_tx_program()),
    ("uart_tx.pio", {"CPB": 600}, lambda: uart_tx_program(600)),
    ("uart_rx.pio", {}, lambda: uart_rx_program()),
    *[("spi_master.pio", {"MODE": m, "HALF": h}, lambda m=m, h=h: spi_master_program(m, h))
      for m in range(4) for h in (3, 4, 9)],
    ("spi_master.pio", {}, lambda: spi_master_program(0, 4)),
    ("uart_duplex.pio", {}, lambda: list(DUPLEX_WORDS)),   # R181: frozen words
    # R179: the SPI slave, one file per clock phase
    *[(f"spi_slave_cpha{m & 1}.pio", {"CPOL": m >> 1}, lambda m=m: spi_slave_program(m)) for m in range(4)],
    ("spi_slave_cpha0.pio", {}, lambda: spi_slave_program(0)),
    ("spi_slave_cpha1.pio", {}, lambda: spi_slave_program(1)),
    *[("i2c_master.pio", {"HALF": h}, lambda h=h: i2c_master_program(h)) for h in (2, 4, 150)],
    ("i2c_master.pio", {}, lambda: i2c_master_program(4)),
    ("i2c_target.pio", {}, lambda: list(I2C_TARGET_WORDS)),
    ("ws2812.pio", {}, lambda: ws2812_program()),
    ("ws2812.pio", {"T1": 36, "T2": 12}, lambda: ws2812_program(t_first=36, t_second=12)),
    ("can_rx_full.pio", {}, lambda: canrx_full_program(CANFULL_IDLE, err_drain=True, delim_check=True)),
    ("sent_rx.pio", {}, lambda: sent_rx_program()),   # R123: the held-out SENT receiver (R121)
    # R124: the held-out CAN 2.0A transmitter, MDIO station and I2S controller, with their negative variants' defines
    ("can_tx.pio", {}, lambda: can_program()),
    ("can_tx.pio", {"GAP": 54}, lambda: can_program(gap=54)),
    ("mdio.pio", {}, lambda: mdio_program()),
    ("mdio.pio", {"PREAMBLE": 31}, lambda: mdio_program(preamble=31)),
    ("mdio.pio", {"H": 8}, lambda: mdio_program(h=8)),
    ("mdio.pio", {"RELEASE": 0}, lambda: mdio_program(release=False)),
    ("i2s.pio", {}, lambda: i2s_program()),
    *[("i2s.pio", {"H": h}, lambda h=h: i2s_program(h)) for h in (3, 4, 20, 256)],
    ("i2s.pio", {"LJ": 1}, lambda: i2s_program(left_justified=True)),
    # R125: the held-out 1-Wire master, NEC IR transmitter, PS/2 host and DMX512 transmitter
    ("onewire.pio", {}, lambda: onewire_program()),
    ("onewire.pio", {"RELEASE": 50}, lambda: onewire_program(write0_release=50)),
    ("nec_tx.pio", {}, lambda: nec_program()),
    ("ps2_host.pio", {}, lambda: ps2_program()),
    ("ps2_host.pio", {"RTS": 45}, lambda: ps2_program(rts_ticks=45)),
    ("dmx_tx.pio", {}, lambda: dmx_program()),
    ("dmx_tx.pio", {"BREAK_ITERS": 18}, lambda: dmx_program(break_iters=18)),
    ("dmx_tx.pio", {"STOP_DELAY": 0}, lambda: dmx_program(stop_delay=0)),
    # R129: the held-out Manchester receiver and both transmitters
    ("manchester_rx.pio", {}, lambda: manchester_rx_program(120)),
    *[("manchester_rx.pio", {"CPB": c}, lambda c=c: manchester_rx_program(c)) for c in (20, 28, 120)],
    ("manchester_tx.pio", {}, lambda: manchester_tx_program(40)),
    ("manchester_tx.pio", {"CPB": 36, "ZERO_EXTRA": 9}, lambda: manchester_tx_program(36, zero_first_half_extra=9)),
    ("manchester_tx_encoded.pio", {}, lambda: manchester_tx_encoded_program(40)),
    ("manchester_tx_encoded.pio", {"CPB": 8}, lambda: manchester_tx_encoded_program(8)),
    ("manchester_tx_encoded.pio", {"CPB": 36, "HALF_EXTRA": 9},
     lambda: manchester_tx_encoded_program(36, half_extra=9)),
    # R130: the held-out SWD and JTAG hosts (their hold-bug variants reorder instructions: builder-only)
    *[("swd_host.pio", {"H": h}, lambda h=h: swd_program(h)) for h in (3, 4, 8)],
    ("swd_host.pio", {}, lambda: swd_program(4)),
    ("swd_host.pio", {"NO_RELEASE": 1}, lambda: swd_program(4, no_release=True)),
    *[("jtag_host.pio", {"H": h}, lambda h=h: jtag_program(h)) for h in (4, 5, 8)],
    ("jtag_host.pio", {}, lambda: jtag_program(4)),
    ("jtag_host.pio", {"H": 5, "NO_EXIT": 1}, lambda: jtag_program(5, no_exit_tms=True)),
    # R137: the held-out Modbus RTU receiver; EARLY 0 / N1 209 is R134's version
    ("modbus_rx.pio", {}, lambda: modbus_rx_program()),
    ("modbus_rx.pio", {"EARLY": 0, "N1": 209}, lambda: modbus_rx_program(209, early=0)),
    # R142: the held-out HDLC receiver on an NRZI line; D 1 and DH 13 are the planted delays the margin tests reject
    ("hdlc_rx.pio", {}, lambda: hdlc_rx_program()),
    ("hdlc_rx.pio", {"DH": 13}, lambda: hdlc_rx_program(dh=13)),
    ("hdlc_rx.pio", {"D": 1}, lambda: hdlc_rx_program(d=1)),
    ("hdlc_rx.pio", {"N": 10}, lambda: hdlc_rx_program(n=10)),
    # R154: the held-out ISO 7816-3 T=0 reader, against its frozen words; YB 153 is the short etu R151's test rejects
    ("iso7816_reader.pio", {}, lambda: iso_reader_words()),
    ("iso7816_reader.pio", {"YB": 153}, lambda: iso_reader_words(yb=153)),
    # R161: the held-out HDMI CEC initiator, against its frozen words
    ("cec_initiator.pio", {}, lambda: list(CEC_WORDS)),
    # R165: the held-out HD44780 controller, against its frozen words
    ("hd44780.pio", {}, lambda: list(LCD_WORDS)),
    # R171: the held-out 1-Wire device, against its frozen words
    ("onewire_device.pio", {}, lambda: list(OWD_WORDS)),
]


@cocotb.test()
async def test_program_files(dut):
    """R112: every example program in programs/ assembles, with its own defaults and with the parameters other tests
    use, to exactly the words of the builder those tests load; every .pio file there is covered. The defaults are
    the parameters the main tests use (UART at 521 clocks per bit, SPI mode 0 with HALF 4, I2C HALF 4, WS2812 24/24/26,
    the canonical 64-word CAN receiver)."""
    files = sorted(f for f in _os.listdir(PROGRAMS_DIR) if f.endswith(".pio"))
    assert files == sorted({f for f, _, _ in PROGRAM_FILE_CASES}), files
    for name, defines, build in PROGRAM_FILE_CASES:
        words, _ = pa.assemble_text(program_text(name), defines)
        ref = build()
        assert words == ref, (name, defines, [i for i in range(max(len(words), len(ref)))
                                              if i >= min(len(words), len(ref)) or words[i] != ref[i]])
    sizes = {f: len(pa.assemble_text(program_text(f))[0]) for f in files}
    dut._log.info(f"program files: {sizes}")
    # a caller's define replaces the file's default; a name defined twice in the text is still refused
    assert pa.assemble_text(".define A 1\nset x, A", {"A": 7})[0] == [set_(X, 7)]
    try:
        pa.assemble_text(".define A 1\n.define A 2\nnop", {"A": 7})
    except pa.AsmError as e:
        assert "twice" in str(e)
    else:
        assert False, "accepted a double .define"


# ---- R113 (C0): the datasheet's examples ----

@cocotb.test()
async def test_info_md_examples(dut):
    """R113: the datasheet draft (docs/info.md next to src/ and test/: explore/pio/docs/ before promotion, docs/
    after) shows the UART listing and the exact host frames of its "How to test"; they must be the program and the
    frames the UART tests use, so the datasheet cannot drift from the chip."""
    import re
    path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "docs", "info.md")
    with open(path, encoding="utf-8") as f:
        doc = f.read()
    for h in ("## How it works", "## How to test", "## External hardware"):
        assert h in doc, h
    listing = re.search(r"```\n(.*?)```", doc, re.S).group(1)
    ref = uart_tx_program()
    assert pa.assemble_text(listing)[0] == ref
    hexes = lambda b: " ".join(f"{x:02x}" for x in b)
    frames = [hexes(pa.write_reg(0, 0)), hexes(pa.write_imem(ref)),
              hexes(pa.write_reg(1, pa.setcfg(0, 8), pa.setcfg(0, 1), 3, 0, pa.sidecfg(), 0, 0, 0)),
              hexes(pa.write_reg(0, 1)), hexes(pa.write_fifo(ord("H"), ord("i")))]
    shown = re.findall(r"`((?:[0-9a-f]{2} )+[0-9a-f]{2})`", doc)
    for fr in frames:
        assert fr in shown, fr
    # the registers in step 4 are the ones test_uart_tx_exact loads (load(host, uart_tx_program(), out_count=1))
    assert pa.setcfg(0, 8) == 0x80 and pa.setcfg(0, 1) == 0x10


@cocotb.test()
async def test_programming_md_examples(dut):
    """R176 (W1): the programming guide (docs/programming.md beside info.md) shows a program, its registers and a script
    that runs it on the reference model: the listing gives the words of programs/ws2812.pio, the register frame is the
    one the WS2812 tests load, and the script, run as printed from the folder that holds test/ and programs/, prints
    the output shown."""
    import re, subprocess, sys
    design = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    with open(_os.path.join(design, "docs", "programming.md"), encoding="utf-8") as f:
        doc = f.read()
    listing = re.search(r"```\n(\.define.*?)```", doc, re.S).group(1)
    ref = ws2812_program()
    assert pa.assemble_text(listing)[0] == ref == pa.assemble_text(program_text("ws2812.pio"))[0]
    # the registers ws2812_run loads: load(host, program, out_count=1, shift_right=False)
    frame = pa.write_reg(1, pa.setcfg(0, 8), pa.setcfg(0, 1), 2, 0, pa.sidecfg(), 0, 0, 0)
    assert "`" + " ".join(f"{x:02x}" for x in frame) + "`" in doc
    script = re.search(r"```python\n(.*?)```", doc, re.S).group(1)
    shown = re.search(r"It prints:\n\n```\n(.*?)```", doc, re.S).group(1)
    r = subprocess.run([sys.executable, "-c", script], cwd=design, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and r.stdout == shown, (r.stdout, r.stderr)


@cocotb.test()
async def test_formal_proofs(dut):
    """R118 (V2): the formal proofs (formal/*_props.sv next to src/ and test/) run with the suite, so an RTL change
    that breaks a proven property fails the suite. run.sh proves each file by induction with yowasp-yosys (a few
    seconds in all); it runs from the repo root (the first folder above with .github/), since the WebAssembly yosys
    sees only its working directory. No skip when yosys is missing: the test fails and says so."""
    import glob, subprocess
    design = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    root = design
    while not _os.path.isdir(_os.path.join(root, ".github")):
        parent = _os.path.dirname(root)
        assert parent != root, "no repo root (.github/) above " + design
        root = parent
    props = sorted(glob.glob(_os.path.join(design, "formal", "*_props.sv")))
    assert len(props) >= 3, props
    script = _os.path.relpath(_os.path.join(design, "formal", "run.sh"), root)
    r = subprocess.run(["bash", script], cwd=root, capture_output=True, text=True, timeout=900)
    dut._log.info(r.stdout.strip())
    assert r.returncode == 0 and "formal_ok=1" in r.stdout, r.stdout + r.stderr
    for p in props:
        assert f"{_os.path.relpath(p, root)} proven" in r.stdout, p


# ---- R121 (B8): held-out SENT receiver (SAE J2716; ISA frozen at c09d6df, no RTL change) ----

def sent_rx_program():
    """SENT receiver as an edge timestamper on input pin 0 (in_base 0, JMP pin 0, IN shifting left), full clock
    rate. X counts down by one every 3 clocks, in the low and in the high part of every pulse alike, and at every
    falling edge the program pushes X (bits [15:0] of the RX word). The host takes the differences (mod 2^16), so
    each word after the first is one falling-edge-to-falling-edge interval in units of 3 clocks; the host takes the
    tick from each 56-tick sync interval and decodes the nibbles and the CRC. Host-assisted under R054's rule: the
    chip measures, the host decides the values. 12 instructions.

    Both X-- jumps target the next instruction, so X passing 0 (a JMP X-- falls through there) changes nothing."""
    return [
        set_(X, 0),                 # 0
        jmp(2, X_DEC),              # 1: X = 0 -> 0xFFFF (falls through either way)
        wait(1, 0),                 # 2: idle high
        wait(0, 0),                 # 3: the first falling edge
        in_(SRC_X, 16),             # 4: edge: timestamp
        push(),                     # 5
        jmp(7, X_DEC),              # 6: low part: count
        jmp(9, PIN),                # 7: line high: the high part
        jmp(6),                     # 8
        jmp(10, X_DEC, delay=1),    # 9: high part: count
        jmp(9, PIN),                # 10: still high
        jmp(4),                     # 11: fell: timestamp
    ]


SENT_TICK = 180  # clocks per tick: 3 us at 60 MHz, the nominal SENT tick
SENT_MIN_TICK = 10  # R122: the shortest nominal tick the program decodes with +-20 % sensors (model sweep)
SENT_RX_FRAMES = [(0x0, [0x0] * 6), (0xF, [0xF] * 6), (0x3, [1, 2, 3, 4, 5, 6]), (0x8, [0xA, 0x5, 0x0, 0xF, 0x7, 0x8]),
                  (0x5, [0xF, 0x5, 0xA, 0x2, 0x8, 0x0]), (0xC, [0x9, 0x1, 0xE, 0x6, 0xB, 0x3])]


def sent_line(frames, tick, low=5, lead=400, tail=4000, pause=None):
    """The line clock by clock, as bench SentSensor drives it (same rounding), after `lead` idle clocks."""
    edges, t = [], 0.0
    for status, data in frames:
        c = sent_crc4(data)
        for n in [SENT_SYNC, 12 + status] + [12 + d for d in data] + [12 + c] + ([pause] if pause else []):
            edges.append((round(t), round(t + low * tick)))
            t += n * tick
    edges.append((round(t), round(t + low * tick)))  # closing pulse
    line = [1] * (lead + edges[-1][1] + tail)
    for a, b in edges:
        line[lead + a:lead + b] = [0] * (b - a)
    return line


def sent_rx_model(frames, tick, pause=None):
    line = sent_line(frames, tick, pause=pause)
    eng = pa.Engine(sent_rx_program(), in_base=0, jmp_pin=0, in_right=False,
                    pins_in=lambda t: line[t - 2] if 2 <= t < len(line) + 2 else 1)
    got = []
    for _ in range(len(line)):
        eng.step()
        got += eng.rx
        eng.rx = []
    return got


def sent_host_decode(words, n_data=6, pause=False):
    """The host's part: timestamps -> intervals -> frames. Raises AssertionError like a SENT receiver must: a nibble
    outside 12-27 ticks, successive syncs more than 1/64 apart, a CRC mismatch, a frame cut short."""
    ts = [w & 0xFFFF for w in words]
    iv = [(a - b) & 0xFFFF for a, b in zip(ts, ts[1:])]
    per = n_data + 3 + (1 if pause else 0)
    assert iv and len(iv) % per == 0, f"{len(iv)} intervals is not whole frames of {per}"
    frames, prev = [], None
    for f in range(len(iv) // per):
        sync, rest = iv[f * per], iv[f * per + 1:(f + 1) * per]
        tick = sync / SENT_SYNC
        if prev is not None:
            assert abs(tick - prev) <= prev / 64, f"frame {f}: sync {sync} differs from the previous by more than 1/64"
        prev = tick
        if pause:
            assert 12 <= rest[-1] / tick <= 768.5, f"frame {f}: pause of {rest[-1] / tick:.1f} ticks"
            rest = rest[:-1]
        nib = [round(x / tick) - 12 for x in rest]
        assert all(0 <= n <= 15 for n in nib), f"frame {f}: nibble out of 12-27 ticks: {nib}"
        status, data, c = nib[0], nib[1:1 + n_data], nib[-1]
        assert c == sent_crc4(data), f"frame {f}: CRC {c}, expected {sent_crc4(data)}"
        frames.append((status, data))
    return frames


async def sent_rx_run(dut, frames, tick, pause=None, oe_log=None, **sensor_kw):
    """Load the program, let the bench SentSensor send `frames`, reading the RX FIFO whenever it holds a word."""
    host = await reset(dut)
    snd = SentSensor(dut.clk, in_bit(dut, "uio_in", 0), tick=tick, **sensor_kw)  # idle high before the program runs
    await load(host, sent_rx_program(), in_base=0, jmp_pin=0, in_right=False)
    await start(host)
    await ClockCycles(dut.clk, 50)
    got, done = [], [False]

    async def reader():
        while not done[0]:
            if (await status(host)) & 0x20:
                got.extend(await read_words(host, 1))
            else:
                await ClockCycles(dut.clk, 200)

    r = cocotb.start_soon(reader())
    if oe_log is not None:  # L25: record the pin drivers every clock while the sensor sends
        async def watch():
            while not done[0]:
                await FallingEdge(dut.clk)
                oe_log.add(int(dut.uio_oe.value))
        cocotb.start_soon(watch())
    # align (R126): the sensor's first level waits for a falling clock edge like every later one, so every interval is
    # what the reference model sees (R121 started it on a falling edge by hand: without that the first segment is a
    # clock short for a design that samples on rising edges)
    await snd.send(frames, pause=pause, align=True)
    done[0] = True
    await r
    while (await status(host)) & 0x20:
        got.extend(await read_words(host, 1))
    return got


@cocotb.test()
async def test_sent_heldout(dut):
    """Held-out protocol SENT (receiver) from a program alone: six frames from the bench sensor at the nominal 3 us
    tick (180 clocks) give timestamps equal to the reference model's, word for word, and the host decodes them
    exactly; sensors 20 % slow and 20 % fast (the spec's clock tolerance) are decoded exactly too."""
    want = sent_rx_model(SENT_RX_FRAMES, SENT_TICK)
    assert sent_host_decode(want) == SENT_RX_FRAMES
    got = await sent_rx_run(dut, SENT_RX_FRAMES, SENT_TICK)
    assert got == want, f"RTL {[hex(w) for w in got[:12]]} model {[hex(w) for w in want[:12]]}"
    for tick in (SENT_TICK * 1.2, SENT_TICK * 0.8):
        got = await sent_rx_run(dut, SENT_RX_FRAMES[:3], tick)
        assert sent_host_decode(got) == SENT_RX_FRAMES[:3], f"tick {tick}"


@cocotb.test()
async def test_sent_heldout_negative(dut):
    """Checks seen to fail (L7): a wrong CRC nibble in the 2nd frame and a sensor clock drifting 3 % per frame are
    refused by the host decode; a frame cut short is refused; a 1 % drift is accepted."""
    for kw, reason in ((dict(bad_crc=(1,)), "CRC"), (dict(drift=SENT_TICK * 0.03), "1/64")):
        got = await sent_rx_run(dut, SENT_RX_FRAMES[:3], SENT_TICK, **kw)
        try:
            sent_host_decode(got)
            raise RuntimeError(f"{kw} was accepted")
        except AssertionError as e:
            assert reason in str(e), f"{kw}: {e}"
    got = await sent_rx_run(dut, SENT_RX_FRAMES[:3], SENT_TICK, drift=SENT_TICK * 0.01)
    assert sent_host_decode(got) == SENT_RX_FRAMES[:3]
    try:
        sent_host_decode(got[:-1])
        raise RuntimeError("a cut frame was accepted")
    except AssertionError as e:
        assert "whole frames" in str(e), str(e)


@cocotb.test()
async def test_sent_heldout_pause_and_reset(dut):
    """R122 (B8): frames with a pause pulse (100 ticks, so every frame is 10 intervals) equal the model word for word
    and decode exactly; from reset to the last frame the program never turns on a pin driver (L25: uio_oe is 0 on
    every clock); the decoder refuses the pause frames read as frames without a pause (whole-frame count)."""
    want = sent_rx_model(SENT_RX_FRAMES[:3], SENT_TICK, pause=100)
    assert sent_host_decode(want, pause=True) == SENT_RX_FRAMES[:3]
    oe = set()
    got = await sent_rx_run(dut, SENT_RX_FRAMES[:3], SENT_TICK, pause=100, oe_log=oe)
    assert got == want, f"RTL {[hex(w) for w in got[:12]]} model {[hex(w) for w in want[:12]]}"
    assert oe == {0}, oe
    try:
        sent_host_decode(got)
        raise RuntimeError("pause frames decoded as plain frames")
    except AssertionError as e:
        assert "whole frames" in str(e), str(e)


@cocotb.test()
async def test_sent_heldout_short_tick(dut):
    """R122 (B8): the measuring error is a few clocks (3 per count, plus the edge path), so the tick sets the limit:
    model sweep (exact tick, and the +-20 % sensors): decoded exactly down to SENT_MIN_TICK = 10 clocks per tick (the
    fast sensor then has 8), at 9 some sensor is decoded wrongly or refused: 18 times shorter than SENT's 3 us tick at
    60 MHz. Model only: at such ticks a nibble is about 100 clocks and the host port, which needs a few hundred clocks
    to read one RX word, could not keep the 4-word FIFO from filling (L26); the RTL equals the model wherever the
    host keeps up (test_sent_heldout)."""
    def ok(tick):
        for t in (tick, tick * 1.2, tick * 0.8):
            try:
                if sent_host_decode(sent_rx_model(SENT_RX_FRAMES, t)) != SENT_RX_FRAMES:
                    return False
            except AssertionError:
                return False
        return True
    assert ok(SENT_MIN_TICK), SENT_MIN_TICK
    assert not ok(SENT_MIN_TICK - 1), SENT_MIN_TICK - 1


# ---- R128 (B8): Wiegand needs a second-pin JMP condition: measured on the reference model only (no RTL change) ----
#
# R127 (paper): D1 cannot notice a DATA1 pulse without blocking (JMP tests one pin; WAIT has no timeout), so Wiegand
# is not chip-handled on the frozen ISA. These tests put a number on the overflow: `Pin2Engine` is the reference
# model plus a proposed JMP condition 6, "pin JMPCFG + 1 is 1" (cond 6 never jumps on the RTL). Nothing here runs on
# the RTL and nothing here counts as a held-out pass.

from bench.protocols.wiegand import h10301_bits, h10301_decode

WG_PIN2 = 6  # the proposed JMP condition: pin (in_base + jmp_pin + 1) is 1


class Pin2Engine(pa.Engine):
    """D1's reference model with JMP cond 6 = 'pin JMPCFG + 1 is 1' (a proposal; test only)."""

    def step(self) -> None:
        w = self.imem[self.pc]
        if w >> 20 == pa.OP_JMP and (w >> 5) & 7 == WG_PIN2:
            pc, pin = self.pc, self.jmp_pin
            self.imem[pc] = (w & ~(7 << 5)) | (pa.PIN << 5)    # executes as cond 5 on the next pin
            self.jmp_pin = (pin + 1) & 7
            try:
                super().step()
            finally:
                self.imem[pc], self.jmp_pin = w, pin
        else:
            super().step()


def wiegand_panel_program(gap_outer: int = 32):
    """Wiegand panel with the proposed cond 6, DATA0 on input pin 0 (JMP pin 0), DATA1 on pin 1; in_base 0, IN shifts
    left; CLKDIV 60 (1 tick = 1 us at 60 MHz). One RX word per frame: a sentinel 1, then the bits in wire order, so
    the bit count is the word's top 1's position. During any pulse DATA0's level is the bit (R127). A frame ends after
    (gap_outer + 1) x 770 ticks without a pulse (32: 25.4 ms; the longest interval inside a frame is 20 ms).
    18 instructions."""
    return [
        set_(X, 1),                 # 0 FRAME
        in_(SRC_X, 1),              # 1: sentinel
        jmp(4, PIN),                # 2 IDLE: DATA0 high
        jmp(5),                     # 3: DATA0 low: a pulse
        jmp(2, WG_PIN2),            # 4: DATA1 high: nothing yet
        in_(SRC_PINS, 1),           # 5 GOT: DATA0's level is the bit
        wait(1, 0),                 # 6: the pulse ends
        wait(1, 1),                 # 7
        set_(Y, gap_outer),         # 8: silence timer, restarted by every pulse
        set_(X, 255),               # 9 OUTER
        jmp(12, PIN),               # 10 INNER: DATA0 high
        jmp(5),                     # 11: a 0
        jmp(14, WG_PIN2),           # 12: DATA1 high
        jmp(5),                     # 13: a 1
        jmp(10, X_DEC),             # 14: 3 ticks per poll
        jmp(9, Y_DEC),              # 15
        push(),                     # 16: silence: the frame is done
        jmp(0),                     # 17
    ]


def wiegand_ticks(frames, pulse=50, interval=1000, gap=30000, lead=100, intervals=None):
    """Input pins tick by tick (bit 0 DATA0, bit 1 DATA1, idle 3), as the bench WiegandReader drives them at 1 tick
    per us. `intervals` (optional, per frame) replaces the interval before each bit."""
    pins, t = [3] * lead, lead
    for f, bits in enumerate(frames):
        for k, b in enumerate(bits):
            low = 2 if b == 0 else 1          # DATA0 low for a 0, DATA1 low for a 1
            pins += [low] * pulse
            iv = intervals[f][k] if intervals else interval
            if k < len(bits) - 1:
                pins += [3] * (iv - pulse)
        pins += [3] * gap
    return pins


def wiegand_model_run(frames, engine_cls=Pin2Engine, **kw):
    pins = wiegand_ticks(frames, **kw)
    eng = engine_cls(wiegand_panel_program(), in_base=0, jmp_pin=0, in_right=False,
                     pins_in=lambda t: pins[t] if t < len(pins) else 3)
    for _ in range(len(pins)):
        eng.step()
        if len(eng.rx) > 2:
            break
    words = list(eng.rx)
    out = []
    for w in words:
        n = w.bit_length() - 1
        out.append([(w >> (n - 1 - i)) & 1 for i in range(n)])
    return out, eng


WG_CARDS = [(1, 741), (0, 0), (255, 65535), (0x5A, 0x1234), (200, 40000)]


@cocotb.test()
async def test_wiegand_pin2_model(dut):
    """R128, model only: with the proposed cond 6, an 18-word panel program reads H10301 frames exactly at the nominal
    timing (50 us pulses 1 ms apart), at the SIA limits (20 and 100 us pulses, 200 us apart), and with a 20 ms
    interval inside a frame (not split); a 25-bit frame comes back as 25 bits (the host refuses it); the program never
    drives a pin. The same program on the frozen ISA (cond 6 never jumps) reads garbage at once."""
    assert len(wiegand_panel_program()) == 18
    frames = [h10301_bits(fc, card) for fc, card in WG_CARDS]
    for kw in (dict(), dict(pulse=20, interval=200), dict(pulse=100, interval=200)):
        for f in frames:
            got, eng = wiegand_model_run([f], **kw)
            assert got == [f], (kw, got)
            assert eng.pins_oe == 0
    long_iv = [[1000] * 12 + [20000] + [1000] * 13]
    got, _ = wiegand_model_run([frames[3]], intervals=long_iv)
    assert got == [frames[3]] and h10301_decode(got[0]) == WG_CARDS[3], got
    got, _ = wiegand_model_run([frames[0][:25]])
    assert len(got) == 1 and len(got[0]) == 25, got
    got, _ = wiegand_model_run([frames[0]], engine_cls=pa.Engine)
    assert got != [frames[0]], got
    dut._log.info(f"Wiegand panel with cond 6: 18 words; frame end after {33 * 770} ticks of silence")


# ---- R134 (B9): held-out Modbus RTU receiver (ISA frozen at c09d6df; no RTL change) ----

from bench.protocols.modbus import ModbusMaster, crc16 as mb_crc16, rtu_frame, char_bits as mb_char_bits

MB_TICKS = 25                 # ticks per bit: CLKDIV = clocks per bit / 25 (19200 baud at 60 MHz: CLKDIV 125)
MB_END, MB_LATE = 0xFFFFFFFF, 0x0000FFFF


def modbus_rx_program(n1: int = 210, n2: int = 182, early: int = 3):
    """Modbus RTU receiver on input pin 0 (in_base 0, JMP pin 0, IN shifts right), 25 ticks per bit (CLKDIV = clocks
    per bit / 25). One RX word per character: [7:0] data, [8] parity bit, [9] stop bit (0 = framing error), sampled at
    the bit middles. After each character a two-stage silence timer polls the line: a start bit within t1.5 (stage 1,
    2 ticks a poll, `n1`) continues the frame; one within t3.5 (stage 2, 3 ticks a poll, `n2`) continues it after a
    gap over t1.5, and the program pushes MB_LATE after that character (the host discards the frame); stage 2 running
    out is the end of the frame: MB_END. Parity and CRC are checked by the host. Y is the late flag while a character
    is received; X counts its bits and is 0xFFFF after it (JMP X-- falls through at 0 and decrements), which makes
    the marker words. `early` moves every sample point that many ticks before the bit middle (R136: 3 widens the
    fast-sender margin from -2 % to -4 % on the model; slow side +3 %, boundaries unchanged). 29 instructions."""
    return [
        set_(Y, 0),                  # 0 START: a new frame: not late
        wait(0, 0),                  # 1: start edge, seen at tick w
        set_(X, 9, delay=10 - early),  # 2: 10 samples: 8 data, parity, stop
        jmp(0, PIN, delay=1),        # 3: w + 12 - early, the start bit's middle: high again = a glitch
        nop(delay=22),               # 4 BIT
        in_(SRC_PINS, 1),            # 5: w + 37 - early, then every 25 ticks
        jmp(4, X_DEC),               # 6: no delay here, so the silence timer polls within 7 ticks of the stop
                                     #    sample, before the stop bit ends (R134: with the delay after the sample
                                     #    a back-to-back start was seen 5 ticks late, and the lateness grew)
        in_(SRC_ZEROS, 22),          # 7: right-justify the 10 bits
        push(),                      # 8
        jmp(13, Y_ZERO),             # 9: not late
        in_(SRC_X, 16),              # 10: late: MB_LATE after the character
        in_(SRC_ZEROS, 16),
        push(),                      # 12
        set_(Y, n1),                 # 13 S1: up to t1.5 of silence
        jmp(18, PIN),                # 14 G1: still idle
        set_(Y, 0, delay=7 - early),  # 15: a start bit inside t1.5: the next character, timed as after WAIT
        set_(X, 9),
        jmp(3),                      # 17
        jmp(14, Y_DEC),              # 18
        set_(Y, n2),                 # 19 S2: up to t3.5
        jmp(24, PIN),                # 20 G2
        set_(Y, 1, delay=7 - early),  # 21: a start bit after t1.5: late
        set_(X, 9),
        jmp(3),                      # 23
        jmp(20, Y_DEC, delay=1),     # 24: 3 ticks a poll
        in_(SRC_X, 16),              # 25: t3.5 of silence: the end of the frame
        in_(SRC_X, 16),
        push(),                      # 27: MB_END
        jmp(0),                      # 28
    ]


MB_RX_FRAMES = [rtu_frame(1, 3, bytes([0x00, 0x00, 0x00, 0x0A])), rtu_frame(0x11, 0x06, bytes([0x00, 0x01, 0x00, 0x03])),
                rtu_frame(247, 0x01, bytes([0xFF, 0x00, 0x80, 0x7F, 0x55, 0xAA]))]


def modbus_line(frames, cpb, frame_gap_chars=4.0, gaps=None, bad_parity=None, bad_crc=(), lead=500):
    """The line clock by clock as bench ModbusMaster drives it (same running-time rounding), even parity."""
    ch = 11 * cpb
    line, t, now = [1] * lead, 0.0, 0
    def fill(level, upto):
        nonlocal now
        n = round(upto) - now
        line.extend([level] * n)
        now += n
    for f, frame in enumerate(frames):
        frame = bytearray(frame)
        if f in set(bad_crc):
            frame[-1] ^= 1
        for k, byte in enumerate(frame):
            t += (gaps or {}).get(f, {}).get(k, 0) * ch
            fill(1, t)
            bits = mb_char_bits(byte, "even")
            if k in (bad_parity or {}).get(f, set()):
                bits[9] ^= 1
            for b in bits:
                t += cpb
                fill(b, t)
        t += frame_gap_chars * ch
        fill(1, t)
    return line


def modbus_rx_model(line, cpb):
    eng = pa.Engine(modbus_rx_program(), in_base=0, jmp_pin=0, in_right=True, clkdiv=cpb // MB_TICKS,
                    pins_in=lambda t: line[t - 2] if 2 <= t < len(line) + 2 else 1)
    words = []
    for _ in range(len(line) + 4 * cpb):
        eng.step()
        words += eng.rx
        eng.rx = []
    return words


def modbus_host_decode(words):
    """The host's side: character words up to MB_END make a frame; status as bench ModbusReceiver reports it."""
    frames, buf, status = [], bytearray(), "ok"
    for w in words:
        if w == MB_END:
            if status == "ok" and (len(buf) < 4 or mb_crc16(bytes(buf[:-2])) != buf[-2] | (buf[-1] << 8)):
                status = "crc"
            frames.append((status, bytes(buf)))
            buf, status = bytearray(), "ok"
        elif w == MB_LATE:
            status = "incomplete" if status == "ok" else status
        else:
            byte, par, stop = w & 0xFF, (w >> 8) & 1, (w >> 9) & 1
            assert w >> 10 == 0, hex(w)
            if par != mb_char_bits(byte, "even")[9] and status == "ok":
                status = "parity"
            if not stop and status == "ok":
                status = "framing"
            buf.append(byte)
    return frames


@cocotb.test()
async def test_modbus_rtu_model(dut):
    """R134 (L21, model first): at 625 clocks per bit (CLKDIV 25) the 29-word program delivers three frames as "ok";
    a gap of 1.4 characters inside a frame is still "ok", 1.6 is "incomplete"; frames 3.6 characters apart are two
    frames, 3.4 apart merge into one "incomplete" frame (as the bench receiver reports them); a parity flip and a bad
    CRC are reported by the host."""
    cpb = 625
    assert len(modbus_rx_program()) == 29
    dec = lambda **kw: modbus_host_decode(modbus_rx_model(modbus_line(MB_RX_FRAMES, cpb, **kw), cpb))
    assert dec() == [("ok", f) for f in MB_RX_FRAMES], dec()
    assert [st for st, _ in dec(gaps={1: {3: 1.4}})] == ["ok", "ok", "ok"]
    assert [st for st, _ in dec(gaps={1: {3: 1.6}})] == ["ok", "incomplete", "ok"]
    assert [st for st, _ in dec(frame_gap_chars=3.6)] == ["ok", "ok", "ok"]
    assert [st for st, _ in dec(frame_gap_chars=3.4)] == ["incomplete"]
    assert [st for st, _ in dec(bad_parity={0: {2}})] == ["parity", "ok", "ok"]
    assert [st for st, _ in dec(bad_crc=(2,))] == ["ok", "ok", "crc"]


async def modbus_rx_run(dut, frames, cpb, frame_gap_chars=4.0, gaps=None, send_cpb=None, oe_log=None, **send_kw):
    """Load the program, let bench ModbusMaster send `frames` (even parity), reading the RX FIFO whenever it holds a
    word. `gaps` per frame in characters, as `modbus_line`. `send_cpb`: the sender's clocks per bit when its baud rate
    is off (the program keeps CLKDIV = cpb / 25). `oe_log`: a set that gets uio_oe on every clock from reset (L25)."""
    host = await reset(dut)
    watching = [oe_log is not None]
    if oe_log is not None:
        async def watch():
            while watching[0]:
                await FallingEdge(dut.clk)
                oe_log.add(int(dut.uio_oe.value))
        cocotb.start_soon(watch())
    cpb_tx = send_cpb or cpb
    mst = ModbusMaster(dut.clk, in_bit(dut, "uio_in", 0), cpb_tx)          # idle high before the program runs
    await load(host, modbus_rx_program(), in_base=0, jmp_pin=0, in_right=True, clkdiv=cpb // MB_TICKS)
    await start(host)
    await ClockCycles(dut.clk, 50)
    got, done = [], [False]

    async def reader():
        while not done[0]:
            if (await status(host)) & 0x20:
                got.extend(await read_words(host, 1))
            else:
                await ClockCycles(dut.clk, 200)

    r = cocotb.start_soon(reader())
    ch = 11 * cpb_tx
    await mst.send(frames, frame_gap=frame_gap_chars * ch,
                   gaps={f: {k: g * ch for k, g in d.items()} for f, d in (gaps or {}).items()}, **send_kw)
    done[0] = True
    await r
    while (await status(host)) & 0x20:
        got.extend(await read_words(host, 1))
    watching[0] = False
    return got


@cocotb.test()
async def test_modbus_rtu_heldout(dut):
    """Held-out protocol Modbus RTU (receiver) from a program alone, chip-handled (the chip delimits frames and
    applies t1.5 and t3.5; the host checks parity and CRC, as R054 allows): at 625 clocks per bit (CLKDIV 25) the bench
    master's three frames arrive word for word as the model predicts and decode "ok"; a 1.6-character gap inside the
    second frame makes it "incomplete" on the RTL too."""
    cpb = 625
    got = await modbus_rx_run(dut, MB_RX_FRAMES, cpb)
    model = modbus_rx_model(modbus_line(MB_RX_FRAMES, cpb), cpb)
    assert got == model, ([hex(w) for w in got], [hex(w) for w in model])
    assert modbus_host_decode(got) == [("ok", f) for f in MB_RX_FRAMES], modbus_host_decode(got)
    got = await modbus_rx_run(dut, MB_RX_FRAMES, cpb, gaps={1: {3: 1.6}})
    assert [st for st, _ in modbus_host_decode(got)] == ["ok", "incomplete", "ok"], [hex(w) for w in got]


# ---- R136 (B9 step 3): Modbus RTU margins: sample points 3 ticks early (no RTL change) ----

MB_LONG = rtu_frame(0x22, 0x10, bytes(range(0x30, 0x30 + 28)))     # 32 bytes


@cocotb.test()
async def test_modbus_rtu_baud_margin_model(dut):
    """R136 (L21, model first): with the sample points 3 ticks early, senders from 4 % fast to 3 % slow decode "ok"
    (R135 measured R134's program at -2..+4 %: the fast side had 1 % to spare over the spec's 2 %), and the t1.5 and
    t3.5 boundaries stay at 1.5 and 3.5 characters (test_modbus_rtu_model). At 625 clocks per bit, CLKDIV 25."""
    cpb = 625
    frames = MB_RX_FRAMES + [MB_LONG]
    for pct in range(-4, 4):
        tx = cpb * (1 + pct / 100)
        got = modbus_host_decode(modbus_rx_model(modbus_line(frames, tx), cpb))
        assert got == [("ok", f) for f in frames], (pct, got)
    dut._log.info("Modbus RTU on the model: senders -4 % .. +3 % decode ok")


@cocotb.test()
async def test_modbus_rtu_baud_2pct(dut):
    """R136: on the RTL, bench ModbusMaster 2 % fast and 2 % slow (the receive tolerance the spec asks of a UART
    receiver) delivers four frames, one of 32 bytes, word for word as the model predicts, all "ok"."""
    cpb = 625
    frames = MB_RX_FRAMES + [MB_LONG]
    for f in (0.98, 1.02):
        got = await modbus_rx_run(dut, frames, cpb, send_cpb=cpb * f)
        model = modbus_rx_model(modbus_line(frames, cpb * f), cpb)
        assert got == model, (f, [hex(w) for w in got], [hex(w) for w in model])
        assert modbus_host_decode(got) == [("ok", fr) for fr in frames], (f, modbus_host_decode(got))


# ---- R137 (B9 step 4): Modbus RTU at 19200 baud from reset, and a 256-byte frame (no RTL change) ----

@cocotb.test()
async def test_modbus_rtu_19200_from_reset(dut):
    """R137: at 19200 baud and 60 MHz (3125 clocks per bit, CLKDIV 125, the spec's rate for t1.5 and t3.5 in
    characters) the bench master's three frames arrive word for word as the model predicts and decode "ok"; from
    reset to the last word the program never turns on a pin driver (L25: uio_oe is 0 on every clock)."""
    cpb = 3125
    oe = set()
    got = await modbus_rx_run(dut, MB_RX_FRAMES, cpb, oe_log=oe)
    model = modbus_rx_model(modbus_line(MB_RX_FRAMES, cpb), cpb)
    assert got == model, ([hex(w) for w in got], [hex(w) for w in model])
    assert modbus_host_decode(got) == [("ok", f) for f in MB_RX_FRAMES], modbus_host_decode(got)
    assert oe == {0}, oe


MB_MAX = rtu_frame(0x05, 0x10, bytes((i * 37 + 11) & 0xFF for i in range(252)))     # 256 bytes, Modbus's longest ADU


@cocotb.test()
async def test_modbus_rtu_256_byte_frame(dut):
    """R137 (L26): Modbus's longest frame, 256 bytes back to back, then a short one: at 625 clocks per bit one RX word
    per character is one word per 6875 clocks, far slower than the host port needs (256 at best), so the host keeps
    up: 256 + 1 + 8 + 1 words, equal to the model, both frames "ok"."""
    cpb = 625
    frames = [MB_MAX, MB_RX_FRAMES[0]]
    assert len(MB_MAX) == 256
    got = await modbus_rx_run(dut, frames, cpb)
    model = modbus_rx_model(modbus_line(frames, cpb), cpb)
    assert got == model, (len(got), len(model))
    assert len(got) == 256 + 1 + len(MB_RX_FRAMES[0]) + 1
    assert modbus_host_decode(got) == [("ok", f) for f in frames], [st for st, _ in modbus_host_decode(got)]


# ---- R140 (B9): held-out HDLC receiver on an NRZI line (ISA frozen at c09d6df; no RTL change) ----

from bench.protocols.hdlc import HdlcSender, HdlcReceiver, with_fcs, line_bits as hdlc_line_bits, nrzi as hdlc_nrzi, \
    fcs16 as hdlc_fcs16, GOOD_FCS as HDLC_GOOD, MIN_OCTETS as HDLC_MIN

HD_TICKS = 32                 # ticks per bit: CLKDIV = clocks per bit / 32
HD_FLAG, HD_ABORT = 0xFFFF0000, 0xFF000000


def hdlc_rx_program(n: int = 14, d: int = 12, dh: int = 14):
    """HDLC receiver on an NRZI line on input pin 0 (in_base 0, JMP pin 0, IN shifts right), 32 ticks per bit.
    NRZI by the program counter: one bit window per line level (center to center, a JMP PIN poll every 2 ticks, Y
    the poll count `n`); an edge in the window is a 0, none a 1. X counts the run of 1s down from 5. A 1 pushes
    nothing; a 0 pushes X << 16 (X = 1..5: 5 - X ones then a 0; X = 0: five 1s and a stuffed 0) and re-times the bit
    clock (`d`: from the edge to the new bit's center). A sixth 1 (JMP X-- falls through, X = 0xFFFF) enters a second
    window: an edge is a flag (pushes 0xFFFF0000, the same code as a 0), none an abort (pushes 0xFF000000, then waits
    for the next edge: `dh` from it to the center). The host expands the runs, drops the flag's leading 0, and checks
    octets, length and FCS. 39 instructions. R141: `d` 12 (was 10) centers the sender-rate range: -7..+6 % on the
    model (d 10: -8..+5). R142: `dh` 14 (was 13): after an idle line a single opening flag from a 6 % slow sender
    was read as an abort and its frames lost (dh 13: -7..+5 % after idle; 14 and 15: -7..+6, as inside frames)."""
    return [
        jmp(4, PIN),                 # 0 START
        wait(1, 0),                  # 1 HUNT_L: the next edge (a 0 after idle or an abort): not pushed
        set_(X, 5, delay=dh),        # 2
        jmp(21),                     # 3 -> W_H
        wait(0, 0),                  # 4 HUNT_H
        set_(X, 5, delay=dh),        # 5
        jmp(7),                      # 6 -> W_L
        set_(Y, n),                  # 7 W_L: line low; the window starts at a bit center
        jmp(17, PIN),                # 8 P_L: rose: a 0
        jmp(8, Y_DEC),               # 9
        jmp(7, X_DEC),               # 10: no edge: a 1
        set_(Y, n),                  # 11 SIX_L: a sixth 1
        jmp(17, PIN),                # 12: rose: a flag (X = 0xFFFF)
        jmp(12, Y_DEC),              # 13
        in_(SRC_X, 8),               # 14: a seventh 1: abort
        push(),                      # 15
        jmp(1),                      # 16 -> HUNT_L
        in_(SRC_X, 16, delay=d),     # 17 E_L: a 0 (or a flag); new level high
        push(),                      # 18
        set_(X, 5),                  # 19
        jmp(21),                     # 20 -> W_H
        set_(Y, n),                  # 21 W_H
        jmp(27, PIN),                # 22 P_H: still high
        in_(SRC_X, 16, delay=d),     # 23 E_H: fell: a 0; new level low
        push(),                      # 24
        set_(X, 5),                  # 25
        jmp(7),                      # 26 -> W_L
        jmp(22, Y_DEC),              # 27
        jmp(21, X_DEC),              # 28: no edge: a 1
        set_(Y, n),                  # 29 SIX_H
        jmp(35, PIN),                # 30
        in_(SRC_X, 16, delay=d),     # 31: fell: a flag
        push(),                      # 32
        set_(X, 5),                  # 33
        jmp(7),                      # 34
        jmp(30, Y_DEC),              # 35
        in_(SRC_X, 8),               # 36: abort
        push(),                      # 37
        jmp(4),                      # 38 -> HUNT_H
    ]


HD_RX_FRAMES = [with_fcs(bytes([0x7E, 0xFF, 0xFF, 0x7D, 0x00, 0x3F])), with_fcs(bytes(range(0x41, 0x41 + 20))),
                with_fcs(bytes([0xFF] * 8)), with_fcs(bytes([0x96, 0x70]))]


def hdlc_line(frames, cpb, lead=500, levels=None, **kw):
    """The line clock by clock as bench HdlcSender drives it (same running-time rounding), then idle high.
    `levels` (R142): NRZI levels to send instead of `frames`, as `HdlcSender.send_levels` takes them."""
    line, t, now = [1] * lead, 0.0, 0
    for v in (levels if levels is not None else hdlc_nrzi(hdlc_line_bits(frames, **kw))):
        t += cpb
        n = round(t) - now
        line.extend([v] * n)
        now += n
    return line + [1] * int(4 * cpb)


def hdlc_rx_model(line, cpb, prog=None):
    eng = pa.Engine(prog or hdlc_rx_program(), in_base=0, jmp_pin=0, in_right=True, clkdiv=cpb // HD_TICKS,
                    pins_in=lambda t: line[t - 2] if 2 <= t < len(line) + 2 else line[-1])
    words = []
    for _ in range(len(line) + 4 * cpb):
        eng.step()
        words += eng.rx
        eng.rx = []
    return words


def hdlc_host_decode(words):
    """The host's side: run words to bits, a flag word ends a frame (its leading 0 dropped), an abort word drops it;
    statuses as bench HdlcReceiver reports them."""
    frames, bits, opened = [], [], False
    octets = lambda b: bytes(sum(v << i for i, v in enumerate(b[k:k + 8])) for k in range(0, len(b) - 7, 8))
    for w in words:
        if w == HD_FLAG:
            content = bits[:-1]
            if opened and content:
                o = octets(content)
                st = ("align" if len(content) % 8 else "short" if len(o) < HDLC_MIN
                      else "fcs" if hdlc_fcs16(o) != HDLC_GOOD else "ok")
                frames.append((st, o))
            bits, opened = [], True
        elif w == HD_ABORT:
            if opened and bits:
                frames.append(("abort", octets(bits)))
            bits, opened = [], False
        else:
            x = w >> 16
            assert w & 0xFFFF == 0 and x <= 5, hex(w)
            bits += [1] * (5 - x) + ([0] if x else [])
    return frames


@cocotb.test()
async def test_hdlc_model(dut):
    """R140 (L21, model first): at 640 clocks per bit (CLKDIV 20) the 39-word program delivers four frames (flag
    octets, 0xFF runs, the 4-octet minimum inside) as "ok", with one shared flag or three between frames; a flipped
    FCS bit, an abort, three extra bits and a 3-octet frame are reported as the bench receiver reports them."""
    cpb = 640
    assert len(hdlc_rx_program()) == 39
    dec = lambda frames=HD_RX_FRAMES, **kw: hdlc_host_decode(hdlc_rx_model(hdlc_line(frames, cpb, **kw), cpb))
    assert dec() == [("ok", f) for f in HD_RX_FRAMES], dec()
    assert dec(flags_between=3) == [("ok", f) for f in HD_RX_FRAMES]
    assert [st for st, _ in dec(bad_fcs=(1,))] == ["ok", "fcs", "ok", "ok"]
    assert [st for st, _ in dec(abort=(1,))] == ["ok", "abort", "ok", "ok"]
    assert [st for st, _ in dec(extra_zeros={2: 3})] == ["ok", "ok", "align", "ok"]
    assert dec([bytes([1, 2, 3]), HD_RX_FRAMES[3]]) == [("short", bytes([1, 2, 3])), ("ok", HD_RX_FRAMES[3])]


async def hdlc_rx_run(dut, frames, cpb, send_cpb=None, oe_log=None, levels=None, **send_kw):
    """Load the program, let bench HdlcSender send `frames` (or NRZI `levels`, R142), reading the RX FIFO whenever
    it holds a word. `oe_log`: a set that gets uio_oe on every clock from reset (L25)."""
    host = await reset(dut)
    watching = [oe_log is not None]
    if oe_log is not None:
        async def watch():
            while watching[0]:
                await FallingEdge(dut.clk)
                oe_log.add(int(dut.uio_oe.value))
        cocotb.start_soon(watch())
    snd = HdlcSender(dut.clk, in_bit(dut, "uio_in", 0), send_cpb or cpb)          # idle high before the program runs
    await load(host, hdlc_rx_program(), in_base=0, jmp_pin=0, in_right=True, clkdiv=cpb // HD_TICKS)
    await start(host)
    await ClockCycles(dut.clk, 50)
    got, done = [], [False]

    async def reader():
        while not done[0]:
            if (await status(host)) & 0x20:
                got.extend(await read_words(host, 1))
            else:
                await ClockCycles(dut.clk, 200)

    r = cocotb.start_soon(reader())
    if levels is not None:
        await snd.send_levels(levels)
    else:
        await snd.send(frames, **send_kw)
    await ClockCycles(dut.clk, int(4 * (send_cpb or cpb)))
    done[0] = True
    await r
    while (await status(host)) & 0x20:
        got.extend(await read_words(host, 1))
    watching[0] = False
    return got


@cocotb.test()
async def test_hdlc_heldout(dut):
    """Held-out protocol HDLC on an NRZI line (receiver) from a program alone, chip-handled (the chip decodes NRZI,
    recovers the clock, removes stuffed 0s and finds flags and aborts; the host expands run words and checks the FCS,
    as R054 allows): at 640 clocks per bit (CLKDIV 20) the bench sender's four frames arrive word for word as the
    model predicts and decode "ok"; an aborted frame is reported "abort" on the RTL too and the next frame is "ok"."""
    cpb = 640
    got = await hdlc_rx_run(dut, HD_RX_FRAMES, cpb)
    model = hdlc_rx_model(hdlc_line(HD_RX_FRAMES, cpb), cpb)
    assert got == model, ([hex(w) for w in got], [hex(w) for w in model])
    assert hdlc_host_decode(got) == [("ok", f) for f in HD_RX_FRAMES], hdlc_host_decode(got)
    got = await hdlc_rx_run(dut, HD_RX_FRAMES, cpb, abort=(1,))
    assert [st for st, _ in hdlc_host_decode(got)] == ["ok", "abort", "ok", "ok"], [hex(w) for w in got]


# ---- R141 (B9 step 3): HDLC receiver margins (no RTL change) ----

@cocotb.test()
async def test_hdlc_rate_margin_model(dut):
    """R141 (L21, model first): senders from 7 % fast to 6 % slow decode four frames "ok" (the bit clock is re-timed
    on every edge; at most 7 bit times pass without one), with 1 or 3 flags between frames and around an abort; at
    8 % fast and 7 % slow some frame fails, so the range is measured, not assumed. A re-timing delay of 1 tick
    instead of 12 decodes only up to 1 % slow (the check that the delay matters)."""
    cpb = 640
    def ok(pct, prog=None, **kw):
        line = hdlc_line(HD_RX_FRAMES, cpb * (1 + pct / 100), **kw)
        try:
            return hdlc_host_decode(hdlc_rx_model(line, cpb, prog)) == [("ok", f) for f in HD_RX_FRAMES]
        except AssertionError:
            return False
    for pct in range(-7, 7):
        assert ok(pct) and ok(pct, flags_between=3), pct
    assert not ok(-8) and not ok(7)
    assert ok(1, hdlc_rx_program(d=1)) and not ok(2, hdlc_rx_program(d=1))
    for pct in (-7, 6):
        line = hdlc_line(HD_RX_FRAMES, cpb * (1 + pct / 100), abort=(1,))
        assert [st for st, _ in hdlc_host_decode(hdlc_rx_model(line, cpb))] == ["ok", "abort", "ok", "ok"], pct


@cocotb.test()
async def test_hdlc_rate_3pct_from_reset(dut):
    """R141: on the RTL, bench HdlcSender 3 % fast and 3 % slow delivers the four frames word for word as the model
    predicts, all "ok"; from reset to the last word the program never turns on a pin driver (L25: uio_oe only 0)."""
    cpb = 640
    for f in (0.97, 1.03):
        oe = set()
        got = await hdlc_rx_run(dut, HD_RX_FRAMES, cpb, send_cpb=cpb * f, oe_log=oe)
        model = hdlc_rx_model(hdlc_line(HD_RX_FRAMES, cpb * f), cpb)
        assert got == model, (f, [hex(w) for w in got], [hex(w) for w in model])
        assert hdlc_host_decode(got) == [("ok", fr) for fr in HD_RX_FRAMES], (f, hdlc_host_decode(got))
        assert oe == {0}, oe


# ---- R142 (B9 step 4): HDLC idle mark between frames, a 256-octet frame (no RTL change) ----

def hdlc_idle_bits(groups, idle, open_flags=1):
    """Frame groups separated by `idle` 1s after each closing flag (RFC 1662 5.4: 15 or more 1s is an idle line; 7
    to 14 an abort, here outside a frame), each group opened again by `open_flags` flags; NRZI-ready bits."""
    bits = []
    for g, frames in enumerate(groups):
        bits += hdlc_line_bits(frames, open_flags=open_flags, lead_ones=16 if g == 0 else 0,
                               trail_ones=idle if g < len(groups) - 1 else 16)
    return bits


HD_IDLE_GROUPS = [HD_RX_FRAMES[:1], HD_RX_FRAMES[1:2], HD_RX_FRAMES[2:]]


@cocotb.test()
async def test_hdlc_idle_between_frames_model(dut):
    """R142 (L21, model first): after 15, 16 or 40 1s of idle mark the receiver sends one abort word per idle stretch
    (the host ignores it: no frame is open), waits for the next edge, and the four frames decode "ok" with one or two
    opening flags after each idle, for senders from 7 % fast to 6 % slow (R141's range inside frames). Seven 1s (an
    abort outside a frame) also lose nothing (at 7 % fast they read as a flag, which is harmless here). The hunt's
    delay matters: with 13 ticks instead of 14 a single opening flag from a 6 % slow sender reads as an abort and
    frames are lost (found in R142; the bench's two opening flags had hidden it)."""
    cpb = 640
    words = lambda idle, pct, of=1, prog=None: hdlc_rx_model(
        hdlc_line(None, cpb * (1 + pct / 100), levels=hdlc_nrzi(hdlc_idle_bits(HD_IDLE_GROUPS, idle, of))), cpb, prog)
    all_ok = [("ok", f) for f in HD_RX_FRAMES]
    for idle in (15, 16, 40):
        for of in (1, 2):
            for pct in (-7, -3, 0, 3, 6):
                w = words(idle, pct, of)
                assert hdlc_host_decode(w) == all_ok, (idle, of, pct, hdlc_host_decode(w))
                assert w.count(HD_ABORT) == len(HD_IDLE_GROUPS), (idle, of, pct, w.count(HD_ABORT))
    for pct in range(-7, 7):
        assert hdlc_host_decode(words(7, pct)) == all_ok, pct
    assert hdlc_host_decode(words(15, 5, prog=hdlc_rx_program(dh=13))) == all_ok
    assert hdlc_host_decode(words(15, 6, prog=hdlc_rx_program(dh=13))) != all_ok


@cocotb.test()
async def test_hdlc_idle_between_frames(dut):
    """R142: on the RTL, 15 1s of idle mark (exact rate) and 40 (sender 3 % slow) between frame groups, each opened
    by a single flag, give the model's words exactly; the four frames decode "ok" and bench HdlcReceiver, watching
    the same line, reports the same four frames."""
    cpb = 640
    for idle, f in ((15, 1.0), (40, 1.03)):
        levels = hdlc_nrzi(hdlc_idle_bits(HD_IDLE_GROUPS, idle))
        rcv = HdlcReceiver(dut.clk, lambda: int(dut.uio_in.value) & 1 if dut.uio_in.value.is_resolvable else 1, cpb * f)
        task = cocotb.start_soon(rcv.run())
        got = await hdlc_rx_run(dut, None, cpb, send_cpb=cpb * f, levels=levels)
        rcv.stop()
        await task
        model = hdlc_rx_model(hdlc_line(None, cpb * f, levels=levels), cpb)
        assert got == model, (idle, [hex(w) for w in got], [hex(w) for w in model])
        assert hdlc_host_decode(got) == [("ok", f) for f in HD_RX_FRAMES], (idle, hdlc_host_decode(got))
        assert rcv.frames == [("ok", f) for f in HD_RX_FRAMES], (idle, rcv.frames)


HD_LONG = with_fcs(bytes((i * 37 + 11) & 0xFF for i in range(200)) + bytes(56))   # 256 octets before the FCS


@cocotb.test()
async def test_hdlc_256_octet_frame(dut):
    """R142 (L26): a 256-octet frame (AX.25's default information field; 56 zero octets at its end, where every bit
    is a 0 and so one RX word per bit, the host's heaviest load: one word per 640 clocks against about 408 to read
    one) then a short frame: the words equal the model's, both frames "ok"."""
    cpb = 640
    frames = [HD_LONG, HD_RX_FRAMES[3]]
    assert len(HD_LONG) == 258
    got = await hdlc_rx_run(dut, frames, cpb)
    model = hdlc_rx_model(hdlc_line(frames, cpb), cpb)
    assert got == model, (len(got), len(model))
    assert hdlc_host_decode(got) == [("ok", f) for f in frames], [st for st, _ in hdlc_host_decode(got)]
    dut._log.info(f"256-octet frame: {len(got)} RX words")


# ---- R151 (B9 model 5, step 2): ISO 7816-3 T=0 reader, activation and ATR (no RTL change) ----

ISO_READER_TEXT = program_text("iso7816_reader.pio")   # R154 moved the text there; its words: ISO_READER_WORDS
ISO_CFG = dict(base=0, count=3, out_base=0, out_count=1, in_base=0, in_right=True, side_base=1, side_count=1,
               jmp_pin=0, clkdiv=8)
ISO_IDLE, ISO_ACT, ISO_RECV = 0, 1, 2
ISO_GAP = 20 * ISO_ETU          # RECV timeout between characters: 20 etu of idle line


def iso_reader_program(defines=None):
    return pa.assemble_text(ISO_READER_TEXT, defines)[0]


def iso_word(cmd, n=0):
    assert 0 <= cmd < 4 and 0 <= n < 1 << 16
    return cmd | n << 2


def iso_atr_script(first=45000, recvs=8):
    """ACT (RST low 501 card clocks), a RECV long enough for any ATR delay (400-40000), then RECVs with a 20-etu
    timeout; then IDLE words, so the dispatch PULL never finds the FIFO empty (CLK would stop)."""
    return [iso_word(ISO_ACT, 500), iso_word(ISO_RECV, first)] + [iso_word(ISO_RECV, ISO_GAP)] * recvs


def iso_decode(words):
    """Host side: (bytes with good parity, characters with a parity error, timeout words)."""
    got, errors, timeouts = [], 0, 0
    for w in words:
        if (w >> 22) & 1:
            assert w == 0xFFFF0000, hex(w)
            timeouts += 1
            continue
        assert w & 0x3FFFFF == 0, hex(w)
        b, p = (w >> 23) & 0xFF, w >> 31
        if p != iso_parity(b):
            errors += 1
        else:
            got.append(b)
    return bytes(got), errors, timeouts


def iso_alternation_errors(prog):
    """Static check that CLK never pauses: every instruction has delay 0 and the opposite side bit of each of its
    successors (fall-through and jump target), over every address reachable from 0."""
    errs, seen, todo = [], set(), [0]
    while todo:
        pc = todo.pop()
        if pc in seen:
            continue
        seen.add(pc)
        w = prog[pc]
        op, delay, side, arg = w >> 20, (w >> 12) & 0xFF, (w >> 10) & 1, w & 0x3FF
        if delay or op == pa.OP_WAIT:
            errs.append((pc, "delay or wait"))
        succ = []
        if op == pa.OP_JMP:
            succ.append(((arg >> 8) & 1) << 5 | (arg & 0x1F))
            if (arg >> 5) & 7 != pa.ALWAYS:
                succ.append((pc + 1) % pa.DEPTH)
        else:
            succ.append((pc + 1) % pa.DEPTH)
        for s_ in succ:
            if s_ >= len(prog) or (prog[s_] >> 10) & 1 == side:
                errs.append((pc, s_))
            todo.append(s_)
    return errs


def iso_stall_points(prog):
    """Every reachable instruction that can stall (PULL, PUSH, WAIT): the static check above cannot cover these, so
    CLK keeps running there only while the host keeps the TX FIFO ahead and the RX FIFO read (R153)."""
    seen, todo = set(), [0]
    while todo:
        pc = todo.pop()
        if pc in seen:
            continue
        seen.add(pc)
        w = prog[pc]
        op, arg = w >> 20, w & 0x3FF
        if op == pa.OP_JMP:
            todo.append(((arg >> 8) & 1) << 5 | (arg & 0x1F))
            if (arg >> 5) & 7 != pa.ALWAYS:
                todo.append((pc + 1) % pa.DEPTH)
        else:
            todo.append((pc + 1) % pa.DEPTH)
    return sorted(pc for pc in seen if prog[pc] >> 20 in (pa.OP_PULL, pa.OP_PUSH, pa.OP_WAIT))


def iso_card(dut, line, get_out, get_oe, **card_kw):
    """The bench card on the design's pins: CLK = pin 1, RST = pin 2 (0 while not driven), I/O = `line`."""
    clk_hz = 1e12 / CLK_PERIOD_PS
    return SmartCard(dut.clk, lambda: (get_out() & get_oe()) >> 1 & 1, lambda: (get_out() & get_oe()) >> 2 & 1,
                     line, clk_hz=clk_hz, **card_kw)


def iso_stop_when(words, n_chars):
    """Stop once `n_chars` characters and then a timeout word have arrived."""
    chars = [w for w in words if not (w >> 22) & 1]
    return len(chars) >= n_chars and words and words[-1] == 0xFFFF0000


class IsoListHost:
    """R151's host: a fixed list of words, then IDLE words; done once `n_chars` characters and then a timeout word
    have arrived."""

    def __init__(self, script, n_chars):
        self.queue, self.n_chars, self.words = list(script), n_chars, []

    def word(self):
        return self.queue.pop(0) if self.queue else iso_word(ISO_IDLE, 0xFFFF)

    def take(self, w):
        self.words.append(w)

    def done(self):
        return iso_stop_when(self.words, self.n_chars)


def iso_host(script, n_chars):
    return IsoListHost(script, n_chars) if isinstance(script, list) else script


async def iso_model_run(dut, script, n_chars=None, prog=None, max_clocks=3_000_000, cfg=None, host_period=1,
                        probe=None, **card_kw):
    """Model first (L21): the reference engine runs the program clock by clock against the bench card (cocotb
    coroutines on the design clock; the DUT itself is not used). The host (a word list, or an IsoT0Host) fills the
    TX FIFO whenever it has room and takes every RX word at once (R153: only every `host_period` clocks, a host
    that answers late; `cfg` replaces ISO_CFG values, e.g. the clock divider). `probe(engine, line history)` is
    called before each clock's step (R158). Returns (RX words, card)."""
    host = iso_host(script, n_chars)
    cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_PS, unit="ps").start())
    hist = []
    eng = pa.Engine(prog or iso_reader_program(), pins_in=lambda t: hist[t - 2] if t >= 2 else 1,
                    **{**ISO_CFG, **(cfg or {})})
    line = OpenDrainLine(dut.clk, pullers=[design_puller(lambda: eng.pins_out & 1, lambda: eng.pins_oe & 1)])
    card = iso_card(dut, line, lambda: eng.pins_out, lambda: eng.pins_oe, **card_kw)
    task = cocotb.start_soon(card.run())
    words = []
    for clock in range(max_clocks):
        await FallingEdge(dut.clk)
        hist.append(line.level())
        if clock % host_period == 0:
            for w in eng.rx:
                words.append(w)
                host.take(w)
            eng.rx = []
            while len(eng.fifo) < pa.FIFO_DEPTH:
                w = host.word()
                if w is None:
                    break
                eng.fifo.append(w)
        if probe:
            probe(eng, hist)
        eng.step()
        if host.done():
            break
    else:
        assert False, "no end"
    card.stop()
    await ClockCycles(dut.clk, 2)
    return words, card


async def iso_rtl_run(dut, script, n_chars=None, prog=None, max_clocks=3_000_000, oe_log=None, **card_kw):
    """The same on the RTL: the host loads the program over SPI, then keeps the TX FIFO full (a word only when the
    status byte shows room) and reads the RX FIFO whenever it holds a word. `oe_log` gets uio_oe every clock."""
    from cocotb.utils import get_sim_time
    host = await reset(dut)
    line = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 0), out_bit(dut, "uio_oe", 0))],
                         observers=[in_bit(dut, "uio_in", 0)])
    lt = cocotb.start_soon(line.run())
    watching = [oe_log is not None]
    if oe_log is not None:
        async def watch():
            while watching[0]:
                await FallingEdge(dut.clk)
                oe_log.add(int(dut.uio_oe.value))
        cocotb.start_soon(watch())
    card = iso_card(dut, line, lambda: int(dut.uio_out.value), lambda: int(dut.uio_oe.value), **card_kw)
    task = cocotb.start_soon(card.run())
    await load(host, prog or iso_reader_program(), **ISO_CFG)
    sh, words = iso_host(script, n_chars), []
    first = []
    while len(first) < pa.FIFO_DEPTH:
        w = sh.word()
        if w is None:
            break
        first.append(w)
    await host.transfer(pa.write_fifo(*first))
    await start(host)
    t0 = get_sim_time(unit="ps")
    nxt = None
    while not sh.done():
        assert get_sim_time(unit="ps") - t0 < max_clocks * CLK_PERIOD_PS, "no end"
        st = await status(host)
        if nxt is None:
            nxt = sh.word()
        if st & 0x20:
            for w in await read_words(host, 1):
                words.append(w)
                sh.take(w)
        elif nxt is not None and (st >> 2) & 7 < pa.FIFO_DEPTH:
            await host.transfer(pa.write_fifo(nxt))
            nxt = None
        else:
            await ClockCycles(dut.clk, 100)
    card.stop()
    line.stop()
    watching[0] = False
    await ClockCycles(dut.clk, 2)
    return words, card


@cocotb.test()
async def test_iso7816_reader_model(dut):
    """R151 (L21, model first): the reader program on the reference engine against the bench card, CLK at
    3.75 MHz (CLKDIV 8, 50 % duty), with no violations: CLK never pauses (static check: every reachable instruction
    has delay 0 and the opposite side bit of each successor), RST low 500+ card clocks, the ATR (3B 02 14 50) at an
    ATR delay of 1000 card clocks, then a timeout word. With the card sending ATR character 1 (T0) with a wrong
    parity bit once, the program gives the error signal, the card repeats it, and the host gets the right ATR plus
    one character it drops. A bit time 1/6 short (YB 153) fails to read the ATR (the timing matters)."""
    prog = iso_reader_program()
    assert len(prog) == 59, len(prog)
    assert iso_alternation_errors(prog) == []
    words, card = await iso_model_run(dut, iso_atr_script(), 4)
    assert iso_decode(words) == (ISO_ATR, 0, 1), ([hex(w) for w in words], iso_decode(words))
    assert card.violations == [] and card.log == [("atr", ISO_ATR)] and card.repeats == 0, (card.violations, card.log)
    words, card = await iso_model_run(dut, iso_atr_script(), 5, bad_parity=(1,))
    assert iso_decode(words) == (ISO_ATR, 1, 1), ([hex(w) for w in words], iso_decode(words))
    assert card.violations == [] and card.repeats == 1 and card.log == [("atr", ISO_ATR)], (card.violations, card.repeats)
    try:
        words, card = await iso_model_run(dut, iso_atr_script(), 4, prog=iso_reader_program({"YB": 153}),
                                          max_clocks=1_000_000)
        mutant_ok = iso_decode(words)[0] == ISO_ATR
    except AssertionError:                      # a malformed word (a start bit read as 1) or no end: a failure too
        mutant_ok = False
    assert not mutant_ok, [hex(w) for w in words]


@cocotb.test()
async def test_iso7816_reader_heldout(dut):
    """Held-out protocol ISO 7816-3 T=0, the design as the reader, from a program alone (R151: activation and ATR):
    on the RTL, with the host feeding script words over SPI, the RX words equal the model's word for word, the ATR
    decodes, the card reports no violation (CLK 3.75 MHz, 50 % duty, never paused; RST low long enough), and a
    wrong parity bit in T0 is signalled and repeated. uio_oe is 0 from reset until the program drives CLK and RST,
    and I/O is only ever driven low (the open-drain check raises otherwise)."""
    oe = set()
    words, card = await iso_rtl_run(dut, iso_atr_script(), 4, oe_log=oe)
    model, _ = await iso_model_run(dut, iso_atr_script(), 4)
    assert words == model, ([hex(w) for w in words], [hex(w) for w in model])
    assert iso_decode(words) == (ISO_ATR, 0, 1) and card.violations == [], (iso_decode(words), card.violations)
    assert 0 in oe and oe <= {0, 6, 7}, oe
    words, card = await iso_rtl_run(dut, iso_atr_script(), 5, bad_parity=(1,))
    model, _ = await iso_model_run(dut, iso_atr_script(), 5, bad_parity=(1,))
    assert words == model, ([hex(w) for w in words], [hex(w) for w in model])
    assert iso_decode(words) == (ISO_ATR, 1, 1) and card.violations == [] and card.repeats == 1, \
        (iso_decode(words), card.violations, card.repeats)


# ---- R152 (B9 model 5, step 3): ISO 7816-3 T=0 reader, SEND and commands (no RTL change) ----

ISO_SEND = 3
ISO_T0_GAP = 8 * ISO_ETU        # RECV timeout inside a command: the card answers 12-16 etu after a start
ISO_SEND_IDLE = 3 * ISO_ETU     # after each SEND (11 etu): characters 14 etu apart, a repetition 2.5 etu after
                                # the card's error signal ends, and 3 etu for the host to answer an ACK or NACK
ISO_ACK, ISO_NACK = 0x80000000, 0


def iso_send_word(b, bad_parity=False):
    """SEND: 11 pin directions, 1 = pull low: start, data LSB first, parity (even), then 0 (released at 10 etu)."""
    levels = [0] + [(b >> i) & 1 for i in range(8)] + [iso_parity(b) ^ int(bad_parity), 1]
    return iso_word(ISO_SEND, sum((1 - v) << k for k, v in enumerate(levels)))


def iso_t0_session(cmds, log, rst_low=500, gap=ISO_T0_GAP):
    """The host's T=0 logic as a generator of operations: ("act", n), ("recv", count, first timeout) -> bytes,
    ("send", byte). Activation, the ATR (TS, T0, then T0's count of historical bytes), then each command: the
    header, the procedure byte, then the data either way and SW1 SW2 (an unknown INS: SW without a procedure byte).
    `log` gets ("atr", bytes) and (header, data, sw)."""
    yield ("act", rst_low)
    ts_t0 = yield ("recv", 2, 45000)
    hist = yield ("recv", ts_t0[1] & 0x0F, gap)
    log.append(("atr", ts_t0 + hist))
    for header, data in cmds:
        for b in header:
            yield ("send", b)
        proc = (yield ("recv", 1, gap))[0]
        if proc != header[1]:
            sw2 = yield ("recv", 1, gap)
            log.append((header, b"", bytes([proc]) + sw2))
            continue
        got = b""
        if data:
            for b in data:
                yield ("send", b)
        else:
            got = yield ("recv", header[4] or 256, gap)
        log.append((header, got, (yield ("recv", 2, gap))))


class IsoT0Host:
    """Runs an iso_t0_session against the reader program through its TX and RX FIFOs.
    RECV: keeps (characters still needed + 1) RECV words issued, so a character the card repeats after an error
    signal is always being listened for and the dispatch never finds the FIFO empty; a spare RECV left at the end
    of a phase serves the next receive phase, or, before the reader sends, times out (that is also the 12 etu
    turnaround). A word with a parity
    error is dropped (the program has given the error signal; the card repeats). SEND: one SEND and an IDLE of 3
    etu, then the next only after the SEND's result; a NACK sends the same character again. When the session ends:
    IDLE words. `bad_send`: indices of the host's characters sent once with a wrong parity bit. `etu` and `gap`
    (R158): the bit time and the RECV timeout inside a command, in card clocks."""

    def __init__(self, cmds, bad_send=(), etu=ISO_ETU, gap=None):
        self.log, self.bad_send = [], set(bad_send)
        self.gap, self.send_idle = 8 * etu if gap is None else gap, 3 * etu
        self.gen = iso_t0_session(cmds, self.log, gap=self.gap)
        self.inflight = []            # "cur" (a RECV of this phase), "old" (a spare RECV), "send", in FIFO order
        self.words, self.strays = [], []
        self.signalled = self.repeats = self.timeouts = self.n_sent = 0
        self._next(None)

    def _next(self, value):
        try:
            self.op = self.gen.send(value)
        except StopIteration:
            self.op = None
        if self.op and self.op[0] == "recv":
            self.chars, self.first = [], True
            if self.op[1] == 0:
                self._next(b"")
        elif self.op and self.op[0] == "send":
            self.state = "issue"

    def word(self):
        op = self.op
        if op is None:
            return iso_word(ISO_IDLE, 0xFFFF) if not self.inflight else None
        if op[0] == "act":
            self._next(None)
            return iso_word(ISO_ACT, op[1])
        if op[0] == "recv":
            if self.inflight.count("cur") < op[1] - len(self.chars) + 1:
                self.inflight.append("cur")
                t, self.first = (op[2] if self.first else self.gap), False
                return iso_word(ISO_RECV, t)
            return None
        if self.state == "issue":
            self.state = "idle"
            self.inflight.append("send")
            bad = self.n_sent in self.bad_send
            self.bad_send.discard(self.n_sent)
            return iso_send_word(op[1], bad)
        if self.state == "idle":
            self.state = "wait"
            return iso_word(ISO_IDLE, self.send_idle)
        return None

    def take(self, w):
        self.words.append(w)
        kind = self.inflight.pop(0)
        if kind == "send":
            assert w in (ISO_ACK, ISO_NACK), hex(w)
            if w == ISO_ACK:
                self.n_sent += 1
                self._next(None)
            else:
                self.repeats += 1
                self.state = "issue"
            return
        if w == 0xFFFF0000:
            self.timeouts += 1
            return
        if kind == "old":
            self.strays.append(w)
            return
        b, errors, _ = iso_decode([w])
        if errors:
            self.signalled += 1
            return
        self.chars.append(b[0])
        if len(self.chars) == self.op[1]:
            self._next(bytes(self.chars))
            if not (self.op and self.op[0] == "recv"):  # spare RECVs serve a following receive phase, else time out
                self.inflight = ["old" if k == "cur" else k for k in self.inflight]
            else:
                self.first = False

    def done(self):
        return self.op is None and not self.inflight


ISO_CMDS = [(bytes([0x00, 0xB0, 0x00, 0x10, 0x04]), b""),
            (bytes([0x00, 0xD6, 0x00, 0x20, 0x02]), b"\xde\xad"),
            (bytes([0x00, 0xB0, 0x00, 0x1F, 0x03]), b""),
            (bytes([0x00, 0xA4, 0x00, 0x00, 0x02]), b"")]


def iso_expected(card_mem):
    mem = bytearray(card_mem)
    return [("atr", ISO_ATR),
            (ISO_CMDS[0][0], bytes(mem[0x10:0x14]), b"\x90\x00"),
            (ISO_CMDS[1][0], b"", b"\x90\x00"),
            (ISO_CMDS[2][0], bytes(mem[0x1F:0x20]) + b"\xde\xad", b"\x90\x00"),
            (ISO_CMDS[3][0], b"", b"\x6d\x00")]


ISO_MEM0 = bytes((i * 7 + 3) & 0xFF for i in range(256))      # the bench card's memory before any UPDATE


@cocotb.test()
async def test_iso7816_reader_commands_model(dut):
    """R152 (L21, model first): the 59-word reader (SEND added in 10 words) runs a whole T=0 session against the
    bench card at 3.75 MHz: activation, ATR, READ BINARY 4 bytes, UPDATE BINARY 2 bytes, READ back across the
    update, an unknown INS (SW 6D 00), with no violations (CLK never paused, characters 12 etu apart, the line
    turned round after 12 etu) and no error signals."""
    prog = iso_reader_program()
    assert len(prog) == 59 and iso_alternation_errors(prog) == []
    host = IsoT0Host(ISO_CMDS)
    words, card = await iso_model_run(dut, host, max_clocks=40_000_000)
    assert host.log == iso_expected(ISO_MEM0), host.log
    assert card.violations == [] and card.signalled == card.repeats == 0, (card.violations, card.signalled)
    assert host.signalled == host.repeats == 0 and host.strays == [], (host.signalled, host.repeats, host.strays)
    assert [e[0] for e in card.log] == ["atr", "read", "update", "read", "unknown"], card.log


@cocotb.test()
async def test_iso7816_reader_commands_errors_model(dut):
    """R152 (model; a test of its own since R175): both error directions: the card sends T0 and a READ
    data byte with a wrong parity bit once (the program signals, the card repeats), the card refuses the reader's
    7th character once (the program reads the error signal at 11 etu, the host sends it again), and the host
    sends P1 of the first header with a wrong parity bit once (the card signals, the host repeats)."""
    prog = iso_reader_program()
    host = IsoT0Host(ISO_CMDS, bad_send=(2,))
    words, card = await iso_model_run(dut, host, max_clocks=40_000_000, bad_parity=(1, 7), nack=(6,))
    assert host.log == iso_expected(ISO_MEM0), host.log
    assert card.violations == [] and host.strays == [], (card.violations, host.strays)
    assert (host.signalled, card.repeats, card.signalled, host.repeats) == (2, 2, 2, 2), \
        (host.signalled, card.repeats, card.signalled, host.repeats)


@cocotb.test()
async def test_iso7816_reader_commands(dut):
    """Held-out protocol ISO 7816-3 T=0, the design as the reader (R152): the whole session of the model test on
    the RTL, the host feeding script words over SPI: the same log, the RX words equal the model's word for word,
    no violations."""
    host = IsoT0Host(ISO_CMDS)
    words, card = await iso_rtl_run(dut, host, max_clocks=40_000_000)
    mhost = IsoT0Host(ISO_CMDS)
    model, _ = await iso_model_run(dut, mhost, max_clocks=40_000_000)
    assert host.log == iso_expected(ISO_MEM0) and card.violations == [], (host.log, card.violations)
    assert words == model, (len(words), len(model))


@cocotb.test()
async def test_iso7816_reader_commands_errors(dut):
    """R152 (RTL; a test of its own since R175, so it runs beside the one above): the session with both error
    directions gives the same counts as on the model."""
    host = IsoT0Host(ISO_CMDS, bad_send=(2,))
    words, card = await iso_rtl_run(dut, host, max_clocks=40_000_000, bad_parity=(1, 7), nack=(6,))
    assert host.log == iso_expected(ISO_MEM0) and card.violations == [], (host.log, card.violations)
    assert (host.signalled, card.repeats, card.signalled, host.repeats) == (2, 2, 2, 2), \
        (host.signalled, card.repeats, card.signalled, host.repeats)


# ---- R153 (B9 model 5, step 4): ISO 7816 reader margins (no RTL change, no bench change) ----

@cocotb.test()
async def test_iso7816_reader_margins_model(dut):
    """R153 (model): the two instructions where CLK can stop are exactly the dispatch PULL and the receive PUSH
    (both host-bound; everything else alternates, statically). ATR delays at both ends of 400-40000 card clocks
    read the ATR with no violations."""
    prog, labels = pa.assemble_text(ISO_READER_TEXT)
    assert iso_stall_points(prog) == [labels["disp"], labels["e8"] + 1], iso_stall_points(prog)
    for delay in (400, 40000):
        words, card = await iso_model_run(dut, iso_atr_script(), 4, atr_delay=delay)
        assert iso_decode(words) == (ISO_ATR, 0, 1) and card.violations == [], (delay, card.violations)

@cocotb.test()
async def test_iso7816_reader_clkdiv_model(dut):
    """R153 (model; a test of its own since R175): the program does not depend on the clock divider: CLKDIV 7
    (4.29 MHz) and 30 (1.00 MHz) read the ATR with no violations, and the card flags CLKDIV 6 (5.0002 MHz at this
    harness's 60.0024 MHz) and 31 (0.968 MHz), which shows its 1-5 MHz check is live."""
    for div, flag in ((7, None), (30, None), (6, "CLK 5.000"), (31, "CLK 0.968")):
        words, card = await iso_model_run(dut, iso_atr_script(), 4, cfg={"clkdiv": div})
        assert iso_decode(words) == (ISO_ATR, 0, 1), (div, iso_decode(words))
        if flag is None:
            assert card.violations == [], (div, card.violations)
        else:
            assert any(v.startswith(flag) for v in card.violations), (div, card.violations)

@cocotb.test()
async def test_iso7816_reader_host_latency_model(dut):
    """R153 (model; a test of its own since R175): a host that looks at the FIFOs only every 17000 clocks (under the
    3-etu IDLE after a SEND, 17856) still runs ATR and a READ cleanly; every 24000 clocks lets the dispatch PULL find
    the FIFO empty and the card sees CLK stop (the host bounds latency, C39)."""
    cmd = [(bytes([0x00, 0xB0, 0x00, 0x05, 0x01]), b"")]
    host = IsoT0Host(cmd)
    words, card = await iso_model_run(dut, host, host_period=17000)
    assert host.log == [("atr", ISO_ATR), (cmd[0][0], ISO_MEM0[5:6], b"\x90\x00")] and card.violations == [], \
        (host.log, card.violations)
    host = IsoT0Host(cmd)
    words, card = await iso_model_run(dut, host, host_period=24000)
    assert any(v.startswith("CLK 0.") for v in card.violations), card.violations


@cocotb.test()
async def test_iso7816_reader_atr_delay_40000(dut):
    """R153 (RTL): the longest ATR delay (40000 card clocks, 10.7 ms at 3.75 MHz) with the ATR-only script: RX
    words equal the model's, the ATR decodes, no violations."""
    words, card = await iso_rtl_run(dut, iso_atr_script(), 4, atr_delay=40000)
    model, _ = await iso_model_run(dut, iso_atr_script(), 4, atr_delay=40000)
    assert words == model, ([hex(w) for w in words], [hex(w) for w in model])
    assert iso_decode(words) == (ISO_ATR, 0, 1) and card.violations == [], (iso_decode(words), card.violations)


# ---- R158 (B9 model 5): a card that answers late (bench `SmartCard(answer_etu)`, R156; no RTL change) ----

def iso_lag_probe(lags):
    """Records, for every start edge the program takes, the design clocks from the line's fall to the instruction that
    starts the character's timing (rpoll + 1)."""
    _, labels = pa.assemble_text(ISO_READER_TEXT)

    def probe(eng, hist):
        if eng.t % eng.div == 0 and eng.pc == labels["rpoll"] + 1 and not eng.delay:
            n = len(hist) - 1
            k = n
            while k > 0 and hist[k - 1] == 0:
                k -= 1
            lags.append(n - k)
    return probe


ISO_FAST = dict(YB=22, YS=10)        # one etu = 96 instructions = 48 card clocks, about 8 times faster to simulate


ISO_LATE_CMD = [(bytes([0x00, 0xB0, 0x00, 0x05, 0x01]), b"")]


class IsoGapHost(IsoT0Host):
    """A wrong host: it puts an IDLE of 1 etu between two RECVs, so nobody listens for 1 etu."""

    def word(self):
        if getattr(self, "owed", False):
            self.owed = False
            return iso_word(ISO_IDLE, self.send_idle // 3)
        w = super().word()
        self.owed = w is not None and self.op is not None and self.op[0] == "recv" and w & 3 == ISO_RECV
        return w


async def iso_late_session(dut, host, answer, lags=None):
    """One late answer on the model at 48 card clocks per etu: True if the log is right and nothing was violated."""
    _, card = await iso_model_run(dut, host, prog=iso_reader_program(ISO_FAST), etu=48, atr_delay=400, answer_etu=answer,
                                  probe=iso_lag_probe([] if lags is None else lags), max_clocks=1_500_000)
    want = [("atr", ISO_ATR), (ISO_LATE_CMD[0][0], ISO_MEM0[5:6], b"\x90\x00")]
    return host.log == want and card.violations == [] and host.signalled == 0


async def iso_late_sweep(dut, gaps):
    worst = []
    for gap in gaps:
        lags = []
        assert await iso_late_session(dut, IsoT0Host(ISO_LATE_CMD, etu=48, gap=gap), 40, lags), gap
        worst.append(max(lags))
    return worst


@cocotb.test()
async def test_iso7816_reader_late_card_model(dut):
    """R158 (model): a card that answers a header late. The host listens in RECVs of `gap` card clocks, one after the
    other; between two the program does not look at the line. The gap is swept in steps of one card clock so that the
    answer's start edge (40 etu after the last header character's) crosses that hole: the edge is then taken at most
    127 clocks after it fell (15 when the program is polling), 0.02 of a 372-clock etu, and the command works at every
    step. Run at 48 card clocks per etu (the lag is in instructions, so it does not depend on the etu, and is 8 times
    larger against the bit). The sweep's second half and the cases below are tests of their own since R175. An answer after 1000 etu, across more than 100 RECVs, works too. A host that leaves 1 etu
    between RECVs loses the answer when its start edge falls in that hole (gaps 1210 and 1230; at 1100 it does not)."""
    worst = await iso_late_sweep(dut, range(1229, 1235))
    assert worst == [15, 15, 31, 47, 63, 79], worst


@cocotb.test()
async def test_iso7816_reader_late_card_sweep2_model(dut):
    """R158 (model): the second half of the sweep above, with the worst case: 127 clocks."""
    worst = await iso_late_sweep(dut, range(1235, 1240))
    assert worst == [95, 111, 127, 15, 15], worst


@cocotb.test()
async def test_iso7816_reader_late_card_gaps_model(dut):
    """R158 (model): an answer after 1000 etu, and a host that leaves 1 etu between RECVs (see the sweep above)."""
    host = IsoT0Host(ISO_LATE_CMD, etu=48)
    assert await iso_late_session(dut, host, 1000) and host.timeouts > 100, (host.log, host.timeouts)
    ok = []
    for gap in (1100, 1210, 1230):
        try:
            ok.append(await iso_late_session(dut, IsoGapHost(ISO_LATE_CMD, etu=48, gap=gap), 40))
        except AssertionError:
            ok.append(False)
    assert ok == [True, False, False], f"a host that stops listening for 1 etu: {ok}"


@cocotb.test()
async def test_iso7816_reader_late_card(dut):
    """R158 (RTL): the same at the real etu (372 card clocks): the card answers 40 etu after the last header character,
    its start edge where the model takes it 127 clocks late (the worst place between two RECVs), and the
    session's RX words equal the model's, with no violations."""
    gap, lags = 26 * ISO_ETU - 11, []
    host, mhost = IsoT0Host(ISO_LATE_CMD, gap=gap), IsoT0Host(ISO_LATE_CMD, gap=gap)
    model, _ = await iso_model_run(dut, mhost, answer_etu=40, probe=iso_lag_probe(lags), max_clocks=4_000_000)
    assert max(lags) == 127, lags
    words, card = await iso_rtl_run(dut, host, answer_etu=40, max_clocks=4_000_000)
    assert words == model, ([hex(w) for w in words], [hex(w) for w in model])
    assert host.log == [("atr", ISO_ATR), (ISO_LATE_CMD[0][0], ISO_MEM0[5:6], b"\x90\x00")], host.log
    assert card.violations == [], card.violations


# ---- R159 (B9 model 6, steps 1-2): HDMI CEC initiator on a shared bus (no RTL change) ----

CEC_TEXT = program_text("cec_initiator.pio")   # R161 moved the text there; its words: CEC_WORDS
CEC_CFG = dict(base=0, count=1, out_base=0, out_count=1, shift_right=False, in_base=0, in_right=True, jmp_pin=0)
CEC_OK, CEC_NACK, CEC_LOST = 1, 0, 0xFFFF
CEC_DIV = 4                     # scaled time: 4 clocks per 10 us tick, a bit is 960 clocks (144000 at the real rate)


def cec_words(data, free):
    """The host's words for one frame: `free` bit periods, then the blocks."""
    return [(48 * free - 1) << 16] + [b << 24 | int(i == len(data) - 1) << 23 | int(data[0] & 15 == CEC_BROADCAST) << 22
                                      for i, b in enumerate(data)]


async def cec_run(dut, frames, rtl, rival=None, prog=None, div=CEC_DIV, max_clocks=400_000, runs=None, scale=1.0,
                  word_every=None, **bus_kw):
    """`frames`: (bytes, free) for the design. `rival(initiator)`: a coroutine for a second initiator on the line, at
    its first instruction when the program starts. On the RTL or, with rtl False, on the reference engine (L21).
    `runs` gets the design's drive as [level, clocks] runs. `scale`: the bus's microsecond against the design's.
    `word_every` (engine only): ticks from one block word to the next, for a host that delivers just in time. Returns
    (RX words, bus model, the rival's result)."""
    us = div / 10 * scale
    prog = prog or pa.assemble_text(CEC_TEXT)[0]
    words, queue = [], [w for data, free in frames for w in cec_words(data, free)]
    hist, eng, ck = [], None, None
    if rtl:
        host = await reset(dut)
        val, oe = out_bit(dut, "uio_out", 0), out_bit(dut, "uio_oe", 0)
    else:
        ck = cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_PS, unit="ps").start())
        eng = pa.Engine(prog, pins_in=lambda t: hist[t - 2] if t >= 2 else 1, clkdiv=div, **CEC_CFG)
        val, oe = (lambda: eng.pins_out & 1), (lambda: eng.pins_oe & 1)
    line = OpenDrainLine(dut.clk, pullers=[design_puller(val, oe)], observers=[in_bit(dut, "uio_in", 0)] if rtl else [])
    lt = cocotb.start_soon(line.run()) if rtl else None
    if rtl:
        await load(host, prog, clkdiv=div, **CEC_CFG)
        n, queue = min(len(queue), pa.FIFO_DEPTH), queue
        await host.transfer(pa.write_fifo(*queue[:n]))
        queue = queue[n:]
        await start(host)
    bus = CecBus(dut.clk, line, us, **bus_kw)
    cocotb.start_soon(bus.run())
    rt = cocotb.start_soon(rival(CecInitiator(dut.clk, line, us, "rival"))) if rival else None
    clocks, due = [0], [0]
    # the first block word is pulled after 5 free bit periods and the start bit (minus its last 2 ticks)
    first_block = (5 * 240 + 448) * div

    async def drive():
        while True:
            await FallingEdge(dut.clk)
            clocks[0] += 1
            if eng:
                hist.append(line.level())
                words.extend(eng.rx)
                eng.rx = []
                while queue and len(eng.fifo) < pa.FIFO_DEPTH and (word_every is None or clocks[0] >= due[0]):
                    eng.fifo.append(queue.pop(0))
                    if word_every and len(queue) < len(frames[0][0]):       # the frame word and first block at once
                        due[0] = (clocks[0] if due[0] else first_block) + word_every * div
                eng.step()
            if runs is not None:
                v = oe()
                if runs and runs[-1][0] == v:
                    runs[-1][1] += 1
                else:
                    runs.append([v, 1])
    dt = cocotb.start_soon(drive())
    while len(words) < len(frames) or (rt and not rt.done()):
        assert clocks[0] < max_clocks, f"no end: {[hex(w) for w in words]} {bus.log}"
        if not rtl:
            await ClockCycles(dut.clk, 20)
            continue
        st = await status(host)
        if st & 0x20:
            words += await read_words(host, 1)
        elif queue and (st >> 2) & 7 < pa.FIFO_DEPTH:
            await host.transfer(pa.write_fifo(queue.pop(0)))
        else:
            await ClockCycles(dut.clk, 50)
    await ClockCycles(dut.clk, round(3000 * us))     # past the longest bit: an unfinished frame is logged
    dt.cancel()
    bus.stop()
    if lt:
        line.stop()
    await ClockCycles(dut.clk, 3)
    if ck:
        ck.cancel()               # many runs in one test: a clock left running slows every later one
    return words, bus, rt.result() if rt else None


# (name, the design's frames, bus options, the rival, RX words, the bus's log). Initiator 4; the follower is 0.
def cec_rival(data, **kw):
    async def go(ini):
        return await ini.send(data, **kw)
    return go


CEC_CASES = [
    ("frame", [(b"\x40\x44\xa5", 5)], {}, None, [CEC_OK], [("ok", b"\x40\x44\xa5")]),
    ("refused, retried after 3, next after 7, broadcast, poll",
     [(b"\x40\x82\x10\x00", 5), (b"\x40\x82\x10\x00", 3), (b"\x4f\x36", 7), (b"\x45", 7)], {"refuse": (1,)}, None,
     [CEC_NACK, CEC_OK, CEC_OK, CEC_NACK],
     [("nack", b"\x40\x82"), ("ok", b"\x40\x82\x10\x00"), ("ok", b"\x4f\x36"), ("nack", b"\x45")]),
    ("refused broadcast", [(b"\x4f\x82\x10\x00", 5), (b"\x40", 3)], {"refuse": (1,)}, None, [CEC_NACK, CEC_OK],
     [("nack", b"\x4f\x82"), ("ok", b"\x40")]),
    ("arbitration won in bit 1", [(b"\x40\xc3", 5)], {}, cec_rival([0x80, 0x5A], contend=True), [CEC_OK],
     [("ok", b"\x40\xc3")]),
    ("arbitration won in bit 4", [(b"\x40\xc3", 5)], {}, cec_rival([0x50, 0x5A], contend=True, offset_us=100), [CEC_OK],
     [("ok", b"\x40\xc3")]),
    ("arbitration lost in bit 1, sent again", [(b"\x80\xc3\x11", 5), (b"\x80\xc3\x11", 5)], {},
     cec_rival([0x40, 0x5A], contend=True), [CEC_LOST, CEC_OK], [("ok", b"\x40\x5a"), ("ok", b"\x80\xc3\x11")]),
    ("arbitration lost in bit 4, sent again", [(b"\x50\xc3\x11", 5), (b"\x50\xc3\x11", 5)], {},
     cec_rival([0x40, 0x5A], contend=True, offset_us=100), [CEC_LOST, CEC_OK],
     [("ok", b"\x40\x5a"), ("ok", b"\x50\xc3\x11")]),
]


async def cec_case(dut, case, rtl, **kw):
    """Runs a case; returns the list of what is wrong (empty: it passed) and the RX words."""
    name, frames, bus_kw, rival, want, log = case
    words, bus, other = await cec_run(dut, frames, rtl, rival=rival, **{**bus_kw, **kw})
    bad = []
    if words != want:
        bad.append(("words", [hex(w) for w in words]))
    if bus.log != log:
        bad.append(("log", bus.log))
    if bus.violations:
        bad.append(("violations", bus.violations))
    if rival and other != ("ok" if CEC_LOST in want else "lost"):
        bad.append(("rival", other))
    return bad, words


@cocotb.test()
async def test_cec_heldout_model(dut):
    """R159 (model): the HDMI CEC initiator from a program alone. Every case of CEC_CASES on the reference engine: a
    frame, a refused block (the frame stops there, its queued words are dropped, the retry starts after 3 bit periods
    and the next frame after 7), a broadcast and a refused broadcast (ACK inverted), a poll nobody answers, and
    arbitration won and lost in the first and in the last bit of the initiator address; the winner's frame arrives
    whole and the bus model reports no timing violation. Planted faults, each caught: a program that does not read
    back its 1s, one that ignores a refusal, one that does not wait again when another sender takes the line."""
    for case in CEC_CASES:
        bad, _ = await cec_case(dut, case, rtl=False)
        assert not bad, (case[0], bad)
    for old, new, k in (("jmp pin, one ", "jmp one ", 5), ("bad:    set y, 0 [130]", "bad:    jmp good", 1),
                        ("        set x, 255 ", "        nop ", 5)):
        assert CEC_TEXT.count(old) == 1, old
        try:
            bad, _ = await cec_case(dut, CEC_CASES[k], rtl=False, prog=pa.assemble_text(CEC_TEXT.replace(old, new))[0])
        except AssertionError as e:
            bad = [("no end", str(e))]
        assert bad, f"planted fault not caught: {old!r} -> {new!r}"


@cocotb.test()
async def test_cec_heldout(dut):
    """Held-out protocol HDMI CEC, the design as an initiator that shares the bus (R159), on the RTL in scaled time (4
    clocks per 10 us tick): every case of CEC_CASES gives the model's RX words, the right log and no violations; for
    the single frame the design's drive equals the reference engine's clock for clock from its first falling edge."""
    for case in CEC_CASES:
        bad, words = await cec_case(dut, case, rtl=True)
        assert not bad, (case[0], bad)
    rtl_runs, model_runs = [], []
    await cec_case(dut, CEC_CASES[0], rtl=True, runs=rtl_runs)
    await cec_case(dut, CEC_CASES[0], rtl=False, runs=model_runs)
    assert len(model_runs) == 2 * 31 + 1 and rtl_runs[1:-1] == model_runs[1:-1], (rtl_runs, model_runs)


# ---- R160 (B9 model 6, step 3): HDMI CEC initiator margins (no RTL change, no bench change) ----

@cocotb.test()
async def test_cec_races_model(dut):
    """R160 (model): the rival counts its own free time and starts first, or starts after the design's edge: from 300
    us before the design's start bit to 150 us after it, with the design's address winning and losing: both frames
    always arrive whole and nothing is flagged. (From 200 us after, the two start bits together are low longer than
    3.9 ms; a rival that looks at the line before it starts cannot be that late.) The design polls the free line every 50 us, so a
    rival that starts earlier than that is left alone (the design waits 5.33 bit periods from its end), and one that
    starts inside the last poll or later is settled by arbitration."""
    seen = set()
    for mine, theirs in ((0x40, 0x80), (0x80, 0x40)):
        for early in (300, 200, 100, 75, 50, 25, 0, -50, -100, -150):
            async def rival(ini):
                if early > 0:                      # its free time ends `early` us before the design's
                    r = await ini.send([theirs, 0x5A], free_bits=(5 * 2400 - early) / 2400)
                else:
                    r = await ini.send([theirs, 0x5A], contend=True, offset_us=-early)
                return r if r == "ok" else (r, await ini.send([theirs, 0x5A], free_bits=5))
            frames = [(bytes([mine, 0xC3]), 5), (bytes([mine, 0xC3]), 7)]
            words, bus, other = await cec_run(dut, frames, False, rival=rival)
            where = (hex(mine), early, [hex(w) for w in words], bus.log, bus.violations, other)
            own = [x for x in bus.log if x == ("ok", bytes([mine, 0xC3]))]
            assert other == "ok" or other == ("lost", "ok"), where
            assert set(words) <= {CEC_OK, CEC_LOST} and len(own) == words.count(CEC_OK), where
            assert bus.log.count(("ok", bytes([theirs, 0x5A]))) == 1 and len(bus.log) == len(own) + 1, where
            assert bus.violations == [], where
            seen.add((mine, words[0] == CEC_LOST, other == "ok"))
    # the design wins, yields to an earlier start, and loses the arbitration: each happened
    assert seen >= {(0x40, False, False), (0x40, False, True), (0x80, True, True), (0x80, False, True)}, seen


@cocotb.test()
async def test_cec_margins_model(dut):
    """R160 (model): the follower's ACK 0 and 350 us after the edge; the design's clock 4 % fast and slow is clean and
    5 % is flagged (the start bit's total, 4.5 +-0.2 ms, is the narrowest band); a host that delivers one block word
    every 10 bits + 34 ticks stretches the last bit of each block to 2.74 ms, clean, and at + 37 ticks (2.77 ms) the
    bus flags it: the host's deadline is a word per 24.3 ms."""
    for ack in (0, 350):
        bad, _ = await cec_case(dut, CEC_CASES[1], rtl=False, ack_us=ack)
        assert not bad, (ack, bad)
    for scale, clean in ((0.96, True), (1.04, True), (0.95, False), (1.05, False)):
        bad, _ = await cec_case(dut, CEC_CASES[0], rtl=False, scale=scale)
        assert (not bad) == clean, (scale, bad)
    for extra, clean in ((34, True), (37, False)):
        bad, _ = await cec_case(dut, CEC_CASES[0], rtl=False, word_every=2400 + extra)
        assert (not bad) == clean, (extra, bad)


@cocotb.test()
async def test_cec_long_and_idle(dut):
    """R160 (RTL): the longest frame (16 blocks) is acknowledged with no violations; with no host data the program
    never drives the line (L25)."""
    data = bytes([0x40]) + bytes((i * 37 + 11) & 0xFF for i in range(15))
    bad, _ = await cec_case(dut, ("16 blocks", [(data, 5)], {}, None, [CEC_OK], [("ok", data)]), rtl=True)
    assert not bad, bad
    host = await reset(dut)
    await load(host, pa.assemble_text(CEC_TEXT)[0], clkdiv=CEC_DIV, **CEC_CFG)
    await start(host)
    for _ in range(20_000):
        await FallingEdge(dut.clk)
        assert int(dut.uio_oe.value) == 0, "driven with no host data"


@cocotb.test()
async def test_cec_clock_skew_model(dut):
    """R160 (model): the design's clock against the rival's and the bus model's. Lost in the 1st address bit and sent
    again: clean from 4 % slow to 4 % fast; R159's program, whose wait after another's frame was 5 bit periods exactly
    (239 for 255), starts early with a clock only 1 % fast. Decided in the 4th bit, won and lost: clean at 1 % either
    way. (Two senders that do not follow each other's edges drift apart over the start bit and the bits before, about
    12 ms, so 2 % is about 0.2 ms, the whole tolerance of a low; no program of this kind can do better.)"""
    exact = pa.assemble_text(CEC_TEXT.replace("set x, 255 ", "set x, 239 "))[0]
    assert exact != pa.assemble_text(CEC_TEXT)[0]
    for scale in (0.96, 0.99, 1.01, 1.04):
        bad, _ = await cec_case(dut, CEC_CASES[5], rtl=False, scale=scale)
        assert not bad, (scale, bad)
    bad, _ = await cec_case(dut, CEC_CASES[5], rtl=False, scale=1.01, prog=exact)
    assert [b[0] for b in bad] == ["violations"] and bad[0][1][0].startswith("free time 4.9"), bad
    won = ("won in bit 4", [(b"\x40\xc3", 5)], {}, cec_rival([0x50, 0x5A], contend=True), [CEC_OK],
           [("ok", b"\x40\xc3")])
    lost = ("lost in bit 4", [(b"\x50\xc3\x11", 5), (b"\x50\xc3\x11", 5)], {}, cec_rival([0x40, 0x5A], contend=True),
            [CEC_LOST, CEC_OK], [("ok", b"\x40\x5a"), ("ok", b"\x50\xc3\x11")])
    for case in (won, lost):
        for scale in (0.99, 1.01):
            bad, _ = await cec_case(dut, case, rtl=False, scale=scale)
            assert not bad, (case[0], scale, bad)


# ---- R163 (B9 model 7, steps 1-2): HD44780 character display on a 4-bit parallel bus (no RTL change) ----

LCD_TEXT = program_text("hd44780.pio")   # R165 moved the text there; its words: LCD_WORDS
LCD_CFG = dict(base=0, count=7, out_base=0, out_count=4, shift_right=False, in_base=0, in_right=False, jmp_pin=3,
               side_base=5, side_count=2)
LCD_US = 6                      # the display's microsecond in clocks: 10 times faster inside, bus times unscaled
LCD_BUSY = 0xFFFF


def lcd_pulse(v, us_):
    """A power-on pulse of nibble v at least `us_` microseconds after the last."""
    return 1 << 31 | (us_ * LCD_US // 64) << 15 | v << 11


def lcd_word(b=0, rs=0, read=0, tries=3000):
    return (tries - 1) << 15 | rs << 14 | read << 13 | b << 5


LCD_POWER = [lcd_pulse(3, 40000), lcd_pulse(3, 4100), lcd_pulse(3, 100), lcd_pulse(2, 37)]
LCD_SESSION = LCD_POWER + [lcd_word(b) for b in (0x28, 0x0C, 0x01, 0x06)] + [lcd_word(b, 1) for b in b"Hello"] + \
    [lcd_word(0xC0)] + [lcd_word(b, 1) for b in b"chip"] + [lcd_word(0x48)] + \
    [lcd_word(b, 1) for b in (0x15, 0x0A, 0x1F)] + [lcd_word(0x81)] + [lcd_word(0, 1, 1)] * 3 + [lcd_word(0, 0, 1)]
LCD_SESSION_RX = [ord("e"), ord("l"), ord("l"), 0x04]


async def lcd_run(dut, words, n_rx, rtl, prog=None, trace=None, max_clocks=1_500_000, **lcd_kw):
    """Feeds the host words, returns (RX words, the display) once `n_rx` words have come back and every word was
    taken. On the RTL or, with rtl False, on the reference engine (L21). `trace` gets (uio_out, uio_oe) per clock."""
    prog, queue, rx, ck, eng, hist = prog or pa.assemble_text(LCD_TEXT)[0], list(words), [], None, None, []
    if rtl:
        host = await reset(dut)
        get = lambda: (int(dut.uio_out.value), int(dut.uio_oe.value))
        setters = [in_bit(dut, "uio_in", k) for k in range(4)]
    else:
        ck = cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_PS, unit="ps").start())
        eng = pa.Engine(prog, pins_in=lambda t: hist[t - 2] if t >= 2 else 15, **LCD_CFG)
        get = lambda: (eng.pins_out, eng.pins_oe)

    def pins_now():
        v, oe = get()
        c = v & oe
        return c >> 6 & 1, c >> 4 & 1, c >> 5 & 1, v & 15, oe & 15

    def set_levels(v):
        if rtl:
            for k, f in enumerate(setters):
                f(v >> k & 1)
    lcd = Lcd(dut.clk, pins_now, set_levels, us=LCD_US, **lcd_kw)
    if rtl:
        await load(host, prog, **LCD_CFG)
        await host.transfer(pa.write_fifo(*queue[:pa.FIFO_DEPTH]))
        del queue[:pa.FIFO_DEPTH]
    cocotb.start_soon(lcd.run())
    clocks = [0]

    async def drive():
        while True:
            await FallingEdge(dut.clk)
            clocks[0] += 1
            if eng:
                hist.append(lcd.levels())
                rx.extend(eng.rx)
                eng.rx = []
                while queue and len(eng.fifo) < pa.FIFO_DEPTH:
                    eng.fifo.append(queue.pop(0))
                eng.step()
            if trace is not None:
                trace.append(get())
    dt = cocotb.start_soon(drive())
    if rtl:
        await start(host)
    empty = False
    while len(rx) < n_rx or queue or not empty:
        assert clocks[0] < max_clocks, f"no end: {[hex(w) for w in rx]} {lcd.log[-3:]} {lcd.violations}"
        if not rtl:
            await ClockCycles(dut.clk, 50)
            empty = not eng.fifo
            continue
        st = await status(host)
        empty = bool(st & 2)
        if st & 0x20:
            rx += await read_words(host, 1)
        elif queue and (st >> 2) & 7 < pa.FIFO_DEPTH:
            await host.transfer(pa.write_fifo(queue.pop(0)))
    await ClockCycles(dut.clk, 700)          # the last access ends
    dt.cancel()
    lcd.stop()
    await ClockCycles(dut.clk, 3)
    if ck:
        ck.cancel()
    return rx, lcd


def lcd_session_errors(rx, lcd):
    bad = []
    if rx != LCD_SESSION_RX:
        bad.append(("rx", [hex(w) for w in rx]))
    if (lcd.text(0, 6), lcd.text(1, 5), bytes(lcd.cgram[8:11]), lcd.on, lcd.two_lines) != \
            (b"Hello ", b"chip ", b"\x15\x0a\x1f", True, True):
        bad.append(("display", lcd.text(0, 6), lcd.text(1, 5), bytes(lcd.cgram[8:11])))
    if lcd.violations:
        bad.append(("violations", lcd.violations))
    return bad


@cocotb.test()
async def test_lcd_heldout_model(dut):
    """R163 (model): the HD44780 controller from a program alone, on the reference engine: power-on by instruction,
    function set, display on, clear, two lines of text, a custom character, three characters and the address counter
    read back; no bus violation, the busy flag polled by the program. Planted faults, each caught: the busy flag
    ignored, the bus not released for a read, the nibble changed as E falls, a power-on wait cut to 1/2."""
    rx, lcd = await lcd_run(dut, LCD_SESSION, 4, False)
    assert lcd_session_errors(rx, lcd) == [], lcd_session_errors(rx, lcd)
    assert lcd.polls > 2 * 20 and lcd.log[:4] == [("nibble", 3)] * 3 + [("nibble", 2)], (lcd.polls, lcd.log[:4])
    quick = LCD_SESSION[4:]
    for old, new, what in (("jmp pin, busy           side 3", "nop                     side 3", "violations"),
                           ("access: set pindirs, 0x70", "access: set pindirs, 0x7F", ""),
                           ("        nop                     side 0 [20]     ;", "        out pins, 4             side 0 [20] ;",
                            "")):
        assert LCD_TEXT.count(old) == 1, old
        prog = pa.assemble_text(LCD_TEXT.replace(old, new))[0]
        try:
            rx, lcd = await lcd_run(dut, quick, 4, False, prog=prog, initialised=True, max_clocks=150_000)
            bad = lcd_session_errors(rx, lcd)
        except AssertionError as e:
            bad = [("no end", str(e))]
        assert bad and what in [b[0] for b in bad] + [""], (old, bad)
    rx, lcd = await lcd_run(dut, [lcd_pulse(3, 20000)] + LCD_POWER[1:], 0, False)
    assert lcd.violations == ["power-on step 1 under 40000 us"], lcd.violations


@cocotb.test()
async def test_lcd_heldout(dut):
    """Held-out protocol HD44780 on a 4-bit parallel bus, the design as the controller (R163), on the RTL with the bus
    at its real 60 MHz timing: the whole session of the model test, power-on included, gives the same bytes back, the
    same display contents and no violation; and four preloaded accesses drive the pins exactly as the reference
    engine does, clock for clock."""
    rx, lcd = await lcd_run(dut, LCD_SESSION, 4, True)
    assert lcd_session_errors(rx, lcd) == [], lcd_session_errors(rx, lcd)
    four = [lcd_word(0x28), lcd_word(0x41, 1), lcd_word(0x80), lcd_word(0, 1, 1)]
    a, b = [], []
    rx, lcd = await lcd_run(dut, four, 1, True, trace=a, initialised=True)
    assert rx == [0x41] and lcd.violations == [], (rx, lcd.violations)
    rx, lcd = await lcd_run(dut, four, 1, False, trace=b, initialised=True)
    assert rx == [0x41] and lcd.violations == [], (rx, lcd.violations)
    i, j = (next(k for k, t in enumerate(tr) if t[1]) for tr in (a, b))
    n = min(len(a) - i, len(b) - j)
    assert n > 1500 and a[i:i + n] == b[j:j + n], (n, next(k for k in range(n) if a[i + k] != b[j + k]))


# ---- R164 (B9 model 7, step 3): HD44780 controller margins (no RTL change, no bench change) ----

LCD_TIMES = dict(high=29, low=33, cycle=63, setup=6, hold=33, d_setup=42, d_hold=21)     # clocks, R164
LCD_QUICK = [lcd_word(0x28), lcd_word(0x41, 1), lcd_word(0x5A, 1), lcd_word(0x80), lcd_word(0, 1, 1), lcd_word(0, 1, 1)]


@cocotb.test()
async def test_lcd_bus_times(dut):
    """R164 (RTL): the bus times the program makes, measured on the pins in 60 MHz clocks over writes, status polls and
    reads, against the datasheet's limits (2.7-4.5 V): E high, E low, E cycle, RS and RW before and after E, write data
    before E falls and after it. The smallest of each is asserted, so a later edit cannot eat a margin unseen."""
    tr = []
    rx, lcd = await lcd_run(dut, LCD_QUICK, 2, True, trace=tr, initialised=True)
    assert rx == [0x41, 0x5A] and lcd.violations == [], (rx, lcd.violations)
    tr = tr[next(k for k, t in enumerate(tr) if t[1]):]
    e = [v >> 6 & 1 for v, _ in tr]
    ctl = [v >> 4 & 3 for v, _ in tr]
    data = [(v & o & 15, o & 15) for v, o in tr]
    rises = [k for k in range(1, len(e)) if e[k] and not e[k - 1]]
    falls = [k for k in range(1, len(e)) if e[k - 1] and not e[k]]
    assert len(rises) == len(falls) > 30

    def before(sig, k):                       # clocks the signal has kept its value before clock k
        n = 0
        while k - n - 1 >= 0 and sig[k - n - 1] == sig[k - 1]:
            n += 1
        return n

    def after(sig, k):                        # clocks from k on for which it still has the value of clock k - 1
        n = 0
        while k + n < len(sig) and sig[k + n] == sig[k - 1]:
            n += 1
        return n
    writes = [k for k in falls if data[k - 1][1] == 15]
    got = dict(high=min(f - r for r, f in zip(rises, falls)), low=min(r - f for r, f in zip(rises[1:], falls)),
               cycle=min(b - a for a, b in zip(rises, rises[1:])), setup=min(before(ctl, k) for k in rises),
               hold=min(after(ctl, k) for k in falls), d_setup=min(before(data, k) for k in writes),
               d_hold=min(after(data, k) for k in writes))
    for name, limit in (("high", 27), ("cycle", 60), ("setup", 4), ("hold", 2), ("d_setup", 12), ("d_hold", 1)):
        assert got[name] >= limit, (name, got)
    assert got == LCD_TIMES, got


@cocotb.test()
async def test_lcd_margins_model(dut):
    """R164 (model): read data 1 to 24 clocks after E rises is read right (the datasheet's maximum is 22; the program
    samples the pins 26 clocks after), 30 is not. A display 3 times slower than nominal: the session is unchanged,
    the program only polls longer. One that never gets ready: after the polls the host allowed, one 0xFFFF per access
    and nothing is written; the next access after it recovers works."""
    for delay, clean in ((1, True), (24, True), (30, False)):
        try:
            rx, lcd = await lcd_run(dut, LCD_QUICK, 2, False, initialised=True, out_delay=delay, max_clocks=60_000)
            ok = rx == [0x41, 0x5A] and lcd.violations == []
        except AssertionError:
            ok = False
        assert ok == clean, (delay, clean)
    rx, lcd = await lcd_run(dut, LCD_SESSION[4:], 4, False, initialised=True, slow=3.0)
    slow_polls = lcd.polls
    assert lcd_session_errors(rx, lcd) == [], lcd_session_errors(rx, lcd)
    rx, lcd = await lcd_run(dut, LCD_SESSION[4:], 4, False, initialised=True)
    assert slow_polls > 1.5 * lcd.polls, (slow_polls, lcd.polls)
    # clear with a display 20 times slower: busy for 182400 clocks; 100 polls take 12600
    words = [lcd_word(0x28), lcd_word(0x01), lcd_word(0x41, 1, tries=100), lcd_word(0x42, 1, tries=100),
             lcd_word(0x43, 1), lcd_word(0x80), lcd_word(0, 1, 1)]
    rx, lcd = await lcd_run(dut, words, 3, False, initialised=True, slow=20.0)
    assert rx == [LCD_BUSY, LCD_BUSY, 0x43] and lcd.violations == [], ([hex(w) for w in rx], lcd.violations)
    assert [x for x in lcd.log if x[0] == "data"] == [("data", 0x43)], lcd.log


@cocotb.test()
async def test_lcd_from_reset(dut):
    """R164 (RTL): from reset with no host data (L25): E stays low on every clock, RS and RW are driven low and
    D4-D7 are never driven."""
    host = await reset(dut)
    await load(host, pa.assemble_text(LCD_TEXT)[0], **LCD_CFG)
    seen = set()

    async def watch():
        while True:
            await FallingEdge(dut.clk)
            seen.add((int(dut.uio_out.value) & int(dut.uio_oe.value), int(dut.uio_oe.value)))
    w = cocotb.start_soon(watch())
    await start(host)
    await ClockCycles(dut.clk, 20_000)
    w.cancel()
    assert seen == {(0, 0), (0, 0x70)}, seen


# ---- R167: the older transmitters with their partner's clock 1 % off (L7: R160 and R163 each met a limit exactly) ----

@cocotb.test()
async def test_partner_clock_off(dut):
    """R167 (RTL): a design clock 1 % fast and 1 % slow against the bench's microsecond, for the programs whose tests
    ran both sides on one clock: WS2812, DMX512 and NEC infrared decode with no complaint. DMX is flagged at 8 % fast
    (its break, 93.9 us, falls under 88), so the check is live."""
    leds = [[(1, 2, 3), (255, 0, 128)]]
    packet = [0x00, 0x0F, 0xA5]
    for off in (1.01, 0.99):
        assert await ws2812_run(dut, leds, 2, ws2812_program(), mhz=60 * off) == leds, off
        mon = await dmx_run(dut, [packet], us=60 * off)
        assert mon.packets() == [packet], (off, mon.packets())
        log, _, _ = await nec_run(dut, [(NEC_REPEAT, 0)], us=60 * off)
        assert log == [("repeat",)], (off, log)
    try:
        ok = (await dmx_run(dut, [packet], us=60 * 1.08)).packets() == [packet]
    except AssertionError:
        ok = False
    assert not ok, "a break of 87 us was accepted"


async def onewire_clock_off(dut, div):
    """The 1-Wire master at CLKDIV `div` against a 100-clock microsecond: True if a reset with presence and two bytes
    pass, otherwise what went wrong."""
    try:
        log, rx = await onewire_run(dut, [OW_RESET, ow_byte(0xCC), ow_byte(0xBE)], us=100, clkdiv=div)
        return ow_presence(rx[0]) and [x[0] for x in log[:3]] == ["reset", "rom", "func"]
    except (AssertionError, TimeoutError) as e:
        return str(e)


@cocotb.test()
async def test_onewire_clock_off(dut):
    """R167, R173 (RTL): the 1-Wire master with its clock 1, 2 and 5 % fast passes; 7 % fast is refused by the bench
    device, because the reset low (512 us, limit 480) has 6.25 % of margin. Before R173 it was 486 us and 2 % fast was
    refused."""
    got = [await onewire_clock_off(dut, div) for div in (99, 98, 95)]
    assert got == [True] * 3, got
    got = await onewire_clock_off(dut, 93)
    assert isinstance(got, str) and "476.2 us low pulse is neither a slot nor a reset" in got, got


@cocotb.test()
async def test_onewire_clock_slow(dut):
    """R167, R173 (RTL): the same session with the master's clock 1 and 5 % slow."""
    got = [await onewire_clock_off(dut, div) for div in (101, 105)]
    assert got == [True] * 2, got


@cocotb.test()
async def test_mdio_period_margin(dut):
    """R167 (RTL): MDC's shortest period at H = 12 is 24 clocks, 400 ns at 60 MHz: clause 22's minimum exactly, so with
    a clock that may run fast the listing's H 13 (26 clocks, 433 ns, 8 % of margin) is the safe value; the same
    session passes with it."""
    frames = [("write", 1, 4, 0x01E1), ("read", 1, 4, 0)]
    for h in (12, 13):
        rises, prev, clock = [], [0], [0]

        async def watch():
            while True:
                await FallingEdge(dut.clk)
                clock[0] += 1
                v = int(dut.uio_out.value) & int(dut.uio_oe.value) & 1 if dut.uio_out.value.is_resolvable else 0
                if v and not prev[0]:
                    rises.append(clock[0])
                prev[0] = v
        w = cocotb.start_soon(watch())
        _, words = await mdio_session(dut, frames, program=mdio_program(h))
        w.cancel()
        assert words == [0, 0x01E1], (h, [hex(x) for x in words])
        assert min(b - a for a, b in zip(rises, rises[1:])) == 2 * h, h


# ---- R181 (F1): full-duplex UART on the one engine (no RTL change) ----

DUPLEX_WORDS = [0x100001, 0x100101, 0x200000, 0x10021d, 0x301001, 0x0090a7, 0x000016, 0x0090a9, 0x000100, 0x0090ab,
               0x00010b, 0x0020ad, 0x000119, 0x004044, 0x200000, 0x10021d, 0x000004, 0x30e001, 0x400001, 0x000097,
               0x503000, 0x000009, 0x103308, 0x016051, 0x200000, 0x10021d, 0x000011, 0x318001, 0x400001, 0x000181,
               0x503000, 0x00000b, 0x103308, 0x00c05b, 0x200000, 0x10021d, 0x00001b, 0x321001, 0x400001, 0x00018c,
               0x502000, 0x000044, 0x00000e, 0x102308, 0x003145, 0x200000, 0x10021d, 0x000105, 0x304001, 0x400001,
               0x000195, 0x503000, 0x000007, 0x020150, 0x200000, 0x10021d, 0x000110, 0x100309, 0x002150, 0x000116]
DUPLEX_CPB = 520
DUPLEX_CFG = dict(base=1, count=1, out_base=1, out_count=1, clkdiv=13)


def duplex_word(chars):
    """Three characters (None = idle) as one TX word: start, data and stop bits, bit 0 first."""
    assert len(chars) == 3
    return sum((0x3FF if c is None else 0x200 | c << 1) << (10 * i) for i, c in enumerate(chars))


def duplex_words(data):
    data = list(data) + [None] * (-len(data) % 3)
    return [duplex_word(data[i:i + 3]) for i in range(0, len(data), 3)]


def duplex_rx(words):
    """(byte, stop bit) of each RX word."""
    return [((w >> 23) & 0xFF, w >> 31) for w in words]


def duplex_tx_check(levels, data, cpb=DUPLEX_CPB):
    """The TX pin clock by clock, from its first 1: the characters sent, each bit exactly `cpb` clocks from its start
    edge on, whatever the receiver did meanwhile. Returns the shortest and longest stop-and-idle after a character."""
    i, starts = 0, []
    for c in data:
        while levels[i]:
            i += 1
        want = [0] * cpb + [c >> k & 1 for k in range(8) for _ in range(cpb)] + [1] * cpb
        assert levels[i:i + len(want)] == want, (len(starts), hex(c))
        starts.append(i)
        i += len(want)
    gaps = [b - a - 9 * cpb for a, b in zip(starts, starts[1:])]
    return min(gaps), max(gaps)


def duplex_model(rx, tx, cpb=DUPLEX_CPB, offset=0, gap=0, prog=None):
    """The program on the reference model, `rx` arriving at `cpb` clocks per bit from clock 1000 + offset while `tx` goes
    out: (RX words decoded, TX levels from the first 1)."""
    line, _ = uart_line([(b, 1) for b in rx], cpb, gap=gap, lead=1000 + offset)
    n = max(len(line), len(tx) * 11 * DUPLEX_CPB) + 12 * DUPLEX_CPB
    feed = duplex_words(tx) + [duplex_word([None] * 3)] * (n // (30 * DUPLEX_CPB) + 2)
    eng = pa.Engine(prog or DUPLEX_WORDS, **DUPLEX_CFG, fifo=feed,
                    pins_in=lambda t: line[t - 2] if 2 <= t < len(line) + 2 else 1)
    got, levels = [], []
    for _ in range(n):
        eng.step()
        levels.append(eng.pins_out >> 1 & 1)
        while eng.rx:
            got.append(eng.rx.pop(0))
    return duplex_rx(got), levels[levels.index(1):]


@cocotb.test()
async def test_uart_duplex_model(dut):
    """R181 (F1, model): 60 words send and receive 8N1 at once. Nine random characters each way, the received ones
    starting at 13 phases against the sent bits: every byte and stop bit right, every sent bit exactly 520 clocks, the
    stop bit before a PULL 39 clocks longer. Planted faults, each caught: receive copy l1 sampling a third of a bit late;
    a PULL after 29 bits, which cuts a stop bit into the next word."""
    rng = random.Random(181)
    for offset in range(0, DUPLEX_CPB, 40):
        rx, tx = ([rng.randrange(256) for _ in range(9)] for _ in range(2))
        got, levels = duplex_model(rx, tx, offset=offset)
        assert got == [(b, 1) for b in rx], (offset, got, rx)
        assert duplex_tx_check(levels, tx) == (DUPLEX_CPB, DUPLEX_CPB + 39), offset
    text = program_text("uart_duplex.pio")
    for old, new in (("l1: out pins, 1 [24]", "l1: out pins, 1 [37]"), (".define LAST 29", ".define LAST 28")):
        assert text.count(old) == 1, old
        bad = 0
        for offset in range(0, DUPLEX_CPB, 40):
            got, levels = duplex_model(rx, tx, offset=offset, prog=pa.assemble_text(text.replace(old, new))[0])
            try:
                duplex_tx_check(levels, tx)
                bad += got != [(b, 1) for b in rx]
            except (AssertionError, IndexError):
                bad += 1
        assert bad, f"not caught: {new}"


@cocotb.test()
async def test_uart_duplex(dut):
    """R181 (F1, RTL): the host streams words over SPI and reads the received characters, while the bench's UartSource
    sends 12 characters to the chip back to back and its UartSink decodes the 15 the chip sends, both at once at 521
    clocks per bit (115200). Both directions are right, and every sent bit is exactly 520 clocks."""
    rng = random.Random(1181)
    rx, tx = [rng.randrange(256) for _ in range(12)], [rng.randrange(256) for _ in range(15)]
    host = await reset(dut)
    src = UartSource(dut.clk, in_bit(dut, "uio_in", 0), UART_CPB)
    sink = UartSink(dut.clk, lambda: int(dut.uio_out.value) >> 1 & int(dut.uio_oe.value) >> 1 & 1, UART_CPB)
    feed, got, seen, levels = duplex_words(tx), [], [], []
    await load(host, DUPLEX_WORDS, fifo=feed[:3], **DUPLEX_CFG)
    del feed[:3]
    await start(host)
    while not int(dut.uio_oe.value) >> 1 & 1:
        await FallingEdge(dut.clk)

    async def watch():
        while True:
            levels.append(int(dut.uio_out.value) >> 1 & 1)
            await FallingEdge(dut.clk)

    async def send():
        await ClockCycles(dut.clk, 700)
        for b in rx:
            await src.send(b)

    async def receive():
        for _ in tx:
            seen.append(await sink.receive(timeout_cycles=20 * UART_CPB))
    tasks = [cocotb.start_soon(c()) for c in (watch, send, receive)]
    for _ in range(400):
        st = await status(host)
        if st & 0x20:
            got += await read_words(host, 1)
        elif not st & 0x01:
            await host.transfer(pa.write_fifo(feed.pop(0) if feed else duplex_word([None] * 3)))
        else:
            await ClockCycles(dut.clk, 200)
        if len(got) == len(rx) and tasks[1].done() and tasks[2].done():
            break
    assert duplex_rx(got) == [(b, 1) for b in rx], [hex(w) for w in got]
    await tasks[2]
    assert seen == tx, seen
    await ClockCycles(dut.clk, UART_CPB)   # the sink returns in the last stop bit's middle; see all of it
    tasks[0].cancel()
    assert duplex_tx_check(levels, tx) == (DUPLEX_CPB, DUPLEX_CPB + 39)


@cocotb.test()
async def test_uart_duplex_margins_model(dut):
    """R182 (F1, model): received characters 3.5 % fast and 3.5 % slow, back to back, at 26 phases against the sent bits:
    all right, and the sent ones too; at 5 % either way some phases fail, so the sweep can fail. A stop bit of 0 is
    reported at every phase, but the line is then still low, which starts a false character: the next real one is right
    after an idle of one character, and lost after an idle of 2 bits. A glitch of a quarter bit gives 0xFF. A host that stops sending words holds TX at 1 (a longer stop bit) and
    loses nothing it sent."""
    def sweep(pct):
        rng, bad = random.Random(182), 0
        for offset in range(0, DUPLEX_CPB, 20):
            rx = [rng.choice((0x00, 0xFF, 0x55, 0xAA, rng.randrange(256))) for _ in range(12)]
            tx = [rng.randrange(256) for _ in range(6)]
            got, levels = duplex_model(rx, tx, cpb=round(DUPLEX_CPB * (1 + pct / 100)), offset=offset)
            duplex_tx_check(levels, tx)
            bad += got != [(b, 1) for b in rx]
        return bad
    assert [sweep(p) for p in (-3.5, 3.5)] == [0, 0]
    assert sweep(-5) and sweep(5)
    for offset in range(0, DUPLEX_CPB, 40):
        def receive(line):
            eng = pa.Engine(DUPLEX_WORDS, **DUPLEX_CFG, fifo=[duplex_word([None] * 3)] * 4,
                            pins_in=lambda t: line[t - 2] if 2 <= t < len(line) + 2 else 1)
            eng.trace(len(line) + 12 * DUPLEX_CPB)
            return duplex_rx(eng.rx)
        for gap, recovers in ((10, True), (2, False)):
            line, _ = uart_line([(0xA5, 0), (0x3C, 1)], DUPLEX_CPB, gap=gap * DUPLEX_CPB, lead=1000 + offset)
            got = receive(line)
            assert got[0] == (0xA5, 0) and (got[-1] == (0x3C, 1)) == recovers, (offset, gap, got)
        assert receive([1] * (1000 + offset) + [0] * (DUPLEX_CPB // 4)) == [(0xFF, 1)], offset
    eng = pa.Engine(DUPLEX_WORDS, **DUPLEX_CFG, fifo=duplex_words([1, 2, 3]), pins_in=lambda t: 1)
    levels = [o >> 1 & 1 for o, _ in eng.trace(60_000)]
    eng.fifo = duplex_words([4, 5, 6])
    levels += [o >> 1 & 1 for o, _ in eng.trace(40_000)]
    duplex_tx_check(levels[levels.index(1):], [1, 2, 3, 4, 5, 6])


@cocotb.test()
async def test_uart_duplex_rate(dut):
    """R182 (F1, RTL): a sender 3.5 % fast and one 3.5 % slow, 8 characters back to back while the chip sends idle
    words; and from reset with no host data (L25) TX is never driven low."""
    data = [0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80, 0xC3, 0x3C]
    for cpb in (502, 538):
        host = await reset(dut)
        src = UartSource(dut.clk, in_bit(dut, "uio_in", 0), cpb)
        await load(host, DUPLEX_WORDS, **DUPLEX_CFG)
        await start(host)
        for _ in range(3000):
            await FallingEdge(dut.clk)
            assert not (int(dut.uio_oe.value) & 2 and not int(dut.uio_out.value) & 2), "TX low before any data"
        await host.transfer(pa.write_fifo(*[duplex_word([None] * 3)] * 4))

        async def send():
            for b in data:
                await src.send(b)
        task, got = cocotb.start_soon(send()), []
        for _ in range(400):
            st = await status(host)
            if st & 0x20:
                got += await read_words(host, 1)
            elif not st & 0x01:
                await host.transfer(pa.write_fifo(duplex_word([None] * 3)))
            else:
                await ClockCycles(dut.clk, 200)
            if len(got) == len(data):
                break
        await task
        assert duplex_rx(got) == [(b, 1) for b in data], (cpb, duplex_rx(got))


# ---- R169 (B9 model 8, steps 1-2): 1-Wire with the design as the device (no RTL change) ----

OWD_TEXT = program_text("onewire_device.pio")   # R171 moved the text there; its words: OWD_WORDS
OWD_CFG = dict(base=0, count=1, out_base=0, out_count=1, shift_right=True, in_base=0, in_right=True, jmp_pin=0)
OWD_RESET = 0xFFFF
OWD_ROM = make_rom(0x28, 0x0000_00AB_CDEF)


class OwdHost:
    """The host's side of the thermometer: one TX word for every RX word. Skip, Read and Match ROM, Read Scratchpad
    (8 bytes and their CRC) and Write Scratchpad (TH, TL, configuration)."""

    def __init__(self, temp=0x0191):
        self.scratch = [temp & 0xFF, temp >> 8, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10]
        self.log, self.gen = [], None

    def _device(self):
        cmd = yield None                          # yields a byte to send or None to receive; gets the byte received
        self.log.append(cmd)
        if cmd == 0x33:
            for b in OWD_ROM:
                yield b
        elif cmd == 0x55:
            for b in OWD_ROM:
                if (yield None) != b:
                    return
        elif cmd != 0xCC:
            return
        cmd = yield None
        self.log.append(cmd)
        if cmd == 0xBE:
            for b in self.scratch + [crc8(self.scratch)]:
                yield b
        elif cmd == 0x4E:
            for k in (2, 3, 4):
                self.scratch[k] = yield None

    def answer(self, w):
        try:
            if w == OWD_RESET:
                self.log.append("reset")
                self.gen = self._device()
                b = next(self.gen)
            else:
                assert w & 0xFFFFFF == 0, hex(w)
                b = self.gen.send(w >> 24) if self.gen else None
        except StopIteration:
            self.gen = b = None                   # not addressed or done: listen until the next reset
        return 0 if b is None else ~b & 0xFF


async def owd_run(dut, session, rtl, us=16, timing=OWH_NOMINAL, prog=None, late=0, scale=1.0, oe_log=None, div=None):
    """Runs `session(master)` against the program on the RTL (host over SPI) or the reference engine (`late` clocks from
    an RX word to its answer). `us` clocks per microsecond, a tick is a quarter of one; `scale`: the master's
    microsecond against the design's. Returns (the session's result, the master, the host)."""
    prog, sh, ck, eng, hist = prog or pa.assemble_text(OWD_TEXT)[0], OwdHost(), None, None, []
    div = div or us // 4
    if rtl:
        host = await reset(dut)
        val, oe = out_bit(dut, "uio_out", 0), out_bit(dut, "uio_oe", 0)
    else:
        ck = cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_PS, unit="ps").start())
        eng = pa.Engine(prog, pins_in=lambda t: hist[t - 2] if t >= 2 else 1, clkdiv=div, fifo=[0], **OWD_CFG)
        val, oe = (lambda: eng.pins_out & 1), (lambda: eng.pins_oe & 1)
    line = OpenDrainLine(dut.clk, pullers=[design_puller(val, oe)], observers=[in_bit(dut, "uio_in", 0)] if rtl else [])
    lt = cocotb.start_soon(line.run()) if rtl else None
    master = OneWireHost(dut.clk, line, lambda: oe() and not val(), us * scale, timing)
    stop = [False]
    if rtl:
        await load(host, prog, clkdiv=div, fifo=[0], **OWD_CFG)
        await start(host)

        async def serve():
            while not stop[0]:
                if (await status(host)) & 0x20:
                    for w in await read_words(host, 1):
                        await host.transfer(pa.write_fifo(sh.answer(w)))
    else:
        async def serve():
            due = []
            while not stop[0]:
                await FallingEdge(dut.clk)
                hist.append(line.level())
                due = [[n - 1, w] for n, w in due] + [[late, sh.answer(w)] for w in eng.rx]
                eng.rx = []
                while due and due[0][0] <= 0:
                    eng.fifo.append(due.pop(0)[1])
                eng.step()
    st = cocotb.start_soon(serve())
    await ClockCycles(dut.clk, 100)
    result = await session(master)
    await master.idle(100)
    stop[0] = True
    await st
    if lt:
        line.stop()
    await ClockCycles(dut.clk, 3)
    if ck:
        ck.cancel()
    return result, master, sh


async def owd_session(m):
    """ROM read; TH, TL and configuration written; Match ROM and the scratchpad read back; a wrong ROM not answered; a
    reset in the middle of a sent byte and one in place of a byte's last slot; then the scratchpad once more."""
    out = [await m.reset()]
    await m.write(0x33)
    out.append(await m.read(8))
    out.append(await m.reset())
    await m.write(0xCC, 0x4E, 0x12, 0xF0, 0x1F)
    out.append(await m.reset())
    await m.write(0x55, *OWD_ROM)
    await m.write(0xBE)
    out.append(await m.read(9))
    out.append(await m.reset())
    await m.write(0x55, *make_rom(0x28, 0x999))
    await m.write(0xBE)
    out.append(await m.read(2))
    out.append(await m.reset())
    await m.write(0xCC, 0xBE)
    await m.read(1)
    for bits in (3, 7):
        for _ in range(bits):
            await m._slot(m.t.read, m.t.sample)
        out.append(await m.reset())
        await m.write(0xCC, 0xBE)
        if bits == 3:
            await m.read(1)
    out.append(await m.read(9))
    return out


OWD_SCRATCH = [0x91, 0x01, 0x12, 0xF0, 0x1F, 0xFF, 0x0C, 0x10]
OWD_WANT = [True, bytes(OWD_ROM), True, True, bytes(OWD_SCRATCH + [crc8(OWD_SCRATCH)]), True, b"\xff\xff", True, True,
            True, bytes(OWD_SCRATCH + [crc8(OWD_SCRATCH)])]


@cocotb.test()
async def test_owd_heldout_model(dut):
    """R169 (model): the 1-Wire device from a program alone, against the nominal, the fastest and the slowest master the
    standard allows: `owd_session` gives the right bytes and no violation. Planted faults, each caught: a 0 held 10
    us, no presence, a reset taken after 50 us of low (a written 0 passes for one)."""
    for timing in (OWH_NOMINAL, OWH_FAST, OWH_SLOW):
        got, m, _ = await owd_run(dut, owd_session, False, timing=timing)
        assert got == OWD_WANT and m.violations == [], (timing, got, m.violations)
    for old, new in (("out pindirs, 1 [119]", "out pindirs, 1 [39]"), ("set pindirs, 1 [255]", "nop [255]"),
                     ("set x, 255", "set x, 40")):
        assert OWD_TEXT.count(old) == 1, old
        got, m, _ = await owd_run(dut, owd_session, False, prog=pa.assemble_text(OWD_TEXT.replace(old, new))[0])
        assert got != OWD_WANT or m.violations, old


@cocotb.test()
async def test_owd_heldout(dut):
    """Held-out protocol 1-Wire with the design as the device (R169; R171: the whole session, not only two reads), on
    the RTL at the real rate (60 clocks per us, CLKDIV 15) with the host answering over SPI, at the fastest master:
    `owd_session` gives the right bytes with no violation, and the host sees the same commands and resets as on the
    reference engine."""
    got, m, sh = await owd_run(dut, owd_session, True, us=60, timing=OWH_FAST)
    assert got == OWD_WANT and m.violations == [], (got, m.violations)
    got, m, mh = await owd_run(dut, owd_session, False, timing=OWH_FAST)
    assert got == OWD_WANT and m.violations == [], (got, m.violations)
    assert sh.log == mh.log and sh.scratch == mh.scratch and sh.log.count("reset") == OWD_WANT.count(True), (sh.log, mh.log)


# ---- R170 (B9 model 8, step 3): 1-Wire device margins (no RTL change, no bench change) ----

async def owd_short(m):
    out = [await m.reset()]
    await m.write(0xCC, 0x4E, 0x12, 0xF0, 0x1F)
    out.append(await m.reset())
    await m.write(0xCC, 0xBE)
    out.append(await m.read(9))
    return out


OWD_SHORT_WANT = [True, True, OWD_WANT[4]]


@cocotb.test()
async def test_owd_margins_model(dut):
    """R170 (model): the design's clock 5 % fast and slow against the fastest and the slowest master is clean, 60 % slow
    is not (the sample, 30 us, would fall after a written 0 has ended). The host's deadline is the time from a byte's
    push, 30 us into its last slot, to the next slot: 25 us late is clean with the fastest master, 35 us is not."""
    for timing in (OWH_FAST, OWH_SLOW):
        for scale in (0.95, 1.05):
            got, m, _ = await owd_run(dut, owd_short, False, timing=timing, scale=scale)
            assert got == OWD_SHORT_WANT and m.violations == [], (timing, scale, got, m.violations)
    got, m, _ = await owd_run(dut, owd_short, False, timing=OWH_FAST, scale=0.4)
    assert got != OWD_SHORT_WANT, "a sample 75 us into the slot was right"
    for late_us, clean in ((25, True), (35, False)):
        got, m, _ = await owd_run(dut, owd_short, False, timing=OWH_FAST, late=late_us * 16)
        assert (got == OWD_SHORT_WANT and m.violations == []) == clean, (late_us, got, m.violations)


@cocotb.test()
async def test_owd_reset_any_time_model(dut):
    """R170 (model): a reset opened in place of each of the 8 slots of a received byte, and of a sent 0x00 and 0xFF (so
    also while the device owes a 0): presence every time, and the next command is answered right."""
    want = OWD_WANT[4]

    async def session(m):
        out = []
        for scratch_byte in (None, 0, 1):              # receiving; sending TH = 0x00; sending TL = 0xFF
            for slot in range(8):
                await m.reset()
                if scratch_byte is None:
                    for _ in range(slot):
                        await m._slot(m.t.one)
                else:
                    await m.write(0xCC, 0x4E, 0x00, 0xFF, 0x1F)
                    await m.reset()
                    await m.write(0xCC, 0xBE)
                    await m.read(2 + scratch_byte)
                    for _ in range(slot):
                        await m._slot(m.t.read, m.t.sample)
                out.append(await m.reset())
                await m.write(0x33)
                out.append(await m.read(1) == bytes(OWD_ROM[:1]))
        return out
    got, m, _ = await owd_run(dut, session, False, timing=OWH_FAST)
    assert got == [True] * 48 and m.violations == [], (got, m.violations)


@cocotb.test()
async def test_owd_silent(dut):
    """R170 (RTL): from reset with no host data, and then on an idle line with a host, the device never pulls (L25)."""
    host = await reset(dut)
    line_high = in_bit(dut, "uio_in", 0)
    line_high(1)
    await load(host, pa.assemble_text(OWD_TEXT)[0], clkdiv=15, **OWD_CFG)
    await start(host)
    for k in range(30_000):
        await FallingEdge(dut.clk)
        assert int(dut.uio_oe.value) == 0, k
        if k == 10_000:
            await host.transfer(pa.write_fifo(0))


# R188: registers 1-8 of every program file, as recorded from the frames the RTL tests sent (R188's journal entry), except
# two dividers: CEC's tests run in scaled time (4 instead of 600), and Modbus's mostly at 96000 baud (25; 125 at 19200).
PROGRAM_REGISTERS = {
    "can_rx_full.pio": "10 10 03 01 90 00 08 00",
    "can_tx.pio": "10 10 03 01 00 00 10 00",
    "cec_initiator.pio": "10 10 02 00 00 00 58 02",
    "dmx_tx.pio": "10 10 03 00 00 00 00 00",
    "hd44780.pio": "70 40 00 00 25 03 00 00",
    "hdlc_rx.pio": "80 80 03 00 00 00 14 00",
    "i2c_master.pio": "10 10 00 00 91 00 00 00",
    "i2c_target.pio": "20 10 01 00 91 01 00 00",
    "i2s.pio": "30 12 02 00 20 00 00 00",
    "iso7816_reader.pio": "30 10 03 00 11 00 08 00",
    "jtag_host.pio": "30 12 03 03 20 00 00 00",
    "manchester_rx.pio": "80 80 03 00 00 00 00 00",
    "manchester_tx.pio": "80 10 03 00 00 00 00 00",
    "manchester_tx_encoded.pio": "80 10 03 00 00 00 00 00",
    "mdio.pio": "20 11 00 01 10 00 00 00",
    "modbus_rx.pio": "80 80 03 00 00 00 7d 00",
    "nec_tx.pio": "80 80 03 00 00 00 0f 02",
    "onewire.pio": "10 10 03 00 00 00 3c 00",
    "onewire_device.pio": "10 10 03 00 00 00 0f 00",
    "ps2_host.pio": "20 11 03 01 00 00 3c 00",
    "sent_rx.pio": "80 80 01 00 00 00 00 00",
    "spi_master.pio": "30 11 00 03 10 00 00 00",
    "spi_slave_cpha0.pio": "13 13 00 00 00 00 00 00",
    "spi_slave_cpha1.pio": "13 13 00 00 00 00 00 00",
    "swd_host.pio": "20 11 03 01 10 00 00 00",
    "uart_duplex.pio": "11 11 03 00 00 00 0d 00",
    "uart_rx.pio": "80 80 03 00 00 00 00 00",
    "uart_tx.pio": "80 10 03 00 00 00 00 00",
    "ws2812.pio": "80 10 02 00 00 00 00 00",
}


@cocotb.test()
async def test_program_config_lines(dut):
    """R188: every program file's .config line gives the recorded registers; the line adds no word; d1asm.py prints it as a
    frame; mistakes are refused with a reason. load() checks the same line in every test that loads a file's words."""
    import subprocess, sys
    files = sorted(f for f in _os.listdir(PROGRAMS_DIR) if f.endswith(".pio"))
    assert files == sorted(PROGRAM_REGISTERS)
    for f, regs in PROGRAM_REGISTERS.items():
        assert bytes(pa.config_registers(program_text(f))).hex(" ") == regs, f
    repo_tools()
    tool = _os.path.join(_os.path.dirname(protoemu.__file__), "d1asm.py")
    r = subprocess.run([sys.executable, tool, "--registers", _os.path.join(PROGRAMS_DIR, "uart_duplex.pio")],
                       capture_output=True, text=True)
    assert r.stdout == "02 01 " + PROGRAM_REGISTERS["uart_duplex.pio"] + "\n", (r.stdout, r.stderr)
    cr = pa.config_registers
    assert cr("nop") is None and cr(".config") == [0x80, 0x80, 3, 0, 0, 0, 0, 0]
    assert cr(".define B 521\n.config div=B//13 side=6:2:dirs in=7:left", {"B": 26000})[4:] == [0xA6, 0, 0xD0, 0x07]
    assert pa.assemble_text(".config set=0:1\nset x, 1") == ([set_(X, 1)], {})
    for bad, why in [("set=0", "takes 2"), ("set=0:9", "out of range"), ("div=65536", "out of range"), ("clk=3", "bad or repeated"),
                     ("jmp=1 jmp=2", "bad or repeated"), ("in=8", "out of range"), ("in=0:up", "takes 1"), ("side=0:3", "out of range"),
                     ("div=N", "unknown name"), ("set=0:1:left", "takes 2"), ("\n.config", "twice")]:
        try:
            cr(".config " + bad)
        except pa.AsmError as e:
            assert why in str(e), (bad, str(e))
        else:
            assert False, f"accepted {bad!r}"


# ---- H1 (R187): the host library, tools/protoemu.py, run as a host would run it, against the RTL ----
# The library is ordinary blocking Python; cocotb's bridge runs it in a thread, and its xfer is one frame of the
# bench's SPI master. `Careless` hosts each leave out one of the library's precautions and must be seen to fail (L7).

from cocotb.task import bridge, resume


def repo_tools():
    """tools/ on the import path: from explore/pio/test/, and from the promoted test/."""
    import sys
    d = _os.path.dirname(_os.path.abspath(__file__))
    while not _os.path.exists(_os.path.join(d, "tools", "protoemu.py")):
        assert d != _os.path.dirname(d), "tools/protoemu.py not found"
        d = _os.path.dirname(d)
    if _os.path.join(d, "tools") not in sys.path:
        sys.path.append(_os.path.join(d, "tools"))


repo_tools()
import protoemu


def chip_on(host, cls=protoemu.Chip, **kw):
    """A library Chip whose frames go through the bench's SPI master. Use it only inside a bridged function."""
    @resume
    async def xfer(data):
        return bytes(await host.transfer(list(data)))
    return cls(xfer, **kw)


SLOW_ECHO = [pull(delay=255), nop(255), nop(255), nop(255), out(X, 16), in_(SRC_X, 16), out(X, 16), in_(SRC_X, 16),
             push(), jmp(0)]
ECHO_REGS = [0x80, 0x80, 3, 0, 0, 0, 0, 0]


@cocotb.test()
async def test_host_library(dut):
    """R187: send and receive lose and invent nothing on a program slower than the host; a host that ignores the TX level
    loses words. Timeouts report what was done. start() restarts a running program."""
    host = await reset(dut)
    words = [0x10000000 * (k % 15 + 1) + k for k in range(20)]

    @bridge
    def session():
        chip = chip_on(host, polls=200)
        chip.run(SLOW_ECHO, ECHO_REGS)
        assert chip.status().running and chip.status().tx_empty
        got = []
        for i in range(0, 20, 5):
            chip.send(words[i:i + 5])
            got += chip.receive(5)
        assert got == words, [hex(w) for w in got]
        assert chip.receive_ready() == []
        try:
            chip.receive(1)
        except protoemu.HostTimeout as e:
            assert e.done == []
        else:
            assert False, "received a word nobody sent"
        chip.stop()
        try:
            chip.send(range(6))
        except protoemu.HostTimeout as e:
            assert e.done == 4
        else:
            assert False, "sent 6 words to a stopped program"
        # a program that counts its starts: X is kept, so each start pushes one less
        chip.run([jmp(1, X_DEC), in_(SRC_X, 32), push(), jmp(3)], ECHO_REGS)
        a = chip.receive(1)[0]
        chip.start()
        assert chip.receive(1)[0] == (a - 1) & 0xFFFF
        for bad in (lambda: chip.load([0] * 65), lambda: chip.load([1 << 24]), lambda: chip.run([0], [0] * 7),
                    lambda: chip.run([0], ECHO_REGS, first=range(5))):
            try:
                bad()
            except ValueError:
                continue
            assert False, "accepted"

        class Careless(protoemu.Chip):
            def send(self, ws):
                self.xfer(bytes(pa.write_fifo(*ws)))
        chip = chip_on(host, Careless, polls=200)
        chip.run(SLOW_ECHO, ECHO_REGS)
        chip.send(words[:10])
        try:
            chip.receive(10)
        except protoemu.HostTimeout as e:
            assert len(e.done) < 10
        else:
            assert False, "10 words at once into a 4-word FIFO, and none lost"
    await session()


@cocotb.test()
async def test_host_library_receive_race(dut):
    """R187: a word pushed at any clock around a poll is received once. A host that reads and polls in the same frame, and
    trusts the status byte it gets back, loses it for some of them."""
    host = await reset(dut)

    @bridge
    def session():
        class Careless(protoemu.Chip):
            def receive_ready(self, limit=4):
                r = self.xfer(bytes(pa.read_fifo(1)))
                return pa.words_from_read(list(r)) if r[0] & 0x20 else []
        lost = {}
        for cls in (protoemu.Chip, Careless):
            chip = chip_on(host, cls, polls=8)
            lost[cls] = 0
            for d in range(0, 200, 4):
                chip.run([set_(X, d), jmp(1, X_DEC), in_(SRC_X, 16), push(), jmp(4)], ECHO_REGS)
                try:
                    assert chip.receive(1) == [0xFFFF0000], d
                except protoemu.HostTimeout:
                    lost[cls] += 1
        assert lost[protoemu.Chip] == 0 and lost[Careless] > 0, lost
    await session()


@cocotb.test()
async def test_host_library_dead_chip(dut):
    """R196, R197: every wait of the library ends, whatever comes back. MISO stuck at 0 or at 1: NoChip from every method that
    talks to the program, at the first status byte, with no word reported sent. A status byte that is possible but never
    changes: HostTimeout. A stream that is slow but never stops is received whole, however many polls it takes in all. Every
    status byte the chip can send is accepted, and no other. No simulation."""
    def stuck(level):
        frames = []

        def xfer(data):
            frames.append(bytes(data))
            assert len(frames) < 1000, "the library polls for ever"
            return bytes([level]) * len(data)
        return protoemu.Chip(xfer, polls=50), frames
    acts = {"flush": lambda c: c.flush(), "run": lambda c: c.run([0], ECHO_REGS), "release": lambda c: c.release(),
            "send": lambda c: c.send(range(9)), "receive": lambda c: c.receive(1), "status": lambda c: c.status()}
    for level in (0x00, 0xFF):
        for tag, act in acts.items():
            chip, frames = stuck(level)
            try:
                act(chip)
            except protoemu.NoChip:
                assert frames.count(b"\x00") == 1 and not any(f[0] == 0x03 for f in frames), (tag, frames)
            else:
                assert False, f"{tag}: MISO stuck at {level:#x} went unnoticed"
    for level, tag, what in ((0x11, "flush", "TX FIFO does not empty"), (0x62, "flush", "RX FIFO does not empty"),
                             (0x11, "send", "takes no more words"), (0x82, "receive", "no more words")):
        try:
            acts[tag](stuck(level)[0])
        except protoemu.HostTimeout as e:
            assert what in str(e), (level, str(e))
        else:
            assert False, f"{tag}: a status byte stuck at {level:#x} went unnoticed"
    can = {(tx == 4) | (tx == 0) << 1 | tx << 2 | rx << 5 | run << 7 for tx in range(5) for rx in (0, 1, 3) for run in (0, 1)}
    assert {b for b in range(256) if protoemu.Status(b).possible} == can and len(can) == 30
    polls = [0]

    def steady(data):                               # one word at every 5th poll
        if data[0] == 0x00:
            polls[0] += 1
            return bytes([0xA2 if polls[0] % 5 == 0 else 0x82])
        return b"\x82" + polls[0].to_bytes(4, "big")
    assert protoemu.Chip(steady, polls=50).receive(40) == list(range(5, 201, 5))


@cocotb.test()
async def test_host_library_run_replaces(dut):
    """R187: run() after a program that was left with words in both FIFOs, bits in the ISR, side-set on and the slowest
    clock divider: the next program sees none of it. Without the flush it hangs behind them. The library's flush is the datasheet's."""
    assert list(protoemu.Chip.FLUSH) == FLUSH
    host = await reset(dut)
    # leaves 4 RX words, 9 bits in the ISR and 4 TX words
    mess = [set_(PINDIRS, 0xFF, side=1), set_(X, 3, side=1), in_(SRC_X, 32, side=1), push(side=1), jmp(2, X_DEC, side=1),
            in_(SRC_X, 9, side=1), jmp(6, side=1)]

    @bridge
    def session(cls):
        chip = chip_on(host, cls, polls=300)
        chip.run(mess, [0x80, 0x80, 3, 0, 0x10, 0, 0, 0], first=[1, 2, 3, 4])
        for _ in range(3):
            s = chip.status()
        assert s.rx_full and s.tx_full
        chip.stop()
        chip.write_registers(7, [0xFF, 0xFF])
        # pushes the ISR as it finds it, then echoes
        chip.run([push(), pull(), out(X, 16), in_(SRC_X, 16), in_(SRC_ZEROS, 16), push(), jmp(1)], ECHO_REGS)
        chip.send([0xBEEF])
        return chip.receive(2)

    class Careless(protoemu.Chip):
        def flush(self):
            self.stop()
    assert await session(protoemu.Chip) == [0, 0xBEEF]
    # without the flush both FIFOs stay full: the new program waits at its first PUSH and the host can send nothing
    try:
        got = await session(Careless)
    except protoemu.HostTimeout as e:
        assert e.done == 0
    else:
        assert False, f"expected a program stuck behind the old words, got {got}"


# ---- H1 step 3 (R189): one chip, one reset, one protocol after another, from the program files and the library alone ----

def file_program(name, **defines):
    """What a host has: a program file -> (words, registers)."""
    text = program_text(name)
    return pa.assemble_text(text, defines)[0], pa.config_registers(text, defines)


async def switching_session(dut, cls):
    """SPI, UART, I2C, WS2812 and UART again on the same pins without a reset between them, each against its bench partner."""
    host = await reset(dut)
    o = lambda i: out_bit(dut, "uio_out", i)

    faults = []

    async def guard(coro):
        """A partner's complaint is kept for the host's thread instead of ending the test at once."""
        try:
            return await coro
        except (AssertionError, TimeoutError) as e:
            faults.append(e)

    def begin(make):
        """Start a partner's coroutine from the host's thread; returns a function that waits for its result."""
        @resume
        async def go():
            return cocotb.start_soon(guard(make()))

        @resume
        async def end(task):
            return await task
        task = go()

        def result():
            got = end(task)
            if faults:
                raise faults[0]
            return got
        return result

    async def uart_receive(n):
        sink = UartSink(dut.clk, o(0), 521)
        return [await sink.receive(timeout_cycles=40_000) for _ in range(n)]

    async def spi_serve(replies):
        slave = SpiSlave(dut.clk, o(0), o(1), o(2), in_bit(dut, "uio_in", 3), mode=0)
        return [(await slave.transaction([b], timeout_cycles=20_000))[0] for b in replies]

    async def i2c_serve():
        lines = [OpenDrainLine(dut.clk, pullers=[design_puller(o(i), out_bit(dut, "uio_oe", i))],
                               observers=[in_bit(dut, "uio_in", i)]) for i in (0, 1)]
        for ln in lines:
            cocotb.start_soon(guard(ln.run()))
        log = await I2cSlave(dut.clk, *lines, address=0x50).serve(stops=2, timeout_cycles=60_000)
        for ln in lines:
            ln.stop()
        return log

    async def led_serve():
        return await Ws2812Chain(dut.clk, o(0), mhz=60, n=2).serve(timeout_cycles=20_000)

    @bridge
    def session():
        chip = chip_on(host, cls, polls=400)

        def uart(text):
            chip.run(*file_program("uart_tx.pio"))
            got = begin(lambda: uart_receive(len(text)))
            chip.send(text)
            assert bytes(got()) == text

        chip.run(*file_program("spi_master.pio"))
        got = begin(lambda: spi_serve([0x5A, 0xC3, 0xFF]))
        chip.send([0xA5, 0x3C, 0x03])
        assert chip.receive(3) == [0x5A, 0xC3, 0xFF] and got() == [0xA5, 0x3C, 0x03]

        uart(b"Hello")                                  # leaves pin 0, the I2C bus's SDA, driven to 1
        chip.run(*file_program("i2c_master.pio"))     # it releases both lines and waits: the bus is attached now
        log = begin(i2c_serve)
        rx = []
        for w in I2C_SPEC_WORDS:
            chip.send([w])
            rx += chip.receive(1)
        assert log() == I2C_SPEC_LOG                  # first: the bus names the reason when something is wrong
        assert bytes_of(rx[8:]) == [0xDE, 0xAD, 0xBE]

        chip.run(*file_program("ws2812.pio"))
        frames = begin(led_serve)
        chip.send([0x00FF0180, 0x00020304])            # 0x00GGRRBB
        assert frames() == [[(1, 255, 128), (3, 2, 4)]]
        uart(b"again")
    await session()


@cocotb.test()
async def test_switching_protocols(dut):
    """R189: the library and the program files alone: five programs in a row after a single reset, each partner satisfied.
    A host that does not release the pins between programs drives the I2C bus high, because the UART's idle line, SDA's pin,
    stays at the value 1."""
    await switching_session(dut, protoemu.Chip)

    class Careless(protoemu.Chip):
        def release(self):
            pass
    try:
        await switching_session(dut, Careless)
    except AssertionError as e:
        assert "open-drain pin driven high" in str(e), str(e)
    else:
        assert False, "the value the UART left on SDA's pin did not matter"


@cocotb.test()
async def test_programming_md_host_example(dut):
    """R189: the programming guide's host example, run as printed with an xfer that reaches the RTL, sends "Hi"."""
    import re
    design = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    with open(_os.path.join(design, "docs", "programming.md"), encoding="utf-8") as f:
        example = next(b for b in re.findall(r"```python\n(.*?)```", f.read(), re.S) if "protoemu" in b)
    host = await reset(dut)
    sink = UartSink(dut.clk, lambda: 1 if not int(dut.uio_oe.value) & 1 else int(dut.uio_out.value) & 1, 521)
    first = cocotb.start_soon(sink.receive(timeout_cycles=60_000))

    @bridge
    def run():
        import sys
        path, here = list(sys.path), _os.getcwd()
        _os.chdir(design)
        try:
            exec(example, {"xfer": chip_on(host).xfer})
        finally:
            sys.path[:] = path
            _os.chdir(here)
    await run()
    assert [await first, await sink.receive(timeout_cycles=60_000)] == list(b"Hi")


# ---- V3 (R190): what the mutation sweep (tools/mutate.py) showed no test was looking at ----

@cocotb.test()
async def test_reset_values_and_kept_program(dut):
    """R190: the reset values the datasheet gives for registers 1-8, seen through a program: every register is filled with
    something else, the chip is reset, and the program loaded before the reset is started with no register written. It runs
    as on the model with its default arguments, so it also shows that a reset leaves the program memory alone."""
    prog = [set_(PINDIRS, 0xFE, side=3), set_(PINS, 0xA5, side=3), pull(side=3), out(PINS, 8, side=3), out(PINS, 4, side=3),
            in_(SRC_PINS, 3, side=3), in_(SRC_PINS, 8, side=3), push(side=3), jmp(10, PIN, side=3), set_(PINS, 0x00, side=3),
            set_(PINS, 0x5A, side=3), jmp(11, side=3)]
    host = await reset(dut)
    await host.transfer(pa.write_imem(prog))
    await host.transfer(pa.write_reg(1, 0x35, 0x26, 0x00, 5, 0xA6, 6, 0x34, 0x12))
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    dut.uio_in.value = 0x01
    await ClockCycles(dut.clk, 5)
    assert pins(dut) == (0, 0) and await status(host) == 0x02
    await host.transfer(pa.write_fifo(0x12345678))
    before = pins(dut)
    cap = cocotb.start_soon(capture(dut, 300))
    await start(host)
    rtl = await cap
    eng = pa.Engine(prog, fifo=[0x12345678], pins_in=lambda t: 0x01)
    ref = [before] + eng.trace(60)
    r0 = first_change(rtl)
    assert rtl[r0:r0 + 50] == ref[1:51], (rtl[r0:r0 + 20], ref[1:21])
    assert await read_words(host, 1) == eng.rx == [0x01200000], [hex(w) for w in eng.rx]


@cocotb.test()
async def test_miso_between_frames(dut):
    """R190: after a whole frame MISO stays 0 while CS_N is high, although the next status byte begins with a 1 (engine
    running): the status byte is taken when CS_N falls, not before."""
    host = await reset(dut)
    await load(host, [jmp(0)])
    await start(host)
    assert await status(host) == 0x82
    for _ in range(50):
        await FallingEdge(dut.clk)
        assert int(dut.uo_out.value) == 0
    assert await status(host) == 0x82


# ---- R191: what a program takes from the state it starts in (C44) ----

def start_dependence(words, regs):
    """Over every path through the program's control flow (branches taken both ways): the registers (X, Y, OSR) it may
    read before it writes them, and the pins it may drive before it gives them a value. Side-set applies in the same
    instruction. A path the protocol never takes counts too, so an entry is a question, and an empty set is a proof."""
    window = lambda c: [((c & 7) + i) % 8 for i in range((c >> 4) if 1 <= c >> 4 <= 8 else 8)]
    set_w, out_w = window(regs[0]), window(regs[1])
    side_n, side_dirs = min(regs[4] >> 4 & 3, 2), regs[4] >> 7
    imem = list(words) + [0] * (pa.DEPTH - len(words))
    found, seen, todo = set(), {}, [(0, frozenset())]
    while todo:
        pc, done = todo.pop()
        if pc in seen:
            if seen[pc] <= done:
                continue
            done &= seen[pc]        # what has been written on every way here
        seen[pc] = done
        w = imem[pc]
        op, side, arg, sel = w >> 20, w >> 10 & 3, w & 0x3FF, w >> 5 & 7
        reads, writes, drives = set(), set(), set()
        if op == pa.OP_JMP and sel in (X_ZERO, X_DEC, Y_ZERO, Y_DEC):
            reads.add("X" if sel in (X_ZERO, X_DEC) else "Y")
        elif op == pa.OP_SET:
            dest = arg >> 8
            if dest == PINS:
                writes.update(set_w)
            elif dest == PINDIRS:
                drives.update(p for i, p in enumerate(set_w) if arg >> i & 1)
            else:
                writes.add("X" if dest == X else "Y")
        elif op == pa.OP_PULL:
            writes.add("OSR")
        elif op == pa.OP_OUT:
            reads.add("OSR")
            if sel == PINS:
                writes.update(out_w)
            elif sel == PINDIRS:
                drives.update(out_w)
            elif sel in (X, Y):
                writes.add("X" if sel == X else "Y")
        elif op == pa.OP_IN and sel in (SRC_X, SRC_Y):
            reads.add("X" if sel == SRC_X else "Y")
        for i in range(side_n):     # side-set wins over SET and OUT on a shared pin
            p = ((regs[4] & 7) + i) % 8
            if side_dirs:
                drives.discard(p)
                if side >> i & 1:
                    drives.add(p)
            else:
                writes.add(p)
        found |= {(r, "read") for r in reads - done} | {(p, "driven") for p in drives - done - writes}
        after = done | writes
        if op == pa.OP_JMP and sel < 6:
            todo.append(((arg >> 8 & 1) << 5 | arg & 31, after))
        if not (op == pa.OP_JMP and sel == ALWAYS_):
            todo.append(((pc + 1) % pa.DEPTH, after))
    return found


# Programs that take something from the start: a pin value of 0 (run() in tools/protoemu.py restores it), and CAN's Y.
START_DEPENDENCE = {
    "can_rx_full.pio": {(0, "driven")}, "i2c_master.pio": {(0, "driven"), (1, "driven")}, "onewire.pio": {(0, "driven")},
    "jtag_host.pio": {(2, "driven")}, "swd_host.pio": {(1, "driven")}, "ws2812.pio": {(0, "driven")},
    "manchester_tx.pio": {(0, "driven")}, "manchester_tx_encoded.pio": {(0, "driven")}, "nec_tx.pio": {(0, "driven")},
    "spi_slave_cpha0.pio": {(3, "driven")}, "spi_slave_cpha1.pio": {(3, "driven")}, "can_tx.pio": {("Y", "read")},
}


@cocotb.test()
async def test_programs_start_state(dut):
    """R191: which program files depend on what the last program left behind, over all their paths: none on X or OSR,
    one on Y (next test), eleven on pin values. The check is seen to find each kind of dependence."""
    for f in sorted(PROGRAM_REGISTERS):
        text = program_text(f)
        got = start_dependence(pa.assemble_text(text)[0], pa.config_registers(text))
        assert got == START_DEPENDENCE.get(f, set()), (f, got)
    regs = [0x10, 0x11, 3, 0, 0, 0, 0, 0]
    for prog, r, want in [
            ([out(X, 1), jmp(1)], regs, {("OSR", "read")}),
            ([jmp(3, PIN), set_(X, 1), jmp(3), jmp(3, X_DEC), jmp(4)], regs, {("X", "read")}),      # on one way only
            ([set_(X, 1), jmp(1, X_DEC), in_(SRC_Y, 4), jmp(3)], regs, {("Y", "read")}),
            ([pull(), out(PINDIRS, 1), jmp(2)], regs, {(1, "driven")}),
            ([set_(PINDIRS, 1), jmp(1)], regs[:4] + [0x10] + regs[5:], set()),                     # side-set gives the value
            ([nop(side=1), jmp(1)], regs[:4] + [0x92] + regs[5:], {(2, "driven")})]:
        assert start_dependence(prog, r) == want, (want, start_dependence(prog, r))


@cocotb.test()
async def test_can_heldout_any_start_state(dut):
    """R191: the CAN transmitter's text reads Y before writing it on the path of a frame whose first bit is a 1. A frame
    starts with SOF, a 0, so whatever Y the last program left makes no difference: on the RTL the bus carries the same
    bits after programs that left Y at 0, 1 and 65535. With a first bit of 1 it does make one (reference model)."""
    words = can_words(0x123, [0xAA, 0x00, 0xFF])
    traces = []
    for y in (0, 1, 0xFFFF):
        host = await reset(dut)
        prep = [set_(Y, y & 1)] + ([jmp(2, Y_DEC)] if y == 0xFFFF else [nop()]) + [jmp(2)]
        if y == 0xFFFF:
            prep[0] = set_(Y, 0)    # Y-- from 0 leaves 65535
        await load(host, prep)
        await start(host)
        await ClockCycles(dut.clk, 20)
        text = program_text("can_tx.pio")
        await load(host, pa.assemble_text(text)[0], count=1, out_count=1, in_base=1, clkdiv=16, fifo=words)
        tx = can_tx(dut)

        async def loop_back():
            while True:
                await FallingEdge(dut.clk)
                dut.uio_in.value = tx() << 1
        fb = cocotb.start_soon(loop_back())
        await start(host)
        while tx():
            await FallingEdge(dut.clk)
        bits = []
        for _ in range(110):
            await ClockCycles(dut.clk, 240)
            bits.append(tx())
            await ClockCycles(dut.clk, 240)
        fb.cancel()
        traces.append(bits)
    wire = can_wire_bits(0x123, [0xAA, 0x00, 0xFF])
    assert traces[0] == traces[1] == traces[2] and traces[0][:len(wire)] == wire, (wire, traces)
    ends = set()
    for y in (0, 4):
        eng = CanEngine(pa.assemble_text(text)[0], count=1, out_count=1, in_base=1, clkdiv=16,
                        fifo=[25 | 0x3FFFFFF << 5 | 1 << 31])
        eng.y = y
        ends.add(tuple(o & 1 for o, _ in eng.trace(20 * 480)))
    assert len(ends) == 2, "Y at the start made no difference to a frame that starts with a 1"


# ---- T1 (R193): the chip as an I2C target, against the bench's I2cMaster (no RTL change) ----
# The bench master changes SDA in the clock SCL falls. A real device keeps SDA for 300 ns after that (the I2C specification
# asks for it, to bridge SCL's falling edge), so the harness delays the master's SDA by `hold` clocks while SCL is low.

from bench.protocols.i2c import I2cMaster

I2CT_STOP = 0x0FFFF000


def i2ct_word(*pulls):
    assert 1 <= len(pulls) <= 13, "14 clocks of 1s read like the mark for a STOP"
    return (len(pulls) - 1) | sum(b << (5 + i) for i, b in enumerate(pulls))


class I2cTargetHost:
    """The host's side of i2c_target.pio: a memory with an address pointer, like the bench's I2cSlave. One RX word is
    answered by one TX word. `log` holds what the bus did."""
    ACK, FREE = 1, 0

    def __init__(self, address=0x50, mem=None):
        self.address, self.mem, self.ptr, self.log, self.bits = address, dict(mem or {}), 0, [], []
        self.expect("address", [self.FREE] * 8)

    def expect(self, what, pulls):
        self.what, self.n, self.reply = what, len(pulls), i2ct_word(*pulls)

    def clocks(self, w):
        return [(w >> (2 * i)) & 3 for i in range(self.n - 1, -1, -1)]

    def take(self, w):
        """One RX word -> the next TX word."""
        F = self.FREE
        if w & I2CT_STOP == I2CT_STOP:
            self.log.append("restart" if w >> 28 & 1 else "stop")
            self.bits = []
            self.expect("address", [F] * 8)
            return self.reply
        c = self.clocks(w)
        if 2 in c:                                        # a repeated START, then as many address bits as fitted
            assert self.what != "read", c                 # never inside a byte the chip sends
            self.log.append("restart")
            c, self.what, self.bits = c[c.index(2) + 1:], "address", []
        if self.what == "address":
            self.bits += c
            if len(self.bits) < 8:
                self.expect("address", [F] * (8 - len(self.bits)))
                return self.reply
            c, self.bits = self.bits, []
        value = lambda cs: sum((b & 1) << (7 - i) for i, b in enumerate(cs))
        if self.what == "address":
            assert len(c) == 8 and all(b in (0, 3) for b in c), c   # no START or STOP inside the address
            v = value(c)
            hit = v >> 1 == self.address
            self.log.append(("addr", v >> 1, "R" if v & 1 else "W", hit))
            if not hit:
                self.expect("other", [F] * 9)
            elif v & 1:
                self.expect("read", [self.ACK] + self.data() + [F])
            else:
                self.first = True
                self.expect("write", [self.ACK] + [F] * 8)
        elif self.what == "write":
            v = value(c[1:])
            if self.first:
                self.ptr, self.first = v, False
            else:
                self.mem[self.ptr] = v
                self.ptr = (self.ptr + 1) & 0xFF
            self.log.append(("write", v))
            self.expect("write", [self.ACK] + [F] * 8)
        elif self.what == "read":
            acked = c[-1] == 0
            self.log.append(("read", acked))
            self.expect(*(("read", self.data() + [F]) if acked else ("after read", [F] * 9)))
        else:                                             # another device's frame, or the master reading on after its NACK
            self.expect("other", [F] * 9)
        return self.reply

    def data(self):
        v = self.mem.get(self.ptr, 0xFF)
        self.ptr = (self.ptr + 1) & 0xFF
        return [1 - ((v >> i) & 1) for i in range(7, -1, -1)]


async def i2ct_bus(dut, half, hold=18, **master_kw):
    """The two lines and the bench master on them, whose SDA follows `hold` clocks late. Returns (master, tasks)."""
    sda = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 0), out_bit(dut, "uio_oe", 0))],
                        observers=[in_bit(dut, "uio_in", 0)])
    scl = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 1), out_bit(dut, "uio_oe", 1))],
                        observers=[in_bit(dut, "uio_in", 1)])
    tasks = [cocotb.start_soon(sda.run()), cocotb.start_soon(scl.run())]
    pipe = [0] * hold

    async def delayed_sda():
        while True:
            await FallingEdge(dut.clk)
            pipe.append(wanted[0])
            sda.pull("master", pipe.pop(0))
    wanted = [0]
    tasks.append(cocotb.start_soon(delayed_sda()))
    master = I2cMaster(dut.clk, lambda v: wanted.__setitem__(0, v), lambda v: scl.pull("master", v), sda.level, scl.level,
                       half_period=half, **master_kw)
    return master, tasks


async def i2ct_setup(dut, tgt, half, hold=18, idle=240, host_delay=0, **master_kw):
    """Bus, chip and host loop. Returns the bench master and a function that ends the bus and the host."""
    host = await reset(dut)
    master, tasks = await i2ct_bus(dut, half, hold, **master_kw)
    text = program_text("i2c_target.pio")
    words = pa.assemble_text(text, {"IDLE": idle})[0]
    await load(host, words, base=0, count=2, out_base=0, out_count=1, in_base=0, in_right=False, side_base=1, side_count=1,
               side_dirs=True, jmp_pin=1, fifo=[tgt.reply])
    await start(host)

    async def serve():
        while True:
            w = (await read_words(host, 1))[0] if await status(host) & 0x20 else None
            if w is None:
                continue
            await ClockCycles(dut.clk, host_delay + 1)
            try:
                r = tgt.take(w)
            except AssertionError as e:     # a host that cannot make sense of the bus says so and stops answering
                tgt.log.append(f"host: {e}")
                return
            await host.transfer(pa.write_fifo(r))
    tasks.append(cocotb.start_soon(serve()))

    def end():
        for t in tasks:
            t.cancel()
    await ClockCycles(dut.clk, 3 * 2 * idle)
    return master, end


@cocotb.test()
async def test_i2c_target(dut):
    """T1 (R193): the bench master writes, reads back with a repeated START, and calls an address nobody has, at 100 kHz."""
    tgt = I2cTargetHost()
    m, _ = await i2ct_setup(dut, tgt, half=300)
    assert await m.write(0x50, [0x10, 0xDE, 0xAD, 0x00, 0xFF]) == [True] * 6
    await ClockCycles(dut.clk, 300)
    assert await m.write_read(0x50, [0x10], 4) == ([True] * 3, [0xDE, 0xAD, 0x00, 0xFF])
    await ClockCycles(dut.clk, 300)
    assert await m.write(0x51, [0x10]) == [False]
    await ClockCycles(dut.clk, 300)
    assert await m.write_read(0x50, [0x12], 1) == ([True] * 3, [0x00])
    await ClockCycles(dut.clk, 2000)
    A = lambda a, d, h: ("addr", a, d, h)
    assert tgt.log == [A(0x50, "W", True)] + [("write", v) for v in (0x10, 0xDE, 0xAD, 0x00, 0xFF)] + ["stop"] + \
        [A(0x50, "W", True), ("write", 0x10), "restart", A(0x50, "R", True)] + [("read", True)] * 3 + [("read", False), "stop"] + \
        [A(0x51, "W", False), "stop"] + [A(0x50, "W", True), ("write", 0x12), "restart", A(0x50, "R", True), ("read", False), "stop"], tgt.log


async def i2ct_monitor(dut, faults, low):
    """What the chip itself does to the bus: it moves SDA only while SCL is low, at least 300 ns after SCL fell, and sets
    it at least 250 ns (standard mode; fast mode asks 100) before it lets SCL rise. `low` collects how long it holds SCL."""
    scl = lambda: int(dut.uio_in.value) >> 1 & 1
    mine = lambda i: int(dut.uio_oe.value) >> i & 1
    t = fell = moved = held = 0
    sda, s = mine(0), scl()
    while True:
        await FallingEdge(dut.clk)
        t += 1
        if scl() != s:
            s = scl()
            if s == 0:
                fell = t
            elif t - moved < 15:
                faults.append(f"SDA set {t - moved} clocks before SCL rose")
        if mine(0) != sda:
            sda, moved = mine(0), t
            if s or t - fell < 18:
                faults.append(f"SDA moved with SCL {'high' if s else f'low for {t - fell} clocks'}")
        if mine(1):
            held += 1
        elif held:
            low.append(held)
            held = 0


async def i2ct_case(dut, half, idle, gap=300, **kw):
    """One write and one read back with a repeated START; returns None, or what went wrong."""
    tgt = I2cTargetHost()
    m, end = await i2ct_setup(dut, tgt, half=half, idle=idle, **kw)
    faults, low = [], []
    mon = cocotb.start_soon(i2ct_monitor(dut, faults, low))
    try:
        got = await m.write(0x50, [0x10, 0xA5, 0x00, 0xFF])
        await ClockCycles(dut.clk, gap)
        back = await m.write_read(0x50, [0x10], 3)
    except AssertionError as e:
        return str(e)
    finally:
        mon.cancel()
        end()
    i2ct_case.low = low
    if faults:
        return faults[0]
    if got != [True] * 5 or back != ([True] * 3, [0xA5, 0x00, 0xFF]):
        return f"{got} {back}"


async def i2ct_cases(dut, cases):
    for tag, kw in cases.items():
        err = await i2ct_case(dut, **kw)
        assert err is None, (tag, err)
        dut._log.info(f"I2C target {tag}: SCL held {min(i2ct_case.low)} to {max(i2ct_case.low)} clocks at a time")


@cocotb.test()
async def test_i2c_target_100khz(dut):
    """T1 (R194): standard mode: a master with its phases as specified, 30 % shorter and 30 % longer, START right after STOP,
    and SDA kept only 5 clocks after SCL falls. The chip's own edges are watched throughout."""
    await i2ct_cases(dut, {
        "100 kHz": dict(half=300, idle=240), "short": dict(half=210, idle=240), "long": dict(half=390, idle=240),
        "back to back": dict(half=300, idle=240, gap=1), "SDA kept 5": dict(half=300, idle=240, hold=5)})


@cocotb.test()
async def test_i2c_target_400khz(dut):
    """T1 (R194): fast mode, with IDLE 50 and the shortest bus free time (78 clocks), and a host 8000 clocks late with every
    answer: SCL waits for it."""
    await i2ct_cases(dut, {
        "400 kHz": dict(half=75, idle=50, gap=78), "short": dict(half=53, idle=50, gap=78),
        "quick repeated START": dict(half=48, idle=50, gap=78),
        "long": dict(half=97, idle=50, gap=78), "late host": dict(half=75, idle=50, host_delay=8000)})
    assert max(i2ct_case.low) > 8000


@cocotb.test()
async def test_i2c_target_limits(dut):
    """T1 (R194): what the program text warns of is seen to happen: an IDLE shorter than a bit's high phase, one longer than
    STOP to START, a master that keeps SDA for no time after SCL falls, and one that does not support clock stretching. And
    why a word covers at most 13 clocks: all 1s stay clear of the mark at 13 and not at 14."""
    for n, clash in ((13, False), (14, True)):
        assert (((1 << 2 * n) - 1) & I2CT_STOP == I2CT_STOP) == clash, n
    for tag, kw in {"IDLE below a bit": dict(half=300, idle=100), "IDLE beyond STOP to START": dict(half=75, idle=240, gap=1),
                    "SDA not kept": dict(half=300, idle=240, hold=0),
                    "no clock stretching": dict(half=300, idle=240, honor_stretch=False)}.items():
        err = await i2ct_case(dut, **kw)
        dut._log.info(f"I2C target, {tag}: {err}")
        assert err is not None, tag


@cocotb.test()
async def test_i2c_target_header_example(dut):
    """R197: the example in i2c_target.pio's header, word for word, with a slow repeated START (100 kHz) and a quick one
    (30 % faster): its TX words, sent in that order whatever comes back, bring its RX words from the RTL."""
    import re
    rows = [(int(t, 16), int(r, 16)) for t, r in re.findall(r"^;   ([0-9a-f]{4}) > ([0-9a-f]{8})  ", program_text("i2c_target.pio"), re.M)]
    assert len(rows) == 8, rows

    class Script:
        def __init__(self, table):
            self.table, self.reply, self.got, self.log = table, table[0][0], [], []

        def take(self, w):
            self.got.append(w)
            return self.table[len(self.got)][0] if len(self.got) < len(self.table) else 0x7
    for table, half, idle in ((rows[:6], 300, 240), (rows[:2] + rows[6:] + rows[4:6], 210, 240)):
        tgt = Script(table)
        m, end = await i2ct_setup(dut, tgt, half=half, idle=idle)
        assert await m.write_read(0x50, [0x10], 1) == ([True] * 3, [0xDE]), [f"{w:08x}" for w in tgt.got]
        await ClockCycles(dut.clk, 2000)
        end()
        assert tgt.got == [r for _, r in table], [f"{w:08x}" for w in tgt.got]


@cocotb.test()
async def test_i2c_target_host_library(dut):
    """R195: the I2C target run as a user would: tools/protoemu.py, the program file, and a loop of receive and send, started
    right after a UART program that left SDA's pin at 1, with no reset between them."""
    host = await reset(dut)
    tgt = I2cTargetHost(mem={0x20: 0x12, 0x21: 0x34})

    @bridge
    def before():
        chip = chip_on(host)
        chip.run(*file_program("uart_tx.pio"))
        chip.send(b"x")
        chip.run(*file_program("i2c_target.pio"), first=[tgt.reply])
        return chip

    @bridge
    def serve(chip):
        while tgt.log.count("stop") < 2:
            chip.send([tgt.take(chip.receive(1)[0])])
    chip = await before()
    master, tasks = await i2ct_bus(dut, half=300)
    await ClockCycles(dut.clk, 1500)
    loop = cocotb.start_soon(serve(chip))
    assert await master.write(0x50, [0x22, 0x56]) == [True] * 3
    await ClockCycles(dut.clk, 300)
    assert await master.write_read(0x50, [0x20], 3) == ([True] * 3, [0x12, 0x34, 0x56])
    await loop
    assert tgt.log[-1] == "stop" and tgt.log.count("restart") == 1, tgt.log
    for t in tasks:
        t.cancel()


# ---- S1 (R199): the self-test of a finished chip, tools/selftest.py, through the host port alone ----

from cocotb.utils import get_sim_time

import selftest
import selftest_gen


async def float_pins(dut, rng, fault=lambda t, v: v):
    """The board with nothing connected: a driven pin reads its own level, any other a random one, new on every clock."""
    t = 0
    while True:
        await FallingEdge(dut.clk)
        out, oe = pins(dut)
        dut.uio_in.value = fault(t, out & oe | rng.getrandbits(8) & ~oe & 0xFF)
        t += 1


async def selftest_run(dut, half=4, gap=0, fault=lambda t, v: v, only=None):
    """-> (what the self-test says, clocks it took). The caller resets the chip."""
    host = SpiMaster(dut.clk, in_bit(dut, "ui_in", 0), in_bit(dut, "ui_in", 1), in_bit(dut, "ui_in", 2),
                     out_bit(dut, "uo_out", 0), mode=0, half_period=half)
    board = cocotb.start_soon(float_pins(dut, random.Random(half), fault))

    @resume
    async def xfer(data):
        r = bytes(await host.transfer(list(data)))
        await ClockCycles(dut.clk, gap + 1)
        return r
    chip = protoemu.Chip(xfer, polls=300)
    t0 = get_sim_time("ns")
    def parts(c):
        return [e for k in only for e in (selftest.flags(c) if k == "flags" else selftest.timing(c) if k == "timing" else selftest.program(c, k))]
    got = await bridge((lambda c: selftest.run(c, stop=True)) if only is None else parts)(chip)
    board.cancel()
    return got, round((get_sim_time("ns") - t0) / (CLK_PERIOD_PS / 1000))


@cocotb.test()
async def test_selftest(dut):
    """S1 (R199): the design passes its own self-test, with the fastest host allowed."""
    await reset(dut)
    got, clocks = await selftest_run(dut)
    dut._log.info(f"self-test: {clocks} clocks, {clocks / 60e3:.1f} ms at 60 MHz")
    assert got == [], got
    assert pins(dut) == (0, 0)


@cocotb.test()
async def test_selftest_slow_host_1(dut):
    """S1 (R199): and with a host 5 times slower that also pauses between frames: the flags and half of the programs."""
    await reset(dut)
    got, _ = await selftest_run(dut, half=20, gap=300, only=["flags", *range(9)])
    assert got == [], got


@cocotb.test()
async def test_selftest_slow_host_2(dut):
    """S1 (R199): the slow host, the other half of the programs."""
    await reset(dut)
    got, _ = await selftest_run(dut, half=20, gap=300, only=range(9, len(selftest.PROGRAMS)))
    assert got == [], got


async def selftest_sees(dut, make_fault):
    """make_fault(i) on pin i is reported by some program, for every pin."""
    await reset(dut)
    for i in range(8):
        for k in range(len(selftest.PROGRAMS)):
            if (await selftest_run(dut, fault=make_fault(i), only=[k]))[0]:
                break
        else:
            assert False, f"pin {i}: not noticed"


@cocotb.test()
async def test_selftest_sees_pin_low(dut):
    """S1 (R199): any pin stuck at 0 is reported."""
    await selftest_sees(dut, lambda i: lambda t, v: v & ~(1 << i))


@cocotb.test()
async def test_selftest_sees_pin_high(dut):
    """S1 (R199): any pin stuck at 1 is reported."""
    await selftest_sees(dut, lambda i: lambda t, v: v | 1 << i)


@cocotb.test()
async def test_selftest_sees_pins_shorted(dut):
    """S1 (R199): any pin that follows its neighbour is reported."""
    await selftest_sees(dut, lambda i: lambda t, v: v & ~(1 << i) | (v >> (i + 1) % 8 & 1) << i)


@cocotb.test()
async def test_selftest_answers(dut):
    """S1 (R199): the self-test's words are what the reference model gives, whatever the host's timing, the undriven pins and
    the state the program starts from (20 random cases each; other cases than the generator's). No simulation."""
    assert len(selftest.PROGRAMS) == 15
    for words, regs, tx, want in selftest.PROGRAMS:
        words, regs, tx, want = (selftest.unhex(s, n) for s, n in ((words, 6), (regs, 2), (tx, 8), (want, 8)))
        assert len(want) == selftest_gen.ANSWERS or len(words) < 64
        assert selftest_gen.steady(words, regs, tx, 20, seed="test", n=len(want)) == (want, len(tx))


@cocotb.test()
async def test_selftest_timing_slow_host(dut):
    """S1 (R201): the timing part with the slow host, whose polls are 9 times rarer."""
    await reset(dut)
    got, _ = await selftest_run(dut, half=20, gap=300, only=["timing"])
    assert got == [], got


async def selftest_timing_bits(dut, bits):
    """A delay (0-7) or divider (8-23) bit stuck at 0 is reported, for each of these bits. The bit is cleared on its way to the chip, which is
    the same as clearing it in the chip, in the one way that depends on it; two other ways stand beside it."""
    host = await reset(dut)

    @bridge
    def session():
        for b in bits:
            class Stuck(protoemu.Chip):
                def load(self, words, address=0):
                    super().load([w & ~(1 << (12 + b)) if b < 8 and len(words) == 5 else w for w in words], address)

                def write_registers(self, index, values):
                    values = list(values)
                    if b >= 8 and index == 1:
                        values[6 + (b - 8) // 8] &= ~(1 << (b - 8) % 8)
                    super().write_registers(index, values)
            others = dict(delays=[b, (b + 1) % 8, (b + 2) % 8], dividers=[]) if b < 8 else \
                dict(delays=[4, 5], dividers=[b - 8])
            said = selftest.timing(chip_on(host, Stuck), **others)
            name = f"delay {1 << b}:" if b < 8 else f"divider {1 << (b - 8)}:"
            if b == 8:                       # a divider of 0 is a divider of 1
                assert said == [], said
            else:
                assert len(said) == 1 and said[0].startswith(name), (b, said)
    await session()


@cocotb.test()
async def test_selftest_timing_sees_delay_bits(dut):
    """S1 (R201): any delay bit stuck at 0 is reported."""
    await selftest_timing_bits(dut, range(8))


@cocotb.test()
async def test_selftest_timing_sees_divider_bits(dut):
    """S1 (R201): any divider bit stuck at 0 is reported, but bit 0, which makes no difference."""
    await selftest_timing_bits(dut, range(8, 24))


@cocotb.test()
async def test_selftest_timing_rare_polls(dut):
    """S1 (R202): a host that polls about 10 times in 32768 clocks takes 4 times as many, and still finds a stuck bit; one that
    polls less than 8 times even then says so, and does not call the chip good."""
    await reset(dut)
    few, one = dict(delays=[7], dividers=[7, 15]), dict(delays=[7], dividers=[])

    class Stuck(protoemu.Chip):
        def write_registers(self, index, values):
            values = list(values)
            if index == 1:
                values[6] &= 0x7F
            super().write_registers(index, values)
    for gap, cls, want in ((2900, protoemu.Chip, []), (2900, Stuck, ["divider 128: 131072"]), (18000, protoemu.Chip, ["timing: "])):
        host = SpiMaster(dut.clk, in_bit(dut, "ui_in", 0), in_bit(dut, "ui_in", 1), in_bit(dut, "ui_in", 2),
                         out_bit(dut, "uo_out", 0), mode=0, half_period=4)

        @resume
        async def xfer(data):
            r = bytes(await host.transfer(list(data)))
            await ClockCycles(dut.clk, gap)
            return r
        said = await bridge(lambda: selftest.timing(cls(xfer), **(one if gap > 9999 else few)))()
        dut._log.info(f"gap {gap}: {said}")
        assert len(said) == len(want) and all(s.startswith(w) for s, w in zip(said, want)), (gap, said)
