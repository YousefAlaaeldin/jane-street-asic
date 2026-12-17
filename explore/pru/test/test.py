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
from pruasm import ldi, addi, pin_set, bra, djnz, delay, nop, ZERO, NONZERO, CARRY, NOCARRY
from pruasm import shift, pull, push, IN_ZERO, IN_C, IN_PIN, CLR, SET, EQ_C, NOT_C
from pruasm import alu, pinw, wait, bra_pin, ADD, SUB, AND, OR, XOR, MOV, W_PINS, W_DIRS, R_PINS
from bench.protocols.uart import UartSink, UartSource
from bench.protocols.nec import NecReceiver
from bench.protocols.ps2 import Ps2Device, odd_parity
from bench.protocols.manchester import ManchesterSource, ManchesterSink, manchester_bits
from bench.protocols.spi import SpiSlave
from bench.protocols.ws2812 import Ws2812Chain
from bench.protocols.i2c import OpenDrainLine, design_puller  # raises on an open-drain pin driven high (R064, R078)
from bench.protocols.onewire import OneWireSlave, make_rom, crc8
from bench.protocols.dmx import DmxMonitor
from bench.protocols.can import CanReceiver, CanSender, crc15 as can_crc15, frame_bits as can_frame_bits, wire_bits as can_wire_bits
from bench.protocols.jtag import JtagTarget, IDCODE_IR, BYPASS_IR, USER_IR
from bench.protocols.swd import SwdLine, SwdTarget, parity as swd_parity, OK as SWD_OK, WAIT as SWD_WAIT, FAULT as SWD_FAULT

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


async def load(host, program, fifo=()):
    await host.transfer(pa.write_reg(0, 0))  # stop
    await host.transfer(pa.write_imem(program))
    if fifo:
        await host.transfer(pa.write_fifo(*fifo))


async def read_words(host, n):
    return pa.words_from_read(await host.transfer(pa.read_fifo(n)))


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


async def run_and_compare(dut, host, program, cycles, fifo=(), pins_in=None, core=None):
    await load(host, program, fifo)
    before = pins(dut)
    cap = cocotb.start_soon(capture(dut, cycles + 200))
    await start(host)
    rtl = await cap
    core = core or pa.Core(program, fifo=fifo, pins_in=pins_in)
    run_and_compare.core = core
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


# ---- R020: SHIFT through the carry, PIN = C, BRA on carry, PULL / PUSH, UART TX ----

@cocotb.test()
async def test_shift_carry_push(dut):
    """SHIFT by 1 in both directions with 0, C or a pin shifted in; PIN = C / not C; BRA on C; PUSH to the host."""
    host = await reset(dut)
    dut.uio_in.value = 0x20                # pin 5 high
    prog = [
        pin_set(0, SET, direction=True),
        pin_set(1, SET, direction=True),
        pull(1),                           # r1 = 0x8002 (different bits at the two ends)
        shift(1, left=True),               # C = 1 (bit 15), r1 = 0x0004
        pin_set(0, EQ_C),                  # pin 0 = 1
        pin_set(1, NOT_C),                 # pin 1 = 0
        shift(1, left=False, bit_in=IN_C),  # C = 0 (bit 0), r1 = 0x8002
        bra(9, CARRY),                     # not taken
        bra(10, NOCARRY),                  # taken
        pin_set(1, SET),                   # 9: skipped
        shift(1, left=True, bit_in=IN_PIN, pin=5),  # 10: C = 1, r1 = 0x0005
        push(1),
        pin_set(0, NOT_C),                 # pin 0 = 0
        bra(13),                           # 13: park
    ]
    await run_and_compare(dut, host, prog, 60, fifo=[0xFFFF8002], pins_in=lambda t: 0x20)
    assert run_and_compare.core.rx == [0x0005]
    assert await read_words(host, 1) == [0x0005]
    assert pins(dut) == (0x00, 0x03)


def uart_tx_program(cpb=521):
    """8N1 UART TX on pin 0, LSB first, `cpb` clocks per bit. 14 instructions. Each bit: SHIFT the next bit into C,
    PIN 0 = C, DELAY, DJNZ; the last bit leaves the loop through a 1-clock NOP so it is as long as the others. The
    pin's value is set before its direction (R059, C22: the other order drives it low for 1 clock at start)."""
    d = cpb - 4
    return [
        pin_set(0, SET),                   # idle high, before the pin is driven (C22)
        pin_set(0, SET, direction=True),
        pull(1),                           # 2: byte in r1[7:0]
        ldi(2, 8),
        pin_set(0, CLR),                   # 4: start bit
        delay(cpb - 3),
        shift(1),                          # 6: C = next bit (LSB first)
        pin_set(0, EQ_C),
        delay(d),
        djnz(2, 6),
        nop(),
        pin_set(0, SET),                   # 11: stop bit
        delay(cpb - 5),
        bra(2),
    ]


@cocotb.test()
async def test_uart_tx_exact(dut):
    """UART TX from a program: 4 bytes match the model clock for clock, every bit is 521 clocks, and the bench UART
    model decodes them."""
    host = await reset(dut)
    data = [0x55, 0x00, 0xFF, 0xA3]
    sink = UartSink(dut.clk, out_bit(dut, "uio_out", 0), 521)

    async def rx():
        while not out_bit(dut, "uio_out", 0)():
            await FallingEdge(dut.clk)
        return [await sink.receive(timeout_cycles=30_000) for _ in data]

    rxt = cocotb.start_soon(rx())
    tr = await run_and_compare(dut, host, uart_tx_program(), 4 * 10 * 521 + 100, fifo=data)
    assert await rxt == data
    w = widths(tr)
    w = w[1:-1]   # skip the idle before the first start bit (high from the first clock since R059) and the idle tail
    assert all(n % 521 == 0 for _, n in w), f"bit runs {w}"


# ---- R021: SPI master from a program ----

def spi_master_program(mode, half):
    """SPI master, MSB first, one CS frame per byte. Pins: 0 SCK, 1 MOSI, 2 CS, 3 MISO. The host sends each byte as
    byte << 8 (MSB at bit 15) and reads the received byte from the low 8 bits of an RX word. `half` >= 5 clocks per
    SCK half period (the instructions between two edges). The mode is the instruction order and edge levels.
    20 instructions. SCK idle and CS high are set before those pins are driven (R059, C22: the old order drove CS low
    for 2 clocks at start, and in modes 2 and 3 SCK rose while CS was low); each frame ends at the CS-high
    instruction, which is followed by CS's direction again (1 clock, harmless)."""
    assert mode in (0, 1, 2, 3) and half >= 5
    cpol, cpha = mode >> 1, mode & 1
    idle, active = (SET if cpol else CLR), (CLR if cpol else SET)
    head = [
        pin_set(0, idle),                      # SCK idle before it is driven (C22)
        pin_set(0, SET, direction=True), pin_set(1, SET, direction=True),
        pin_set(2, SET),                       # 3: CS high, idle
        pin_set(2, SET, direction=True),       # CS driven only once it is high (C22)
        pull(1),
        ldi(2, 8),
        pin_set(2, CLR),                       # CS low
        delay(half - 1),                       # setup
    ]
    if cpha == 0:   # MOSI set while SCK idle; the leading edge samples
        loop = [
            shift(1, left=True),               # 9: C = next MOSI bit
            pin_set(1, EQ_C),
            delay(half - 5),
            pin_set(0, active),                # leading edge
            shift(3, left=True, bit_in=IN_PIN, pin=3),  # sample MISO
            delay(half - 3),
            pin_set(0, idle),                  # trailing edge
            djnz(2, 9),
        ]
    else:           # MOSI changes on the leading edge; the trailing edge samples
        loop = [
            shift(1, left=True),               # 9
            pin_set(0, active),                # leading edge
            pin_set(1, EQ_C),
            delay(half - 3),
            pin_set(0, idle),                  # trailing edge
            shift(3, left=True, bit_in=IN_PIN, pin=3),
            delay(half - 5),
            djnz(2, 9),
        ]
    return head + loop + [push(3), delay(half - 1), bra(3)]


async def spi_run(dut, mode, half, mosi_bytes, miso_bytes, slave_mode=None, out_delay=0):
    host = await reset(dut)
    slave = SpiSlave(dut.clk, out_bit(dut, "uio_out", 0), out_bit(dut, "uio_out", 1), out_bit(dut, "uio_out", 2),
                     in_bit(dut, "uio_in", 3), mode=mode if slave_mode is None else slave_mode, out_delay=out_delay)

    async def serve():
        while not ((int(dut.uio_oe.value) >> 2) & 1 and (int(dut.uio_out.value) >> 2) & 1):
            await FallingEdge(dut.clk)   # undriven pins read 0 (CS low) until the program drives CS high (L13)
        got = []
        try:
            for b in miso_bytes:
                got += await slave.transaction([b], timeout_cycles=20_000)
        except (AssertionError, TimeoutError) as e:
            return e
        return got

    await load(host, spi_master_program(mode, half))
    srv = cocotb.start_soon(serve())
    sck = cocotb.start_soon(capture(dut, 3000 + 40 * half * len(mosi_bytes)))
    await start(host)
    await host.transfer(pa.write_fifo(*[b << 8 for b in mosi_bytes]))
    got_mosi = await srv
    if isinstance(got_mosi, Exception):
        raise got_mosi
    tr = await sck
    rx = []
    for _ in range(200):
        if len(rx) >= len(miso_bytes):
            break
        if (await host.transfer([0x00]))[0] & 0x20:
            rx += await read_words(host, 1)
        else:
            await ClockCycles(dut.clk, 50)
    return got_mosi, rx, tr


@cocotb.test()
async def test_spi_master_modes(dut):
    """SPI master in all 4 modes from programs: the bench slave receives the bytes, the host reads back the slave's
    bytes, and inside each frame every active SCK level lasts exactly `half` clocks."""
    mosi = [0xA5, 0x3C, 0xFF, 0x00]
    miso = [0x5A, 0xC3, 0x00, 0xFF]
    for mode in (0, 1, 2, 3):
        got_mosi, rx, tr = await spi_run(dut, mode, 6, mosi, miso)
        assert got_mosi == mosi, f"mode {mode}: slave received {[hex(v) for v in got_mosi]}"
        assert [w & 0xFF for w in rx] == miso, f"mode {mode}: host read {[hex(v) for v in rx]}"
        cpol = mode >> 1
        first_idle = next(i for i, (o, oe) in enumerate(tr) if (oe >> 2) & 1 and (o >> 2) & 1)
        runs, cur = [], None
        for o, _ in tr[first_idle:]:
            if (o >> 2) & 1:
                cur = None
                continue
            lvl = o & 1
            if cur is not None and cur[0] == lvl:
                cur[1] += 1
            else:
                cur = [lvl, 1]
                runs.append(cur)
        active = [n for lvl, n in runs if lvl != cpol]
        assert len(active) == 8 * len(mosi) and all(n == 6 for n in active), f"mode {mode}: active SCK {active}"


@cocotb.test()
async def test_spi_master_min_half_and_negative(dut):
    """The minimum half period (5 clocks, set by the instructions between edges) works in mode 0 and 3; a mode 0
    program against a mode 1 slave is rejected."""
    for mode in (0, 3):
        got_mosi, rx, _ = await spi_run(dut, mode, 5, [0x81, 0x7E], [0x42, 0x99])
        assert got_mosi == [0x81, 0x7E] and [w & 0xFF for w in rx] == [0x42, 0x99], (mode, got_mosi, rx)
    try:
        got_mosi, rx, _ = await spi_run(dut, 0, 6, [0xA5, 0x3C], [0x5A, 0xC3], slave_mode=1)
        ok = got_mosi == [0xA5, 0x3C] and [w & 0xFF for w in rx] == [0x5A, 0xC3]
    except (AssertionError, TimeoutError) as e:
        ok = False
        dut._log.info(f"mode mismatch rejected: {e}")
    assert not ok, "a mode 0 program passed against a mode 1 slave"


# ---- R022: ALU, PINW, WAIT, BRA on a pin ----

@cocotb.test()
async def test_alu_ops(dut):
    """Every ALU operation, checked through PUSH and the host read (and against the model)."""
    host = await reset(dut)
    prog = [pin_set(0, SET, direction=True), ldi(1, 0x1234), ldi(2, 0x0F0F)]
    expect = []
    for op, fn in ((ADD, lambda x, y: x + y), (SUB, lambda x, y: x - y), (AND, lambda x, y: x & y),
                   (OR, lambda x, y: x | y), (XOR, lambda x, y: x ^ y), (MOV, lambda x, y: y)):
        prog += [ldi(3, 0x1234), alu(3, 2, op), push(3)]
        expect.append(fn(0x1234, 0x0F0F) & 0xFFFF)
    prog += [ldi(4, 1), alu(4, 1, SUB), push(4), bra(len(prog) + 3)]   # 1 - 0x1234 wraps to 0xEDCD
    expect.append((1 - 0x1234) & 0xFFFF)
    await load(host, prog)
    await start(host)
    got = []
    for _ in range(50):
        if len(got) >= len(expect):
            break
        if (await host.transfer([0x00]))[0] & 0x20:
            got += await read_words(host, 1)
        else:
            await ClockCycles(dut.clk, 20)
    depth, pa.FIFO_DEPTH = pa.FIFO_DEPTH, 100   # nobody drains the model's RX FIFO, so let it grow
    try:
        core = pa.Core(prog)
        core.trace(200)
    finally:
        pa.FIFO_DEPTH = depth
    assert core.rx == expect, [hex(v) for v in core.rx]
    assert got == expect, [hex(v) for v in got]


class LoopbackCore(pa.Core):
    """Model with the testbench's loopback: input pin `dst` follows output pin `src`, 3 clocks after the instruction
    that drove it (1 to the pin, 2 in the synchroniser), as measured for D1 in R010."""

    def __init__(self, program, src=0, dst=2):
        self.hist, self.src, self.dst = [], src, dst
        super().__init__(program, pins_in=self._lb)

    def _lb(self, t):
        return (((self.hist[t - 3] >> self.src) & 1) << self.dst) if t >= 3 else 0

    def step(self):
        super().step()
        self.hist.append(self.pins_out)


@cocotb.test()
async def test_pinw_wait_bra_pin(dut):
    """PINW writes all pins and directions and reads the pins; WAIT and BRA test a looped-back pin."""
    host = await reset(dut)

    async def loopback():
        while True:
            await FallingEdge(dut.clk)
            dut.uio_in.value = (int(dut.uio_out.value) & 1) << 2

    lb = cocotb.start_soon(loopback())
    prog = [
        ldi(1, 0x0B), pinw(1, W_DIRS),     # pins 0, 1, 3 driven
        ldi(1, 0x01), pinw(1, W_PINS),     # 3: pin 0 high (looped back to pin 2)
        wait(2, 1),                        # 3 clocks later
        pin_set(1, SET),                   # marker 1
        bra_pin(8, 2, high=True),          # taken
        pin_set(3, SET),                   # 7: skipped
        pinw(5, R_PINS),                   # 8: r5 = pins = 0x04
        push(5),
        pin_set(0, CLR),
        wait(2, 0),
        bra_pin(14, 2, high=False),        # 12: taken
        pin_set(3, SET),                   # skipped
        pin_set(1, CLR),                   # 14: marker off
        bra(15),                           # 15: park
    ]
    core = LoopbackCore(prog)
    await run_and_compare(dut, host, prog, 80, core=core)
    lb.kill()
    assert core.rx == [0x04], core.rx
    assert await read_words(host, 1) == [0x04]
    assert pins(dut) == (0x00, 0x0B)


# ---- R023: held-out WS2812 on the frozen D2 ISA (11653de; no RTL change) ----

def ws2812_program(t_first=24, t_second=24):
    """WS2812 on pin 0 at 60 MHz. PULL loads 16 bits, so the host sends each LED as two words: (G << 8) | R, then
    B << 8, bits MSB first. Every bit: PIN 0 high, SHIFT the bit into C, PIN 0 = C at clock t_first, PIN 0 low at
    t_first + t_second, 75 clocks per bit (77-78 at a word or LED boundary). 22 instructions."""
    x = t_first - 3
    y = t_second - 2

    def bits(start):
        return [
            pin_set(0, SET),            # start: rise
            shift(1, left=True),        # C = bit
            delay(x),
            pin_set(0, EQ_C),           # a 0 falls here (t_first)
            delay(y),
            pin_set(0, CLR),            # a 1 falls here (t_first + t_second)
            delay(75 - t_first - t_second - 3),
            djnz(2, start),
        ]

    prog = [pin_set(0, SET, direction=True)]
    prog += [pull(1), ldi(2, 16)]       # 1: G and R
    prog += bits(len(prog))
    prog += [pull(1), ldi(2, 8)]        # B
    prog += bits(len(prog))
    prog += [bra(1)]
    return prog


async def ws2812_run(dut, frames, n, program):
    host = await reset(dut)
    chain = Ws2812Chain(dut.clk, out_bit(dut, "uio_out", 0), mhz=60, n=n)
    await load(host, program)

    async def serve():
        try:
            return await chain.serve(timeout_cycles=300_000, frames=len(frames))
        except (AssertionError, TimeoutError) as e:
            return e

    srv = cocotb.start_soon(serve())
    await start(host)
    for frame in frames:
        pending = []
        for r, g, b in frame:
            pending += [(g << 8) | r, b << 8]
        while pending:
            if not (await host.transfer([0x00]))[0] & 0x01:
                await host.transfer(pa.write_fifo(pending.pop(0)))
            else:
                await ClockCycles(dut.clk, 200)
        while not (await host.transfer([0x00]))[0] & 0x02:
            await ClockCycles(dut.clk, 200)
        await ClockCycles(dut.clk, 24 * 80 + 60 * 60)   # the last LED's bits, then 60 us of low line
    got = await srv
    if isinstance(got, Exception):
        raise got
    return got


@cocotb.test()
async def test_ws2812_heldout(dut):
    """Held-out WS2812 on the frozen D2 ISA: two frames to an 8-LED chain within the datasheet bands."""
    f1 = [(i * 30, 255 - i * 30, (i * 77) & 0xFF) for i in range(8)]
    f2 = [(0, 0, 0), (255, 255, 255), (0x80, 0x01, 0xFE), (1, 2, 3), (0, 0, 0), (0xAA, 0x55, 0xAA), (7, 7, 7),
          (0xFF, 0, 0)]
    assert len(ws2812_program()) == 22
    got = await ws2812_run(dut, [f1, f2], 8, ws2812_program())
    assert got == [f1, f2], f"latched {got}"


@cocotb.test()
async def test_ws2812_heldout_negative(dut):
    """A 0 bit held high for 36 clocks (600 ns) is rejected by the bench chain."""
    try:
        await ws2812_run(dut, [[(1, 2, 3)]], 1, ws2812_program(t_first=36, t_second=12))
        rejected = None
    except AssertionError as e:
        rejected = str(e)
    assert rejected and "ambiguous" in rejected, f"600 ns high time not rejected: {rejected}"


# ---- R025: held-out 1-Wire master on the frozen D2 ISA (11653de; no RTL change) ----

def onewire_program(write0_release=3900):
    """1-Wire master on pin 0 (open drain: value 0, direction 1 pulls low), 60 clocks per us, no divider.
    TX words: 0x8000 = reset; otherwise the low 8 bits are a byte, sent as is (PIN = not C releases for a 1, so the
    host does not invert). A read is a write of 0xFF. RX words: bit 15 = line 70 us after a reset's release (0 = a
    device answered); after a byte, bits [15:8] = the 8 sampled bits. 28 of 32 instructions: CRC-8 on the chip
    (about 9 more) does not fit beside it."""
    rel = write0_release
    return [
        pull(1),                              # 0
        alu(6, 1, MOV),
        shift(6, left=True),                  # C = bit 15
        bra(18, CARRY),                       # reset
        ldi(2, 8),
        ldi(4, 0),
        pin_set(0, SET, direction=True),      # 6: slot: pull low (t = 0)
        shift(1),                             # C = next bit, LSB first
        delay(177),
        pin_set(0, NOT_C, direction=True),    # t = 180 (3 us): a 1 releases, a 0 keeps pulling
        delay(418),
        shift(4, bit_in=IN_PIN, pin=0),       # t = 600 (10 us): sample
        delay(rel - 602),
        pin_set(0, CLR, direction=True),      # t = 3900 (65 us): release
        delay(356),                           # recovery: next slot at 4259 clocks (71 us)
        djnz(2, 6),
        push(4),
        bra(0),
        pin_set(0, SET, direction=True),      # 18: reset low 28803 clocks (480 us)
        delay(16383),
        delay(12417),
        pin_set(0, CLR, direction=True),
        delay(4198),
        shift(4, bit_in=IN_PIN, pin=0),       # 70 us after release: presence
        push(4),
        delay(16383),                         # leave the line alone for 480 us in all
        delay(8217),
        bra(0),
    ]


async def onewire_run(dut, words, rom=None, program=None, device=True, slave_kw=None):
    host = await reset(dut)
    line = OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", 0), out_bit(dut, "uio_oe", 0))],
                         observers=[in_bit(dut, "uio_in", 0)])
    cocotb.start_soon(line.run())
    slave = OneWireSlave(dut.clk, line, us=60, rom=rom, **(slave_kw or {})) if device else None
    prog = program or onewire_program()
    assert len(prog) <= 32
    await load(host, prog)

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
        st = (await host.transfer([0x00]))[0]
        if st & 0x20:
            rx += await read_words(host, 1)
        elif pending and not st & 0x01:
            await host.transfer(pa.write_fifo(pending.pop(0)))
        else:
            await ClockCycles(dut.clk, 500)
    log = await srv if device else None
    line.stop()
    if isinstance(log, Exception):
        raise log
    return log, rx


def ow_presence(w):
    return (w >> 15) & 1 == 0


def ow_byte_of(w):
    return (w >> 8) & 0xFF


@cocotb.test()
async def test_onewire_heldout(dut):
    """Held-out 1-Wire on the frozen D2 ISA: Read ROM (CRC checked on the host), Write and Read Scratchpad."""
    rom = make_rom(0x28, 0x0000_00AB_CDEF)
    data = [0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x80, 0x55, 0xAA]
    words = ([0x8000, 0x33] + [0xFF] * 8 + [0x8000, 0xCC, 0x4E] + data + [0x8000, 0xCC, 0xBE] + [0xFF] * 9)
    log, rx = await onewire_run(dut, words, rom=rom)
    assert ow_presence(rx[0]), "no presence pulse seen"
    got_rom = [ow_byte_of(w) for w in rx[2:10]]
    assert got_rom == rom and crc8(got_rom) == 0, f"ROM {[hex(b) for b in got_rom]}"
    i = 10 + 3 + len(data)
    assert ow_presence(rx[10]) and ow_presence(rx[i])
    got = [ow_byte_of(w) for w in rx[i + 3:i + 12]]
    assert got == data + [crc8(data)], f"scratchpad {[hex(b) for b in got]}"
    assert ("rom", 0x33) in log and ("func", 0x4E) in log and ("func", 0xBE) in log, log


@cocotb.test()
async def test_onewire_heldout_negative(dut):
    """No device: no presence. Write-0 slots released at 50 us are rejected by the bench device."""
    _, rx = await onewire_run(dut, [0x8000], device=False)
    assert not ow_presence(rx[0]), "presence seen on an empty line"
    try:
        await onewire_run(dut, [0x8000, 0xCC], program=onewire_program(write0_release=3000))
        rejected = None
    except AssertionError as e:
        rejected = str(e)
    assert rejected and "ambiguous" in rejected, f"50 us write-0 not rejected: {rejected}"


# ---- R028 (B1): UART RX from a program on the frozen ISA (11653de; no RTL change) ----

UART_CPB = 521  # 115200 baud at 60 MHz


def uart_rx_program():
    """8N1 UART receiver on input pin 0, 521 clocks per bit. One RX word per byte, the same as D1's: bits [7:0] the
    data, bit 8 the stop bit as sampled (0 = framing error). 12 instructions (9 if the host takes bits [15:7]).

    WAIT sees the line 2 clocks after it falls; BRA on the pin checks it 260 clocks after the edge (back to WAIT if it
    is high again); then SHIFT takes the pin into r1's MSB every 521 clocks, the first at 781 (bit 0's middle), 9
    times; 7 more right shifts move the data to [7:0] and the stop bit to [8] (and clear the old bits)."""
    return [
        wait(0, 0),                        # 0: start edge
        delay(258),
        bra_pin(0, 0, high=True),          # 2: glitch: line high again in the start bit's middle
        ldi(2, 9),                         # 9 samples: 8 data bits and the stop bit
        delay(518),                        # 4: per bit 519 + 1 + 1 = 521 clocks
        shift(1, bit_in=IN_PIN, pin=0),    # sample into r1[15]
        djnz(2, 4),
        ldi(2, 7),
        shift(1),                          # 8: right-justify
        djnz(2, 8),
        push(1),
        bra(0),
    ]


def uart_line(frames, cpb, gap=0, lead=600):
    """The RX line clock by clock: `frames` are (byte, stop_bit) pairs, 8N1 LSB first, each bit `cpb` clocks."""
    line, starts = [1] * lead, []
    for byte, stop in frames:
        starts.append(len(line))
        for b in [0] + [(byte >> i) & 1 for i in range(8)] + [stop]:
            line += [b] * cpb
        line += [1] * gap
    return line + [1] * (2 * cpb), starts


class SampleCore(pa.Core):
    """Model that records the line clock every SHIFT from a pin samples (the line 2 clocks before)."""

    def __init__(self, program, line):
        self.line, self.samples = line, []
        super().__init__(program, pins_in=lambda t: self.line[t - 2] if 2 <= t < len(self.line) + 2 else 1)

    def step(self):
        w = self.imem[self.pc]
        if w >> 20 == pa.SHIFT and (w >> 1) & 3 == IN_PIN:
            self.samples.append(self.t - 2)
        super().step()


def uart_rx_model(frames, cpb, gap=0):
    line, starts = uart_line(frames, cpb, gap)
    core = SampleCore(uart_rx_program(), line)
    got = []
    for _ in range(len(line)):
        core.step()
        if len(core.rx) == 4:  # the model's host reads the RX FIFO as soon as it is full
            got += core.rx
            core.rx = []
    return got + core.rx, core, starts


def uart_word(byte, stop=1):
    return byte | (stop << 8)


async def uart_rx_run(dut, frames, cpb, gap=0):
    """Load the RX program, send `frames` with the bench UartSource (stop bit 1) or by hand (stop bit 0), reading the
    RX FIFO after every 4 frames. Returns the RX words."""
    host = await reset(dut)
    src = UartSource(dut.clk, in_bit(dut, "uio_in", 0), cpb)  # idle high before the program runs (L13)
    await load(host, uart_rx_program())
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
    while (await host.transfer([0x00]))[0] & 0x20:
        got += await read_words(host, 1)
    return got


@cocotb.test()
async def test_uart_rx_exact(dut):
    """UART RX at 115200 from a program: 8 bytes back to back are received with the stop bit; the model samples every
    bit within 1 clock of its middle (the same test as D1's)."""
    data = [0x55, 0x00, 0xFF, 0xA3, 0x01, 0x80, 0x3C, 0xC3]
    frames = [(b, 1) for b in data]
    words, core, starts = uart_rx_model(frames, UART_CPB)
    assert words == [uart_word(b) for b in data], f"model {[hex(w) for w in words]}"
    assert len(core.samples) == 9 * len(data)
    for f, s0 in enumerate(starts):
        for k in range(9):
            off = core.samples[9 * f + k] - (s0 + (k + 1) * UART_CPB + UART_CPB // 2)
            assert abs(off) <= 1, f"frame {f} bit {k} sampled {off} clocks from its middle"
    got = await uart_rx_run(dut, frames, UART_CPB)
    assert got == words, f"RTL {[hex(w) for w in got]} model {[hex(w) for w in words]}"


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
    await load(host, uart_rx_program())
    await start(host)
    await ClockCycles(dut.clk, 50)
    line(0)
    await ClockCycles(dut.clk, 100)
    line(1)
    await ClockCycles(dut.clk, 12 * UART_CPB)
    assert (await host.transfer([0x00]))[0] & 0x20 == 0, "a 100-clock glitch was taken for a byte"
    got = await uart_rx_run(dut, [(0xA5, 0), (0x3C, 1)], UART_CPB, gap=UART_CPB)
    assert got == [uart_word(0xA5, 0), uart_word(0x3C)], f"framing: {[hex(w) for w in got]}"
    data = [0x5A, 0xF0, 0x0F, 0x99]
    got = await uart_rx_run(dut, [(b, 1) for b in data], 563)
    assert got != [uart_word(b) for b in data], "8 % slow sender still received exactly: the check is too loose"


# ---- R031 (B1): SPI slave from a program on the frozen ISA (11653de; no RTL change) ----

def spi_slave_program(mode):
    """SPI slave, MSB first, 8-bit words; the same pins and host protocol as D1's (0 MOSI, 1 SCK, 2 CS_N, 3 MISO), except
    that PULL loads 16 bits, so the host queues each reply byte as byte << 8. Each received byte is one RX word in
    [7:0] (higher bits: the previous byte, masked by the host). MISO is SHIFT of the reply register into C, then
    PIN = C. 12 instructions in every mode; CS_N is waited for once, as in D1. MISO stays undriven from reset until
    CS_N first falls (R062); it is not released between frames."""
    cpol, cpha = mode >> 1, mode & 1
    lead, trail = 1 - cpol, cpol
    if cpha == 0:
        return [
            wait(2, 0),                            # 0: CS_N low
            pin_set(3, SET, direction=True),       # MISO driven only once selected (R062)
            pull(2),                               # 2: reply byte << 8
            ldi(3, 8),
            shift(2, left=True),                   # 4: C = next reply bit
            pin_set(3, EQ_C),                      # MISO, before the leading edge
            wait(1, lead),                         # 6
            shift(1, left=True, bit_in=IN_PIN, pin=0),   # sample MOSI into r1[0]
            wait(1, trail),                        # 8
            djnz(3, 4),
            push(1),                               # 10: before the PULL (see D1, R029)
            bra(2),
        ]
    return [
        wait(2, 0),                                # 0: CS_N low
        pin_set(3, SET, direction=True),           # MISO driven only once selected (R062)
        pull(2),                                   # 2
        ldi(3, 8),
        wait(1, lead),                             # 4
        shift(2, left=True),
        pin_set(3, EQ_C),                          # 6: MISO, just after the leading edge
        wait(1, trail),
        shift(1, left=True, bit_in=IN_PIN, pin=0),   # 8: sample MOSI just after the trailing edge
        djnz(3, 4),
        push(1),                                   # 10
        bra(2),
    ]


async def spi_slave_run(dut, mode, half, frames, replies, master_mode=None):
    """As D1's: the bench SpiMaster on uio 0-3 against the slave program; returns (MISO bytes read, MOSI bytes pushed)."""
    host = await reset(dut)
    m = SpiMaster(dut.clk, in_bit(dut, "uio_in", 1), in_bit(dut, "uio_in", 0), in_bit(dut, "uio_in", 2),
                  out_bit(dut, "uio_out", 3), mode=mode if master_mode is None else master_mode, half_period=half)
    await load(host, spi_slave_program(mode))
    await start(host)
    await ClockCycles(dut.clk, 20)
    miso, mosi, queued = [], [], 0
    for frame in frames:
        n = len(frame)
        await host.transfer(pa.write_fifo(*[b << 8 for b in replies[queued:queued + n]]))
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
    """SPI slave in all four modes at 10 clocks per SCK half period (D2's CPHA 0 minimum; D1's test uses 8): the same
    frames and replies as D1's test."""
    mosi_all = [b for f in SPI_FRAMES for b in f]
    for mode in range(4):
        miso, mosi = await spi_slave_run(dut, mode, 10, SPI_FRAMES, SPI_REPLIES)
        assert mosi == mosi_all, f"mode {mode}: slave received {[hex(b) for b in mosi]}"
        assert miso == SPI_REPLIES, f"mode {mode}: master read {[hex(b) for b in miso]}"



SPI_SLAVE_MIN_HALF = {0: 10, 1: 6, 2: 10, 3: 6}  # measured in R031 (D1: 7, 6, 7, 6)


@cocotb.test()
async def test_spi_slave_min_half_and_negative(dut):
    """Each mode works at its minimum half period (10 clocks for CPHA 0: between bytes DJNZ, PUSH, BRA, PULL, LDI,
    SHIFT and PIN all run before the next MISO bit; 6 for CPHA 1) and fails one clock below it; the same mode
    mismatches as D1's receive wrong data."""
    mosi_all = [b for f in SPI_FRAMES for b in f]
    for mode, half in SPI_SLAVE_MIN_HALF.items():
        miso, mosi = await spi_slave_run(dut, mode, half, SPI_FRAMES, SPI_REPLIES)
        assert (mosi, miso) == (mosi_all, SPI_REPLIES), f"mode {mode} half {half}: {mosi} / {miso}"
        miso, mosi = await spi_slave_run(dut, mode, half - 1, SPI_FRAMES, SPI_REPLIES)
        assert miso != SPI_REPLIES, f"mode {mode}: half {half - 1} still works, so the minimum is wrong"
    for prog_mode, master_mode in ((1, 0), (0, 2)):
        miso, mosi = await spi_slave_run(dut, prog_mode, 10, SPI_FRAMES, SPI_REPLIES, master_mode=master_mode)
        assert mosi != mosi_all or miso != SPI_REPLIES, (
            f"mode {prog_mode} program against a mode {master_mode} master: {mosi} / {miso}")


# ---- R033 (B1): held-out NEC infrared transmitter (ISA frozen at 11653de; no RTL change) ----

NEC_K = 16383        # the longest DELAY: 16384 clocks; with its DJNZ one wait iteration is 16385 clocks (273 us)
NEC_IT = NEC_K + 2


def nec_program(space1_iters=6):
    """NEC IR transmitter on pin 0, active high, with no clock divider: every wait is a loop of 16385-clock iterations
    (2 per NEC unit, so the unit is 546 us, 2.9 % short, inside every band). The host sends a control word (0 = frame,
    anything else = repeat code), then for a frame two words: [15:0] = address | ~address << 8, then
    command | ~command << 8. r3:r2 shift right as one 32-bit register (SHIFT r3, then SHIFT r2 taking r3's bit
    through C), r5 counts bits, r4 counts wait iterations. The stop mark is the bit mark with r5 = 0. 32 instructions:
    all of D2's program memory."""
    return [
        pin_set(0, SET, direction=True),
        pin_set(0, CLR),                 # idle: space
        pull(1),                         # 2: control word
        pin_set(0, SET),                 # leader mark: 32 iterations
        ldi(4, 32),
        delay(NEC_K),                    # 5
        djnz(4, 5),
        pin_set(0, CLR),                 # 7: leader space
        ldi(5, 0),                       # repeat: no bits, straight to the stop mark
        ldi(4, 8),                       # repeat space: 8 iterations
        bra(15, NONZERO, 1),             # 10
        pull(2),                         # frame: low 16 bits
        pull(3),                         # 12: high 16 bits
        ldi(5, 32),
        ldi(4, 16),                      # 14: frame space: 16 iterations
        delay(NEC_K),                    # 15
        djnz(4, 15),
        pin_set(0, SET),                 # 17: bit mark (or the stop mark), 2 iterations
        ldi(4, 2),
        delay(NEC_K),                    # 19
        djnz(4, 19),
        pin_set(0, CLR),                 # 21: space
        bra(2, ZERO, 5),                 # no bits left: that was the stop mark
        shift(3),                        # 23: r3:r2 >> 1, C = next bit
        shift(2, bit_in=IN_C),
        ldi(4, 2),                       # 25: 0: 2 iterations
        bra(28, NOCARRY),
        ldi(4, space1_iters),            # 27: 1: 6 iterations
        delay(NEC_K),                    # 28
        djnz(4, 28),
        djnz(5, 17),                     # 30
        bra(17),                         # after the last bit: the stop mark
    ]


def nec_expected_runs(words):
    """Pin 0 run lengths in clocks from the first leader mark, counted by hand from the program (one clock per
    instruction, DELAY n = 1 + n)."""
    runs = []
    for ctrl, data in words:
        runs.append((1, 2 + 32 * NEC_IT))                      # SET, LDI, 32 iterations
        if ctrl:
            runs.append((0, 4 + 8 * NEC_IT))                   # CLR, LDI, LDI, BRA taken
        else:
            runs.append((0, 8 + 16 * NEC_IT))                  # CLR, LDI, LDI, BRA, PULL, PULL, LDI, LDI
            for i in range(32):
                bit = (data >> i) & 1
                runs.append((1, 2 + 2 * NEC_IT))               # SET, LDI, 2 iterations
                space = (7 + 6 * NEC_IT) if bit else (6 + 2 * NEC_IT)   # CLR BRA SHIFT SHIFT LDI BRA (LDI)
                runs.append((0, space + 1 + (i == 31)))        # + DJNZ (+ BRA after the last bit)
        runs.append((1, 2 + 2 * NEC_IT))                       # stop mark
        runs.append((0, None))                                 # idle
    return runs


def nec_word(address, command):
    return address | ((~address & 0xFF) << 8) | (command << 16) | ((~command & 0xFF) << 24)


def run_lengths(levels):
    out_ = []
    for v in levels:
        if out_ and out_[-1][0] == v:
            out_[-1][1] += 1
        else:
            out_.append([v, 1])
    return [tuple(r) for r in out_]


def nec_model_runs(program, fifo, clocks):
    core = pa.Core(program, fifo=fifo)
    runs, cur, n = [], 0, 0
    for _ in range(clocks):
        core.step()
        v = core.pins_out & 1
        if v == cur:
            n += 1
        else:
            runs.append((cur, n))
            cur, n = v, 1
    runs.append((cur, n))
    return runs


async def nec_run(dut, words, program=None):
    program = program or nec_program()
    host = await reset(dut)
    fifo = []
    for ctrl, data in words:
        fifo += [ctrl] if ctrl else [0, data & 0xFFFF, data >> 16]
    rcv = NecReceiver(dut.clk, out_bit(dut, "uio_out", 0), us=60, active=1)
    levels = []

    async def record():
        while True:
            await FallingEdge(dut.clk)
            levels.append(int(dut.uio_out.value) & 1)

    rec = cocotb.start_soon(record())
    await load(host, program, fifo=fifo)
    serve = cocotb.start_soon(rcv.serve(timeout_cycles=6_000_000, events=len(words)))
    await start(host)
    log = await serve
    await ClockCycles(dut.clk, 200)
    rec.kill()
    return log, run_lengths(levels), fifo


@cocotb.test()
async def test_nec_heldout(dut):
    """Held-out protocol NEC IR from a program alone (the same frame and repeat as D1's test): decoded by the bench
    receiver at 60 MHz; every run equals its hand-counted clocks and the reference model's."""
    words = [(0, nec_word(0x04, 0x08)), (1, 0)]
    log, runs, fifo = await nec_run(dut, words)
    assert log == [("frame", [0x04, 0xFB, 0x08, 0xF7]), ("repeat",)], log
    body = runs[1:]
    for i, ((lvl, n), (elvl, en)) in enumerate(zip(body, nec_expected_runs(words))):
        assert lvl == elvl, f"run {i}: level {lvl}, expected {elvl}"
        if en is not None:
            assert n == en, f"run {i}: {n} clocks, expected {en}"
    model = nec_model_runs(nec_program(), fifo, sum(n for _, n in runs[1:-1]) + 100)
    k = len(body) - 1
    diff = [i for i in range(k) if i + 1 >= len(model) or model[i + 1] != body[i]]
    assert not diff, f"RTL and model differ from run {diff[0]}: RTL {body[diff[0]]}, model {model[diff[0] + 1:diff[0] + 2]}"


@cocotb.test()
async def test_nec_heldout_negative(dut):
    """Checks seen to fail (L7): 1 spaces of 4 iterations (1092 us, between the bands) are rejected as ambiguous."""
    try:
        await nec_run(dut, [(0, nec_word(0x01, 0x00))], program=nec_program(space1_iters=4))
        err = None
    except AssertionError as e:
        err = str(e)
    assert err and "ambiguous" in err, f"short 1 space not rejected: {err}"


# ---- R035 (B1): held-out PS/2 host (ISA frozen at 11653de; no RTL change) ----

def ps2_program(out_before_wait=True, rts_clocks=7200):
    """PS/2 host on pins 0 (CLK) and 1 (DATA), open drain by pin direction, no divider. The same transactions as D1's
    program, one TX word each, with CLK held low between them:
      receive: word = 0. Releases CLK, reads 11 bits on CLK falling edges, pushes them right-justified (bit 0 start,
               1-8 data, 9 parity, 10 stop); the host checks parity.
      send:    word bit 0 = 1, bits 1-10 = data LSB first, parity, stop, *not* inverted (PIN direction = not C drives
               open drain with the data as is); parity is computed by the host, as on D1. CLK stays low 120 us (one
               DELAY), DATA goes low, CLK is released; pushes the acknowledge bit (0 = acknowledged).
    After releasing CLK the program waits 5 clocks: at one instruction per clock the 2-clock input synchroniser
    would otherwise still show the old low level, and the first WAIT for a falling edge would pass at once. (Waiting
    to see CLK high instead fails against a device that starts clocking 1 clock after the release.)
    32 instructions: all of D2's program memory."""
    bit = ([wait(0, 0), shift(1), pin_set(1, NOT_C, direction=True), wait(0, 1)] if out_before_wait else
           [wait(0, 0), wait(0, 1), shift(1), pin_set(1, NOT_C, direction=True)])
    return [
        pin_set(0, SET, direction=True),     # 0: idle: CLK low (inhibit)
        pull(1),                             # transaction
        delay(rts_clocks),                   # 2: CLK has now been low at least 120 us
        shift(1),                            # C = send flag
        bra(20, NOCARRY),                    # 4
        pin_set(1, SET, direction=True),     # send: DATA low (start bit) while CLK is low
        delay(300),                          # 6: 5 us
        pin_set(0, CLR, direction=True),     # release CLK
        delay(4),                            # 8: let the release reach the 2-clock synchroniser
        ldi(2, 10),                          # 10 bits: 8 data, parity, stop
        *bit,                                # 10-13: DATA changes while CLK is low
        djnz(2, 10),                         # 14
        wait(0, 0),                          # 11th clock: the device's acknowledge
        ldi(3, 0),                           # 16
        shift(3, left=True, bit_in=IN_PIN, pin=1),
        wait(0, 1),                          # 18
        bra(30),
        pin_set(0, CLR, direction=True),     # 20: receive: release CLK
        delay(4),                            # 21: likewise
        ldi(2, 11),                          # 22
        wait(0, 0),
        shift(3, bit_in=IN_PIN, pin=1),      # 24: DATA into r3[15]
        wait(0, 1),
        djnz(2, 23),                         # 26
        ldi(2, 5),                           # right-justify: 5 more shifts
        shift(3),                            # 28
        djnz(2, 28),
        push(3),                             # 30
        bra(0),
    ]


def ps2_tx_word(byte):
    bits = [(byte >> i) & 1 for i in range(8)] + [odd_parity(byte), 1]
    return 1 | sum(b << (1 + i) for i, b in enumerate(bits))


def ps2_rx_byte(word):
    byte = (word >> 1) & 0xFF
    assert word & 1 == 0 and (word >> 10) & 1 == 1 and (word >> 9) & 1 == odd_parity(byte), f"bad frame {word:#x}"
    return byte


def ps2_lines(dut):
    lines = [OpenDrainLine(dut.clk, pullers=[design_puller(out_bit(dut, "uio_out", k), out_bit(dut, "uio_oe", k))],
                           observers=[in_bit(dut, "uio_in", k)]) for k in (0, 1)]
    for ln in lines:
        cocotb.start_soon(ln.run())
    return lines


async def ps2_session(dut, dev, script, program=None):
    """As D1's: transactions ("rx",) or ("tx", byte), queued 4 at a time; returns one RX word per transaction."""
    host = await reset(dut)
    clk_line, data_line = ps2_lines(dut)
    dev.cl, dev.dl = clk_line, data_line
    await load(host, program or ps2_program())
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
        await host.transfer(pa.write_fifo(*[0 if t[0] == "rx" else ps2_tx_word(t[1]) for t in chunk]))
        while len(got) < k + len(chunk):
            await ClockCycles(dut.clk, 5000)
            if served.done():
                clk_line.stop()
                data_line.stop()
                raise AssertionError(served.result() or "device stopped")
            if (await host.transfer([0x00]))[0] & 0x20:
                got += await read_words(host, 1)
    dev.stop()
    clk_line.stop()
    data_line.stop()
    return got


@cocotb.test()
async def test_ps2_heldout(dut):
    """Held-out protocol PS/2 host from a program alone: the same session as D1's test (three scan codes, set LEDs,
    echo), judged by the bench keyboard at 60 MHz."""
    dev = Ps2Device(dut.clk, None, None, us=60)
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
    """With no transaction queued the program holds CLK low: the keyboard sends nothing for 2 ms, then its byte."""
    dev = Ps2Device(dut.clk, None, None, us=60)
    dev.send(0x2A)
    host = await reset(dut)
    clk_line, data_line = ps2_lines(dut)
    dev.cl, dev.dl = clk_line, data_line
    await load(host, ps2_program())
    await start(host)
    await ClockCycles(dut.clk, 200)
    served = cocotb.start_soon(dev.run())
    await ClockCycles(dut.clk, 120_000)
    assert not dev.log and clk_line.level() == 0, f"device sent while inhibited: {dev.log}"
    await host.transfer(pa.write_fifo(0))
    await ClockCycles(dut.clk, 120_000)
    assert ps2_rx_byte((await read_words(host, 1))[0]) == 0x2A
    dev.stop()
    await served


@cocotb.test()
async def test_ps2_heldout_negative(dut):
    """Checks seen to fail (L7): DATA changed after CLK rises, and a 45 us request-to-send, are each rejected."""
    for prog, reason in ((ps2_program(out_before_wait=False), "changed DATA while CLK was high"),
                         (ps2_program(rts_clocks=2700), "request-to-send")):
        dev = Ps2Device(dut.clk, None, None, us=60)
        try:
            await ps2_session(dut, dev, [("tx", 0xED)], program=prog)
            err = None
        except AssertionError as e:
            err = str(e)
        assert err and reason in err, f"expected '{reason}', got {err}"


# ---- R038 (B2): held-out Manchester receiver (ISA frozen at 11653de; no RTL change) ----

def manchester_rx_program(cpb):
    """Manchester receiver on input pin 0, `cpb` clocks per bit: the same method as D1's (sample at 3/4 bit after the
    last mid-bit edge; WAIT for a 0's fall, or poll for a 1's rise with a timeout that also ends the frame; every
    mid-bit edge re-times the next sample). SHIFT takes each bit into r1[15]; after 8 bits the byte is in r1[15:8] and
    is pushed as is (the host takes bits [15:8]: right-justifying would take 8 more shifts, longer than the 3/4-bit
    window at a byte boundary). The boundary path has its own, shorter DELAY so its sample lands where the others do.
    15 instructions."""
    d = (3 * cpb) // 4 - 4
    assert d >= 3 and cpb // 4 >= 1
    return [
        wait(0, 1),                        # 0: the start bit's mid-bit rise
        ldi(2, 8),                         # 8 bits per byte
        delay(d),                          # 2: to 3/4 bit after the last mid-bit edge
        bra_pin(8, 0, high=True),          # first half high: a 0 follows
        ldi(4, cpb // 4),                  # 4: first half low: a 1, or the end of the frame
        bra_pin(9, 0, high=True),          # 5: poll for the rise
        djnz(4, 5),
        bra(0),                            # 7: no edge for half a bit: end of frame
        wait(0, 0),                        # 8: the falling mid-bit edge of a 0
        shift(1, bit_in=IN_PIN, pin=0),    # 9: the second half is the bit, into r1[15]
        djnz(2, 2),
        push(1),                           # 11: byte in [15:8]
        ldi(2, 8),
        delay(d - 3),                      # 13: PUSH and LDI took 2 clocks, the BRA takes 1
        bra(3),
    ]


def manchester_line(frames, cpb, idle_bits=3, lead=200):
    line = [0] * lead
    for f in frames:
        for b in manchester_bits(f):
            line += [1 - b] * (cpb // 2) + [b] * (cpb - cpb // 2)
        line += [0] * (idle_bits * cpb)
    return line + [0] * (2 * cpb)


def manchester_rx_model(frames, cpb):
    line = manchester_line(frames, cpb)
    core = pa.Core(manchester_rx_program(cpb), pins_in=lambda t: line[t - 2] if 2 <= t < len(line) + 2 else 0)
    got = []
    for _ in range(len(line)):
        core.step()
        got += [(w >> 8) & 0xFF for w in core.rx]
        core.rx = []
    return got


async def manchester_rx_run(dut, frames, cpb, cpb_src=None, **src_kw):
    host = await reset(dut)
    src = ManchesterSource(dut.clk, in_bit(dut, "uio_in", 0), cpb_src or cpb, **src_kw)
    await load(host, manchester_rx_program(cpb))
    await start(host)
    await ClockCycles(dut.clk, 50)
    got = []
    for f in frames:
        await src.send(f)
        while (await host.transfer([0x00]))[0] & 0x20:
            got += [(w >> 8) & 0xFF for w in await read_words(host, 1)]
    return got


MAN_FRAMES = [[0x00, 0xFF, 0xA5], [0x3C], [0x80, 0x01, 0x5A]]


@cocotb.test()
async def test_manchester_rx_heldout(dut):
    """Held-out protocol Manchester from a program alone: the same frames and senders as D1's test, at 120 clocks per
    bit, equal to the reference model."""
    flat = [b for f in MAN_FRAMES for b in f]
    assert manchester_rx_model(MAN_FRAMES, 120) == flat
    assert await manchester_rx_run(dut, MAN_FRAMES, 120) == flat
    for cpb_src in (123.6, 116.4):
        got = await manchester_rx_run(dut, MAN_FRAMES, 120, cpb_src=cpb_src)
        assert got == flat, f"sender at {cpb_src} clocks per bit: {[hex(b) for b in got]}"



@cocotb.test()
async def test_manchester_rx_heldout_limits_and_negative(dut):
    """10 clocks per bit (6 Mbit/s, the shortest this program can encode: its boundary DELAY reaches 0) decodes exactly
    at the nominal rate and with senders 3 % either side; D1's program stops at 28 because its byte boundary adds 4
    uncompensated clocks. Checks seen to fail (L7): senders 40 % slow or 30 % fast at 120 clocks per bit."""
    flat = [b for f in MAN_FRAMES for b in f]
    for cpb_src in (10, 10.3, 9.7):
        got = await manchester_rx_run(dut, MAN_FRAMES, 10, cpb_src=cpb_src)
        assert got == flat, f"10 clocks per bit, sender at {cpb_src}: {[hex(b) for b in got]}"
    for cpb_src in (168, 84):
        got = await manchester_rx_run(dut, MAN_FRAMES, 120, cpb_src=cpb_src)
        assert got != flat, f"a sender at {cpb_src} clocks per bit was decoded exactly: the check is too loose"


# ---- R041 (B2): held-out Manchester transmitter (ISA frozen at 11653de; no RTL change) ----

def manchester_tx_program(cpb: int, first_half_extra: int = 0):
    """Manchester transmitter (IEEE 802.3) on pin 0, `cpb` clocks per bit (even), full clock rate. One TX word per
    byte, as D1's: [7:0] the byte, bit 8 = 1 for the frame's last byte. No branch on the bit value: SHIFT puts the bit
    in C, PIN = not C is the first half and PIN = C the second. The start bit is the same code entered with C = 1 (one
    SHIFT of r2 = 19 sets C and leaves the count 9). Every half bit is exactly cpb/2 clocks on every path: the delays
    absorb the instructions between pin moves, and the byte boundary (flag SHIFT, BRA, PULL, LDI) has its own, shorter
    DELAY. After a frame the line idles low for 2 bits so a receiver sees the frame end. The host queues a frame's
    words ahead (a PULL that waits would stretch a half bit). 22 instructions."""
    h = cpb // 2
    assert cpb % 2 == 0 and 9 <= h
    return [
        pin_set(0, SET, direction=True),
        pin_set(0, CLR),                        # idle low
        pull(1),                                # 2: a frame's first byte
        ldi(2, 19),
        shift(2),                               # 4: C = 1 (the start bit), r2 = 9 bits to send
        pin_set(0, NOT_C),                      # 5: first half = not bit
        delay(h - 2 + first_half_extra),
        pin_set(0, EQ_C),                       # 7: second half = bit
        djnz(2, 16),
        shift(1),                               # 9: byte done: C = the last-byte flag
        bra(18, CARRY),
        pull(1),                                # 11: the next byte
        ldi(2, 8),
        delay(h - 9),                           # 13: the boundary's own delay (+ DJNZ, SHIFT, BRA, PULL, LDI)
        shift(1),                               # 14: C = the next bit, LSB first
        bra(5),
        delay(h - 6),                           # 16: between bits (+ DJNZ, BRA, SHIFT, BRA)
        bra(14),
        delay(h - 5),                           # 18: last byte: the boundary edge after a final 1 comes at h
        pin_set(0, CLR),                        # back to idle low for 2 bits, so the frame ends
        delay(2 * cpb),
        bra(2),                                 # 21
    ]


def man_words(frame):
    return [b | ((i == len(frame) - 1) << 8) for i, b in enumerate(frame)]


async def manchester_tx_run(dut, frames, cpb, program=None):
    """Load the transmitter with all frames queued (at most 4 words), decode each frame with the bench sink while
    comparing the pins with the reference model clock for clock. Returns (decoded frames, pin trace)."""
    words = [w for f in frames for w in man_words(f)]
    assert len(words) <= 4
    host = await reset(dut)
    sink = ManchesterSink(dut.clk, out_bit(dut, "uio_out", 0), cpb)

    async def rx():  # returns the sink's error instead of leaving it in a task (it would fail the test at once)
        try:
            return [await sink.receive(timeout_cycles=20_000) for _ in frames]
        except AssertionError as e:
            return e

    rxt = cocotb.start_soon(rx())
    n = sum(1 + 8 * len(f) for f in frames) * cpb + 40 * cpb
    tr = await run_and_compare(dut, host, program or manchester_tx_program(cpb), n, fifo=words)
    got = await rxt
    if isinstance(got, AssertionError):
        raise got
    return got, tr


@cocotb.test()
async def test_manchester_tx_heldout(dut):
    """Held-out protocol Manchester transmitter from a program alone, D1's test: frames of 3 and 1 bytes at 40 clocks
    per bit decode exactly in the bench sink, the pins equal the reference model clock for clock, and every run on
    the wire is exactly a half bit or a whole bit."""
    frames = [[0x00, 0xFF, 0xA5], [0x80]]
    got, tr = await manchester_tx_run(dut, frames, 40)
    assert got == frames, got
    runs = widths(tr)[1:-1]  # drop the idle before the first frame and after the last
    idle = [n for lvl, n in runs if n > 40]
    assert len(idle) == 1 and all(lvl == 0 for lvl, n in runs if n > 40), f"one idle gap between frames: {runs}"
    assert all(n in (20, 40) for lvl, n in runs if n <= 40), f"runs that are not a half or a whole bit: {runs}"


@cocotb.test()
async def test_manchester_tx_fast_and_negative(dut):
    """18 clocks per bit (3.3 Mbit/s, the shortest this program encodes: its boundary DELAY reaches 0) also decodes
    exactly and equals the model. Check seen to fail (L7): a program whose first halves are 9 clocks long too long
    (a quarter bit at 36) is rejected by the sink."""
    frames = [[0x5A, 0xC3]]
    got, tr = await manchester_tx_run(dut, frames, 18)
    assert got == frames, got
    assert all(n in (9, 18) for lvl, n in widths(tr)[1:-1] if n <= 18), widths(tr)
    try:
        await manchester_tx_run(dut, [[0x00, 0x00]], 36, program=manchester_tx_program(36, first_half_extra=9))
        err = None
    except AssertionError as e:
        err = str(e)
    assert err and "mid-bit" in err, f"a stretched half bit was not rejected: {err}"


# ---- R049 (B2): held-out SWD host (ISA frozen at 11653de; no RTL change) ----
# Paper count first (L18): D1's split (R047: the chip reads the data phase itself after an OK read) needs about 33-36
# words here, because PULL and PUSH move 16 bits and every SWCLK edge is its own instruction. The structural fix is
# the split of L22 taken further: the program is a generic bit engine (write n bits, or release SWDIO and read n bits)
# and the host decides after every ACK while SWCLK waits low, which SWD allows.

SWD2_MAX = 14  # bits per word: kind bit, up to 14 bits, and an end marker in 16


async def status(host):
    return (await host.transfer([0x00]))[0]


def swd2_program(high: int = 1, no_release: bool = False, hold_bug: bool = False):
    """SWD host as a bit engine on pins 0 (SWCLK) and 1 (SWDIO). One TX word (bits [15:0]) per run of bits:
      write (bit 0 = 0): bits [n:1] are n <= 14 bits driven LSB first, bit n + 1 is an end marker;
      read  (bit 0 = 1): bit n + 1 is the marker; SWDIO is released and n bits are read, each just before SWCLK rises,
          into r3 from the top (the host takes r3 >> (16 - n) from the RX word).
    Every SWCLK cycle: SWDIO changes or is sampled in the low phase (5 clocks), the target samples on the rise; SWCLK
    is high for `high` clocks (high >= 2 adds a DELAY to each loop). The marker ends a loop with no counter: shift
    the word right, stop when what is left is 0. 20 instructions (22 with high >= 2). Negative variants: no_release
    keeps driving SWDIO in a read; hold_bug changes SWDIO one clock after SWCLK rises."""
    assert high >= 1
    hi = [delay(high - 2)] if high >= 2 else []
    k = len(hi)
    idle, w, rd = 1, 5, 11 + k
    r, done = rd + 1, 18 + 2 * k
    if hold_bug:
        wbit = [pin_set(0, SET), pin_set(1, EQ_C), *hi]          # rise, then SWDIO changes 1 clock later
    else:
        wbit = [pin_set(1, EQ_C), pin_set(0, SET), *hi]          # SWDIO while SWCLK is low, then the rise
    prog = [
        pin_set(0, SET, direction=True),     # 0: drive SWCLK (low)
        pull(1),                             # 1 IDLE: next word
        shift(1),                            # C = kind (1 = read)
        bra(rd, CARRY),
        pin_set(1, SET, direction=True),     # 4: drive SWDIO
        shift(1),                            # 5 W: C = next bit
        bra(idle, ZERO, 1),                  # the marker came out: done
        *wbit,
        pin_set(0, CLR),
        bra(w),
        pin_set(1, SET if no_release else CLR, direction=True),  # READ: release SWDIO
        shift(1),                            # R
        bra(done, ZERO, 1),
        shift(3, bit_in=IN_PIN, pin=1),      # sample SWDIO just before the rise
        pin_set(0, SET),
        *hi,
        pin_set(0, CLR),
        bra(r),
        push(3),                             # DONE: RX word, the bits in r3's top n
        bra(idle),
    ]
    assert len(prog) == 20 + 2 * k and prog[done] == push(3) and prog[r] == shift(1)
    return prog


def swd2_write_words(bits):
    out = []
    for i in range(0, len(bits), SWD2_MAX):
        chunk = bits[i:i + SWD2_MAX]
        out.append(sum(b << (1 + j) for j, b in enumerate(chunk)) | (1 << (len(chunk) + 1)))
    return out


def swd2_read_word(n):
    assert 1 <= n <= SWD2_MAX
    return 1 | (1 << (n + 1))


def swd2_request_bits(apndp, rnw, addr):
    a2, a3 = (addr >> 2) & 1, (addr >> 3) & 1
    return [1, apndp, rnw, a2, a3, apndp ^ rnw ^ a2 ^ a3, 0, 1]


SWD2_LINE_RESET = [1] * 52 + [0] * 2


class Swd2Probe:
    """Host side of the bit engine: every SWD decision is here. Per transaction: request (write 8), turnaround and
    ACK (read 4: the turnaround bit and 3 ACK bits); then for a read answered OK, 32 data bits, parity and the
    turnaround (read 14, 14, 6); for anything else a turnaround (read 1), and for a write answered OK the 33 data
    bits (write 14, 14, 5). Counts the SWCLK rises each step should take (46 per OK transfer, 13 otherwise)."""

    def __init__(self, dut, host, served):
        self.dut, self.host, self.served = dut, host, served
        self.rises = 0

    async def _rx(self):
        for _ in range(400):
            if self.served.done():
                raise AssertionError(self.served.result() or "target stopped")
            if (await status(self.host)) & 0x20:
                return (await read_words(self.host, 1))[0]
            await ClockCycles(self.dut.clk, 100)
        raise AssertionError("timeout waiting for an RX word")

    async def write(self, bits):
        await self.host.transfer(pa.write_fifo(*swd2_write_words(bits)))
        self.rises += len(bits)

    async def read(self, n):
        await self.host.transfer(pa.write_fifo(swd2_read_word(n)))
        self.rises += n
        w = await self._rx()
        return [(w >> (16 - n + i)) & 1 for i in range(n)]

    async def xfer(self, apndp, rnw, addr, data=0):
        """One transaction; returns (ack, data or None, parity bit or None)."""
        await self.write(swd2_request_bits(apndp, rnw, addr))
        bits = await self.read(4)                      # turnaround, ACK bits 0-2
        ack = bits[1] | (bits[2] << 1) | (bits[3] << 2)
        if ack == SWD_OK and rnw:
            b = await self.read(14) + await self.read(14) + await self.read(6)   # 32 data, parity, turnaround
            return ack, sum(v << i for i, v in enumerate(b[:32])), b[32]
        await self.read(1)                             # turnaround
        if ack == SWD_OK:
            await self.write([(data >> i) & 1 for i in range(32)] + [swd_parity(data)])
        return ack, None, None

    async def retry(self, apndp, rnw, addr, data=0, tries=8):
        for waits in range(tries):
            ack, value, par = await self.xfer(apndp, rnw, addr, data)
            if ack != SWD_WAIT:
                return ack, value, par, waits
        return SWD_WAIT, None, None, tries


async def swd2_setup(dut, program, hold=1, out_delay=0):
    host = await reset(dut)
    line = SwdLine(dut.clk, design_oe=lambda: (int(dut.uio_oe.value) >> 1) & 1,
                   design_out=lambda: (int(dut.uio_out.value) >> 1) & 1, observers=[in_bit(dut, "uio_in", 1)])
    tgt = SwdTarget(dut.clk, out_bit(dut, "uio_out", 0), line, hold=hold, out_delay=out_delay)
    cocotb.start_soon(line.run())
    await load(host, program)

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
    return Swd2Probe(dut, host, served), tgt, line, counter


async def swd2_session(dut, high, out_delay=0):
    """D1's script (R047), with the host deciding after every ACK; returns (probe, target, counter, results)."""
    probe, tgt, line, counter = await swd2_setup(dut, swd2_program(high), out_delay=out_delay)
    r = {}
    r["no_reply"] = await probe.xfer(0, 1, 0x0)        # before any line reset the target does not answer
    await probe.write(SWD2_LINE_RESET)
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
    await ClockCycles(dut.clk, 200)
    if probe.served.done():
        raise AssertionError(probe.served.result() or "target stopped")
    tgt.stop()
    line.stop()
    return probe, tgt, counter, r


def swd2_check(probe, tgt, counter, r):
    ok = lambda v: (SWD_OK, v, swd_parity(v))
    assert r["no_reply"] == (0b111, None, None), r["no_reply"]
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
    """Held-out protocol SWD host from a program alone (SWCLK high 4 clocks, low 5: 9 clocks per cycle), with D1's
    script and checks (R047): no answer before a line reset (ACK 0b111; this host then only turns the line around),
    line reset, DPIDR, CTRL/STAT power-up write and read-back, SELECT, an AP write answered WAIT twice and retried,
    a posted AP read and RDBUFF, a sticky FAULT cleared by ABORT, read parity, the target's log, and SWCLK rises equal
    to the hand count (46 per OK transfer, 13 otherwise, 1 per line-reset or idle bit)."""
    swd2_check(*(await swd2_session(dut, 4)))


@cocotb.test()
async def test_swd_heldout_fast_and_negative(dut):
    """The same script with SWCLK high for 1 clock (6 clocks per cycle, 10 MHz, the fastest: 20 instructions, no
    DELAY). Checks seen to fail (L7): a program that keeps driving SWDIO when it should read is caught as contention,
    and one that changes SWDIO one clock after SWCLK rises by the hold check."""
    swd2_check(*(await swd2_session(dut, 1)))
    for kw, reason in ((dict(no_release=True), "contention"), (dict(hold_bug=True), "hold")):
        probe, tgt, line, counter = await swd2_setup(dut, swd2_program(4, **kw))
        try:
            await probe.write(SWD2_LINE_RESET)
            await probe.xfer(0, 1, 0x0)
            err = None
        except AssertionError as e:
            err = str(e)
        tgt.stop()
        line.stop()
        assert err and reason in err, f"expected '{reason}', got {err}"


# ---- R051 (B2): held-out JTAG host (ISA frozen at 11653de; no RTL change) ----
# Paper count first (L18): walking the TAP on the chip, as D1 does (R050, 27 words), is about 49 words here (every TMS
# step is 3 one-clock instructions; 32-bit scans need two 16-bit words re-armed). So D2 runs a bit engine and the host
# walks the TAP (L22): each TX word carries up to 7 TCK cycles as (TMS, TDI) pairs, each RX word their TDO bits.

JTAG2_PAIRS = 7  # (TMS, TDI) pairs per 16-bit word, plus an end marker


def jtag2_program(high: int = 2, hold_bug: bool = False):
    """JTAG bit engine on pins 0 (TCK), 1 (TMS), 2 (TDI) and 3 (TDO). A TX word (bits [15:0]) holds k <= 7 cycles,
    pair i in bits 2i (TMS) and 2i + 1 (TDI), and an end marker at bit 2k. Per cycle: TMS, then TDI, set while TCK is
    low, TCK rises, TDO (stable since the last fall) is read in the high phase, TCK falls. One RX word per TX word:
    the k TDO bits in r3's top k bits (the host takes r3 >> (16 - k)). TCK low 7 clocks, high `high` (>= 2: SET and
    the TDO read; more adds a DELAY). 14 instructions (15 with the DELAY). Negative variant: hold_bug sets TDI after
    the rise instead of before it."""
    assert high >= 2
    hi = [delay(high - 3)] if high >= 3 else []
    k = len(hi)
    idle, loop, done = 2, 3, 12 + k
    if hold_bug:
        body = [pin_set(1, EQ_C), shift(1), pin_set(0, SET), pin_set(2, EQ_C)]   # TDI changes 1 clock after the rise
    else:
        body = [pin_set(1, EQ_C), shift(1), pin_set(2, EQ_C), pin_set(0, SET)]
    prog = [
        ldi(7, 0b111),
        pinw(7, W_DIRS),                     # 1: drive TCK, TMS, TDI
        pull(1),                             # 2 IDLE
        shift(1),                            # 3 L: C = TMS
        bra(done, ZERO, 1),                  # the marker came out: word done
        *body,                               # TMS, C = TDI, TDI, rise (5-8)
        shift(3, bit_in=IN_PIN, pin=3),      # 9: TDO, in the high phase
        *hi,
        pin_set(0, CLR),                     # fall: the target changes TDO
        bra(loop),
        push(3),                             # DONE: TDO bits in r3's top k
        bra(idle),
    ]
    assert len(prog) == 14 + k and prog[done] == push(3)
    return prog


def jtag2_cycles(op):
    """The TCK cycles (tms, tdi, shifted) of one host operation from Run-Test/Idle back to Run-Test/Idle:
    ("reset",) or ("ir" / "dr", value, n). `shifted` marks the cycles whose TDO bit belongs to the scan."""
    if op[0] == "reset":
        return [(1, 0, False)] * 5 + [(0, 0, False)]
    kind, value, n = op
    head = [(1, 0, False)] + ([(1, 0, False)] if kind == "ir" else []) + [(0, 0, False), (0, 0, False)]
    bits = [(int(i == n - 1), (value >> i) & 1, True) for i in range(n)]
    return head + bits + [(1, 0, False), (0, 0, False)]


def jtag2_words(cycles):
    out = []
    for i in range(0, len(cycles), JTAG2_PAIRS):
        chunk = cycles[i:i + JTAG2_PAIRS]
        out.append(sum((tms << (2 * j)) | (tdi << (2 * j + 1)) for j, (tms, tdi, _) in enumerate(chunk))
                   | (1 << (2 * len(chunk))))
    return out


def jtag2_tdo(cycles, rx_words):
    """The scan's TDO value from the RX words (one per TX word) of `cycles`."""
    bits = []
    for i, w in zip(range(0, len(cycles), JTAG2_PAIRS), rx_words):
        k = len(cycles[i:i + JTAG2_PAIRS])
        bits += [(w >> (16 - k + j)) & 1 for j in range(k)]
    return sum(b << i for i, b in enumerate(b for b, c in zip(bits, cycles) if c[2]))


JTAG2_SCRIPT = [("reset",), ("dr", 0, 32), ("ir", USER_IR, 4), ("dr", 0xCAFEF00D, 32), ("dr", 0x12345678, 32),
                ("ir", BYPASS_IR, 4), ("dr", 0b1011, 4), ("reset",), ("dr", 0, 32)]


def jtag2_check(tgt, got, rises, expect):
    assert got == [0x4BA00477, 0b0001, 0, 0xCAFEF00D, 0b0001, 0b0110, 0x4BA00477], [hex(g) for g in got]
    assert tgt.log == [("dr", IDCODE_IR, 32, 0), ("ir", USER_IR), ("dr", USER_IR, 32, 0xCAFEF00D),
                       ("dr", USER_IR, 32, 0x12345678), ("ir", BYPASS_IR), ("dr", BYPASS_IR, 4, 1), ("tlr",),
                       ("dr", IDCODE_IR, 32, 0)], tgt.log
    assert tgt.user == 0x12345678 and tgt.state == 1, (hex(tgt.user), tgt.state)  # 1 = Run-Test/Idle
    assert rises == expect, f"TCK rose {rises} times, expected {expect}"


async def jtag2_session(dut, program, out_delay=0):
    """D1's JTAG script (R050) with the host walking the TAP; returns (target, scan results, rises, expected)."""
    host = await reset(dut)
    tgt = JtagTarget(dut.clk, out_bit(dut, "uio_out", 0), out_bit(dut, "uio_out", 1), out_bit(dut, "uio_out", 2),
                     in_bit(dut, "uio_in", 3), idcode=0x4BA00477, out_delay=out_delay)
    await load(host, program)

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
    got, expect = [], 0
    for op in JTAG2_SCRIPT:
        cyc = jtag2_cycles(op)
        expect += len(cyc)
        rx = []
        for w in jtag2_words(cyc):   # one word at a time: the 4-deep TX FIFO drops a word sent while full
            await host.transfer(pa.write_fifo(w))
            for _ in range(400):
                if served.done():
                    raise AssertionError(served.result() or "target stopped")
                if (await status(host)) & 0x20:
                    rx += await read_words(host, 1)
                    break
                await ClockCycles(dut.clk, 50)
            else:
                raise AssertionError("timeout waiting for a TDO word")
        if op[0] != "reset":
            got.append(jtag2_tdo(cyc, rx))
    await ClockCycles(dut.clk, 100)
    if served.done():
        raise AssertionError(served.result() or "target stopped")
    tgt.stop()
    return tgt, got, counter["rises"], expect


@cocotb.test()
async def test_jtag_heldout(dut):
    """Held-out protocol JTAG host from a program alone (TCK high 4 clocks, low 7), with D1's script and checks
    (R050): reset, IDCODE, an IR scan (capture pattern 0b0001), USER written twice, BYPASS delaying TDI by one bit,
    a second reset and IDCODE again; the TAP's log, final state and TCK rises equal to the hand count."""
    jtag2_check(*(await jtag2_session(dut, jtag2_program(4))))


@cocotb.test()
async def test_jtag_heldout_fast_and_negative(dut):
    """The same with TCK high 2 clocks (9 clocks per cycle, 6.7 MHz, the fastest: 14 instructions). Check seen to fail
    (L7): a program that sets TDI one clock after TCK rises is caught by the TAP's hold check."""
    jtag2_check(*(await jtag2_session(dut, jtag2_program(2))))
    try:
        await jtag2_session(dut, jtag2_program(2, hold_bug=True))
        err = None
    except AssertionError as e:
        err = str(e)
    assert err and "hold" in err, f"expected 'hold', got {err}"


# ---- R056 (B2): held-out DMX512 transmitter (ISA frozen at 11653de; no RTL change) ----

def dmx_program(break_clocks: int = 5631, stop_delay: int = 476):
    """DMX512 transmitter on pin 0 (line high = mark), D1's word format (R055): one TX word per slot, bit 0 = 1 sends a
    break and a mark after break first, bits [8:1] the value; framing on the chip. A data bit is SHIFT, PIN = C,
    DELAY 236, DJNZ: 240 clocks. The break is one DELAY (PIN low + 5632 = 5633 clocks, 93.9 us), the mark after break
    another (768, 12.8 us): D2's 14-bit DELAY needs no loop. Stop bits 480 clocks plus 2 of mark. The pin's value is
    set before its direction (C22). 20 instructions. Negative variants: break_clocks = 4600 (77 us), stop_delay = 0."""
    return [
        pin_set(0, SET),                       # mark first (C22)
        pin_set(0, SET, direction=True),
        pull(1),                               # 2 NEXT
        shift(1),                              # C = break first
        bra(9, NOCARRY),                       # 4
        pin_set(0, CLR),                       # break
        delay(break_clocks),                   # 6
        pin_set(0, SET),                       # mark after break
        delay(766),                            # 8
        pin_set(0, CLR),                       # 9 SLOT: start bit
        ldi(2, 8),
        delay(236),                            # 11
        shift(1),                              # 12 D: C = next bit
        pin_set(0, EQ_C),
        delay(236),                            # 14
        djnz(2, 12),
        nop(),                                 # 16: keeps the last data bit 240 clocks
        pin_set(0, SET),                       # stop bits
        delay(stop_delay),                     # 18
        bra(2),
    ]


def dmx_words(packets):
    return [(int(k == 0)) | (v << 1) for p in packets for k, v in enumerate(p)]


async def dmx_run(dut, packets, program=None):
    """D1's harness (R055): one TX word at a time while the FIFO has room; the line reads high when undriven."""
    host = await reset(dut)
    mon = DmxMonitor(dut.clk, lambda: (int(dut.uio_out.value) & 1) if int(dut.uio_oe.value) & 1 else 1)
    task = cocotb.start_soon(mon.run())
    await load(host, program or dmx_program())
    await start(host)
    for w in dmx_words(packets):
        while (await status(host)) & 0x01:
            await ClockCycles(dut.clk, 200)
        await host.transfer(pa.write_fifo(w))
    while not (await status(host)) & 0x02:
        await ClockCycles(dut.clk, 200)
    await ClockCycles(dut.clk, 3000)
    mon.stop()
    await task
    return mon


@cocotb.test()
async def test_dmx_heldout_exact(dut):
    """The pins equal the reference model clock for clock for a 3-slot packet (preloaded FIFO); break 5633 clocks low,
    mark after break 768 high, and the slot runs derived from the slot format alone (2 clocks of mark between slots)."""
    host = await reset(dut)
    tr = await run_and_compare(dut, host, dmx_program(), 15000, fifo=dmx_words([[0x00, 0x0F, 0xA5]]))
    runs = widths(tr)
    assert runs[1] == (0, 5633) and runs[2] == (1, 768), runs[:4]
    line = []
    for v in (0x00, 0x0F, 0xA5):
        line += [b for b in [0] + [(v >> i) & 1 for i in range(8)] + [1, 1] for _ in range(240)] + [1] * 2
    want = [n for _, n in widths([(b, 0) for b in line])]
    assert [n for _, n in runs[3:-1]] == want[:-1], (runs, want)


@cocotb.test()
async def test_dmx_heldout(dut):
    """Held-out protocol DMX512 from a program alone, D1's packets and monitor (R055)."""
    a = [0x00] + [(17 * i) & 0xFF for i in range(24)]
    b = [0xCC, 0x00, 0xFF, 0x55, 0xAA, 0x01]
    mon = await dmx_run(dut, [a, b])
    assert mon.packets() == [a, b], mon.packets()


@cocotb.test()
async def test_dmx_heldout_negative(dut):
    """Checks seen to fail (L7): a 77 us break and stop bits of about one bit are each rejected by the monitor."""
    for prog, reason in ((dmx_program(break_clocks=4600), "shorter than a break"),
                         (dmx_program(stop_delay=0), "stop bits")):
        mon = await dmx_run(dut, [[0x00, 0x00, 0x42, 0x00]], program=prog)
        try:
            mon.packets()
            err = None
        except AssertionError as e:
            err = str(e)
        assert err and reason in err, f"expected '{reason}', got {err}"


# ---- R058 (B3): sample margins with the target's output late (bench `out_delay`, R057; C21) ----

async def expect_fail(coro):
    """Runs a session that should fail; returns its error text (an AssertionError from the target or a check)."""
    try:
        await coro
    except AssertionError as e:
        return str(e) or "check failed"
    return None


@cocotb.test()
async def test_swd_heldout_margin(dut):
    """SWD bit engine (R049) at its fastest (SWCLK high 1 clock, 6 clocks per cycle) passes the whole script with the
    target 2 clocks late; 3 clocks late fails (contention: the target's late release meets the engine's next
    drive). Margin 2 clocks at 6 clocks per cycle (D1's fastest SWD programs have 0 there)."""
    swd2_check(*(await swd2_session(dut, 1, out_delay=2)))

    async def late3():
        swd2_check(*(await swd2_session(dut, 1, out_delay=3)))
    err = await expect_fail(late3())
    assert err, "SWD at 6 clocks per cycle passed with the target 3 clocks late"


@cocotb.test()
async def test_jtag_heldout_margin(dut):
    """JTAG bit engine (R051) at its fastest (TCK high 2, low 7: 9 clocks per cycle) passes with the target 5 clocks
    late and fails with 6: TDO is read late in the cycle, so the margin is 5 clocks."""
    jtag2_check(*(await jtag2_session(dut, jtag2_program(2), out_delay=5)))

    async def late6():
        jtag2_check(*(await jtag2_session(dut, jtag2_program(2), out_delay=6)))
    err = await expect_fail(late6())
    assert err, "JTAG at 9 clocks per cycle passed with the target 6 clocks late"


# ---- R059 (B3): start-up levels (C22). From reset, with no host data, every pin a program drives must be at its
# protocol's idle level from the first clock it is driven: a pin driven before its value is set shows a pulse, which a
# receiver of an idle-high line takes as a start bit (UART, DMX) and an SPI slave as a chip select.

STARTUP_CASES = [  # (name, program, {pin: idle level})
    ("UART TX", uart_tx_program(), {0: 1}),
    *[(f"SPI master mode {m}", spi_master_program(m, 5), {0: m >> 1, 2: 1}) for m in range(4)],
    ("WS2812", ws2812_program(), {0: 0}),
    ("NEC IR", nec_program(), {0: 0}),
    ("SWD", swd2_program(1), {0: 0}),
    ("JTAG", jtag2_program(2), {0: 0}),
    ("DMX512", dmx_program(), {0: 1}),
]


async def startup_levels(dut, program, idle, clocks=3000):
    """Reset, load, start with an empty TX FIFO; returns the faults: (clock, pin, level) where a listed pin was driven
    away from its idle level, plus (None, pin, None) for a listed pin never driven (the check would be empty)."""
    host = await reset(dut)
    await load(host, program)
    rec = []

    async def record():
        while True:
            await FallingEdge(dut.clk)
            rec.append((int(dut.uio_out.value), int(dut.uio_oe.value)))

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
    WS2812, NEC, SWCLK and TCK low) holds it from the first clock the pin is driven, on the RTL from reset (C22)."""
    bad = {}
    for name, program, idle in STARTUP_CASES:
        faults = await startup_levels(dut, program, idle)
        if faults:
            bad[name] = faults[:3]
    assert not bad, f"start-up pulses: {bad}"


@cocotb.test()
async def test_startup_check_catches_pulse(dut):
    """The start-up check is seen to fail (L7): UART TX with the pin's direction set before its value shows the pin
    driven low for 1 clock."""
    prog = uart_tx_program()
    prog[0], prog[1] = pin_set(0, SET, direction=True), pin_set(0, SET)
    faults = await startup_levels(dut, prog, {0: 1})
    assert faults and faults[0][1:] == (0, 0) and len(faults) == 1, faults



# ---- R061 (B3): SPI master sample margin with the slave's MISO late (bench `SpiSlave(out_delay)`, R060; L24).
# MISO is shifted in by the instruction after the sampling edge, so at the minimum half period 5 the slave may answer
# up to 3 clocks late.

async def spi_margin_ok(dut, mode, half, d):
    mosi, miso = [0xA5, 0x3C, 0x81], [0x5A, 0xC3, 0x7E]
    got_mosi, rx, _ = await spi_run(dut, mode, half, mosi, miso, out_delay=d)
    return got_mosi == mosi and [w & 0xFF for w in rx] == miso


@cocotb.test()
async def test_spi_master_margin(dut):
    """In all 4 modes, at the minimum half period 5 (6 MHz SCK), every byte is read with the slave 3 clocks late and
    read wrong with 4: 3 clocks of margin at the fastest rate (D1 has 0 at its minimum 3 and 1 at 4)."""
    for mode in range(4):
        assert await spi_margin_ok(dut, mode, 5, 3), f"mode {mode}: half 5 failed with the slave 3 clocks late"
        assert not await spi_margin_ok(dut, mode, 5, 4), f"mode {mode}: half 5 passed with the slave 4 clocks late"


# ---- R062 (B3): the SPI slave leaves MISO undriven until it is first selected ----

@cocotb.test()
async def test_spi_slave_miso_released_until_selected(dut):
    """From reset, with CS_N high and a reply byte queued, no mode's slave program drives MISO for 2000 clocks; after
    CS_N falls it does (and the frame then works: test_spi_slave_modes). Before R062 MISO was driven from clock 1."""
    for mode in range(4):
        host = await reset(dut)
        in_bit(dut, "uio_in", 2)(1)   # CS_N high, SCK at CPOL
        in_bit(dut, "uio_in", 1)(mode >> 1)
        await load(host, spi_slave_program(mode), fifo=[0xA5 << 8])
        await start(host)
        driven = 0
        for _ in range(2000):
            await FallingEdge(dut.clk)
            driven |= (int(dut.uio_oe.value) >> 3) & 1
        assert not driven, f"mode {mode}: MISO driven while CS_N was high"
        in_bit(dut, "uio_in", 2)(0)
        await ClockCycles(dut.clk, 20)
        assert (int(dut.uio_oe.value) >> 3) & 1, f"mode {mode}: MISO not driven after CS_N fell"


# ---- R063 (B3): the host port's sustained word rate (C16), on the pins. The host port is the same RTL as D1's
# (`host_spi.v`); measured here too, through D2's PULL. A 6-instruction program pulses pin 0 once per word.

def word_pulse_program():
    """Pin 0 low (value before driver, L25), then per word: PULL, pin high, pin low."""
    return [pin_set(0, CLR), pin_set(0, SET, direction=True), pull(1), pin_set(0, SET), pin_set(0, CLR), bra(2)]


async def word_intervals(dut, write_words, words, polled=False):
    """Clocks between successive word pulses while the host sends `words`: in one WRITE_FIFO frame
    (write_words = len(words)) or one word per frame, optionally polling the status byte before each write."""
    host = await reset(dut)
    await load(host, word_pulse_program())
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
            assert not (await host.transfer([0x00]))[0] & 0x01, "TX FIFO full: the engine should never fall behind"
        await host.transfer(pa.write_fifo(*words[k:k + write_words]))
    await ClockCycles(dut.clk, 100)
    w.cancel()
    assert len(rises) == len(words), (len(rises), len(words))
    return [b - a for a, b in zip(rises, rises[1:])]


@cocotb.test()
async def test_host_port_word_rate(dut):
    """The same spacings as D1 (one port): 256 clocks per word in one WRITE_FIFO frame, 332 with one word per frame,
    408 with a status poll per word. D2 takes 16 bits per word, so its sustained transmit rate is bounded by 16 bits
    per 256 clocks at best, half of D1's 32 when D1's format packs a whole word."""
    words = [0x01020304 * (i + 1) & 0xFFFFFFFF for i in range(12)]
    one_frame = await word_intervals(dut, len(words), words)
    per_word = await word_intervals(dut, 1, words)
    polled = await word_intervals(dut, 1, words, polled=True)
    dut._log.info(f"word spacing: one frame {one_frame}; one word per frame {per_word}; polled {polled}")
    assert one_frame == [256] * 11, one_frame
    assert per_word == [332] * 11, per_word
    assert polled == [408] * 11, polled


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
    await load(host, word_pulse_program())
    await start(host)
    await host.transfer(pa.write_fifo(1))
    await ClockCycles(dut.clk, 200)
    line.stop()
    await ClockCycles(dut.clk, 2)
    err = await task
    assert err and "driven high" in err, err


# ---- R068 (B4): held-out CAN 2.0A transmitter (ISA frozen at 11653de; no RTL change) ----
# TX on uio pin 0, RX (the bus) on uio pin 1; 125 kbit/s = 480 clocks per bit. The host computes the CRC (allowed by
# the counting rule); the program does the bit stuffing, the bit timing, the ACK read-back and the frame spacing.

CAN_CPB = 480
TX, RX = 0, 1


def can_program(stuffing: bool = True, gap: int = 5508):
    """CAN 2.0A transmitter, 32 of 32 instructions (it ends by wrapping from 31 to 0, which re-sets the idle pin).
    No register holds the last bit: before driving a bit the program reads the bus (RX), which still shows the last
    one, and a two-level branch on (C = the new bit, RX) picks "same" or "changed"; r3 counts the run (DJNZ falls
    into a stuff bit on the 5th equal bit, after it is driven, so a stuff bit after the last CRC bit needs no special
    case). All four branch leaves reach their bit's PIN 3 clocks after DEC (two 1-clock pads), every bit's tail is
    D + 3 clocks and every head A + 5, so every bit, stuff bits and word boundaries included, is exactly 480 clocks.
    TX word (16 bits): data bits LSB first with a 1 marker above the last (up to 15 bits); a 0 word ends the frame.
    After the frame: CRC delimiter, the pins read in the middle of the ACK slot and pushed (bit 1 = RX: 0 means
    ACKed), then recessive through EOF and 3 bits of intermission (`gap` makes the next SOF come exactly then).
    Negative variants: stuffing=False (never stuffs), gap=gap-480 (the next SOF one bit early)."""
    D, A = 468, 4
    return [
        pin_set(TX, SET),                      # 0: recessive first, then drive
        pin_set(TX, SET, direction=True),      # 1
        pull(1),                               # 2 WEND: the frame's first word or the next one
        bra(26, ZERO, 1),                      # 3: a 0 word ends the frame
        shift(1),                              # 4: C = first bit
        bra(9),                                # 5: 4 clocks from 2 to 5 = DELAY A on the other path
        shift(1),                              # 6 BIT: C = next bit, or the marker
        bra(2, ZERO, 1),                       # 7: only the marker was left: next word
        delay(A - 1),                          # 8
        bra(12, CARRY),                        # 9 DEC: new bit 1?
        bra_pin(21, RX, high=True),            # 10: 0 after 1: changed
        bra(14),                               # 11: 0 after 0: same (3 clocks from DEC)
        bra_pin(21, RX, high=False),           # 12: 1 after 0: changed
        delay(0),                              # 13: 1 after 1: same (pad to 3 clocks)
        pin_set(TX, EQ_C),                     # 14 SAME: the bit starts
        djnz(3, 24) if stuffing else bra(24),  # 15: run not yet 5
        delay(477),                            # 16: 2 + 478 = 480 after the 5th equal bit
        pin_set(TX, NOT_C),                    # 17: stuff bit (the complement of the 5th)
        ldi(3, 4),                             # 18: a new run of 1
        delay(D - 1),                          # 19: tail 1 + 1 + D + 1 = D + 3, as SAME's
        bra(6),                                # 20
        delay(0),                              # 21 CHANGED: pad to 3 clocks from DEC
        pin_set(TX, EQ_C),                     # 22: the bit starts
        ldi(3, 4),                             # 23: a new run of 1
        delay(D - 1),                          # 24 CONT: D
        bra(6),                                # 25: head: 1 + 1 + A + 3 = A + 5; bit = D + 3 + A + 5 = 480
        delay(4),                              # 26 TAIL: 1 + 1 + 1 + 1 + 5 = A + 5 from BIT: on the grid
        pin_set(TX, SET),                      # 27: CRC delimiter
        delay(718),                            # 28: 720 clocks: the middle of the ACK slot
        pinw(6, R_PINS),                       # 29: r6 = pins (bit 1 = RX)
        push(6),                               # 30
        delay(gap),                            # 31: 720 + 1 + 1 + 5509 + 9 = 6240 = 13 bits to the next SOF; wraps to 0
    ]


def can_words(ident, data=(), rtr=False, dlc=None, crc_xor=0):
    """The host side: SOF through CRC, unstuffed (the CRC computed by the host), 15 bits per word with a marker
    above the last, then a 0 word."""
    body = can_frame_bits(ident, data, rtr, dlc)
    crc = can_crc15(body) ^ crc_xor
    bits = body + [(crc >> (14 - k)) & 1 for k in range(15)]
    words = []
    for i in range(0, len(bits), 15):
        chunk = bits[i:i + 15]
        words.append(sum(b << k for k, b in enumerate(chunk)) | (1 << len(chunk)))
    return words + [0]


def can_tx(dut):
    """TX as the transceiver sees it: undriven reads recessive (the TXD input's pull-up)."""
    return lambda: (int(dut.uio_out.value) & 1) if int(dut.uio_oe.value) & 1 else 1


class CanCore(pa.Core):
    """The reference model with the bus fed back: RX = TX, seen 3 clocks after the clock that drove it (the
    receiver's ACK changes only the pushed word, not the pins)."""

    def __init__(self, program, fifo=()):
        self.hist = []
        super().__init__(program, fifo=fifo, pins_in=self._rx)

    def _rx(self, t):
        if t < 3 or t - 3 >= len(self.hist):
            return 0b10
        out_, oe = self.hist[t - 3]
        return ((out_ & 1) if oe & 1 else 1) << 1

    def step(self):
        super().step()
        self.hist.append((self.pins_out, self.pins_oe))


async def can_session(dut, frames, program=None, receiver_ack=True, settle_bits=12):
    """Send `frames` ((ident, data, kwargs) each) through the program, writing TX words while the FIFO has room and
    collecting the ACK words meanwhile (a full RX FIFO would stall PUSH, C23); done when every frame's ACK word is in.
    Returns (receiver, ACK words)."""
    host = await reset(dut)
    rcv = CanReceiver(dut.clk, can_tx(dut), in_bit(dut, "uio_in", 1), cpb=CAN_CPB, ack=receiver_ack)
    task = cocotb.start_soon(rcv.run())
    await load(host, program or can_program())
    await ClockCycles(dut.clk, 12 * CAN_CPB)
    await start(host)
    acks = []
    words = [w for ident, data, kw in frames for w in can_words(ident, data, **kw)]
    for w in words:
        while (st := await status(host)) & 0x01:      # TX FIFO full
            if st & 0x20:
                acks += await read_words(host, 1)
            await ClockCycles(dut.clk, 200)
        await host.transfer(pa.write_fifo(w))
    for _ in range(2000):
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


async def can_exact(dut, ident, data):
    """One frame, preloaded: the pins equal the reference model clock for clock, and the bus equals the bench
    encoder's wire bits, every bit exactly 480 clocks, the receiver's ACK included; the program reports the ACK.
    Returns the wire bits."""
    host = await reset(dut)
    rcv = CanReceiver(dut.clk, can_tx(dut), in_bit(dut, "uio_in", 1), cpb=CAN_CPB)
    task = cocotb.start_soon(rcv.run())
    await ClockCycles(dut.clk, 12 * CAN_CPB)
    words = can_words(ident, data)
    assert len(words) <= 4                         # preloaded: the whole frame fits the TX FIFO
    wire = can_wire_bits(ident, data)
    core = CanCore(can_program(), fifo=words)
    tr = await run_and_compare(dut, host, can_program(), (len(wire) + 4) * CAN_CPB, fifo=words, core=core)
    assert len(tr) >= (len(wire) + 3) * CAN_CPB
    await ClockCycles(dut.clk, 6 * CAN_CPB)
    rcv.stop()
    await task
    assert rcv.frames() == [(ident, 0, len(data), list(data))] and rcv.acked == [True]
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
    assert (ack[0] >> RX) & 1 == 0, ack            # RX dominant in the middle of the ACK slot
    return wire


@cocotb.test()
async def test_can_heldout_exact(dut):
    """The program's pins equal the reference model clock for clock for one frame with stuffing (ID 0x000, data 0xFF:
    stuff bits of both values, 3 data words and the 0 word, preloaded), and the bus equals the frame's wire bits from the bench encoder,
    every bit exactly 480 clocks, the receiver's ACK included. The program pushes the pins with RX = 0."""
    await can_exact(dut, 0x000, [0xFF])


@cocotb.test()
async def test_can_heldout_exact_stuff_after_crc(dut):
    """R069: the stuff bit after the last CRC bit, clock for clock. ID 0x009, DLC 0 has CRC 0x7C20, whose last 5 bits
    are dominant, so a recessive stuff bit follows them and the CRC delimiter comes 1 bit later; the bus equals the
    encoder's bits (which carry that stuff bit) exactly, so the stuff path into the frame's end is on the grid too."""
    wire = await can_exact(dut, 0x009, [])
    assert wire[-16:-10] == [0, 0, 0, 0, 0, 1], wire[-16:]   # 5 dominant CRC bits, the stuff bit, then the delimiter


@cocotb.test()
async def test_can_heldout(dut):
    """Held-out protocol CAN 2.0A from a program alone, judged by the bench receiver (D1's frames, R067): DLC 0 to 8,
    all-0 and all-1 data, a remote frame, ID 0x009 (a stuff bit after the last CRC bit), back to back; every frame is
    ACKed by the receiver and the program reports each ACK (RX = 0 in the pushed pins)."""
    frames = [(0x123, [0xDE, 0xAD], {}), (0x7FF, [], {}), (0x000, [0x00] * 8, {}), (0x555, [0xFF] * 8, {}),
              (0x009, [], {}), (0x2AA, [0x01, 0x80, 0x7E, 0x3C, 0x5A], {}), (0x456, [], dict(rtr=True, dlc=4))]
    rcv, acks = await can_session(dut, frames)
    want = [(i, int(kw.get("rtr", False)), kw.get("dlc", len(d)), d) for i, d, kw in frames]
    assert rcv.frames() == want, rcv.frames()
    assert rcv.acked == [True] * len(frames)
    assert [(a >> RX) & 1 for a in acks] == [0] * len(frames), [hex(a) for a in acks]


@cocotb.test()
async def test_can_heldout_negative(dut):
    """Checks seen to fail (L7), as on D1: a never-stuffing variant ("stuff bit missing"); the next SOF one bit early
    (caught in the 3rd intermission bit); a wrong host CRC is rejected and not ACKed, and the program reports RX
    recessive in the ACK slot; a receiver with ACK off shows the same."""
    for prog, frames, reason in (
            (can_program(stuffing=False), [(0x000, [0x00], {})], "stuff bit missing"),
            (can_program(gap=5508 - 480), [(0x123, [0x42], {}), (0x124, [0x43], {})], "intermission bit")):
        rcv, _ = await can_session(dut, frames, program=prog)
        try:
            rcv.frames()
            err = None
        except AssertionError as e:
            err = str(e)
        assert err and reason in err, f"expected '{reason}', got {err}"
    rcv, acks = await can_session(dut, [(0x321, [0x11, 0x22], dict(crc_xor=0x0100))])
    assert rcv.errors and "CRC does not match" in rcv.errors[0], rcv.errors
    assert [(a >> RX) & 1 for a in acks] == [1], [hex(a) for a in acks]
    rcv, acks = await can_session(dut, [(0x321, [0x11, 0x22], {})], receiver_ack=False)
    assert rcv.frames() == [(0x321, 0, 2, [0x11, 0x22])] and [(a >> RX) & 1 for a in acks] == [1], (rcv.frames(), acks)


# ---- R074 (B4): held-out MDIO station, IEEE 802.3 clause 22 (ISA frozen at 11653de; no RTL change) ----
# MDC on uio pin 0, MDIO on pin 1, as on D1 (R073). Two TX words per frame (16 bits each, the frame bits after the
# preamble); two RX words back per frame (the line's last 16 bits, and a word whose bit 0 is TA's second bit).
from bench.protocols.mdio import MdioLine, MdioPhy

MDC, MDIO = 0, 1


def mdio2_program(h: int = 12, preamble: int = 32, release: bool = True):
    """MDIO station, 32 of 32 instructions, chip-handled. MDC is `h` clocks high and at least `h` low (12: 2.5 MHz,
    the clause 22 maximum); MDIO changes 4 clocks after MDC falls and is sampled in the clock before MDC rises.
    TX word 1 = ST OP PHYAD REGAD and TA's slot (write: 1 0; read: 0 0), word 2 = the write data (0 for a read).
    The program drives `preamble` (32) ones, then one shared bit loop shifts r1:r3 out as one 32-bit register MSB
    first while it shifts the line into r7: 14 bits, then a decision on r1 (what is left of word 1 is TA's slot:
    nonzero = write, keep driving; zero = read, release MDIO), then 18 more. So a write sends TA 1 0 and the data, a
    read reads TA and the PHY's 16 bits, and either way r7 ends with the line's last 16 bits (a write's read back).
    C then holds the bit before them, TA's second bit (the PHY's 0, or 1 from the pull-up if no PHY answered), which
    is shifted into r5's bit 0 (r5's other bits are older frames' and ignored). RX: r7, then r5. A phase counter
    r4 = 1 picks the exit: DJNZ falls through the first time (1 -> 0) and branches the second (0 -> 0xFFFF).
    Negative variants: preamble (number of MDC cycles), h (half period), release=False (drives MDIO through a read)."""
    L, DONE = 13, 27
    prog = [
        pin_set(MDC, SET, direction=True),   # 0: drive MDC (its value is 0 from reset)
        pull(1),                             # 1 START: header word (MDC low while waiting)
        pull(3),                             # 2: data word, before the preamble so no PULL stalls a frame
        pin_set(MDIO, SET),                  # 3: MDIO 1 for the preamble, value first (L25)
        pin_set(MDIO, SET, direction=True),  # 4: then drive it (a frame's end released it)
        ldi(2, preamble),                    # 5
        ldi(4, 1),                           # 6: phase
        delay(h - 3),                        # 7 PRE: low = CLR + DJNZ + DELAY = h
        pin_set(MDC, SET),                   # 8
        delay(h - 2),                        # 9: high = SET + DELAY = h
        pin_set(MDC, CLR),                   # 10
        djnz(2, 7),                          # 11
        ldi(2, 14),                          # 12: ST, OP, PHYAD, REGAD
        shift(3, left=True),                 # 13 L: C = r3's top bit
        shift(1, left=True, bit_in=IN_C),    # 14: C = r1's top bit, r1 takes r3's
        pin_set(MDIO, EQ_C),                 # 15: MDIO changes 4 clocks after MDC fell
        delay(h - 7),                        # 16
        shift(7, left=True, bit_in=IN_PIN, pin=MDIO),  # 17: sample the line just before the rise
        pin_set(MDC, SET),                   # 18: low = CLR, DJNZ, 3 instructions, DELAY, SHIFT = h
        delay(h - 2),                        # 19: high = h
        pin_set(MDC, CLR),                   # 20
        djnz(2, L),                          # 21
        djnz(4, DONE),                       # 22: first exit falls through, second branches
        ldi(2, 18),                          # 23 MID: TA and 16 data bits
        bra(L, NONZERO, 1),                  # 24: TA's slot 1 0 left in r1: write, keep driving
        pin_set(MDIO, CLR if release else SET, direction=True),  # 25: read: release MDIO for TA
        bra(L),                              # 26
        pin_set(MDIO, CLR, direction=True),  # 27 DONE: release MDIO (idle)
        push(7),                             # 28: the line's last 16 bits
        shift(5, left=True, bit_in=IN_C),    # 29: r5 bit 0 = TA's second bit
        push(5),                             # 30
        bra(1),                              # 31
    ]
    assert len(prog) == 32 and prog[L] == shift(3, left=True) and prog[DONE] == pin_set(MDIO, CLR, direction=True)
    return prog


def mdio2_words(op, phyad, regad, data=0):
    head = (0b01 << 14) | ((0b10 if op == "read" else 0b01) << 12) | (phyad << 7) | (regad << 2)
    if op == "read":
        return [head, 0]
    return [head | 0b10, data & 0xFFFF]


def mdio2_result(w7, w5):
    """The host's view, as D1's RX word: bit 16 = TA's second bit, [15:0] = the line's last 16 bits."""
    return ((w5 & 1) << 16) | (w7 & 0xFFFF)


async def mdio2_session(dut, frames, program=None, phy_kw=None):
    """Frames ((op, phyad, regad, data) each), each word sent when the TX FIFO has room; RX drained meanwhile (L28).
    Returns (phy, results) with one result per frame (mdio2_result)."""
    host = await reset(dut)
    line = MdioLine(dut.clk, design_oe=out_bit(dut, "uio_oe", MDIO), design_out=out_bit(dut, "uio_out", MDIO),
                    observers=[in_bit(dut, "uio_in", MDIO)])
    phy = MdioPhy(dut.clk, lambda: (int(dut.uio_out.value) & 1) if int(dut.uio_oe.value) & 1 else 0, line,
                  **(phy_kw or {}))

    async def guarded():   # the PHY's wire errors are returned, so a negative test can catch them
        try:
            await phy.run()
            return None
        except AssertionError as e:
            return str(e)

    lt, pt = cocotb.start_soon(line.run()), cocotb.start_soon(guarded())
    await load(host, program or mdio2_program())
    await start(host)
    words = []
    for op, phyad, regad, data in frames:
        for w in mdio2_words(op, phyad, regad, data):
            while (st := await status(host)) & 0x01:
                if st & 0x20:
                    words += await read_words(host, 1)
                await ClockCycles(dut.clk, 200)
            await host.transfer(pa.write_fifo(w))
    for _ in range(500):
        if len(words) == 2 * len(frames) or pt.done():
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
    assert len(words) == 2 * len(frames), f"{len(words)} RX words for {len(frames)} frames (2 each)"
    return phy, [mdio2_result(words[i], words[i + 1]) for i in range(0, len(words), 2)]


@cocotb.test()
async def test_mdio_heldout(dut):
    """Held-out protocol MDIO from a program alone, judged by the bench PHY, with D1's frames and checks (R073):
    writes, reads back, the read-only PHY ID, an unknown register (0), and a read from an absent address (0xFFFF, TA
    at the pull-up: bit 16 = 1). D2 also reads a write's line back: each write returns its own data with TA's 0."""
    frames = [("write", 1, 4, 0x01E1), ("read", 1, 4, 0), ("read", 1, 2, 0), ("read", 1, 3, 0),
              ("write", 1, 0, 0x8000 | 0x1200), ("read", 1, 0, 0), ("write", 1, 2, 0xBEEF), ("read", 1, 2, 0),
              ("read", 1, 21, 0), ("read", 5, 1, 0)]
    phy, res = await mdio2_session(dut, frames)
    reads = [w for (op, *_), w in zip(frames, res) if op == "read"]
    writes = [(w, d) for (op, _, _, d), w in zip(frames, res) if op == "write"]
    assert all(w == d for w, d in writes), [(hex(w), hex(d)) for w, d in writes]
    assert reads == [0x01E1, 0x0022, 0x1622, 0x9200, 0x0022, 0x0000, 0x1FFFF], [hex(w) for w in reads]
    assert phy.log == [("write", 4, 0x01E1), ("read", 4, 0x01E1), ("read", 2, 0x0022), ("read", 3, 0x1622),
                       ("write", 0, 0x9200), ("read", 0, 0x9200), ("write", 2, 0xBEEF), ("read", 2, 0x0022),
                       ("read", 21, 0)], phy.log


@cocotb.test()
async def test_mdio_heldout_exact(dut):
    """The pins equal the reference model clock for clock for a write frame (both words preloaded), and the hand count
    holds: 64 MDC rises (32 preamble + 14 header + 2 TA + 16 data), every MDC high phase exactly 12 clocks and every
    low phase at least 12; MDIO carries the frame's bits at the rises."""
    host = await reset(dut)
    fifo = mdio2_words("write", 1, 4, 0xA5C3)
    tr = await run_and_compare(dut, host, mdio2_program(), 64 * 24 + 200, fifo=fifo)
    mdc = widths(tr, MDC)
    highs = [n for v, n in mdc if v == 1]
    lows = [n for v, n in mdc[1:-1] if v == 0]
    assert len(highs) == 64 and all(n == 12 for n in highs), highs
    assert all(n >= 12 for n in lows), lows
    bits = [(tr[i][0] >> MDIO) & 1 for i in range(1, len(tr)) if (tr[i][0] & 1) and not (tr[i - 1][0] & 1)]
    want = [1] * 32 + [(fifo[0] >> (15 - k)) & 1 for k in range(16)] + [(fifo[1] >> (15 - k)) & 1 for k in range(16)]
    assert bits == want, bits


@cocotb.test()
async def test_mdio_heldout_negative(dut):
    """Checks seen to fail (L7), as on D1: a preamble of 31 cycles, MDC half periods of 8 clocks, and a program that
    keeps driving MDIO through a read are each caught by the PHY with the right reason."""
    for prog, frames, reason in ((mdio2_program(preamble=31), [("write", 1, 4, 1)], "preamble of 31"),
                                 (mdio2_program(h=8), [("write", 1, 4, 1)], "minimum 10"),
                                 (mdio2_program(release=False), [("read", 1, 2, 0)], "contention")):
        err = await expect_fail(mdio2_session(dut, frames, program=prog))
        assert err and reason in err, f"expected '{reason}', got {err}"


@cocotb.test()
async def test_mdio_heldout_margin(dut):
    """Read margin for the PHY's output delay (L24), measured in R074: at MDC 2.5 MHz (24 clocks per cycle) a PHY that
    drives its bit up to 20 clocks after it sees MDC rise (333 ns; 802.3 allows 300 ns = 18 clocks) reads right, and
    21 reads wrong (the limit is seen to bite, L7). One clock less than D1 (21): D2 samples in the clock before the
    rise, D1 on the rise's own instruction."""
    _, res = await mdio2_session(dut, [("read", 1, 3, 0)], phy_kw=dict(out_delay=20))
    assert res == [0x1622], [hex(w) for w in res]
    _, res = await mdio2_session(dut, [("read", 1, 3, 0)], phy_kw=dict(out_delay=21))
    assert res != [0x1622], [hex(w) for w in res]


# ---- R075 (B4 spare): start-up levels (L25) of the programs written after R059 ----

@cocotb.test()
async def test_startup_idle_levels_b4(dut):
    """R059's from-reset check (L25) on the B4 programs, which were written after it: from reset with no host data,
    CAN TX is recessive (1) from the first clock it is driven (a dominant pulse is a start of frame to every node) and
    MDC low (a pulse is a clock edge to the PHY). MDIO is not listed: it is driven only once a frame starts."""
    bad = {}
    for name, program, idle in (("CAN 2.0A transmit", can_program(), {TX: 1}),
                                ("MDIO station", mdio2_program(), {MDC: 0})):
        faults = await startup_levels(dut, program, idle)
        if faults:
            bad[name] = faults[:3]
    assert not bad, f"start-up pulses: {bad}"


# ---- R079 (B4): held-out I2S controller, Philips format (ISA frozen at 11653de; no RTL change) ----
# SCK on uio pin 0, WS on pin 1, SD on pin 2, as on D1 (R077). Two TX words per stereo frame (PULL takes 16 bits):
# left, then right, each sent MSB first.
from bench.protocols.i2s import I2sReceiver

SCK, WS, SD = 0, 1, 2


def i2s2_program(h: int = 20, left_justified: bool = False):
    """I2S controller, 25 instructions, chip-handled. One bit loop serves the whole frame: it shifts the data out of
    r1:r5 (left, then right) as one 32-bit register and WS out of r3:r4, a second 32-bit register holding the frame's
    WS pattern 0x0001FFFE (WS 1 at the left word's LSB, 0 at the right word's LSB: the Philips one-bit delay), so 0s,
    1s and both WS changes share one code path. SCK falls, then WS and SD change; SCK rises h clocks after it fell and
    is high h clocks. After the frame's last rise (DJNZ falls through) the high phase pulls both words, reloads the
    pattern by two ADDIs (the shifts left r3 and r4 at 0) and the count, so every bit clock is exactly 2h while the
    host keeps up; a late host stalls PULL with SCK high (the last frame is complete). Start: a 4-bit lead whose WS
    bits are 0 0 1 0 (r3 = 0x2000), so the first frame's left MSB follows a WS change to 0 like every other.
    Negative variant: left_justified (WS pattern 0x0000FFFF: WS changes with the MSB). h >= 9."""
    assert 9 <= h <= 8000
    B, HI = 6, 23
    pat_hi, pat_lo = (0, -1) if left_justified else (1, -2)
    prog = [
        ldi(6, 1 << WS),                      # 0: WS 1, SCK 0, SD 0
        pinw(6, W_PINS),                      # 1: values first (L25)
        ldi(6, 0b111),                        # 2
        pinw(6, W_DIRS),                      # 3: then drive all three
        ldi(3, 0x2000),                       # 4: lead WS bits 0 0 1 0
        ldi(2, 4),                            # 5
        pin_set(SCK, CLR),                    # 6 B: SCK falls
        shift(4, left=True),                  # 7: WS pattern r3:r4, MSB first
        shift(3, left=True, bit_in=IN_C),     # 8: C = this bit clock's WS
        pin_set(WS, EQ_C),                    # 9
        shift(5, left=True),                  # 10: data r1:r5, MSB first
        shift(1, left=True, bit_in=IN_C),     # 11: C = this bit clock's SD
        pin_set(SD, EQ_C),                    # 12
        delay(h - 8),                         # 13: low = 7 + (h - 7) = h
        pin_set(SCK, SET),                    # 14: SCK rises
        djnz(2, HI),                          # 15
        pull(1),                              # 16: frame done: left word (stalls with SCK high if the host is late)
        pull(5),                              # 17: right word
        addi(3, pat_hi),                      # 18: WS pattern (r3, r4 are 0 after 32 shifts)
        addi(4, pat_lo),                      # 19
        ldi(2, 32),                           # 20
        delay(h - 9),                         # 21: high = 8 + (h - 8) = h
        bra(B),                               # 22
        delay(h - 4),                         # 23 HI: high = SET, DJNZ, DELAY, BRA = h
        bra(B),                               # 24
    ]
    assert len(prog) == 25 and prog[B] == pin_set(SCK, CLR) and prog[HI] == delay(h - 4)
    return prog


I2S_TEST_FRAMES = [(0x0000, 0xFFFF), (0x8000, 0x0001), (0x7FFF, 0x8001), (0x1234, 0xFEDC), (0x8003, 0x4006)] + \
    [((i * 0x9E37 + 0x51) & 0xFFFF, (i * 0x7F4A + 0x1C3) & 0xFFFF) for i in range(15)]   # D1's frames (R077)


async def i2s2_session(dut, frames, h=20, program=None, batch=1, preload=4, **rcv_kw):
    """Streams `frames` as two TX words each, topping up the TX FIFO whenever it has room (L26: up to `batch` words per
    WRITE_FIFO frame, 4 preloaded before the start), while the bench receiver checks the wire. Returns (receiver,
    error or None)."""
    host = await reset(dut)
    bit = lambda n: (lambda: (int(dut.uio_out.value) >> n) & 1 if (int(dut.uio_oe.value) >> n) & 1 else 0)
    rcv = I2sReceiver(dut.clk, bit(SCK), bit(WS), bit(SD), **rcv_kw)

    async def guarded():
        try:
            await rcv.run()
            return None
        except AssertionError as e:
            return str(e)

    task = cocotb.start_soon(guarded())
    words = [w for f in frames for w in f]
    await load(host, program or i2s2_program(h), fifo=words[:preload])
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
    """Held-out protocol I2S from a program alone, judged by the bench receiver with D1's frames (R077): 20 stereo
    frames streamed by the host at 40 clocks per bit clock (1.5 MHz, 46.9 kHz 16-bit stereo), every bit clock period
    exactly 40 (0 clocks of jitter allowed), no wire errors."""
    rcv, err = await i2s2_session(dut, I2S_TEST_FRAMES)
    assert err is None, err
    assert rcv.frames == I2S_TEST_FRAMES, [(hex(a), hex(b)) for a, b in rcv.frames]
    assert rcv.period == 40, rcv.period


@cocotb.test()
async def test_i2s_heldout_exact(dut):
    """The pins equal the reference model clock for clock for 2 preloaded frames (4 words), and the hand count holds:
    after the start every SCK phase is exactly 20 clocks, 4 + 2 x 32 rises, and WS and SD change only while SCK is low
    (never in the clock SCK rises or while it is high)."""
    host = await reset(dut)
    words = [w for f in I2S_TEST_FRAMES[:2] for w in f]
    tr = await run_and_compare(dut, host, i2s2_program(20), 68 * 40 + 100, fifo=words)
    sck = widths(tr, SCK)
    assert all(n == 20 for v, n in sck[1:-1]), sck[:6]
    assert sum(1 for v, n in sck if v == 1) == 68, len(sck)
    for i in range(1, len(tr)):
        if (tr[i][0] ^ tr[i - 1][0]) & 0b110:
            assert not (tr[i][0] & 1), f"WS or SD changed at clock {i} with SCK high"


@cocotb.test()
async def test_i2s_heldout_negative(dut):
    """Checks seen to fail (L7): a left-justified variant (WS pattern 0x0000FFFF: WS changes with the MSB) is caught on
    the wire, because the lead's WS change to 0 locks the receiver one bit clock before the left-justified frame's
    first MSB, so WS then changes one bit clock late (on D1 the same variant decodes wrong instead); and a host that
    cannot keep up (two words per frame at h = 9, the program's minimum) stalls PULL with SCK high, which the receiver
    rejects as a stalled stream."""
    rcv, err = await i2s2_session(dut, I2S_TEST_FRAMES[:6], program=i2s2_program(20, left_justified=True))
    assert err and "WS did not change after 16" in err, (err, rcv.frames)
    rcv, err = await i2s2_session(dut, I2S_TEST_FRAMES, h=9)
    assert err and "stream stalled" in err, err


@cocotb.test()
async def test_i2s_heldout_host_rate(dut):
    """The fastest gap-free stream is set by the host port (L26), not the program (which runs at h = 9), measured in
    R079 over 40 frames: with one word per WRITE_FIFO frame and a status poll before each, h = 13 (832 clocks per frame,
    2.3 MHz bit clock, 72 kHz 16-bit stereo) streams with no gap and h = 12 stalls; with up to 4 words per frame,
    h = 11 streams and h = 10 (640 clocks per frame, 320 per word) stalls. About 2.2x D1's (R077: 6 / 5 and 5 / 4),
    because PULL takes 16 bits: two host words per stereo frame against one. Each limit is seen to bite (L7)."""
    frames = I2S_TEST_FRAMES * 2
    for batch, ok_h, bad_h in ((1, 13, 12), (4, 11, 10)):
        rcv, err = await i2s2_session(dut, frames, h=ok_h, batch=batch)
        assert err is None and rcv.frames == frames, (batch, ok_h, err)
        rcv, err = await i2s2_session(dut, frames, h=bad_h, batch=batch)
        assert err and "stream stalled" in err, (batch, bad_h, err)



@cocotb.test()
async def test_i2s_heldout_start_needs_preload(dut):
    """R080: D2's program runs its 4 lead bit clocks before its first PULL, so the host must put the first frame (2
    words) in the TX FIFO before starting the engine. Started empty, the receiver locks to the stalled lead (a
    706-clock period, measured) and rejects the stream (L7: the limit is seen); with one frame preloaded and the rest
    streamed it passes. D1 pulls first (R080, 17 instructions); here that fix counts to about 33 words on paper."""
    rcv, err = await i2s2_session(dut, I2S_TEST_FRAMES[:6], preload=0)
    assert err and "stream stalled" in err and not rcv.frames, (err, rcv.frames)
    rcv, err = await i2s2_session(dut, I2S_TEST_FRAMES, preload=2)
    assert err is None and rcv.frames == I2S_TEST_FRAMES, (err, len(rcv.frames))


# ---- R082 (B5): 1-Wire at the slave's spec corners (no program change) ----

OW_ROM_B5 = make_rom(0x28, 0x0000_00AB_CDEF)


async def ow_read_rom_ok(dut, **slave_kw):
    """Reset + Read ROM against a slave with these timings: (ok, detail). ok = presence seen and the ROM read exactly
    with a valid CRC."""
    words = [0x8000, 0x33] + [0xFF] * 8
    try:
        log, rx = await onewire_run(dut, words, rom=OW_ROM_B5, slave_kw=slave_kw)
    except AssertionError as e:
        return False, str(e)
    got = [ow_byte_of(w) for w in rx[2:10]]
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


# ---- R091 (B6): CAN 2.0A receiver that resynchronises on every recessive-to-dominant edge (ISA frozen at 11653de) ----
# Not a held-out pass (the benchmark lists CAN in the transmitter role only). D1's R088 scheme on D2: the chip stores
# every wire bit and re-centres its sample half a bit after each falling edge; the host destuffs and takes each frame's
# length from its DLC. RX (the bus) on uio pin 1; no pin is driven. One instruction per clock, 480 clocks per bit.

def canrx_resync_program(T: int = CAN_CPB):
    """Resynchronising CAN receiver, 30 instructions. r1 collects bits (SHIFT right, 16 per RX word), r2 counts the
    word's bits, r3 times the edge search, r6 = 0x8000 (to store a 1). SMP samples the bus and decides one clock later.
    A 0 waits one bit. A 1 polls the bus every 2 clocks (BRA on pin low, DJNZ r3) from clock 6 to T - 4; a low level
    seen at poll t re-centres the next sample at t - 1 + T/2. No edge in the whole bit: TO stores a 1 (shift in 0,
    OR r6) for the bit now under the sample point and polls on. Every path keeps sample-to-sample time T."""
    h, N, S = T // 2, (T - 8) // 2, 7
    assert 8 + 2 * N == T
    return [
        ldi(6, 0x2000),                 # 0
        alu(6, 6, ADD),                 # 1
        alu(6, 6, ADD),                 # 2: r6 = 0x8000
        ldi(2, 16),                     # 3
        wait(1, 1),                     # 4: bus recessive
        wait(1, 0),                     # 5: SOF edge
        delay(h - 2),                   # 6: to its middle
        shift(1, False, IN_PIN, 1),     # 7 SMP (t = 0)
        bra_pin(16, 1, True),           # 8: 1 -> ONE
        djnz(2, 14),                    # 9: a 0; word not full -> ZNF
        push(1),                        # 10
        ldi(2, 16),                     # 11
        delay(T - 7),                   # 12 (t = 5)
        bra(S),                         # 13
        delay(T - 5),                   # 14 ZNF (t = 3)
        bra(S),                         # 15
        djnz(2, 28),                    # 16 ONE (t = 2): word not full -> ONF
        push(1),                        # 17
        ldi(2, 16),                     # 18
        ldi(3, N),                      # 19 (t = 5)
        bra_pin(26, 1, False),          # 20 POLL (t = 6 + 2k): low -> EDGE
        djnz(3, 20),                    # 21
        shift(1, False, IN_ZERO),       # 22 TO (t = T - 2)
        alu(1, 6, OR),                  # 23: a 1
        delay(0),                       # 24
        bra(16),                        # 25: ONE at T + 2
        delay(h - 4),                   # 26 EDGE: SMP at t - 1 + h
        bra(S),                         # 27
        nop(),                          # 28 ONF (t = 3)
        bra(19),                        # 29
    ]


def canrx_resync_decode(words):
    """Host side: the wire bits (16 per word, first bit at bit 0), then each frame from a dominant bit after idle:
    destuffed, its length from the DLC, SOF..CRC. A stuff violation raises."""
    stream = [(w >> b) & 1 for w in words for b in range(16)]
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


def can_expected_bits(ident, data=(), rtr=False, dlc=None):
    body = can_frame_bits(ident, data, rtr, dlc)
    crc = can_crc15(body)
    return body + [(crc >> (14 - k)) & 1 for k in range(15)]


def can_edge_gaps(bits):
    e = [k for k in range(len(bits)) if bits[k] == 0 and (k == 0 or bits[k - 1] == 1)]
    return [b - a for a, b in zip(e, e[1:])]


# D1's frames (R071's 7, and R088's frame with six 10-bit gaps between falling edges, the most stuffing allows)
CANRX_FRAMES = [(0x123, [0xDE, 0xAD], {}), (0x7FF, [], {}), (0x000, [0x00] * 8, {}), (0x555, [0xFF] * 8, {}),
                (0x009, [], {}), (0x2AA, [0x01, 0x80, 0x7E, 0x3C, 0x5A], {}), (0x456, [], dict(rtr=True, dlc=4))]
CANRS_GAP10 = (0x329, [0x3E, 0x83, 0xE0, 0xF8, 0x3E, 0x1F, 0x0F, 0x83], {})


async def canrx_resync_session(dut, frames, cpb=CAN_CPB, tail=40, T=CAN_CPB, poll=100, stats=None):
    """CanSender drives RX (pin 1); the design listens. Returns the RX words read while the frames were sent. `T` is
    the program's bit time in clocks; `poll` the clocks the host waits between status reads (R095: 0 = as fast as
    its port allows); `stats`, a dict, gets "full": whether the host ever saw the RX FIFO full."""
    host = await reset(dut)
    bus = in_bit(dut, "uio_in", 1)
    snd = CanSender(dut.clk, bus, lambda: (int(dut.uio_in.value) >> 1) & 1, cpb=cpb)
    await load(host, canrx_resync_program(T))
    await start(host)
    words, driven = [], []

    async def reader():
        while True:
            st = (await host.transfer([0x00]))[0]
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


async def canrx_resync_ok(dut, frames, cpb):
    words = await canrx_resync_session(dut, frames, cpb=cpb)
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
    """R091 measurement: the resynchronising receiver (30 instructions) at 480 clocks per bit stores every wire bit of
    D1's 8 frames sent back to back, and the host's destuffing gives each frame's SOF..CRC exactly; no pin is driven
    (checked by the session)."""
    assert len(canrx_resync_program()) == 30
    gaps = can_edge_gaps(can_wire_bits(CANRS_GAP10[0], CANRS_GAP10[1])[:-10])
    assert max(gaps) == 10 and gaps.count(10) == 6, gaps
    words = await canrx_resync_session(dut, CANRX_FRAMES + [CANRS_GAP10])
    got = canrx_resync_decode(words)
    assert len(got) == 8, len(got)
    for bits, (ident, data, kw) in zip(got, CANRX_FRAMES + [CANRS_GAP10]):
        assert bits == can_expected_bits(ident, data, **kw), hex(ident)


@cocotb.test()
async def test_canrx_resync_rate_tolerance(dut):
    """R091 measurement, D1's R088 sweep: relative offsets (CAN needs about 3.2 %, 2 df). On the worst-gap frame and
    8 bytes of 0x55 it passes at +-3.2 % and +-4.5 %; the worst-gap frame is lost at +-6 % (the limit seen to bite,
    L7); +-5 % is logged (the model: a sender 5 % slow is lost, 5 % fast passes)."""
    frames = [CANRS_GAP10, (0x2A5, [0x55] * 8, {})]
    results = {}
    for e in (0.032, -0.032, 0.045, -0.045):
        results[e] = await canrx_resync_ok(dut, frames, CAN_CPB * (1 + e))
    for e in (0.05, -0.05, 0.06, -0.06):
        results[e] = await canrx_resync_ok(dut, [CANRS_GAP10], CAN_CPB * (1 + e))
    dut._log.info(f"CAN RX rate tolerance (resync on every falling edge): {results}")
    assert all(results[e] for e in (0.032, -0.032, 0.045, -0.045)), results
    assert not results[0.06] and not results[-0.06], results


# ---- R095 (B7): the R091 receiver at real bit rates (one instruction per clock, so T is in clocks) ----

CANRS_SHORT = (0x01B, [], {})   # DLC 0: 38 wire bits SOF..CRC with one 10-bit edge gap (the most any DLC-0 frame
                                # has), inside the 4 x 16-bit RX FIFO, so the host port is out of the way


async def canrx_ceiling_run(dut, T, e, frames=None):
    """R088's frames (or `frames`) at T clocks per bit, the sender off by e; the host reads as fast as its port
    allows. Returns (frames exact, RX FIFO seen full)."""
    frames = frames or [CANRS_GAP10, (0x2A5, [0x55] * 8, {})]
    stats = {"full": False}
    words = await canrx_resync_session(dut, frames, cpb=T * (1 + e), T=T, poll=0, stats=stats)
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
    """R095 measurement (B7): the R091 program at T clocks per bit (60 is CAN's 1 Mbit/s at 60 MHz, 40 USB low
    speed's 1.5 Mbit/s), at a relative offset of +-3.2 % (CAN's 2 df) and at the exact rate. On R088's two frames it
    passes all three down to 30 clocks per bit; from 20 down every run fails with the RX FIFO seen full: one 16-bit
    word per 16 bits outruns the host port (about 400 clocks per word read). With the host out of the way (one
    DLC-0 frame, which the 4-word FIFO holds) the timing limit shows: at 20 the exact rate and a fast sender pass and
    a slow one is lost; at 16 the exact rate is lost (the limit seen to bite, L7)."""
    res = {}
    for T in (60, 40, 30, 20, 16, 12, 10):
        for e in (0.032, -0.032, 0.0):
            res[(T, e)] = await canrx_ceiling_run(dut, T, e)
    dut._log.info(f"CAN RX resync at T clocks per bit (pass, RX FIFO seen full): {res}")
    short = {}
    for T in (20, 16, 12, 10):
        for e in (0.032, -0.032, 0.0):
            short[(T, e)] = await canrx_ceiling_run(dut, T, e, frames=[CANRS_SHORT])
    dut._log.info(f"CAN RX resync, one short frame (pass, RX FIFO seen full): {short}")
    assert all(res[(T, e)] == (True, False) for T in (60, 40, 30) for e in (0.032, -0.032, 0.0)), res
    assert all(not res[(T, e)][0] and res[(T, e)][1] for T in (20, 16, 12, 10) for e in (0.032, -0.032, 0.0)), res
    assert short[(20, 0.0)] == (True, False) and short[(20, -0.032)] == (True, False), short
    assert not short[(20, 0.032)][0] and not short[(16, 0.0)][0], short
    assert not any(full for _, full in short.values()), short
