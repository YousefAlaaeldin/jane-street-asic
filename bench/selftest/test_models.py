"""Each protocol model is checked against its partner model through a wire loopback.

A model that is wrong in the same way on both sides would still pass here, so every model also needs at least
one check against hand-computed timing (see test_uart_bit_timing).
"""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from bench.protocols.pins import in_bit, out_bit
from bench.protocols.spi import SpiMaster, SpiSlave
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


# ---------------------------------------------------------------- pins

@cocotb.test()
async def test_pins_same_timestep_writes(dut):
    """Two setters on one bus in the same timestep must both take effect (cocotb defers writes)."""
    await start(dut)
    dut.drive.value = 0x00
    await FallingEdge(dut.clk)
    a, b = in_bit(dut, "drive", 0), in_bit(dut, "drive", 5)
    a(1)
    b(1)
    await FallingEdge(dut.clk)
    assert int(dut.sense.value) == 0x21, hex(int(dut.sense.value))

    async def setter(fn, v):
        await FallingEdge(dut.clk)
        fn(v)

    t1 = cocotb.start_soon(setter(a, 0))
    t2 = cocotb.start_soon(setter(in_bit(dut, "drive", 3), 1))
    await t1
    await t2
    await FallingEdge(dut.clk)
    assert int(dut.sense.value) == 0x28, hex(int(dut.sense.value))


# ---------------------------------------------------------------- SPI
# Loopback bus: drive[0]=SCLK, drive[1]=MOSI, drive[2]=CS, drive[3]=MISO.

def spi_pair(dut, mode, half, slave_mode=None, master_bits=8, slave_bits=8, msb_first=True):
    master = SpiMaster(dut.clk, in_bit(dut, "drive", 0), in_bit(dut, "drive", 1), in_bit(dut, "drive", 2),
                       out_bit(dut, "sense", 3), mode=mode, half_period=half, bits=master_bits,
                       msb_first=msb_first)
    slave = spi_slave(dut, mode if slave_mode is None else slave_mode, bits=slave_bits, msb_first=msb_first)
    return master, slave


def spi_slave(dut, mode, bits=8, msb_first=True):
    return SpiSlave(dut.clk, out_bit(dut, "sense", 0), out_bit(dut, "sense", 1), out_bit(dut, "sense", 2),
                    in_bit(dut, "drive", 3), mode=mode, bits=bits, msb_first=msb_first)


@cocotb.test()
async def test_spi_loopback_all_modes(dut):
    await start(dut)
    rng = random.Random(2)
    for mode in range(4):
        for half in (2, 5):
            for msb_first in (True, False):
                master, slave = spi_pair(dut, mode, half, msb_first=msb_first)
                await FallingEdge(dut.clk)
                for n in (1, 2, 4):
                    mosi = [rng.randrange(256) for _ in range(n)]
                    miso = [rng.randrange(256) for _ in range(n)]
                    task = cocotb.start_soon(slave.transaction(miso, timeout_cycles=100))
                    got_miso = await master.transfer(mosi)
                    got_mosi = await task
                    tag = f"mode {mode} half {half} msb_first {msb_first}"
                    assert got_mosi == mosi, (tag, got_mosi, mosi)
                    assert got_miso == miso, (tag, got_miso, miso)


async def hand_frame(dut, mode, bits):
    """Drive SCLK/MOSI/CS by hand (no SpiMaster). MOSI holds the right value only around the edge where a
    correct slave samples it and is inverted around the other edge, so a slave sampling on the wrong edge reads
    garbage. Returns the MISO bits sampled where a correct master would sample them."""
    sclk, mosi, cs = (in_bit(dut, "drive", i) for i in range(3))
    miso = out_bit(dut, "sense", 3)
    cpol, cpha = mode >> 1, mode & 1

    async def wait(n):
        for _ in range(n):
            await FallingEdge(dut.clk)

    sclk(cpol)
    cs(1)
    await wait(4)
    cs(0)
    await wait(4)
    seen = []
    for b in bits:
        if cpha == 0:
            mosi(b)
            await wait(4)
            seen.append(miso())
            sclk(1 - cpol)
            await wait(2)
            mosi(1 - b)
            await wait(2)
            sclk(cpol)
        else:
            sclk(1 - cpol)
            mosi(1 - b)
            await wait(2)
            mosi(b)
            await wait(2)
            seen.append(miso())
            sclk(cpol)
            await wait(4)
    await wait(4)
    cs(1)
    await wait(4)
    return seen


@cocotb.test()
async def test_spi_slave_hand_waveforms(dut):
    """Checks the slave against hand-built waveforms, so a master and slave both wrong about CPHA cannot pass."""
    await start(dut)
    mosi_bytes, miso_bytes = [0xA5, 0x3C], [0x96, 0x0F]
    mosi_bits = [(w >> i) & 1 for w in mosi_bytes for i in range(7, -1, -1)]
    miso_bits = [(w >> i) & 1 for w in miso_bytes for i in range(7, -1, -1)]
    for mode in range(4):
        slave = spi_slave(dut, mode)
        task = cocotb.start_soon(slave.transaction(miso_bytes, timeout_cycles=100))
        seen = await hand_frame(dut, mode, mosi_bits)
        got = await task
        assert got == mosi_bytes, (mode, [hex(x) for x in got])
        assert seen == miso_bits, (mode, seen, miso_bits)


async def expect_error(coro, kind=AssertionError):
    try:
        await coro
    except kind as e:
        return str(e)
    raise AssertionError(f"expected {kind.__name__}, got none")


@cocotb.test()
async def test_spi_slave_rejects_bad_frames(dut):
    """The slave's checks are not vacuous: wrong CPOL, a short frame and no frame all raise."""
    await start(dut)
    # Master idles SCLK high (mode 2) while the slave expects mode 0.
    master, slave = spi_pair(dut, mode=2, half=3, slave_mode=0)
    await FallingEdge(dut.clk)
    task = cocotb.start_soon(expect_error(slave.transaction([0x00], timeout_cycles=50)))
    await master.transfer([0x12])
    assert "CPOL" in await task

    # 7-bit frame into an 8-bit slave.
    master, slave = spi_pair(dut, mode=0, half=3, master_bits=7)
    await FallingEdge(dut.clk)
    task = cocotb.start_soon(expect_error(slave.transaction([0x00], timeout_cycles=50)))
    await master.transfer([0x55])
    assert "multiple" in await task

    # No CS at all.
    slave = spi_slave(dut, 0)
    msg = await expect_error(slave.transaction(timeout_cycles=20), TimeoutError)
    assert "CS" in msg


@cocotb.test()
async def test_spi_wrong_cpha_is_caught(dut):
    """A master with the wrong CPHA changes MOSI on the slave's sampling edge: the slave must raise.
    (A slave that sampled one clock after the edge it saw let a mode-1 master through to a mode-0 slave: R001.)"""
    await start(dut)
    for master_mode, slave_mode in ((1, 0), (0, 1), (3, 2), (2, 3)):
        master, slave = spi_pair(dut, mode=master_mode, half=3, slave_mode=slave_mode)
        await FallingEdge(dut.clk)
        task = cocotb.start_soon(expect_error(slave.transaction([0x96, 0x0F], timeout_cycles=50)))
        await master.transfer([0xA5, 0x3C])
        assert "MOSI changed" in await task, (master_mode, slave_mode)
