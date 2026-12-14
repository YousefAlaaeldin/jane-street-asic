"""Each protocol model is checked against its partner model through a wire loopback.

A model that is wrong in the same way on both sides would still pass here, so every model also needs at least
one check against hand-computed timing (see test_uart_bit_timing).
"""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from bench.protocols.i2c import I2cMaster, I2cSlave, OpenDrainLine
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


# ---------------------------------------------------------------- I2C
# Loopback bus: drive[4]/drive[5] = the "design" (I2cMaster or a hand-built waveform) pulls SDA/SCL low,
# drive[6]/drive[7] = resolved SDA/SCL fed back to the "design". The slave pulls the lines directly.

def i2c_lines(dut):
    sda = OpenDrainLine(dut.clk, pullers=[out_bit(dut, "sense", 4)], observers=[in_bit(dut, "drive", 6)])
    scl = OpenDrainLine(dut.clk, pullers=[out_bit(dut, "sense", 5)], observers=[in_bit(dut, "drive", 7)])
    cocotb.start_soon(sda.run())
    cocotb.start_soon(scl.run())
    return sda, scl


async def i2c_setup(dut, half=3, stretch=0, honor=True, address=0x50):
    sda, scl = i2c_lines(dut)
    master = I2cMaster(dut.clk, in_bit(dut, "drive", 4), in_bit(dut, "drive", 5), out_bit(dut, "sense", 6),
                       out_bit(dut, "sense", 7), half_period=half, honor_stretch=honor)
    slave = I2cSlave(dut.clk, sda, scl, address=address, stretch=stretch)
    await ClockCycles(dut.clk, 4)
    return master, slave, sda, scl


@cocotb.test()
async def test_i2c_transfers(dut):
    """Write with pointer, then pointer write + repeated START + read, with and without clock stretching."""
    await start(dut)
    for half in (2, 5):
        for stretch in (0, 7):
            master, slave, _, _ = await i2c_setup(dut, half=half, stretch=stretch)
            task = cocotb.start_soon(slave.serve(stops=2, timeout_cycles=5000))
            acks = await master.write(0x50, [0x10, 0xDE, 0xAD, 0xBE])
            assert acks == [True] * 5, acks
            acks, data = await master.write_read(0x50, [0x10], 3)
            log = await task
            tag = f"half {half} stretch {stretch}"
            assert acks == [True] * 3, (tag, acks)
            assert data == [0xDE, 0xAD, 0xBE], (tag, [hex(x) for x in data])
            assert log == [
                ("start",), ("addr", 0x50, "W", True), ("write", 0x10), ("write", 0xDE), ("write", 0xAD),
                ("write", 0xBE), ("stop",),
                ("start",), ("addr", 0x50, "W", True), ("write", 0x10), ("restart",), ("addr", 0x50, "R", True),
                ("read", 0xDE, 1), ("read", 0xAD, 1), ("read", 0xBE, 0), ("stop",),
            ], (tag, log)


@cocotb.test()
async def test_i2c_wrong_address_nacked(dut):
    """Another address gets a NACK, changes nothing, and the slave still answers its own address afterwards."""
    await start(dut)
    master, slave, _, _ = await i2c_setup(dut, stretch=5)
    before = list(slave.mem)
    task = cocotb.start_soon(slave.serve(stops=2, timeout_cycles=3000))
    assert await master.write(0x51, [0x00, 0x11]) == [False]
    assert await master.write(0x50, [0x00, 0x22]) == [True] * 3
    log = await task
    assert log[:3] == [("start",), ("addr", 0x51, "W", False), ("stop",)], log
    assert slave.mem[0] == 0x22 and slave.mem[1:] == before[1:]


def hand_i2c(dut, scl_line):
    """Bit-bang the lines without I2cMaster. lv() waits for SCL to really rise (the slave may stretch) and
    returns how many extra clocks it waited."""
    psda, pscl = in_bit(dut, "drive", 4), in_bit(dut, "drive", 5)

    async def lv(sda, scl, n=3):
        psda(1 - sda)
        pscl(1 - scl)
        held = 0
        await ClockCycles(dut.clk, 2)
        while scl == 1 and scl_line.level() == 0:
            await FallingEdge(dut.clk)
            held += 1
        await ClockCycles(dut.clk, n)
        return held

    return lv


@cocotb.test()
async def test_i2c_slave_hand_waveform(dut):
    """Hand-built START, 0xA0 (0x50 write), ptr 0x07, data 0x5A, STOP: ACKs on the bus, memory written, and the
    slave holds SCL low after every ACK when stretching."""
    await start(dut)
    for stretch in (0, 20):  # longer than the 10 clocks lv() spends between the ACK and the next SCL rise
        _, slave, sda, scl = await i2c_setup(dut, stretch=stretch)
        lv = hand_i2c(dut, scl)
        task = cocotb.start_soon(slave.serve(stops=1, timeout_cycles=2000))
        await lv(1, 1)
        await lv(0, 1)
        await lv(0, 0)
        acks, holds = [], []
        for byte in (0xA0, 0x07, 0x5A):
            for i in range(7, -1, -1):
                b = (byte >> i) & 1
                await lv(b, 0)
                holds.append(await lv(b, 1))
                await lv(b, 0)
            await lv(1, 0)
            await lv(1, 1)
            acks.append(sda.level())
            await lv(1, 0)
        await lv(0, 0)
        held_after_ack = await lv(0, 1)
        await lv(1, 1)
        log = await task
        assert acks == [0, 0, 0], (stretch, acks)
        assert log == [("start",), ("addr", 0x50, "W", True), ("write", 0x07), ("write", 0x5A), ("stop",)], log
        assert slave.mem[7] == 0x5A
        # Clocks after an ACK are the 1st of the next byte (index 8, 16) and the STOP clock.
        stretched = [holds[8], holds[16], held_after_ack]
        others = [h for k, h in enumerate(holds) if k not in (8, 16)]
        assert all(h == 0 for h in others), (stretch, holds)
        if stretch:
            assert all(h > 0 for h in stretched), (stretch, stretched)
        else:
            assert stretched == [0, 0, 0], stretched


@cocotb.test()
async def test_i2c_slave_rejects_bad_frames(dut):
    """SDA changing on the clock SCL rises, and a STOP inside a byte, both raise."""
    await start(dut)
    _, slave, sda, scl = await i2c_setup(dut)
    lv = hand_i2c(dut, scl)
    task = cocotb.start_soon(expect_error(slave.serve(stops=1, timeout_cycles=500)))
    await lv(1, 1)
    await lv(0, 1)
    await lv(0, 0)
    await lv(1, 0)
    await lv(1, 1)
    await lv(1, 0)
    await lv(0, 1)  # SDA falls on the same clock SCL rises
    assert "setup/hold" in await task

    _, slave, sda, scl = await i2c_setup(dut)
    lv = hand_i2c(dut, scl)
    await lv(1, 1)
    task = cocotb.start_soon(expect_error(slave.serve(stops=1, timeout_cycles=500)))
    await lv(0, 1)
    await lv(0, 0)
    for b in (1, 0, 1):
        await lv(b, 0)
        await lv(b, 1)
        await lv(b, 0)
    await lv(0, 0)
    await lv(0, 1)
    await lv(1, 1)  # STOP after 3 bits
    assert "STOP after 3 bits" in await task


@cocotb.test()
async def test_i2c_master_ignoring_stretch_fails(dut):
    """A master that does not wait for SCL to rise loses clocks while the slave stretches: the transfer must not
    come out right. (Positive control: the same transfer with honor_stretch=True passes in test_i2c_transfers.)"""
    await start(dut)
    master, slave, _, _ = await i2c_setup(dut, half=3, stretch=12, honor=False)
    async def capture(coro):
        try:
            return await coro, None
        except (AssertionError, TimeoutError) as e:
            return None, e

    task = cocotb.start_soon(capture(slave.serve(stops=2, timeout_cycles=3000)))
    acks = await master.write(0x50, [0x10, 0xDE, 0xAD])
    acks2, data = await master.write_read(0x50, [0x10], 2)
    await ClockCycles(dut.clk, 50)
    log, err = task.result() if task.done() else (None, "slave still waiting")
    ok = (err is None and log is not None and acks == [True] * 4 and acks2 == [True] * 3 and data == [0xDE, 0xAD])
    dut._log.info(f"ignoring stretch: acks={acks} acks2={acks2} data={data} err={err} log={log}")
    assert not ok, "a master that ignores clock stretching passed the I2C slave"
