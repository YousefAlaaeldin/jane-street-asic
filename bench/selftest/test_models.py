"""Each protocol model is checked against its partner model through a wire loopback.

A model that is wrong in the same way on both sides would still pass here, so every model also needs at least
one check against hand-computed timing (see test_uart_bit_timing).
"""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

from bench.protocols.i2c import I2cMaster, I2cSlave, OpenDrainLine, design_puller
from bench.protocols.onewire import OneWireMaster, OneWireSlave, crc8, make_rom
from bench.protocols.pins import in_bit, out_bit
from bench.protocols.spi import SpiMaster, SpiSlave
from bench.protocols.uart import UartSink, UartSource
from bench.protocols.ws2812 import Ws2812Chain, Ws2812Driver
from bench.protocols.nec import NecReceiver, NecSender
from bench.protocols.ps2 import Ps2Device, Ps2Host, odd_parity
from bench.protocols.manchester import ManchesterSink, ManchesterSource
from bench.protocols.swd import SwdHost, SwdLine, SwdTarget, OK, WAIT, FAULT, parity as swd_parity
from bench.protocols.dmx import DmxMonitor, DmxSender
from bench.protocols.jtag import JtagHost, JtagTarget, IDCODE_IR, BYPASS_IR, USER_IR
from bench.protocols.mdio import MdioLine, MdioPhy, MdioStation
from bench.protocols.i2s import I2sReceiver, I2sSender
from bench.protocols.hdlc import HdlcReceiver, HdlcSender, FLAG_BITS, GOOD_FCS, fcs16 as hdlc_fcs16, line_bits as hdlc_line_bits, nrzi, stuff as hdlc_stuff, with_fcs
from bench.protocols.modbus import ModbusMaster, ModbusReceiver, char_bits as mb_char_bits, crc16 as mb_crc16, rtu_frame
from bench.protocols.wiegand import WiegandPanel, WiegandReader, h10301_bits, h10301_decode
from bench.protocols.sent import SentReceiver, SentSensor, crc4 as sent_crc4, frame_ticks as sent_frame_ticks
from bench.protocols.cec import CecBus, CecInitiator, header as cec_header, block_bits as cec_block_bits
from bench.protocols.onewire_host import OneWireHost, NOMINAL as OWH_NOMINAL, FAST as OWH_FAST, SLOW as OWH_SLOW
from bench.protocols.hd44780 import Lcd, LcdHost, LcdWires
from bench.protocols.iso7816 import Reader as IsoReader, SmartCard, DEFAULT_ATR as ISO_ATR, char_bits as iso_char_bits, parity as iso_parity
from bench.protocols.can import CanReceiver, CanSender, crc15 as can_crc15, frame_bits as can_frame_bits, stuff as can_stuff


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


@cocotb.test()
async def test_spi_slave_output_delay(dut):
    """R060 (C21): with `out_delay` = 1 every MISO change lands exactly 1 clock later than with 0 and the partner master
    (half period 5) still reads every byte in all 4 modes; a delay of a whole SCK period (10) makes it read wrong (L7)."""
    await start(dut)
    miso_pin = out_bit(dut, "sense", 3)
    for mode in range(4):
        lags, got = {}, {}
        for d in (0, 1, 10):
            master = SpiMaster(dut.clk, in_bit(dut, "drive", 0), in_bit(dut, "drive", 1), in_bit(dut, "drive", 2),
                               out_bit(dut, "sense", 3), mode=mode, half_period=5)
            slave = SpiSlave(dut.clk, out_bit(dut, "sense", 0), out_bit(dut, "sense", 1), out_bit(dut, "sense", 2),
                             in_bit(dut, "drive", 3), mode=mode, out_delay=d)
            await ClockCycles(dut.clk, 3)
            rec = []

            async def record():
                while True:
                    await FallingEdge(dut.clk)
                    rec.append(miso_pin())

            r = cocotb.start_soon(record())
            task = cocotb.start_soon(slave.transaction([0x5A, 0xC3], timeout_cycles=100))
            got[d] = await master.transfer([0x00, 0x00])
            await task
            r.cancel()
            lags[d] = [i for i in range(1, len(rec)) if rec[i] != rec[i - 1]]
        assert got[0] == got[1] == [0x5A, 0xC3], (mode, got)
        assert len(lags[0]) == len(lags[1]) > 4 and all(b == a + 1 for a, b in zip(lags[0][:-1], lags[1][:-1])), (
            mode, lags[0][:6], lags[1][:6])
        assert got[10] != [0x5A, 0xC3], (mode, got)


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


async def i2c_setup(dut, half=3, stretch=0, honor=True, address=0x50, valid_delay=0):
    sda, scl = i2c_lines(dut)
    master = I2cMaster(dut.clk, in_bit(dut, "drive", 4), in_bit(dut, "drive", 5), out_bit(dut, "sense", 6),
                       out_bit(dut, "sense", 7), half_period=half, honor_stretch=honor)
    slave = I2cSlave(dut.clk, sda, scl, address=address, stretch=stretch, valid_delay=valid_delay)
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


@cocotb.test()
async def test_i2c_slave_valid_delay(dut):
    """R084: a slave whose SDA changes come `valid_delay` clocks after SCL falls. With SCL low longer than that, the
    whole write + read transfer is exact, and the ACK appears on the wire exactly 8 clocks after its SCL fall; a
    master whose SCL low phase is shorter is rejected with the reason (L7)."""
    await start(dut)
    master, slave, sda, scl = await i2c_setup(dut, half=12, valid_delay=8)
    task = cocotb.start_soon(slave.serve(stops=2, timeout_cycles=20_000))
    trace = []

    async def watch():
        while not task.done():
            await FallingEdge(dut.clk)
            trace.append((scl.level(), sda._models.get("slave", 0)))  # SCL, and the slave's own pull on SDA

    cocotb.start_soon(watch())
    acks = await master.write(0x50, [0x10, 0xDE, 0xAD])
    acks2, data = await master.write_read(0x50, [0x10], 2)
    log = await task
    assert acks == [True] * 4 and acks2 == [True] * 3 and data == [0xDE, 0xAD], (acks, acks2, data)
    assert ("read", 0xAD, 0) in log, log
    # the first ACK: the slave starts pulling SDA while SCL is low; count back to the SCL fall before it
    k = next(i for i in range(1, len(trace)) if trace[i - 1][1] == 0 and trace[i][1] == 1)
    assert trace[k][0] == 0, "the slave's ACK began with SCL high"
    f = max(i for i in range(1, k + 1) if trace[i - 1][0] == 1 and trace[i][0] == 0)
    assert k - f == 8, (k, f)
    master, slave, _, _ = await i2c_setup(dut, half=5, valid_delay=8)

    async def capture(coro):
        try:
            await coro
            return None
        except (AssertionError, TimeoutError) as e:
            return str(e)

    got = cocotb.start_soon(capture(slave.serve(stops=1, timeout_cycles=5000)))
    m = cocotb.start_soon(master.write(0x50, [0x10]))
    await ClockCycles(dut.clk, 3000)
    m.cancel()
    err = got.result() if got.done() else "slave still waiting"
    assert "before the slave's data was valid" in err, err


# ---------------------------------------------------------------- 1-Wire (held-out)
# Loopback bus: drive[2] = the "design" (OneWireMaster or a hand-built waveform) pulls the line low,
# drive[3] = resolved line fed back to the "design". The slaves pull the line directly.

def ow_setup(dut, us, roms=(None,), **master_kw):
    line = OpenDrainLine(dut.clk, pullers=[out_bit(dut, "sense", 2)], observers=[in_bit(dut, "drive", 3)])
    cocotb.start_soon(line.run())
    master = OneWireMaster(dut.clk, in_bit(dut, "drive", 2), out_bit(dut, "sense", 3), us, **master_kw)
    slaves = [OneWireSlave(dut.clk, line, us, rom=r, name=f"ow{i}") for i, r in enumerate(roms)]
    return master, slaves, line


@cocotb.test()
async def test_onewire_crc(dut):
    """CRC-8 against Maxim's published ROM example (family 02, serial 00000001B81C, CRC A2)."""
    assert crc8([0x02, 0x1C, 0xB8, 0x01, 0x00, 0x00, 0x00]) == 0xA2
    assert crc8([0x02, 0x1C, 0xB8, 0x01, 0x00, 0x00, 0x00, 0xA2]) == 0
    assert make_rom(0x02, 0x00000001B81C) == [0x02, 0x1C, 0xB8, 0x01, 0x00, 0x00, 0x00, 0xA2]


@cocotb.test()
async def test_onewire_transfers(dut):
    """Read ROM, Skip ROM + write/read scratchpad, Match ROM right and wrong, at two clock rates."""
    await start(dut)
    for us in (2, 3):
        master, (slave,), line = ow_setup(dut, us)
        await ClockCycles(dut.clk, 4)
        task = cocotb.start_soon(slave.serve(timeout_cycles=60_000 * us))
        assert await master.reset()
        await master.write_byte(0x33)
        assert [await master.read_byte() for _ in range(8)] == slave.rom
        data = [0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x80, 0x55, 0xAA]
        assert await master.reset()
        await master.write_byte(0xCC)
        await master.write_byte(0x4E)
        for b in data:
            await master.write_byte(b)
        assert await master.reset()
        await master.write_byte(0x55)
        for b in slave.rom:
            await master.write_byte(b)
        await master.write_byte(0xBE)
        got = [await master.read_byte() for _ in range(9)]
        assert got == data + [crc8(data)]
        assert await master.reset()
        await master.write_byte(0x55)
        for b in make_rom(0x28, 0x999):  # someone else
            await master.write_byte(b)
        await master.write_byte(0xBE)
        assert await master.read_byte() == 0xFF  # nobody answers
        log = await task
        line.stop()
        assert log.count(("reset",)) == 4
        assert ("match", True) in log and ("match", False) in log
        assert [e[1] for e in log if e[0] == "write"] == data
        assert [e[1] for e in log if e[0] == "read"] == data + [crc8(data)]


@cocotb.test()
async def test_onewire_search_and_absence(dut):
    """Search ROM finds both devices on one line (they collide on the wire bit by bit); an empty line has no
    presence pulse."""
    await start(dut)
    roms = [make_rom(0x28, 0x0000_1234_5678), make_rom(0x28, 0x0000_1234_5679), make_rom(0x10, 0xABCDEF)]
    master, slaves, line = ow_setup(dut, 2, roms=roms)
    await ClockCycles(dut.clk, 4)
    tasks = [cocotb.start_soon(s.serve(timeout_cycles=400_000)) for s in slaves]
    found = await master.search()
    for t in tasks:
        await t
    line.stop()
    key = lambda r: r[::-1]  # noqa: E731
    assert sorted(found, key=key) == sorted(roms, key=key), found
    for s in slaves:
        assert ("search", True) in s.log

    master, _, line = ow_setup(dut, 2, roms=())
    await ClockCycles(dut.clk, 4)
    assert not await master.reset()
    line.stop()


@cocotb.test()
async def test_onewire_slave_hand_waveform(dut):
    """Hand-built pulses at the limits: a 480 us reset gets a presence pulse 30 us later lasting 120 us; Read ROM
    sent with 14 us ones and 60 us zeros; in read slots the slave holds a 0 for 15 us after the master's edge and
    leaves a 1 alone."""
    await start(dut)
    us = 2
    _, (slave,), line = ow_setup(dut, us)
    pull = in_bit(dut, "drive", 2)
    sense = out_bit(dut, "sense", 3)
    pull(0)
    await ClockCycles(dut.clk, 4)
    task = cocotb.start_soon(slave.serve(timeout_cycles=20_000))

    async def low(t_us, then_us):
        pull(1)
        for _ in range(t_us * us):
            await FallingEdge(dut.clk)
        pull(0)
        for _ in range(then_us * us):
            await FallingEdge(dut.clk)

    async def trace(n):
        seen = []
        for _ in range(n):
            await FallingEdge(dut.clk)
            seen.append(sense())
        return seen

    pull(1)
    for _ in range(480 * us):
        await FallingEdge(dut.clk)
    pull(0)
    seen = await trace(480 * us)
    rise = seen.index(1)  # the end of our own reset pulse takes a clock or two to show
    first = seen.index(0, rise)
    width = seen.index(1, first) - first
    # The line takes 1-2 clocks to show each edge here; presence must start ~30 us and last ~120 us.
    assert abs(first - 30 * us) <= 3 and abs(width - 120 * us) <= 2, (first, width)
    for i in range(8):  # 0x33, LSB first
        await low(14 if (0x33 >> i) & 1 else 60, 50 if (0x33 >> i) & 1 else 5)
    assert ("rom", 0x33) in slave.log
    # ROM byte 0 is 0x28: bits 0..3 = 0 0 0 1.
    for bit in (0, 0, 0, 1):
        pull(1)
        await FallingEdge(dut.clk)
        pull(0)
        seen = await trace(70 * us)
        held = seen.index(1) if 1 in seen else len(seen)
        if bit == 0:
            assert abs(held - 15 * us) <= 3, held
        else:
            assert held <= 3, held
    line.stop()
    task.cancel()


@cocotb.test()
async def test_onewire_slave_rejects_bad_masters(dut):
    """Each broken master timing is caught by the slave, with the right reason."""
    await start(dut)
    cases = [
        (dict(write0_us=30), "ambiguous"),            # a zero that is neither 1 nor 0
        (dict(reset_us=300), "neither a slot"),       # reset too short
        (dict(after_reset_us=100), "presence window"),  # talks during the presence window
        (dict(slot_us=40), "apart"),                  # slots too short
        (dict(read_low_us=20, sample_us=22), "held a read slot"),  # holds read slots too long
        (dict(write0_us=65, slot_us=65, recovery_us=0.5), "recovery"),  # 1 clock high after a zero
    ]
    for kw, reason in cases:
        master, (slave,), line = ow_setup(dut, 2, **kw)
        await ClockCycles(dut.clk, 4)
        task = cocotb.start_soon(expect_error(slave.serve(timeout_cycles=20_000)))
        await master.reset()
        await master.write_byte(0x33)
        for _ in range(2):
            await master.read_byte()
        await ClockCycles(dut.clk, 2500)
        assert task.done(), kw
        msg = task.result()
        line.stop()
        assert reason in msg, (kw, msg)


@cocotb.test()
async def test_onewire_late_sampling_master_reads_wrong(dut):
    """A master that samples after the slave has let go is not a timing error the slave can see, but it must read
    the wrong ROM. (Positive control: the same read with the default sample time passes in test_onewire_transfers.)"""
    await start(dut)
    master, (slave,), line = ow_setup(dut, 2, sample_us=20)
    await ClockCycles(dut.clk, 4)
    task = cocotb.start_soon(slave.serve(timeout_cycles=40_000))
    assert await master.reset()
    await master.write_byte(0x33)
    got = [await master.read_byte() for _ in range(8)]
    await task
    line.stop()
    assert got != slave.rom and got == [0xFF] * 8, got


# ---------------------------------------------------------------- WS2812 (held-out)

async def ws_setup(dut, mhz, n=3, **driver_kw):
    drv = Ws2812Driver(dut.clk, in_bit(dut, "drive", 4), mhz, **driver_kw)
    await ClockCycles(dut.clk, 3)  # start() leaves the bus high; let the driver's idle low reach the pin
    chain = Ws2812Chain(dut.clk, out_bit(dut, "sense", 4), mhz, n=n)
    return drv, chain


@cocotb.test()
async def test_ws2812_frames(dut):
    """Full frame, short frame (the last LED keeps its colour), and a long frame (extra bits fall off the end),
    at 20 and 60 clocks per microsecond."""
    await start(dut)
    rng = random.Random(5)
    for mhz in (20, 60):
        drv, chain = await ws_setup(dut, mhz)
        task = cocotb.start_soon(chain.serve(timeout_cycles=200_000, frames=3))
        a = [tuple(rng.randrange(256) for _ in range(3)) for _ in range(3)]
        b = [(0xFF, 0x00, 0x80), (0x01, 0x02, 0x03)]
        c = [(0x11, 0x22, 0x33), (0x44, 0x55, 0x66), (0x77, 0x88, 0x99), (0xAA, 0xBB, 0xCC)]
        await drv.send(a)
        await drv.send(b)
        await drv.send(c)
        frames = await task
        assert frames[0] == a, frames[0]
        assert frames[1] == b + [a[2]], frames[1]
        assert frames[2] == c[:3], frames[2]
        assert chain.overflow == [0, 0, 24], chain.overflow


@cocotb.test()
async def test_ws2812_hand_waveform(dut):
    """Hand-built pulses at 20 clocks/us (50 ns per clock) at the edges of every band: 0s high 250 and 550 ns,
    1s high 650 and 950 ns, periods of 650 and 1850 ns. G=0xA5 R=0x0F B=0xC3 must decode, and the frame must latch
    only once the line has been low for 50 us."""
    await start(dut)
    mhz = 20
    set_ = in_bit(dut, "drive", 4)
    set_(0)
    await ClockCycles(dut.clk, 3)
    chain = Ws2812Chain(dut.clk, out_bit(dut, "sense", 4), mhz, n=1)
    task = cocotb.start_soon(chain.serve(timeout_cycles=10_000))
    word = (0xA5 << 16) | (0x0F << 8) | 0xC3
    bits = [(word >> (23 - i)) & 1 for i in range(24)]
    for i, bit in enumerate(bits):
        high = (19 if i % 2 else 13) if bit else (11 if i % 2 else 5)
        period = 37 if i % 3 == 0 else max(13, high + 6)  # low >= 6 clocks = 300 ns
        set_(1)
        await ClockCycles(dut.clk, high, rising=False)
        set_(0)
        await ClockCycles(dut.clk, period - high, rising=False)
    # Already low for (period - high) clocks after the last bit; 50 us = 1000 clocks in all.
    await ClockCycles(dut.clk, 990 - (period - high), rising=False)
    assert chain.frames == [], "latched before 50 us of low"
    await ClockCycles(dut.clk, 20, rising=False)
    assert task.done(), "no latch after 50 us of low"
    assert chain.frames == [[(0x0F, 0xA5, 0xC3)]], chain.frames


@cocotb.test()
async def test_ws2812_rejects_bad_drivers(dut):
    """Each broken driver timing is caught by the chain, with the right reason."""
    await start(dut)
    cases = [
        (dict(t0h_ns=600), "ambiguous"),                   # a 0 in the gap between the bands
        (dict(t0h_ns=200), "neither a 0"),                 # a 0 too short
        (dict(t1h_ns=1000, period_ns=1500), "neither a 0"),  # a 1 too long
        (dict(period_ns=2500), "neither a bit gap"),       # bits too far apart
        (dict(reset_us=30), "neither a bit gap"),          # reset too short: the next frame looks like a long gap
        (dict(t1h_ns=800, period_ns=1050), "low for only"),  # 250 ns low after a 1
        # Period 600 ns with 300 ns high and 300 ns low: each part legal, the period is not. Only 0s can be sent
        # this way (a 1 needs 650 ns high), so this case sends black pixels.
        (dict(t0h_ns=300, period_ns=600), "bit period"),
    ]
    colours = [(0x80, 0x01, 0xFF), (0x00, 0xFF, 0x00)]
    for kw, reason in cases:
        drv, chain = await ws_setup(dut, 20, **kw)
        task = cocotb.start_soon(expect_error(chain.serve(timeout_cycles=20_000, frames=2)))
        black = reason == "bit period"
        await drv.send([(0, 0, 0)] * 2 if black else colours)
        await drv.send([(0, 0, 0)] if black else [(0x12, 0x34, 0x56)])
        await ClockCycles(dut.clk, 50)
        assert task.done(), kw
        msg = task.result()
        assert reason in msg, (kw, msg)
    # A frame that stops inside a pixel.
    drv, chain = await ws_setup(dut, 20)
    task = cocotb.start_soon(expect_error(chain.serve(timeout_cycles=20_000)))
    await drv.send_bits([1, 0] * 11 + [1])
    await drv.latch()
    await ClockCycles(dut.clk, 5)
    assert task.done()
    assert "pixel boundary" in task.result(), task.result()


@cocotb.test()
async def test_ws2812_wrong_byte_order_shows_wrong_colours(dut):
    """RGB on the wire instead of GRB is not a timing error, but the LEDs must show the wrong colours.
    (Positive control: the same pixels in GRB order pass in test_ws2812_frames.)"""
    await start(dut)
    drv, chain = await ws_setup(dut, 20, n=1, order="rgb")
    task = cocotb.start_soon(chain.serve(timeout_cycles=20_000))
    await drv.send([(0xFF, 0x10, 0x00)])
    frames = await task
    assert frames == [[(0x10, 0xFF, 0x00)]], frames


# ---------------------------------------------------------------- NEC infrared (held-out)
# The "design" drives drive[5]; the receiver watches sense[5]. 2 clocks per microsecond keeps frames short.

async def nec_setup(dut, us=2, active=1, **sender_kw):
    snd = NecSender(dut.clk, in_bit(dut, "drive", 5), us, active=active, **sender_kw)
    await ClockCycles(dut.clk, 3)  # let the sender's idle level reach the pin
    rcv = NecReceiver(dut.clk, out_bit(dut, "sense", 5), us, active=active)
    return snd, rcv


@cocotb.test()
async def test_nec_frames_and_repeat(dut):
    """Two frames and a repeat code decode in order, for an active-high and an active-low line."""
    await start(dut)
    for active in (1, 0):
        snd, rcv = await nec_setup(dut, active=active)
        task = cocotb.start_soon(rcv.serve(timeout_cycles=400_000, events=3))
        await snd.send(0x00, 0x45)
        await snd.send(0xA5, 0x0F)
        await snd.repeat()
        log = await task
        assert log == [("frame", [0x00, 0xFF, 0x45, 0xBA]), ("frame", [0xA5, 0x5A, 0x0F, 0xF0]), ("repeat",)], log


@cocotb.test()
async def test_nec_hand_waveform(dut):
    """Hand-built marks and spaces at the edges of every band decode to the intended bytes."""
    await start(dut)
    us = 2
    set_ = in_bit(dut, "drive", 5)
    set_(0)
    await ClockCycles(dut.clk, 3)
    rcv = NecReceiver(dut.clk, out_bit(dut, "sense", 5), us)
    task = cocotb.start_soon(rcv.serve(timeout_cycles=400_000, events=1))

    async def hold(v, t_us):
        set_(v)
        await ClockCycles(dut.clk, int(t_us * us), rising=False)

    data = [0x96, 0x69, 0xC3, 0x3C]
    await hold(1, 8100)          # leader mark at its minimum
    await hold(0, 4950)          # leader space at its maximum
    k = 0
    for byte in data:
        for i in range(8):
            await hold(1, 450 if k % 2 else 675)                      # bit marks at both edges
            if (byte >> i) & 1:
                await hold(0, 1350 if k % 3 else 2025)                # 1 spaces at both edges
            else:
                await hold(0, 450 if k % 3 else 675)                  # 0 spaces at both edges
            k += 1
    await hold(1, 562)           # stop mark
    await hold(0, 1000)
    assert await task == [("frame", data)]


@cocotb.test()
async def test_nec_rejects_bad_senders(dut):
    """Each broken sender timing is caught by the receiver, with the right reason."""
    await start(dut)
    cases = [
        (dict(bit_mark=350), "bit mark"),                 # bit marks too short
        (dict(space1=1000), "ambiguous"),                 # a 1 space in the gap between the bands
        (dict(space0=300), "neither a 0 nor a 1"),        # a 0 space too short
        (dict(space1=2600), "inside a frame"),            # a 1 space too long
        (dict(leader_mark=7000), "leader"),               # leader mark too short
        (dict(leader_space=3300), "after the leader"),    # leader space between repeat and frame
    ]
    for kw, reason in cases:
        snd, rcv = await nec_setup(dut, **kw)

        async def serve():
            try:
                await rcv.serve(timeout_cycles=400_000)
                return None
            except AssertionError as e:
                return str(e)

        task = cocotb.start_soon(serve())
        sender = cocotb.start_soon(snd.send(0x12, 0x34))
        err = await task
        sender.kill()
        in_bit(dut, "drive", 5)(0)
        await ClockCycles(dut.clk, 5)
        assert err is not None and reason in err, f"{kw}: expected '{reason}', got {err}"


# ---- PS/2 (R030 review: held-out model) ----

def ps2_setup(dut, us=2, **host_kw):
    clk_line, data_line = OpenDrainLine(dut.clk), OpenDrainLine(dut.clk)
    dev = Ps2Device(dut.clk, clk_line, data_line, us)
    host = Ps2Host(dut.clk, clk_line, data_line, us, **host_kw)
    return dev, host, clk_line, data_line


async def ps2_device_error(dev, coro):
    """Run the device while `coro` (a host action) runs; return the device's AssertionError text, or None."""

    async def serve():
        try:
            await dev.run()
            return None
        except AssertionError as e:
            return str(e)

    task = cocotb.start_soon(serve())
    host = cocotb.start_soon(coro)
    for _ in range(200):
        await ClockCycles(dev.clk, 1000)
        if task.done():
            break
    host.cancel()
    dev.stop()
    return await task


@cocotb.test()
async def test_ps2_parity(dut):
    assert odd_parity(0x00) == 1 and odd_parity(0x01) == 0 and odd_parity(0xFF) == 1 and odd_parity(0x1C) == 0


@cocotb.test()
async def test_ps2_transfers(dut):
    """Scan codes from the device; set-LEDs, echo and reset commands from the host, with the keyboard's replies;
    bit timing on the wire: 40 us half periods, DATA changing only in the middle of CLK high."""
    await start(dut)
    dev, host, cl, dl = ps2_setup(dut)
    task = cocotb.start_soon(dev.run())
    dev.send(0x1C, 0xF0, 0x1C)
    got = [await host.receive(timeout_cycles=50_000) for _ in range(3)]
    assert got == [0x1C, 0xF0, 0x1C], got
    assert await host.send(0xED)
    assert await host.receive(timeout_cycles=50_000) == 0xFA
    assert await host.send(0x02)
    assert await host.receive(timeout_cycles=50_000) == 0xFA
    assert dev.leds == 0x02
    assert await host.send(0xEE)
    assert await host.receive(timeout_cycles=50_000) == 0xEE
    assert await host.send(0xFF)
    assert [await host.receive(timeout_cycles=50_000) for _ in range(2)] == [0xFA, 0xAA]
    assert [e for e in dev.log if e[0] == "rx"] == [("rx", 0xED), ("rx", 0x02), ("rx", 0xEE), ("rx", 0xFF)]
    # one more byte, recording the wire: CLK lows and highs are 80 clocks (40 us at 2 clocks/us), DATA moves only
    # while CLK is high, 40 clocks after it rose
    dev.send(0xA5)
    trace = []
    for _ in range(2000):
        await FallingEdge(dut.clk)
        trace.append((cl.level(), dl.level()))
    dev.stop()
    await task
    runs, cur, n = [], trace[0][0], 0
    for c, _ in trace:
        if c == cur:
            n += 1
        else:
            runs.append((cur, n))
            cur, n = c, 1
    lows = [n for c, n in runs if c == 0]
    assert len(lows) == 11 and all(n == 80 for n in lows), runs
    for i in range(1, len(trace)):
        if trace[i][1] != trace[i - 1][1]:
            assert trace[i][0] == 1 and trace[i - 1][0] == 1, f"DATA changed next to a CLK low at clock {i}"


@cocotb.test()
async def test_ps2_inhibit_and_retry(dut):
    """A host holding CLK low keeps the device quiet; holding it low in the middle of a byte aborts it, and the
    device sends the whole byte again once CLK is released (logged once as sent)."""
    await start(dut)
    dev, host, cl, dl = ps2_setup(dut)
    cl.pull("host", 1)  # inhibited from the start
    task = cocotb.start_soon(dev.run())
    dev.send(0x5A)
    await ClockCycles(dut.clk, 2000)
    assert dl.level() == 1 and not dev.log, "the device sent while inhibited"
    cl.pull("host", 0)
    # wait for the 4th falling edge of the frame, then inhibit
    edges, prev = 0, 1
    while edges < 4:
        await FallingEdge(dut.clk)
        c = cl.level()
        edges += prev == 1 and c == 0
        prev = c
    await ClockCycles(dut.clk, 100)  # inside the high phase after the 4th low
    await host.inhibit(300)
    assert await host.receive(timeout_cycles=50_000) == 0x5A
    dev.stop()
    await task
    assert ("abort", 3) in dev.log or ("abort", 4) in dev.log, dev.log
    assert [e for e in dev.log if e[0] == "tx"] == [("tx", 0x5A)], dev.log


@cocotb.test()
async def test_ps2_rejects_bad_hosts(dut):
    """Each broken host is caught by the device, with the right reason (L7)."""
    await start(dut)
    cases = [
        (dict(rts_us=60), "request-to-send"),
        (dict(late_data=True), "changed DATA while CLK was high"),
        (dict(parity_error=True), "parity error"),
        (dict(keep_data_low=True), "stop bit 0"),
    ]
    for kw, reason in cases:
        dev, host, cl, dl = ps2_setup(dut, **kw)
        err = await ps2_device_error(dev, host.send(0xED, timeout_cycles=20_000))
        cl.pull("host", 0)
        dl.pull("host", 0)
        assert err is not None and reason in err, f"{kw}: expected '{reason}', got {err}"
    # DATA pulled low with CLK high, without a request-to-send
    dev, host, cl, dl = ps2_setup(dut)

    async def bad():
        await ClockCycles(dut.clk, 10)
        dl.pull("host", 1)

    err = await ps2_device_error(dev, bad())
    assert err is not None and "outside a frame" in err, err


@cocotb.test()
async def test_ps2_late_answer(dut):
    """R084: a device that polls for a request-to-send late (answer_us = 10 ms, the spec's longest poll) still takes
    the command, its first clock coming 10 ms after the host released CLK; a host that gives up the request-to-send
    state (releases DATA) before the device answers is caught with the reason (L7); a poll over 10 ms is refused."""
    await start(dut)
    clk_line, data_line = OpenDrainLine(dut.clk), OpenDrainLine(dut.clk)
    dev = Ps2Device(dut.clk, clk_line, data_line, 2, answer_us=10_000)
    host = Ps2Host(dut.clk, clk_line, data_line, 2)
    task = cocotb.start_soon(dev.run())
    sent = cocotb.start_soon(host.send(0xEE))
    released = first_fall = None
    prev, n = 1, 0
    while first_fall is None:
        await FallingEdge(dut.clk)
        n += 1
        c = clk_line.level()
        if prev == 0 and c == 1 and released is None:
            released = n
        if prev == 1 and c == 0 and released is not None:
            first_fall = n
        prev = c
    assert await sent
    assert await host.receive(timeout_cycles=50_000) == 0xEE
    dev.stop()
    await task
    assert 20_000 <= first_fall - released <= 20_010, (released, first_fall)
    # a host that releases DATA 1 ms into the wait
    clk_line, data_line = OpenDrainLine(dut.clk), OpenDrainLine(dut.clk)
    dev = Ps2Device(dut.clk, clk_line, data_line, 2, answer_us=10_000)

    async def bad():
        clk_line.pull("host", 1)
        await ClockCycles(dut.clk, 220)
        data_line.pull("host", 1)
        await ClockCycles(dut.clk, 10)
        clk_line.pull("host", 0)
        await ClockCycles(dut.clk, 2000)
        data_line.pull("host", 0)

    err = await ps2_device_error(dev, bad())
    assert err is not None and "left the request-to-send state" in err, err
    try:
        Ps2Device(dut.clk, clk_line, data_line, 2, answer_us=10_001)
        refused = False
    except AssertionError:
        refused = True
    assert refused, "a poll over 10 ms was accepted"


# ---- Manchester (R036 review: held-out model) ----

async def manchester_pair(dut, cpb_src, cpb_sink=40, **src_kw):
    in_bit(dut, "drive", 6)(0)
    await ClockCycles(dut.clk, 3)
    src = ManchesterSource(dut.clk, in_bit(dut, "drive", 6), cpb_src, **src_kw)
    await ClockCycles(dut.clk, 3)
    sink = ManchesterSink(dut.clk, out_bit(dut, "sense", 6), cpb_sink)
    return src, sink


@cocotb.test()
async def test_manchester_loopback(dut):
    """Frames at 40 and 37 clocks per bit decode exactly, including runs of equal bits (boundary edges) and a last
    bit of 1 and of 0; senders 3 % slow and 3 % fast also decode (the sink re-times on every mid-bit edge)."""
    await start(dut)
    frames = [[0x00, 0xFF, 0xA5], [0x3C], [0x80, 0x01]]
    for cpb_src, cpb_sink in ((40, 40), (37, 37), (41.2, 40), (38.8, 40)):
        src, sink = await manchester_pair(dut, cpb_src, cpb_sink)
        for f in frames:
            rx = cocotb.start_soon(sink.receive(timeout_cycles=1000))
            await src.send(f)
            assert await rx == f, f"cpb {cpb_src}/{cpb_sink}: {f}"


@cocotb.test()
async def test_manchester_wire_timing(dut):
    """On the wire, a frame of 0x00 is a start bit and 8 zeros: the start bit's mid-bit rise, a whole bit to the first
    0's mid-bit fall (a 1 then a 0 need no boundary edge), then an edge every half bit."""
    await start(dut)
    src, sink = await manchester_pair(dut, 40)
    levels = []

    async def rec():
        for _ in range(500):
            await FallingEdge(dut.clk)
            levels.append(out_bit(dut, "sense", 6)())

    r = cocotb.start_soon(rec())
    await src.send([0x00], idle_bits=0)
    await r
    edges = [i for i in range(1, len(levels)) if levels[i] != levels[i - 1]]
    gaps = [b - a for a, b in zip(edges, edges[1:])]
    assert gaps == [40] + [20] * 14, f"edge gaps {gaps}"


async def manchester_error(dut, coro_src, sink, timeout=2000):
    async def serve():
        try:
            await sink.receive(timeout_cycles=timeout)
            return None
        except AssertionError as e:
            return str(e)

    task = cocotb.start_soon(serve())
    snd = cocotb.start_soon(coro_src)
    err = await task
    snd.cancel()
    return err


@cocotb.test()
async def test_manchester_rejects_bad_senders(dut):
    """Each broken sender is caught with the right reason (L7): a mid-bit edge 10 clocks early (a quarter bit: outside
    both windows), one 10 clocks late (seen as a missing edge, since the line is still high when the window closes), a
    frame of 12 data bits, a sender 15 % slow, and a line left high for 2.5 bits."""
    await start(dut)
    cases = [
        (dict(skew=(3, -10)), 40, "from the mid-bit time"),
        (dict(skew=(3, 10)), 40, "missing mid-bit edge"),     # bit 3 is a 0 of 0x5A: high until its mid-bit edge
        (dict(extra_bits=[1, 0, 1, 1]), 40, "not whole bytes"),
        (dict(), 46, "from the mid-bit time"),
    ]
    for kw, cpb_src, reason in cases:
        src, sink = await manchester_pair(dut, cpb_src, 40, **kw)
        err = await manchester_error(dut, src.send([0x5A, 0xC3]), sink)
        in_bit(dut, "drive", 6)(0)
        await ClockCycles(dut.clk, 200)
        assert err is not None and reason in err, f"{kw} cpb {cpb_src}: expected '{reason}', got {err}"
    src, sink = await manchester_pair(dut, 40)
    line = in_bit(dut, "drive", 6)

    async def stuck_high():
        line(1)
        await ClockCycles(dut.clk, 100)
        line(0)

    err = await manchester_error(dut, stuck_high(), sink)
    assert err is not None and "line left high" in err, err


# ---- SWD (R042 review: held-out model) ----

IDCODE = 0x2BA01477


async def swd_setup(dut, hold=1, out_delay=0, half=4, **host_kw):
    line = SwdLine(dut.clk)
    host = SwdHost(dut.clk, in_bit(dut, "drive", 7), line, half=half, **host_kw)
    await ClockCycles(dut.clk, 3)
    tgt = SwdTarget(dut.clk, out_bit(dut, "sense", 7), line, idcode=IDCODE, hold=hold, out_delay=out_delay)
    return host, tgt, line


async def swd_session(tgt, coro):
    """Run the target while `coro` (host actions) runs; return (coro's result, the target's AssertionError text or
    None). A target error ends the session at once."""

    async def serve():
        try:
            await tgt.run()
            return None
        except AssertionError as e:
            return str(e)

    task = cocotb.start_soon(serve())
    h = cocotb.start_soon(coro)
    while not h.done() and not task.done():
        await ClockCycles(tgt.clk, 10)
    if not h.done():
        h.cancel()
        return None, await task
    res = await h
    tgt.stop()
    return res, await task


@cocotb.test()
async def test_swd_parity(dut):
    assert swd_parity(0) == 0 and swd_parity(1) == 1 and swd_parity(0x50000000) == 0 and swd_parity(IDCODE) == 0


@cocotb.test()
async def test_swd_transfers(dut):
    """Line reset, DPIDR, power-up request and its acknowledge in CTRL/STAT, SELECT, an AP write, a posted AP read
    (returns the previous AP read, 0) and RDBUFF (returns the AP register); the target logs each transaction."""
    await start(dut)
    host, tgt, line = await swd_setup(dut)

    async def script():
        await host.line_reset()
        out = [await host.transfer(0, 1, 0x0),
               await host.transfer(0, 0, 0x4, 0x50000000),
               await host.transfer(0, 1, 0x4),
               await host.transfer(0, 0, 0x8, 0x00000010),
               await host.transfer(1, 0, 0x4, 0xDEADBEEF),
               await host.transfer(1, 1, 0x4),
               await host.transfer(0, 1, 0xC)]
        await host.idle(2)
        return out

    got, err = await swd_session(tgt, script())
    assert err is None, err
    assert got == [(OK, IDCODE), (OK, None), (OK, 0xF0000000), (OK, None), (OK, None), (OK, 0), (OK, 0xDEADBEEF)], got
    assert tgt.line_resets == 1 and tgt.ap == {(0x10, 0x4): 0xDEADBEEF}
    assert tgt.log[0] == (1, 0, 0x0, IDCODE, OK) and tgt.log[4] == (0, 1, 0x4, 0xDEADBEEF, OK), tgt.log


@cocotb.test()
async def test_swd_wait_and_fault(dut):
    """WAIT twice, then the host's retry succeeds and the write lands once; a FAULT is sticky (AP reads and a SELECT
    write get FAULT, CTRL/STAT shows STICKYERR) until ABORT with STKERRCLR clears it."""
    await start(dut)
    host, tgt, line = await swd_setup(dut)

    async def script():
        await host.line_reset()
        out = [await host.transfer(0, 1, 0x0)]
        tgt.acks[:] = [WAIT, WAIT]
        out.append(await host.retry(1, 0, 0x0, 0x1234))
        tgt.acks[:] = [FAULT]
        out += [await host.transfer(1, 1, 0x0), await host.transfer(1, 1, 0x0), await host.transfer(0, 1, 0x4),
                await host.transfer(0, 0, 0x8, 0x0), await host.transfer(0, 0, 0x0, 0x4),
                await host.transfer(1, 1, 0x0), await host.transfer(0, 1, 0xC)]
        return out

    got, err = await swd_session(tgt, script())
    assert err is None, err
    assert got == [(OK, IDCODE), (OK, None, 2), (FAULT, None), (FAULT, None), (OK, 0x20), (FAULT, None), (OK, None),
                   (OK, 0), (OK, 0x1234)], got
    assert [e for e in tgt.log if e[1] == 1 and e[0] == 0] == [(0, 1, 0, None, WAIT), (0, 1, 0, None, WAIT),
                                                               (0, 1, 0, 0x1234, OK)], tgt.log


@cocotb.test()
async def test_swd_wire_timing(dut):
    """Hand-checked wire: after a line reset (56 cycles of 1, 2 of 0), a DPIDR read is the request 0xA5 (1 0 1 0 0 1
    0 1) from the host, a turnaround with nobody driving (the pull-up reads 1), ACK 1 0 0 and IDCODE LSB first with
    its parity from the target, and a turnaround; a write of 0x50000000 to CTRL/STAT is the request 1 0 0 1 0 1 0 1,
    turnaround, ACK, turnaround, then 32 bits and parity 0 from the host. 150 SWCLK cycles of 4 + 4 clocks."""
    await start(dut)
    host, tgt, line = await swd_setup(dut)
    rec = []
    clk = out_bit(dut, "sense", 7)

    async def record():
        while True:
            await FallingEdge(dut.clk)
            rec.append((clk(), line.level(), line.host_oe(), line.target_oe()))

    r = cocotb.start_soon(record())

    async def script():
        await host.line_reset()
        await host.transfer(0, 1, 0x0)
        await host.transfer(0, 0, 0x4, 0x50000000)

    _, err = await swd_session(tgt, script())
    r.cancel()
    assert err is None, err
    rises = [i for i in range(1, len(rec)) if rec[i][0] and not rec[i - 1][0]]
    assert len(rises) == 150 and all(b - a == 8 for a, b in zip(rises, rises[1:])), (len(rises), rises[:3])
    edges = [rec[i - 1][1:] for i in rises]  # (level, host drives, target drives) just before each rising edge
    H, T, N = (1, 0), (0, 1), (0, 0)
    want = [(1, *H)] * 56 + [(0, *H)] * 2
    want += [(b, *H) for b in (1, 0, 1, 0, 0, 1, 0, 1)] + [(1, *N)] + [(b, *T) for b in (1, 0, 0)]
    want += [((IDCODE >> i) & 1, *T) for i in range(32)] + [(swd_parity(IDCODE), *T), (1, *N)]
    want += [(b, *H) for b in (1, 0, 0, 1, 0, 1, 0, 1)] + [(1, *N)] + [(b, *T) for b in (1, 0, 0)] + [(1, *N)]
    want += [((0x50000000 >> i) & 1, *H) for i in range(32)] + [(0, *H)]
    assert edges == want, next((k, edges[k], want[k]) for k in range(len(want)) if edges[k] != want[k])


@cocotb.test()
async def test_swd_rejects_bad_hosts(dut):
    """Each broken host is caught by the target with the right reason (L7); a host that skips the line reset gets no
    reply (ACK 1 1 1 from the pull-up) and the target logs nothing."""
    await start(dut)

    async def dpidr_then(host, apndp=0, rnw=1, addr=0, data=0, skip_idr=False):
        await host.line_reset()
        if not skip_idr:
            await host.transfer(0, 1, 0x0)
        return await host.transfer(apndp, rnw, addr, data)

    cases = [
        (dict(bad_req_parity=True), dict(), "request parity error"),
        (dict(), dict(addr=0x4, skip_idr=True), "must read DPIDR"),
        (dict(no_turnaround=True), dict(), "contention"),
        (dict(bad_data_parity=True), dict(rnw=0, addr=0x8, data=0x1), "write data parity error"),
        (dict(glitch_cycle=59, hold=2), dict(skip_idr=True), "hold"),  # cycle 59 is the request's APnDP bit
    ]
    for host_kw, kw, reason in cases:
        hold = host_kw.pop("hold", 1)
        host, tgt, line = await swd_setup(dut, hold=hold, **host_kw)
        _, err = await swd_session(tgt, dpidr_then(host, **kw))
        line.target(0)
        line.host(0)
        assert err is not None and reason in err, f"{host_kw} {kw}: expected '{reason}', got {err}"
    host, tgt, line = await swd_setup(dut)
    got, err = await swd_session(tgt, host.transfer(0, 1, 0x0))
    assert err is None and got == (7, None) and tgt.log == [], (got, err, tgt.log)


async def swd_target_edges(dut, out_delay, half=4):
    """A DPIDR read after a line reset; returns (read result, target error, clocks from each SWCLK rise to each change
    of the target's drive or level while it drives)."""
    host, tgt, line = await swd_setup(dut, out_delay=out_delay, half=half)
    rec = []
    clk = out_bit(dut, "sense", 7)

    async def record():
        while True:
            await FallingEdge(dut.clk)
            rec.append((clk(), line.target_oe(), line.level() if line.target_oe() else None))

    r = cocotb.start_soon(record())

    async def script():
        await host.line_reset()
        return await host.transfer(0, 1, 0x0)

    got, err = await swd_session(tgt, script())
    r.cancel()
    line.target(0)
    line.host(0)
    rises = [i for i in range(1, len(rec)) if rec[i][0] and not rec[i - 1][0]]
    changes = [i for i in range(1, len(rec)) if rec[i][1:] != rec[i - 1][1:]]
    lags = sorted({i - max(r for r in rises if r < i) for i in changes})
    return got, err, lags


@cocotb.test()
async def test_swd_output_delay(dut):
    """R057 (C21): `out_delay` moves every target drive and release exactly that many clocks later after the SWCLK
    rise; with 1 clock a host with 4-clock phases still reads DPIDR, and with a delay of a whole SWCLK cycle (8 clocks)
    the host's read goes wrong (the option can make a host fail, L7). A delay of 5 still passes: this host reads just
    before its next rise, 8 clocks after the target saw the last one."""
    await start(dut)
    got0, err0, lag0 = await swd_target_edges(dut, 0)
    got1, err1, lag1 = await swd_target_edges(dut, 1)
    assert err0 is None and err1 is None and got0 == got1 == (OK, IDCODE), (got0, got1, err0, err1)
    assert len(lag0) == 1 and lag1 == [lag0[0] + 1], (lag0, lag1)
    got5, err5, _ = await swd_target_edges(dut, 5)
    assert err5 is None and got5 == (OK, IDCODE), (got5, err5)
    got8, err8, _ = await swd_target_edges(dut, 8)
    assert got8 != (OK, IDCODE) or err8 is not None, (got8, err8)


# ---- JTAG (R048 review: held-out model) ----

JTAG_ID = 0x4BA00477


async def jtag_setup(dut, hold=1, min_half=2, half=4, out_delay=0, **host_kw):
    """Host on drive[2:0] (TCK, TMS, TDI) seen by the target on sense[2:0]; TDO from the target on drive[3]."""
    host = JtagHost(dut.clk, in_bit(dut, "drive", 0), in_bit(dut, "drive", 1), in_bit(dut, "drive", 2),
                    out_bit(dut, "sense", 3), half=half, **host_kw)
    await ClockCycles(dut.clk, 3)
    tgt = JtagTarget(dut.clk, out_bit(dut, "sense", 0), out_bit(dut, "sense", 1), out_bit(dut, "sense", 2),
                     in_bit(dut, "drive", 3), idcode=JTAG_ID, hold=hold, min_half=min_half, out_delay=out_delay)
    await ClockCycles(dut.clk, 2)
    return host, tgt


@cocotb.test()
async def test_jtag_idcode_and_bypass(dut):
    """After Test-Logic-Reset IDCODE is selected: a 32-bit DR scan reads it; an IR scan shows the capture pattern
    0b0001 on TDO; through BYPASS (1 bit, captures 0) a 4-bit DR scan comes back delayed by one bit."""
    await start(dut)
    host, tgt = await jtag_setup(dut)

    async def script():
        await host.reset()
        return [await host.shift_dr(0, 32), await host.shift_ir(BYPASS_IR), await host.shift_dr(0b1011, 4)]

    got, err = await swd_session(tgt, script())
    assert err is None, err
    assert got == [JTAG_ID, 0b0001, 0b0110], [hex(g) for g in got]
    assert tgt.log == [("dr", IDCODE_IR, 32, 0), ("ir", BYPASS_IR), ("dr", BYPASS_IR, 4, 1)], tgt.log


@cocotb.test()
async def test_jtag_user_register_and_pause(dut):
    """USER is a 32-bit read/write register: a scan returns the old value and stores the new one, also when the scan
    passes through Pause-DR halfway; five TMS = 1 cycles reset the TAP from Run-Test/Idle and select IDCODE again."""
    await start(dut)
    host, tgt = await jtag_setup(dut)

    async def script():
        await host.reset()
        await host.shift_ir(USER_IR)
        out = [await host.shift_dr(0xCAFEF00D, 32), await host.shift_dr(0x12345678, 32, pause_at=16)]
        await host.reset()
        out.append(await host.shift_dr(0, 32))
        return out

    got, err = await swd_session(tgt, script())
    assert err is None, err
    assert got == [0, 0xCAFEF00D, JTAG_ID], [hex(g) for g in got]
    assert tgt.user == 0x12345678
    assert tgt.log == [("ir", USER_IR), ("dr", USER_IR, 32, 0xCAFEF00D), ("dr", USER_IR, 32, 0x12345678), ("tlr",),
                       ("dr", IDCODE_IR, 32, 0)], tgt.log
    assert "PauseDR" in tgt.states and "Ex2DR" in tgt.states


@cocotb.test()
async def test_jtag_wire_timing(dut):
    """Hand-checked wire: Test-Logic-Reset then an IR scan of USER passes exactly TLR x5, RTI, SelDR, SelIR, CapIR,
    ShIR x4, Ex1IR, UpdIR, RTI (16 TCK rises, 8 clocks apart); TDO shows 1 0 0 0 before the 4 shifting rises and
    changes only in the clock after TCK falls."""
    await start(dut)
    host, tgt = await jtag_setup(dut)
    rec = []
    tck, tdo = out_bit(dut, "sense", 0), out_bit(dut, "sense", 3)

    async def record():
        while True:
            await FallingEdge(dut.clk)
            rec.append((tck(), tdo()))

    r = cocotb.start_soon(record())

    async def script():
        await host.reset()
        return await host.shift_ir(USER_IR)

    got, err = await swd_session(tgt, script())
    r.cancel()
    assert err is None and got == 0b0001, (err, got)
    assert tgt.states == ["TLR"] * 5 + ["RTI", "SelDR", "SelIR", "CapIR", "ShIR", "ShIR", "ShIR", "ShIR", "Ex1IR",
                                        "UpdIR", "RTI"], tgt.states
    rises = [i for i in range(1, len(rec)) if rec[i][0] and not rec[i - 1][0]]
    assert len(rises) == 16 and all(b - a == 8 for a, b in zip(rises, rises[1:])), rises
    assert [rec[i - 1][1] for i in rises[10:14]] == [1, 0, 0, 0], [rec[i - 1][1] for i in rises]
    falls = {i for i in range(1, len(rec)) if not rec[i][0] and rec[i - 1][0]}
    changes = [i for i in range(1, len(rec)) if rec[i][1] != rec[i - 1][1]]
    assert changes and all(i - 1 in falls for i in changes), (changes, sorted(falls))


@cocotb.test()
async def test_jtag_rejects_bad_hosts(dut):
    """Each broken host is caught with the right reason (L7): TDI inverted 1 clock after TCK rises (hold; hold = 2
    because a 1-clock check races the partner model in the loopback, as for SWD), TDI changed together with TCK's rise
    (setup), TCK phases of 2 clocks against a 3-clock minimum. A host that sends an IR scan's last bit with TMS = 0
    shifts 5 bits, and the target's log shows the wrong instruction (0b0101, not USER)."""
    await start(dut)
    cases = [(dict(glitch_cycle=10, hold=2), "hold"), (dict(setup_cycle=11), "setup"),
             (dict(half=2, min_half=3), "minimum")]
    for kw, reason in cases:
        host, tgt = await jtag_setup(dut, **kw)

        async def script():
            await host.reset()
            await host.shift_ir(USER_IR)

        _, err = await swd_session(tgt, script())
        assert err is not None and reason in err, f"{kw}: expected '{reason}', got {err}"
    host, tgt = await jtag_setup(dut, no_exit_tms=True)

    async def script():
        await host.reset()
        await host.shift_ir(USER_IR)

    _, err = await swd_session(tgt, script())
    assert err is None and tgt.log == [("ir", 0b0101)], (err, tgt.log)


@cocotb.test()
async def test_jtag_output_delay(dut):
    """R057 (C21): `out_delay` = 1 moves every TDO change exactly 1 clock later after TCK falls, and a host with
    4-clock phases still reads IDCODE; with a delay of 4 (the whole low phase) the host reads it wrong (L7)."""
    await start(dut)
    tck, tdo = out_bit(dut, "sense", 0), out_bit(dut, "sense", 3)
    results = {}
    for d in (0, 1, 4):
        host, tgt = await jtag_setup(dut, out_delay=d)
        rec = []

        async def record():
            while True:
                await FallingEdge(dut.clk)
                rec.append((tck(), tdo()))

        r = cocotb.start_soon(record())

        async def script():
            await host.reset()
            return await host.shift_dr(0, 32)

        got, err = await swd_session(tgt, script())
        r.cancel()
        assert err is None, err
        falls = [i for i in range(1, len(rec)) if not rec[i][0] and rec[i - 1][0]]
        changes = [i for i in range(1, len(rec)) if rec[i][1] != rec[i - 1][1]]
        results[d] = (got, sorted({i - max(f for f in falls if f < i) for i in changes}))
    assert results[0][0] == results[1][0] == JTAG_ID, results
    assert len(results[0][1]) == 1 and results[1][1] == [results[0][1][0] + 1], results
    assert results[4][0] != JTAG_ID, results


# ---- DMX512 (R054 review: held-out model) ----

async def dmx_record(dut, coro_fn, cpb=240, **mon_kw):
    """Sender on drive[4], monitor on sense[4]; runs coro_fn(sender), then 3000 clocks of mark; returns the monitor."""
    mon = DmxMonitor(dut.clk, out_bit(dut, "sense", 4), **mon_kw)
    snd = DmxSender(dut.clk, in_bit(dut, "drive", 4), cpb=cpb)
    await ClockCycles(dut.clk, 3)
    task = cocotb.start_soon(mon.run())
    await coro_fn(snd)
    await snd.idle(50)
    mon.stop()
    await task
    return mon


@cocotb.test()
async def test_dmx_packets(dut):
    """Two packets (start code 0x00 and 8 levels; start code 0xCC and 3 levels with 20 us between slots and a 200 us
    break) decode exactly at 250 kbaud (240 clocks per bit at 60 clocks per us)."""
    await start(dut)
    a = [0x00, 0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80, 0x7E, 0x3C]
    b = [0xCC, 0x12, 0x34, 0x56]

    async def go(snd):
        await snd.idle(20)
        await snd.send_packet(a)
        await snd.idle(30)
        await snd.send_packet(b, break_us=200, mtbs_us=20)

    mon = await dmx_record(dut, go)
    assert mon.packets() == [a, b], mon.packets()


@cocotb.test()
async def test_dmx_wire_timing(dut):
    """Hand-checked wire: a 100 us break is 6000 clocks low, a 12 us mark after break 720 high, slot 0x00 is 9 bits low
    (2160 clocks) and 2 stop bits high (480), then slot 0x01 is 1 low bit (240), 1 high (240), 7 low (1680), then
    the stop bits and the trailing mark (480 + 50 us = 3480 high)."""
    await start(dut)

    async def go(snd):
        await snd.idle(5)
        await snd.send_packet([0x00, 0x01])

    mon = await dmx_record(dut, go)
    runs = []
    for v in mon.samples:
        if runs and runs[-1][0] == v:
            runs[-1][1] += 1
        else:
            runs.append([v, 1])
    assert [tuple(r) for r in runs[1:-1]] == [(0, 6000), (1, 720), (0, 2160), (1, 480), (0, 240), (1, 240),
                                              (0, 1680)], runs
    assert runs[-1] == [1, 3480], runs[-1]
    assert mon.packets() == [[0x00, 0x01]]


@cocotb.test()
async def test_dmx_rate_tolerance(dut):
    """Senders 1.5 % slow and fast decode; 3.5 % slow and fast are rejected as off the bit grid (the spec's +-2 %).
    No slot has 9 low bits here: a slow 0x00 is rejected earlier, by the low-length check."""
    await start(dut)
    slots = [0x55, 0xFF, 0xA5, 0x0F]
    for cpb, ok in ((240 * 1.015, True), (240 * 0.985, True), (240 * 1.035, False), (240 * 0.965, False)):
        async def go(snd):
            await snd.idle(5)
            await snd.send_packet(slots)

        mon = await dmx_record(dut, go, cpb=cpb)
        try:
            got, err = mon.packets(), None
        except AssertionError as e:
            got, err = None, str(e)
        if ok:
            assert err is None and got == [slots], (cpb, err, got)
        else:
            assert err and "bit grid" in err, (cpb, err, got)


@cocotb.test()
async def test_dmx_rejects_bad_senders(dut):
    """Each broken transmitter is caught with the right reason (L7): an 80 us break, a 6 us mark after break, one stop
    bit, and slots sent without any break."""
    await start(dut)
    cases = [(dict(break_us=80), "shorter than a break"), (dict(mab_us=6), "mark after break"),
             (dict(stop_bits=1), "stop bits"), (dict(no_break=True), "before the first break")]
    for kw, reason in cases:
        async def go(snd):
            await snd.idle(5)
            await snd.send_packet([0x00, 0x00, 0x42], **kw)

        mon = await dmx_record(dut, go)
        try:
            mon.packets()
            err = None
        except AssertionError as e:
            err = str(e)
        assert err and reason in err, f"{kw}: expected '{reason}', got {err}"


# ---------------------------------------------------------------- CAN 2.0A

def crc15_by_division(bits) -> int:
    """CAN CRC-15 written independently of the model: the remainder of (message * x^15) / (x^15 + 0x4599)."""
    m = int("".join(map(str, bits)), 2) << 15
    g = (1 << 15) | 0x4599
    for i in range(m.bit_length() - 1, 14, -1):
        if (m >> i) & 1:
            m ^= g << (i - 15)
    return m


async def can_record(dut, coro_fn, cpb=48, **kw):
    """TX on drive[0] -> sense[0]; the receiver's resolved bus on drive[1] -> sense[1] (the sender's RX)."""
    rcv = CanReceiver(dut.clk, out_bit(dut, "sense", 0), in_bit(dut, "drive", 1), cpb=cpb, **kw)
    snd = CanSender(dut.clk, in_bit(dut, "drive", 0), out_bit(dut, "sense", 1), cpb=cpb)
    task = cocotb.start_soon(rcv.run())
    await snd.idle(12)
    result = await coro_fn(snd)
    await snd.idle(5)
    rcv.stop()
    await task
    return rcv, result


@cocotb.test()
async def test_can_crc_two_ways(dut):
    """The model's shift-register CRC equals plain polynomial division on 300 random frames, and the all-zero frame's
    CRC is 0 (a zero message leaves a zero remainder)."""
    rng = random.Random(7)
    for _ in range(300):
        rtr = rng.random() < 0.2
        bits = can_frame_bits(rng.randrange(2048), [rng.randrange(256) for _ in range(rng.randrange(9))], rtr=rtr)
        assert can_crc15(bits) == crc15_by_division(bits)
    assert can_crc15(can_frame_bits(0, [])) == 0


@cocotb.test()
async def test_can_frames(dut):
    """Frames with DLC 0 to 8, a remote frame, all-zero and all-one data (heavy stuffing) decode exactly, each ACKed
    by the receiver and seen as ACKed by the sender; 3 bits of intermission between frames are enough."""
    await start(dut)
    frames = [(0x123, [0xDE, 0xAD]), (0x7FF, []), (0x000, [0x00] * 8), (0x555, [0xFF] * 8),
              (0x2AA, [0x01, 0x80, 0x7E]), (0x009, [])]

    async def go(snd):
        acks = []
        for ident, data in frames:
            acks.append(await snd.send(ident, data))
            await snd.idle(3)
        acks.append(await snd.send(0x456, rtr=True, dlc=4))
        return acks

    rcv, acks = await can_record(dut, go)
    assert rcv.frames() == [(i, 0, len(d), d) for i, d in frames] + [(0x456, 1, 4, [])], rcv.frames()
    assert acks == [True] * 7 and rcv.acked == [True] * 7, (acks, rcv.acked)


@cocotb.test()
async def test_can_wire_timing(dut):
    """Hand-checked wire at 480 clocks per bit (125 kbit/s at 60 MHz). ID 0, DLC 0: SOF and 18 dominant bits, then a
    CRC of 0, so 34 dominant bits stuffed as 6 x (5 dominant, 1 recessive) + 4 dominant; then the CRC delimiter
    (recessive), the ACK slot driven dominant by the receiver, and the recessive ACK delimiter, EOF and idle."""
    await start(dut)
    cpb = 480

    async def go(snd):
        return await snd.send(0x000)

    rcv, acked = await can_record(dut, go, cpb=cpb)
    runs = []
    for v in rcv.samples:
        if runs and runs[-1][0] == v:
            runs[-1][1] += 1
        else:
            runs.append([v, 1])
    want = [(0, 5 * cpb), (1, cpb)] * 6 + [(0, 4 * cpb), (1, cpb), (0, cpb)]
    assert [tuple(r) for r in runs[1:len(want) + 1]] == want, runs[:20]
    assert runs[len(want) + 1][0] == 1 and len(runs) == len(want) + 2, runs[-3:]
    assert acked and rcv.frames() == [(0, 0, 0, [])]


@cocotb.test()
async def test_can_stuff_after_crc(dut):
    """ID 0x009, DLC 0 has CRC 0x7C20, whose last 5 bits are dominant: a stuff bit (recessive) follows the last CRC
    bit, before the recessive CRC delimiter. The receiver accepts the frame and ACKs it. A sender that leaves that
    stuff bit out is one bit short: the receiver takes its CRC delimiter for the stuff bit and ACKs one bit late, in
    the sender's ACK delimiter, so the sender reads no ACK in its own slot. The receiver cannot tell this from a good
    frame, so a design's harness must check that the design itself saw the ACK."""
    await start(dut)
    body = can_frame_bits(0x009, [])
    crc = can_crc15(body)
    assert crc == crc15_by_division(body) == 0x7C20
    full = body + [(crc >> (14 - k)) & 1 for k in range(15)]
    wire = can_stuff(full)
    assert wire[-6:] == [0, 0, 0, 0, 0, 1] and len(wire) == len(can_stuff(full[:-1])) + 2

    async def go(snd):
        return await snd.send(0x009)

    rcv, acked = await can_record(dut, go)
    assert acked and rcv.frames() == [(0x009, 0, 0, [])]

    async def go_short(snd):
        return await snd.send(0x009, drop_last_stuff=True)

    rcv, acked = await can_record(dut, go_short)
    assert not acked and rcv.acked == [True], (acked, rcv.acked)


@cocotb.test()
async def test_can_rate_tolerance(dut):
    """Senders 1 % slow and fast decode (resync on recessive-to-dominant edges); 5 % slow and fast are rejected as
    off the bit grid."""
    await start(dut)
    for cpb, ok in ((48 * 1.01, True), (48 * 0.99, True), (48 * 1.05, False), (48 * 0.95, False)):
        rcv = CanReceiver(dut.clk, out_bit(dut, "sense", 0), in_bit(dut, "drive", 1), cpb=48)
        snd = CanSender(dut.clk, in_bit(dut, "drive", 0), out_bit(dut, "sense", 1), cpb=cpb)
        task = cocotb.start_soon(rcv.run())
        await snd.idle(12)
        await snd.send(0x3C5, [0xA5, 0x0F, 0xFF, 0x00])
        await snd.idle(15)
        rcv.stop()
        await task
        try:
            got, err = rcv.frames(), None
        except AssertionError as e:
            got, err = None, str(e)
        if ok:
            assert err is None and got == [(0x3C5, 0, 4, [0xA5, 0x0F, 0xFF, 0x00])], (cpb, err, got)
        else:
            assert err and "bit grid" in err, (cpb, err, got)


@cocotb.test()
async def test_can_rejects_bad_senders(dut):
    """Each broken transmitter is caught with the right reason (L7), and a frame with a wrong CRC is not ACKed:
    no stuffing, one CRC bit flipped, a dominant CRC delimiter, an extended frame's IDE bit; and a receiver with
    ACK off leaves the sender's ACK slot recessive."""
    await start(dut)
    cases = [(dict(stuffing=False), "stuff bit missing", None), (dict(crc_xor=0x0010), "CRC does not match", False),
             (dict(crc_delim=0), "CRC delimiter dominant", None)]
    for kw, reason, want_ack in cases:
        async def go(snd):
            return await snd.send(0x000, [0x00, 0x00], **kw)

        rcv, acked = await can_record(dut, go)
        try:
            rcv.frames()
            err = None
        except AssertionError as e:
            err = str(e)
        assert err and reason in err, f"{kw}: expected '{reason}', got {err}"
        if want_ack is not None:
            assert acked == want_ack, (kw, acked)

    rcv = CanReceiver(dut.clk, out_bit(dut, "sense", 0), in_bit(dut, "drive", 1), cpb=48)
    task = cocotb.start_soon(rcv.run())
    set_tx = in_bit(dut, "drive", 0)
    snd = CanSender(dut.clk, set_tx, out_bit(dut, "sense", 1), cpb=48)
    await snd.idle(12)
    # an extended frame starts like a base frame with IDE (bit 13) recessive
    for b in can_stuff([0] + [1, 0] * 5 + [1] + [1, 1]):
        set_tx(b)
        await ClockCycles(dut.clk, 48)
    await snd.idle(15)
    rcv.stop()
    await task
    assert rcv.errors and "IDE recessive" in rcv.errors[0], rcv.errors

    async def go(snd):
        return await snd.send(0x123, [0x42])

    rcv, acked = await can_record(dut, go, ack=False)
    assert not acked and rcv.frames() == [(0x123, 0, 1, [0x42])] and rcv.acked == [False]



# ---------------------------------------------------------------- MDIO (clause 22)

async def mdio_setup(dut, half=12, **kw):
    """MDC on drive[2] -> sense[2]; MDIO is a model line (station = host side, PHY = target side)."""
    await start(dut)
    line = MdioLine(dut.clk)
    phy = MdioPhy(dut.clk, out_bit(dut, "sense", 2), line, **kw)
    sta = MdioStation(dut.clk, in_bit(dut, "drive", 2), line, half=half)
    task = cocotb.start_soon(phy.run())
    await ClockCycles(dut.clk, 4)
    return line, phy, sta, task


async def mdio_done(phy, task, dut):
    await ClockCycles(dut.clk, 30)
    phy.stop()
    await task


@cocotb.test()
async def test_mdio_read_write(dut):
    """Writes reach the PHY's registers and read back; the PHY ID registers are read-only; an unknown register reads 0;
    a frame to another PHY address is ignored (its read sees the pull-up: 0xFFFF) and not logged."""
    line, phy, sta, task = await mdio_setup(dut)
    await sta.frame("write", 1, 4, 0x01E1)
    await sta.frame("write", 1, 2, 0xBEEF)                 # read-only: ignored
    assert await sta.frame("read", 1, 4) == 0x01E1
    assert await sta.frame("read", 1, 2) == 0x0022
    assert await sta.frame("read", 1, 3) == 0x1622
    assert await sta.frame("read", 1, 20) == 0x0000
    assert await sta.frame("read", 7, 0) == 0xFFFF         # nobody at address 7
    assert sta.ta1 == 1 and sta.ta2 == 1                    # no PHY: TA stays at the pull-up
    await mdio_done(phy, task, dut)
    assert phy.log == [("write", 4, 0x01E1), ("write", 2, 0xBEEF), ("read", 4, 0x01E1), ("read", 2, 0x0022),
                       ("read", 3, 0x1622), ("read", 20, 0)], phy.log


@cocotb.test()
async def test_mdio_wire_timing(dut):
    """Hand-checked wire, recorded at every MDC rise independently of both models: a read of register 2 at PHY 1 is
    32 ones, ST 0 1, OP 1 0, PHYAD 0 0 0 0 1, REGAD 0 0 0 1 0, TA Z (1) then 0, data 0x0022 MSB first, then idle 1;
    MDC is 12 clocks high and 12 low; the PHY drives only from just after the first TA rise to just after the last
    data rise."""
    line, phy, sta, task = await mdio_setup(dut)
    get_mdc = out_bit(dut, "sense", 2)
    seen, phy_drive, prev = [], [], 0
    stop = [False]

    async def rec():   # the level in the clock before each rise (the PHY may change it in the rise's own clock)
        nonlocal prev
        last = (line.level(), line.target_oe())
        while not stop[0]:
            await FallingEdge(dut.clk)
            c = get_mdc()
            if c and not prev:
                seen.append(last[0])
                phy_drive.append(last[1])
            prev, last = c, (line.level(), line.target_oe())

    r = cocotb.start_soon(rec())
    assert await sta.frame("read", 1, 2) == 0x0022
    stop[0] = True
    await r
    await mdio_done(phy, task, dut)
    want = [1] * 32 + [0, 1, 1, 0] + [0, 0, 0, 0, 1] + [0, 0, 0, 1, 0] + [1, 0] + [(0x0022 >> (15 - k)) & 1
                                                                                  for k in range(16)] + [1]
    assert seen == want, (seen, want)
    assert phy_drive == [0] * 47 + [1] * 17 + [0], phy_drive  # driven at TA bit 2 and the 16 data rises only


@cocotb.test()
async def test_mdio_rejects_bad_stations(dut):
    """Each broken station is caught with the right reason (L7): a preamble of 31 ones, a write TA of 0 0, MDC half
    periods of 8 clocks (minimum 10), and a station that keeps driving MDIO through a read's TA and data."""
    cases = [(dict(), dict(preamble=31), "write", "preamble of 31"), (dict(), dict(ta=(0, 0)), "write", "write TA"),
             (dict(half=8), dict(), "write", "minimum 10"), (dict(), dict(release=False), "read", "contention")]
    for setup_kw, frame_kw, op, reason in cases:
        line, phy, sta, task = await mdio_setup(dut, **setup_kw)

        async def guarded():
            try:
                await task
                return None
            except AssertionError as e:
                return str(e)

        g = cocotb.start_soon(guarded())
        await sta.frame(op, 1, 4, 0x1234, **frame_kw)
        await ClockCycles(dut.clk, 30)
        phy.stop()
        err = await g
        assert err and reason in err, f"{frame_kw or setup_kw}: expected '{reason}', got {err}"


@cocotb.test()
async def test_mdio_output_delay(dut):
    """With the PHY's outputs 3 clocks late (`out_delay`), a station sampling just before each rise still reads right;
    with a delay of a whole MDC period (24) it reads every bit one rise late (L7: the option bites)."""
    line, phy, sta, task = await mdio_setup(dut, out_delay=3)
    assert await sta.frame("read", 1, 3) == 0x1622
    await mdio_done(phy, task, dut)
    line, phy, sta, task = await mdio_setup(dut, out_delay=24)
    assert await sta.frame("read", 1, 3) != 0x1622
    await mdio_done(phy, task, dut)


# ---- I2S (R076 review): held-out model, the design as the controller (SCK, WS, SD on drive[3:5] -> sense[3:5]) ----

async def i2s_setup(dut, half=5, **kw):
    await start(dut)
    rcv = I2sReceiver(dut.clk, out_bit(dut, "sense", 3), out_bit(dut, "sense", 4), out_bit(dut, "sense", 5), **kw)
    snd = I2sSender(dut.clk, in_bit(dut, "drive", 3), in_bit(dut, "drive", 4), in_bit(dut, "drive", 5), half=half)
    await ClockCycles(dut.clk, 4)

    async def guarded():
        try:
            await rcv.run()
            return None
        except AssertionError as e:
            return str(e)
    return rcv, snd, cocotb.start_soon(guarded())


async def i2s_done(rcv, task, dut):
    await ClockCycles(dut.clk, 20)
    rcv.stop()
    return await task


I2S_FRAMES = [(0x0000, 0xFFFF), (0x8000, 0x0001), (0x7FFF, 0x8001), (0x1234, 0xFEDC)] + \
    [(random.Random(5).randrange(1 << 16), random.Random(6 + i).randrange(1 << 16)) for i in range(16)]


@cocotb.test()
async def test_i2s_loopback(dut):
    """20 stereo frames (extremes, sign bits, random) at 10 clocks per bit clock decode exactly, back to back, and the
    receiver locks at a period of 10."""
    rcv, snd, task = await i2s_setup(dut)
    await snd.send(I2S_FRAMES)
    assert await i2s_done(rcv, task, dut) is None
    assert rcv.frames == I2S_FRAMES, rcv.frames
    assert rcv.period == 10


@cocotb.test()
async def test_i2s_wire_timing(dut):
    """Hand-checked wire, recorded at every SCK rise independently of both models: one frame (0x8003, 0x4006; not bit palindromes, so LSB first would show) after
    2 lead bit clocks is WS 1, then 0 one bit clock before the left MSB, 1 at the left LSB (one bit clock before the
    right MSB), 0 at the right LSB; SD 0 0, 1000000000000011, 0100000000000110, 0 0; every rise 10 clocks after the
    last."""
    rcv, snd, task = await i2s_setup(dut)
    sck, ws, sd = out_bit(dut, "sense", 3), out_bit(dut, "sense", 4), out_bit(dut, "sense", 5)
    seen, rises, stop = [], [], [False]

    async def rec():
        prev, t = sck(), 0
        while not stop[0]:
            await FallingEdge(dut.clk)
            t += 1
            c = sck()
            if c and not prev:
                seen.append((ws(), sd()))
                rises.append(t)
            prev = c

    r = cocotb.start_soon(rec())
    await snd.send([(0x8003, 0x4006)])
    stop[0] = True
    await r
    assert await i2s_done(rcv, task, dut) is None
    want_ws = [1] + [0] * 16 + [1] * 16 + [0] * 3
    want_sd = [0, 0] + [1] + [0] * 13 + [1, 1] + [0, 1] + [0] * 11 + [1, 1, 0] + [0, 0]
    assert seen == list(zip(want_ws, want_sd)), seen
    assert {b - a for a, b in zip(rises, rises[1:])} == {10}, rises
    assert rcv.frames == [(0x8003, 0x4006)], rcv.frames


@cocotb.test()
async def test_i2s_rejects_bad_senders(dut):
    """Each broken sender is caught with the right reason (L7): a stream that stalls 4 clocks before its 4th frame,
    SD and WS changing in the clock SCK rises, a 17-bit-clock slot (WS late), SCK phases of 2 clocks against a minimum of 3; a
    left-justified sender (WS with the MSB) raises nothing on the wire but decodes wrong; and `jitter` bites: a 1-clock
    stall passes with jitter 1 and fails with 0."""
    cases = [(dict(), dict(stall=(3, 4)), "stream stalled"), (dict(), dict(change_on_rise=True), "setup"),
             (dict(), dict(slot=17), "WS did not change after 16"), (dict(half=2, min_half=3), dict(), "minimum 3"),
             (dict(), dict(stall=(3, 1)), "stream stalled")]
    for setup_kw, send_kw, reason in cases:
        rcv, snd, task = await i2s_setup(dut, **setup_kw)
        await snd.send(I2S_FRAMES[:6], **send_kw)
        err = await i2s_done(rcv, task, dut)
        assert err and reason in err, f"{send_kw or setup_kw}: expected '{reason}', got {err}"
    rcv, snd, task = await i2s_setup(dut, jitter=1)
    await snd.send(I2S_FRAMES[:6], stall=(3, 1))
    assert await i2s_done(rcv, task, dut) is None and rcv.frames == I2S_FRAMES[:6]
    rcv, snd, task = await i2s_setup(dut)
    await snd.send(I2S_FRAMES[:6], msb_delay=0)
    assert await i2s_done(rcv, task, dut) is None
    assert rcv.frames and rcv.frames != I2S_FRAMES[:6][:len(rcv.frames)], rcv.frames


@cocotb.test()
async def test_design_puller_open_drain(dut):
    """R078: the design puller pulls the line low only while the driver is on with value 0, leaves it to the pull-up
    when the driver is off (either value), and raises the first time the driver is on with value 1 (open-drain
    discipline, L7: seen to fail), also while a device pulls the line low (the fight the check exists for; before
    R078 the line did not ask the design's puller while a model pulled)."""
    await start(dut)
    state = {"out": 0, "oe": 0}
    line = OpenDrainLine(dut.clk, pullers=[design_puller(lambda: state["out"], lambda: state["oe"])])

    async def guarded():
        try:
            await line.run()
            return None
        except AssertionError as e:
            return str(e)

    task = cocotb.start_soon(guarded())
    levels = []
    for out, oe in ((0, 0), (1, 0), (0, 1), (0, 0)):
        state["out"], state["oe"] = out, oe
        await ClockCycles(dut.clk, 3)
        levels.append(line.level())
    assert levels == [1, 1, 0, 1], levels
    state["out"], state["oe"] = 1, 1
    await ClockCycles(dut.clk, 3)
    line.stop()
    err = await task
    assert err and "driven high" in err, err
    state["out"], state["oe"] = 0, 0
    line = OpenDrainLine(dut.clk, pullers=[design_puller(lambda: state["out"], lambda: state["oe"])])
    task = cocotb.start_soon(guarded())
    line.pull("device", 1)
    await ClockCycles(dut.clk, 3)
    state["out"], state["oe"] = 1, 1
    await ClockCycles(dut.clk, 3)
    line.stop()
    err = await task
    assert err and "driven high" in err, f"a design driving high against a device pulling low: {err}"


# ---- SENT (R120) ----

async def sent_setup(dut, tick=12, n_data=6, pause=False, **kw):
    await start(dut)
    rcv = SentReceiver(dut.clk, out_bit(dut, "sense", 6), n_data=n_data, pause=pause)
    snd = SentSensor(dut.clk, in_bit(dut, "drive", 6), tick=tick, **kw)
    await ClockCycles(dut.clk, 4)

    async def guarded():
        try:
            await rcv.run()
            return None
        except AssertionError as e:
            return str(e)
    return rcv, snd, cocotb.start_soon(guarded())


async def sent_done(rcv, task, dut):
    await ClockCycles(dut.clk, 20)
    rcv.stop()
    return await task


SENT_FRAMES = [(0x0, [0x0] * 6), (0xF, [0xF] * 6), (0x3, [0x1, 0x2, 0x3, 0x4, 0x5, 0x6]),
               (0x8, [0xA, 0x5, 0x0, 0xF, 0x7, 0x8])] + \
    [(random.Random(40 + i).randrange(16), [random.Random(60 + 7 * i + k).randrange(16) for k in range(6)])
     for i in range(8)]


def sent_crc_by_division(nibbles, legacy=False):
    """The SENT CRC-4 computed without the table: the GF(2) remainder of (seed * x^(4N) + data) * x^4 by
    x^4 + x^3 + x^2 + 1 (the recommended form; legacy leaves out the final * x^4), with Python integers as
    polynomials. Written independently of bench/protocols/sent.py."""
    v = 0b0101
    for n in nibbles:
        v = (v << 4) | n
    if not legacy:
        v <<= 4
    poly = 0b11101
    while v.bit_length() > 4:
        v ^= poly << (v.bit_length() - 5)
    return v


@cocotb.test()
async def test_sent_crc(dut):
    """The model's CRC-4 (table form) equals polynomial division for the recommended and the legacy form, on every
    single-nibble message and 2000 random 6-nibble messages; the two forms differ on most messages; and ST's worked
    example (AN6024: data F 5 A 2 8 0, CRC pulse 21 ticks) gives 9 (the legacy form would give 6)."""
    assert sent_crc4([0xF, 0x5, 0xA, 0x2, 0x8, 0x0]) == 9
    assert sent_crc4([0xF, 0x5, 0xA, 0x2, 0x8, 0x0], legacy=True) == 6
    msgs = [[n] for n in range(16)] + [[random.Random(900 + i).randrange(16) for _ in range(6)] for i in range(2000)]
    differ = 0
    for m in msgs:
        assert sent_crc4(m) == sent_crc_by_division(m), m
        assert sent_crc4(m, legacy=True) == sent_crc_by_division(m, legacy=True), m
        differ += sent_crc4(m) != sent_crc4(m, legacy=True)
    assert differ > len(msgs) // 2, differ


@cocotb.test()
async def test_sent_loopback(dut):
    """12 frames (all zeros, all ones, counting, random) decode exactly at 12 clocks per tick, at the 20 % slow and
    fast sensor clocks the spec allows (14.4 and 9.6), with a 1 % per-frame clock drift, and with a pause pulse; the
    tick measured from each sync pulse is the sensor's."""
    for tick, drift, pause in ((12, 0.0, None), (14.4, 0.0, None), (9.6, 0.0, None), (12, 0.12, None), (12, 0.0, 100)):
        rcv, snd, task = await sent_setup(dut, tick=tick, drift=drift, pause=pause is not None)
        await snd.send(SENT_FRAMES, pause=pause)
        assert await sent_done(rcv, task, dut) is None, (tick, drift, pause)
        assert rcv.frames == SENT_FRAMES, (tick, drift, pause, rcv.frames)
        assert abs(rcv.ticks[0] - tick) < 0.05, rcv.ticks
        assert abs(rcv.ticks[-1] - (tick + drift * (len(SENT_FRAMES) - 1))) < 0.05, rcv.ticks


@cocotb.test()
async def test_sent_wire_timing(dut):
    """Hand-checked wire, recorded at every clock independently of both models: at 4 clocks per tick, the frame
    status 3, data 1 2 3 4 5 6 (CRC 2 by polynomial division) is falling edges 224 (sync, 56 ticks), 60 (status, 15
    ticks), 52 56 60 64 68 72 (data, 13-18 ticks), 56 (CRC, 14 ticks) clocks apart, then a closing pulse; every low
    pulse is 20 clocks (5 ticks) and the line idles high."""
    rcv, snd, task = await sent_setup(dut, tick=4)
    line = out_bit(dut, "sense", 6)
    falls, lows, stop = [], [], [False]

    async def rec():
        prev, t, down = line(), 0, None
        while not stop[0]:
            await FallingEdge(dut.clk)
            t += 1
            v = line()
            if prev == 1 and v == 0:
                falls.append(t)
                down = t
            if prev == 0 and v == 1:
                lows.append(t - down)
            prev = v

    assert line() == 1
    r = cocotb.start_soon(rec())
    data = [1, 2, 3, 4, 5, 6]
    assert sent_crc_by_division(data) == 2
    await snd.send([(3, data)])
    stop[0] = True
    await r
    assert await sent_done(rcv, task, dut) is None
    assert [b - a for a, b in zip(falls, falls[1:])] == [224, 60, 52, 56, 60, 64, 68, 72, 56], falls
    assert lows == [20] * 10, lows
    assert rcv.frames == [(3, data)], rcv.frames
    assert sent_frame_ticks(3, data) == [56, 15, 13, 14, 15, 16, 17, 18, 14]


@cocotb.test()
async def test_sent_send_align(dut):
    """R126: a send started just after a rising clock edge, seen by a sampler on rising edges (as a design sees its
    input pin): without `align` the first low pulse is one clock short (19 of 20 clocks at 4 clocks per tick), the
    later ones are exact, and the sync gap is one clock short too (223 for 224); with `align=True` every low pulse is 20 clocks and every falling-edge gap is the wire's
    (224 for the sync, 60 for status 3)."""
    line = out_bit(dut, "sense", 6)
    data = [1, 2, 3, 4, 5, 6]
    results = {}
    for align in (False, True):
        await start(dut)
        snd = SentSensor(dut.clk, in_bit(dut, "drive", 6), tick=4)
        await ClockCycles(dut.clk, 4)
        falls, lows, stop = [], [], [False]

        async def rec():
            prev, t, down = line(), 0, None
            while not stop[0]:
                await RisingEdge(dut.clk)
                t += 1
                v = line()
                if prev == 1 and v == 0:
                    falls.append(t)
                    down = t
                if prev == 0 and v == 1:
                    lows.append(t - down)
                prev = v

        await RisingEdge(dut.clk)
        r = cocotb.start_soon(rec())
        await snd.send([(3, data)], align=align)
        stop[0] = True
        await r
        results[align] = (lows, [b - a for a, b in zip(falls, falls[1:])])
    lows, gaps = results[False]
    assert lows[0] == 19 and lows[1:] == [20] * 9, lows
    assert gaps[0] == 223 and gaps[1:] == [60, 52, 56, 60, 64, 68, 72, 56], gaps
    lows, gaps = results[True]
    assert lows == [20] * 10, lows
    assert gaps == [224, 60, 52, 56, 60, 64, 68, 72, 56], gaps


@cocotb.test()
async def test_sent_rejects_bad_sensors(dut):
    """Each broken sensor is caught with the right reason (L7): a wrong CRC nibble in the 3rd frame, a legacy-CRC
    sensor (no final zero step), a clock that drifts 3 % per frame (sync pulses differ by more than 1/64), low pulses
    of 3 ticks, and a status nibble of 16 (28 ticks); and the 1/64 limit bites: 1 % per frame passes (in the
    loopback test), 3 % fails."""
    bad_status = [(16, [1, 2, 3, 4, 5, 6])]
    cases = [(dict(bad_crc=(2,)), SENT_FRAMES[:4], "CRC nibble"), (dict(crc="legacy"), SENT_FRAMES[2:4], "CRC nibble"),
             (dict(drift=0.36), SENT_FRAMES[:4], "by more than 1/64"), (dict(low_ticks=3), SENT_FRAMES[:2], "low pulse"),
             (dict(), bad_status, "nibble 1 of frame 0")]
    for kw, frames, reason in cases:
        rcv, snd, task = await sent_setup(dut, **kw)
        await snd.send(frames)
        err = await sent_done(rcv, task, dut)
        assert err and reason in err, f"{kw}: expected '{reason}', got {err}"


# ---- Wiegand (R126) ----

WG_FRAMES = [(1, 741), (0, 0), (255, 65535), (0x5A, 0x1234), (200, 40000)]


async def wiegand_setup(dut, us=2, panel_kw=None, **reader_kw):
    await start(dut)
    pnl = WiegandPanel(dut.clk, out_bit(dut, "sense", 4), out_bit(dut, "sense", 5), us=us, **(panel_kw or {}))
    rdr = WiegandReader(dut.clk, in_bit(dut, "drive", 4), in_bit(dut, "drive", 5), us=us, **reader_kw)
    await ClockCycles(dut.clk, 4)

    async def guarded():
        try:
            await pnl.run()
            return None
        except AssertionError as e:
            return str(e)
    return pnl, rdr, cocotb.start_soon(guarded())


async def wiegand_done(pnl, task, dut):
    await ClockCycles(dut.clk, 20)
    pnl.stop()
    return await task


def wiegand_parity_by_count(facility, card):
    """H10301 written from the vendors' description, independently of the model: P (even over the 12 bits after it),
    8 facility bits, 16 card bits, P (odd over the 12 bits before it), as a string."""
    body = format(facility, "08b") + format(card, "016b")
    first = "0" if body[:12].count("1") % 2 == 0 else "1"
    last = "1" if body[12:].count("1") % 2 == 0 else "0"
    return first + body + last


@cocotb.test()
async def test_wiegand_h10301(dut):
    """The model's H10301 bits equal Telaeris's worked example (facility 1, card 741 -> 10000000100000010111001011)
    and an independent string version on 2000 random cards; decode inverts them; flipping any single one of the 26
    bits of any of 50 frames is refused by a parity check."""
    assert "".join(map(str, h10301_bits(1, 741))) == "10000000100000010111001011"
    rng = random.Random(126)
    cards = [(rng.randrange(256), rng.randrange(65536)) for _ in range(2000)] + WG_FRAMES
    for fc, card in cards:
        bits = h10301_bits(fc, card)
        assert "".join(map(str, bits)) == wiegand_parity_by_count(fc, card), (fc, card)
        assert h10301_decode(bits) == (fc, card)
    for fc, card in cards[:50]:
        for k in range(26):
            bits = h10301_bits(fc, card)
            bits[k] ^= 1
            try:
                h10301_decode(bits)
            except AssertionError as e:
                assert "parity" in str(e)
            else:
                assert False, (fc, card, k)


@cocotb.test()
async def test_wiegand_loopback(dut):
    """Five H10301 frames back to back decode exactly at the nominal timing (50 us pulses 1 ms apart), at the SIA
    limits (20 us and 100 us pulses, 200 us apart), and with a fractional interval (733.3 us), at 2 clocks per us."""
    for kw in (dict(), dict(pulse_us=20, interval_us=200), dict(pulse_us=100, interval_us=200),
               dict(interval_us=733.3)):
        pnl, rdr, task = await wiegand_setup(dut, **kw)
        for fc, card in WG_FRAMES:
            await rdr.send(h10301_bits(fc, card))
        assert await wiegand_done(pnl, task, dut) is None, kw
        assert [h10301_decode(f) for f in pnl.frames] == WG_FRAMES, (kw, pnl.frames)


@cocotb.test()
async def test_wiegand_wire_timing(dut):
    """Hand-checked wire, recorded at every clock independently of both models: at 1 clock per us, bits 0 1 1 0 are
    falling edges on DATA0 at 0 and 3000 and on DATA1 at 1000 and 2000 (relative to the first), every low pulse 50
    clocks, never both lines low, both idle high after; a 4-bit panel takes it as one frame."""
    pnl, rdr, task = await wiegand_setup(dut, us=1, panel_kw=dict(n_bits=4))
    d0, d1 = out_bit(dut, "sense", 4), out_bit(dut, "sense", 5)
    falls, lows, both, stop = {0: [], 1: []}, [], [0], [False]

    async def rec():
        prev, t, down = (d0(), d1()), 0, {}
        while not stop[0]:
            await FallingEdge(dut.clk)
            t += 1
            v = (d0(), d1())
            both[0] += v == (0, 0)
            for k in (0, 1):
                if prev[k] == 1 and v[k] == 0:
                    falls[k].append(t)
                    down[k] = t
                if prev[k] == 0 and v[k] == 1:
                    lows.append(t - down[k])
            prev = v

    r = cocotb.start_soon(rec())
    await rdr.send([0, 1, 1, 0])
    stop[0] = True
    await r
    assert await wiegand_done(pnl, task, dut) is None
    t0 = falls[0][0]
    assert [t - t0 for t in falls[0]] == [0, 3000] and [t - t0 for t in falls[1]] == [1000, 2000], falls
    assert lows == [50] * 4 and both[0] == 0, (lows, both)
    assert d0() == 1 and d1() == 1
    assert pnl.frames == [[0, 1, 1, 0]], pnl.frames


@cocotb.test()
async def test_wiegand_rejects_bad_readers(dut):
    """Each broken reader is caught with the right reason (L7): 15 us pulses, 110 us pulses, pulses 150 us apart, a
    bit sent on both lines at once, a 25-bit frame, a parity error (the 5th bit flipped)."""
    good = h10301_bits(1, 741)
    flipped = list(good)
    flipped[4] ^= 1
    cases = [(dict(pulse_us=15), good, "pulse of"), (dict(pulse_us=110), good, "pulse of"),
             (dict(interval_us=150), good, "apart"), (dict(both_low=(3,)), good, "both low"),
             (dict(), good[:25], "frame of 25 bits"), (dict(), flipped, "parity")]
    for kw, bits, reason in cases:
        pnl, rdr, task = await wiegand_setup(dut, **kw)
        await rdr.send(bits)
        err = await wiegand_done(pnl, task, dut)
        assert err and reason in err, f"{kw}: expected '{reason}', got {err}"


# ---- Modbus RTU (R132) ----

MB_FRAMES = [rtu_frame(1, 3, bytes([0x00, 0x00, 0x00, 0x0A])), rtu_frame(0x11, 0x06, bytes([0x00, 0x01, 0x00, 0x03])),
             rtu_frame(0, 0x10, bytes(range(20))), rtu_frame(247, 0x01, bytes([0xFF, 0x00, 0x80, 0x7F, 0x55, 0xAA]))]


def mb_crc_msb_first(data):
    """CRC-16/MODBUS computed the other way round, independently of the model: each byte bit-reversed, the polynomial
    0x8005 MSB first from 0xFFFF, and the result bit-reversed."""
    rev8 = lambda b: int(format(b, "08b")[::-1], 2)
    crc = 0xFFFF
    for b in data:
        crc ^= rev8(b) << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x8005) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return int(format(crc, "016b")[::-1], 2)


async def modbus_setup(dut, cpb=12, parity="even", **rcv_kw):
    await start(dut)
    rcv = ModbusReceiver(dut.clk, out_bit(dut, "sense", 3), cpb, parity=parity, **rcv_kw)
    mst = ModbusMaster(dut.clk, in_bit(dut, "drive", 3), cpb, parity=parity)
    await ClockCycles(dut.clk, 4)
    task = cocotb.start_soon(rcv.run())
    return rcv, mst, task


async def modbus_done(rcv, task, dut):
    await ClockCycles(dut.clk, 20)
    rcv.stop()
    await task


@cocotb.test()
async def test_modbus_crc(dut):
    """The model's CRC-16 equals an independent MSB-first computation on 2000 random messages, and the worked
    example from Simply Modbus (the spec has none): the request 11 03 00 6B 00 03 carries the CRC bytes 76 87 (low
    byte first); and 01 03 00 00 00 0A gives C5 CD."""
    assert rtu_frame(0x11, 3, bytes([0x00, 0x6B, 0x00, 0x03]))[-2:] == bytes([0x76, 0x87])
    assert rtu_frame(1, 3, bytes([0, 0, 0, 0x0A]))[-2:] == bytes([0xC5, 0xCD])
    rng = random.Random(132)
    for _ in range(2000):
        m = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 40)))
        assert mb_crc16(m) == mb_crc_msb_first(m), m
    for f in MB_FRAMES:
        assert mb_crc16(f) == 0, f    # a frame with its CRC appended leaves remainder 0


@cocotb.test()
async def test_modbus_loopback(dut):
    """Four frames (2 to 24 bytes) decode as "ok" with even, odd and no parity, at a fractional bit time (12.6 clocks),
    and with a 1.4-character gap between every two characters (inside the 1.5 limit)."""
    for cpb, parity, char_gap in ((12, "even", 0), (12, "odd", 0), (12, "none", 0), (12.6, "even", 0),
                                  (12, "even", 1.4 * 11 * 12)):
        rcv, mst, task = await modbus_setup(dut, cpb=cpb, parity=parity)
        await mst.send(MB_FRAMES, frame_gap=4 * 11 * cpb, char_gap=char_gap)
        await modbus_done(rcv, task, dut)
        assert rcv.frames == [("ok", f) for f in MB_FRAMES], (cpb, parity, char_gap, rcv.frames)


@cocotb.test()
async def test_modbus_wire_timing(dut):
    """Hand-checked wire at 4 clocks per bit, recorded every clock independently of both models: the byte 0x01 with
    even parity is low 4 (start), high 4 (bit 0), low 28 (bits 1-7), high from the parity bit on (parity 1: one 1
    among the data bits; then the stop bit and idle); 0x03 with no parity ends low 24 then high (two stop bits)."""
    assert mb_char_bits(0x01, "even") == [0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 1]
    assert mb_char_bits(0x03, "none") == [0, 1, 1, 0, 0, 0, 0, 0, 0, 1, 1]
    assert mb_char_bits(0x03, "odd")[9] == 1 and mb_char_bits(0x03, "even")[9] == 0
    for byte, parity, runs_exp in ((0x01, "even", [(0, 4), (1, 4), (0, 28)]), (0x03, "none", [(0, 4), (1, 8), (0, 24)])):
        await start(dut)
        mst = ModbusMaster(dut.clk, in_bit(dut, "drive", 3), 4, parity=parity)
        line = out_bit(dut, "sense", 3)
        levels, stop = [], [False]

        async def rec():
            while not stop[0]:
                await FallingEdge(dut.clk)
                levels.append(line())

        await ClockCycles(dut.clk, 2)
        r = cocotb.start_soon(rec())
        await mst.send([bytes([byte])], frame_gap=40)
        stop[0] = True
        await r
        runs = []
        for v in levels[levels.index(0):]:
            if runs and runs[-1][0] == v:
                runs[-1] = (v, runs[-1][1] + 1)
            else:
                runs.append((v, 1))
        assert runs[:3] == runs_exp and runs[3][0] == 1 and len(runs) == 4, (byte, parity, runs)


@cocotb.test()
async def test_modbus_rejects_bad_frames(dut):
    """Each bad frame is reported with the right status and the good frames around it stay "ok" (L7): a 2-character
    gap inside a frame -> "incomplete" (1.4 passes, in the loopback test); a flipped parity bit -> "parity"; a wrong
    CRC byte -> "crc"; and the 3.5-character rule bites: two frames 3.4 character times apart merge into one frame,
    reported "incomplete" (its inside gap is over 1.5), 3.6 apart they are two good frames."""
    cpb, ch = 12, 11 * 12
    cases = [(dict(gaps={1: {3: 2.0 * ch}}), 4 * ch, [("ok", 0), ("incomplete", 1), ("ok", 2)]),
             (dict(bad_parity={1: {2}}), 4 * ch, [("ok", 0), ("parity", 1), ("ok", 2)]),
             (dict(bad_crc=(1,)), 4 * ch, [("ok", 0), ("crc", 1), ("ok", 2)])]
    for kw, gap, expect in cases:
        rcv, mst, task = await modbus_setup(dut, cpb=cpb)
        await mst.send(MB_FRAMES[:3], frame_gap=gap, **kw)
        await modbus_done(rcv, task, dut)
        assert [st for st, _ in rcv.frames] == [st for st, _ in expect], (kw, rcv.frames)
        for (st, f), (_, i) in zip(rcv.frames, expect):
            if st == "ok":
                assert f == MB_FRAMES[i]
    for gap_chars, n_frames, status in ((3.4, 1, "incomplete"), (3.6, 2, "ok")):
        rcv, mst, task = await modbus_setup(dut, cpb=cpb)
        await mst.send(MB_FRAMES[:2], frame_gap=gap_chars * ch)
        await modbus_done(rcv, task, dut)
        assert len(rcv.frames) == n_frames and rcv.frames[0][0] == status, (gap_chars, rcv.frames)


# ---- HDLC on an NRZI line (R138: B9 model 4) ----

HD_FRAMES = [with_fcs(bytes([0x7E, 0xFF, 0xFF, 0x7D, 0x00, 0x3F])),           # flag octet, runs of 1s, a 0x7D
             with_fcs(bytes(range(0x41, 0x41 + 20))),
             with_fcs(bytes([0xFF] * 8)),                                      # stuffing after every five 1s
             with_fcs(bytes([0x96, 0x70]))]                                    # the shortest good frame: 4 octets


async def hdlc_setup(dut, cpb=12, rcv_cpb=None):
    await start(dut)
    rcv = HdlcReceiver(dut.clk, out_bit(dut, "sense", 3), rcv_cpb or cpb)
    snd = HdlcSender(dut.clk, in_bit(dut, "drive", 3), cpb)
    await ClockCycles(dut.clk, 4)
    task = cocotb.start_soon(rcv.run())
    return rcv, snd, task


async def hdlc_done(rcv, task, dut):
    await ClockCycles(dut.clk, 40)
    rcv.stop()
    await task


@cocotb.test()
async def test_hdlc_fcs(dut):
    """FCS-16 (RFC 1662 App. C): over "123456789" the complemented register is 0x906E (CRC-16/X-25's catalogue
    check value); every frame with its FCS leaves the register at 0xF0B8 (PPPGOODFCS16); the model equals an
    independent MSB-first computation (polynomial 0x1021 on bit-reversed octets) on 2000 random messages."""
    assert hdlc_fcs16(b"123456789") ^ 0xFFFF == 0x906E
    rev8 = lambda b: int(f"{b:08b}"[::-1], 2)
    rev16 = lambda v: int(f"{v:016b}"[::-1], 2)
    rng = random.Random(138)
    for _ in range(2000):
        msg = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 40)))
        crc = 0xFFFF
        for b in msg:
            crc ^= rev8(b) << 8
            for _ in range(8):
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
        assert hdlc_fcs16(msg) == rev16(crc), msg.hex()
        assert hdlc_fcs16(with_fcs(msg)) == GOOD_FCS


@cocotb.test()
async def test_hdlc_stuffing_and_nrzi(dut):
    """Stuffing puts a 0 after every five 1s (also across octets); the flag is 0 111111 0 LSB first; NRZI from idle
    high: a 0 changes the level, a 1 keeps it. In the bit stream of HD_FRAMES the only six 1s in a row are the flags,
    and inside a frame a level lasts at most 6 bits (a flag 7), so a receiver always meets an edge in time."""
    assert hdlc_stuff([1] * 12) == [1] * 5 + [0] + [1] * 5 + [0] + [1, 1]
    assert hdlc_stuff([1] * 5) == [1] * 5 + [0]
    assert FLAG_BITS == [0, 1, 1, 1, 1, 1, 1, 0]
    assert nrzi([0, 1, 1, 0, 0]) == [0, 0, 0, 1, 0]
    bits = hdlc_line_bits(HD_FRAMES, open_flags=2, flags_between=1, close_flags=1, lead_ones=0, trail_ones=0)
    six = [i for i in range(len(bits) - 7) if bits[i:i + 8] == FLAG_BITS]
    assert len(six) == 2 + len(HD_FRAMES), six
    lv = nrzi(bits)
    run, longest = 1, 1
    for a, b in zip(lv, lv[1:]):
        run = run + 1 if a == b else 1
        longest = max(longest, run)
    assert longest == 7, longest


@cocotb.test()
async def test_hdlc_wire_timing(dut):
    """Hand-checked wire at 4 clocks per bit, recorded every clock independently of both models: from idle high, a
    flag is low for 7 bits (28 clocks: its leading 0 changes the level, six 1s keep it), then its closing 0 makes it
    high; the octet 0x01 that follows (1 then seven 0s) is high 4 more (8 in all), then toggles every 4 clocks."""
    await start(dut)
    snd = HdlcSender(dut.clk, in_bit(dut, "drive", 3), 4)
    line = out_bit(dut, "sense", 3)
    levels, stop = [], [False]

    async def rec():
        while not stop[0]:
            await FallingEdge(dut.clk)
            levels.append(line())

    await ClockCycles(dut.clk, 2)
    r = cocotb.start_soon(rec())
    await snd.send_levels(nrzi(FLAG_BITS + [1, 0, 0, 0, 0, 0, 0, 0]))
    await ClockCycles(dut.clk, 8)
    stop[0] = True
    await r
    runs = []
    for v in levels[levels.index(0):]:
        if runs and runs[-1][0] == v:
            runs[-1] = (v, runs[-1][1] + 1)
        else:
            runs.append((v, 1))
    assert runs[:8] == [(0, 28), (1, 8), (0, 4), (1, 4), (0, 4), (1, 4), (0, 4), (1, 4)], runs


@cocotb.test()
async def test_hdlc_loopback(dut):
    """Four frames (4 to 22 octets, with flag octets, runs of 1s and 0xFF x 8 inside) decode "ok" at 12 and 12.6
    clocks per bit, with one shared flag or three flags between frames, and with the sender 3 % fast or slow against
    the receiver's 12 (every edge re-times it)."""
    for cpb, rcv_cpb, between in ((12, 12, 1), (12.6, 12.6, 3), (12 * 0.97, 12, 1), (12 * 1.03, 12, 1)):
        rcv, snd, task = await hdlc_setup(dut, cpb=cpb, rcv_cpb=rcv_cpb)
        await snd.send(HD_FRAMES, flags_between=between)
        await hdlc_done(rcv, task, dut)
        assert rcv.frames == [("ok", f) for f in HD_FRAMES], (cpb, rcv_cpb, between, rcv.frames)


@cocotb.test()
async def test_hdlc_rejects_bad_frames(dut):
    """A flipped FCS bit -> "fcs"; a frame stopped by fifteen 1s -> "abort" (and the next frame, after its own flag,
    is "ok"); three extra 0 bits -> "align"; 3 octets -> "short"; idle 1s after the last flag report nothing."""
    cases = [({"bad_fcs": (1,)}, ["ok", "fcs", "ok", "ok"]),
             ({"abort": (1,)}, ["ok", "abort", "ok", "ok"]),
             ({"extra_zeros": {2: 3}}, ["ok", "ok", "align", "ok"])]
    for kw, want in cases:
        rcv, snd, task = await hdlc_setup(dut)
        await snd.send(HD_FRAMES, **kw)
        await hdlc_done(rcv, task, dut)
        assert [st for st, _ in rcv.frames] == want, (kw, rcv.frames)
    rcv, snd, task = await hdlc_setup(dut)
    await snd.send([bytes([1, 2, 3]), HD_FRAMES[3]], trail_ones=40)
    await hdlc_done(rcv, task, dut)
    assert rcv.frames == [("short", bytes([1, 2, 3])), ("ok", HD_FRAMES[3])], rcv.frames


# ---- ISO 7816-3 T=0 smart card (R144) ----

async def iso_setup(dut, etu=31, half=2, card_kw=None, reader_kw=None, clk_hz=None):
    """Reader drives CLK on drive[4] and RST on drive[5]; the card reads them back from sense (one clock later, as a
    design's pins would be seen). The I/O line is an OpenDrainLine mirrored on drive[6] for waveform checks."""
    await start(dut)
    line = OpenDrainLine(dut.clk, observers=[in_bit(dut, "drive", 6)])
    in_bit(dut, "drive", 4)(0)
    in_bit(dut, "drive", 5)(0)
    await ClockCycles(dut.clk, 2)
    card = SmartCard(dut.clk, out_bit(dut, "sense", 4), out_bit(dut, "sense", 5), line, etu=etu, clk_hz=clk_hz,
                     **(card_kw or {}))
    rdr = IsoReader(dut.clk, in_bit(dut, "drive", 4), in_bit(dut, "drive", 5), line, half=half, etu=etu,
                    **(reader_kw or {}))
    task = cocotb.start_soon(card.run())
    return card, rdr, task, line


async def iso_done(card, task, dut):
    await ClockCycles(dut.clk, 4)
    card.stop()
    await ClockCycles(dut.clk, 2)


@cocotb.test()
async def test_iso7816_chars(dut):
    """Even parity over the data (data and parity hold an even number of 1s), checked on 256 bytes against an
    independent XOR; TS = 0x3B as line levels by hand: start 0, then 1 1 0 1 1 1 0 0 (LSB first), parity 1."""
    for b in range(256):
        x = 0
        for i in range(8):
            x ^= (b >> i) & 1
        assert iso_parity(b) == x and sum(iso_char_bits(b)[1:]) % 2 == 0, b
    assert iso_char_bits(0x3B) == [0, 1, 1, 0, 1, 1, 1, 0, 0, 1]
    assert iso_char_bits(0x3B, bad_parity=True)[-1] == 0


@cocotb.test(timeout_time=2, timeout_unit="ms")   # a hang (a lost repetition) fails, not stalls
async def test_iso7816_wire_timing(dut):
    """By hand, with 4 design clocks per card clock and 31 card clocks per etu (F 372 / D 12): RST rises after 500
    card clocks low; the ATR's TS starts 400 card clocks (1600 design clocks) after the card sees RST high; on the
    line TS is low 1 etu, high 2, low 1, high 3, low 2, then the parity bit high until the next character, whose start
    is 12 etu after TS's."""
    card, rdr, task, line = await iso_setup(dut, card_kw={"atr_delay": 400})
    levels = []

    async def record():
        while True:
            await FallingEdge(dut.clk)
            levels.append(((int(dut.sense.value) >> 5) & 1, (int(dut.sense.value) >> 6) & 1))
    rec = cocotb.start_soon(record())
    atr = await rdr.activate()
    rec.cancel()
    await iso_done(card, task, dut)
    assert atr == ISO_ATR and card.violations == [], (atr, card.violations)
    rst_up = next(i for i, (r, _) in enumerate(levels) if r)
    io = [v for _, v in levels[rst_up:]]
    start = io.index(0)
    assert abs(start - 1600) <= 8, start
    e = 31 * 4
    runs, k = [], start
    for _ in range(6):
        n = 1
        while io[k + n] == io[k]:
            n += 1
        runs.append(n)
        k += n
    assert runs[:5] == [e, 2 * e, e, 3 * e, 2 * e], runs
    assert runs[5] == e + 2 * e, runs          # parity 1, then idle high to 12 etu: T0's start bit next


@cocotb.test(timeout_time=60, timeout_unit="ms")   # a hang (a lost repetition) fails, not stalls
async def test_iso7816_commands(dut):
    """ATR, READ BINARY, UPDATE BINARY and READ back, and an unknown INS (SW 6D 00, no procedure byte), at 31 card
    clocks per etu; then at the default 372 per etu with CLK at 3.85 MHz (13 + 13 clocks of this harness's 100 MHz):
    ATR and a 4-byte read. No violations, no error signals."""
    card, rdr, task, _ = await iso_setup(dut)
    assert await rdr.activate() == ISO_ATR
    assert await rdr.command(bytes([0x00, 0xB0, 0x00, 0x10, 0x08])) == (bytes(card.memory[16:24]), b"\x90\x00")
    assert await rdr.command(bytes([0x00, 0xD6, 0x00, 0x20, 0x04]), b"\xde\xad\xbe\xef") == (b"", b"\x90\x00")
    assert await rdr.command(bytes([0x00, 0xB0, 0x00, 0x1E, 0x06])) == (bytes(card.memory[30:32]) + b"\xde\xad\xbe\xef", b"\x90\x00")
    assert await rdr.command(bytes([0x00, 0xA4, 0x00, 0x00, 0x02])) == (b"", b"\x6d\x00")
    await iso_done(card, task, dut)
    assert card.violations == [] and card.signalled == rdr.signalled == card.repeats == rdr.repeats == 0
    assert [e[0] for e in card.log] == ["atr", "read", "update", "read", "unknown"], card.log
    card, rdr, task, _ = await iso_setup(dut, etu=372, half=13, clk_hz=100e6)
    assert await rdr.activate() == ISO_ATR
    got = await rdr.command(bytes([0x00, 0xB0, 0x00, 0x00, 0x04]))
    await iso_done(card, task, dut)
    assert got == (bytes(card.memory[:4]), b"\x90\x00") and card.violations == [], (got, card.violations)


@cocotb.test(timeout_time=5, timeout_unit="ms")   # a hang (a lost repetition) fails, not stalls
async def test_iso7816_error_signal(dut):
    """T=0 character repetition, both ways. The card sends T0 (ATR character 1) and the 2nd data byte of a read
    with a wrong parity bit once: the reader signals each, the card repeats, the reader gets the right bytes. The
    reader sends P1 of a header with a wrong parity bit and the card is told to refuse the reader's 7th character
    once: the card signals both, the reader repeats. On the wire the card's error signal starts 10.5 etu after the
    refused character's start edge and lasts 1 etu."""
    card, rdr, task, line = await iso_setup(dut, card_kw={"bad_parity": (1, 6)}, reader_kw={"bad_parity": (2,)})
    assert await rdr.activate() == ISO_ATR
    assert await rdr.command(bytes([0x00, 0xB0, 0x00, 0x10, 0x04])) == (bytes(card.memory[16:20]), b"\x90\x00")
    await iso_done(card, task, dut)
    assert (rdr.signalled, card.repeats, card.signalled, rdr.repeats) == (2, 2, 1, 1), \
        (rdr.signalled, card.repeats, card.signalled, rdr.repeats)
    assert card.violations == [] and card.log[1][1][2] == 0x00, card.log
    card, rdr, task, line = await iso_setup(dut, card_kw={"nack": (6,)})
    levels = []

    async def record():
        while True:
            await FallingEdge(dut.clk)
            levels.append((int(dut.sense.value) >> 6) & 1)
    assert await rdr.activate() == ISO_ATR
    rec = cocotb.start_soon(record())
    got = await rdr.command(bytes([0x00, 0xD6, 0x00, 0x40, 0x02]), b"\x12\x34")
    rec.cancel()
    await iso_done(card, task, dut)
    assert got == (b"", b"\x90\x00") and bytes(card.memory[0x40:0x42]) == b"\x12\x34"
    assert (card.signalled, rdr.repeats) == (1, 1), (card.signalled, rdr.repeats)
    # Every level inside a character lasts whole etu; the error signal is the only low pulse that follows a high
    # run of 1.5 etu (the parity bit, then the half etu after the sender releases the line).
    e = 31 * 4
    runs, k = [], 0
    while k < len(levels):
        n = 1
        while k + n < len(levels) and levels[k + n] == levels[k]:
            n += 1
        runs.append((levels[k], k, n))
        k += n
    sig = [(r1, r2) for r1, r2 in zip(runs, runs[1:]) if r1[0] == 1 and abs(r1[2] - 1.5 * e) <= 8]
    assert len(sig) == 1, [(a[2] / e, b[2] / e) for a, b in sig]
    (_, hk, hn), (lv, lk, ln) = sig[0]
    assert lv == 0 and abs(ln - e) <= 8, ln / e                  # low for 1 etu
    start = lk - round(10.5 * e)                                 # 10.5 etu after the refused character's start
    assert any(levels[i - 1] == 1 and levels[i] == 0 for i in range(start - 4, start + 5)), start   # a start edge


@cocotb.test(timeout_time=10, timeout_unit="ms")   # a hang (a lost repetition) fails, not stalls
async def test_iso7816_violations(dut):
    """The card reports what a reader does wrong: RST low for 100 card clocks (400 needed), a CLK of 0.75 MHz (1 to
    5 MHz; this harness runs at 100 MHz, so 67 + 67 clocks), and a reader that answers the card 11 etu after its
    last character's start (12 etu needed)."""
    card, rdr, task, _ = await iso_setup(dut, half=67, clk_hz=100e6, etu=8)
    assert await rdr.activate(rst_low=100) == ISO_ATR
    await iso_done(card, task, dut)
    assert any(v.startswith("RST low 99") or v.startswith("RST low 100") or v.startswith("RST low 101")
               for v in card.violations), card.violations
    assert any(v.startswith("CLK 0.746") for v in card.violations), card.violations
    card, rdr, task, _ = await iso_setup(dut)
    assert await rdr.activate() == ISO_ATR
    rdr.last_start["other"] = -10**9                     # forget the ATR: answer at once
    await rdr.command(bytes([0x00, 0xB0, 0x00, 0x00, 0x01]))
    await iso_done(card, task, dut)
    assert card.violations == ["reader turned the line round under 12 etu"], card.violations


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_iso7816_late_card(dut):
    """R156: a card that answers `answer_etu` after the reader's last start edge (16 and 100 etu): the longest high
    level inside the command, from the last header character's parity bit (P3 = 1: parity 1, line high from 9 etu) to
    the procedure byte's start, is answer - 9 etu; the command still works."""
    for answer in (16, 100):
        card, rdr, task, _ = await iso_setup(dut, card_kw={"answer_etu": answer})
        assert await rdr.activate() == ISO_ATR
        levels = []

        async def record():
            while True:
                await FallingEdge(dut.clk)
                levels.append((int(dut.sense.value) >> 6) & 1)
        rec = cocotb.start_soon(record())
        got = await rdr.command(bytes([0x00, 0xB0, 0x00, 0x00, 0x01]))
        rec.cancel()
        await iso_done(card, task, dut)
        assert got == (bytes(card.memory[:1]), b"\x90\x00") and card.violations == [], (got, card.violations)
        run = max(len(x) for x in "".join(map(str, levels[levels.index(0):])).split("0"))
        assert abs(run - (answer - 9) * 31 * 4) <= 12, (answer, run / 124)


# ---- HDMI CEC (R156) ----

CEC_US = 0.2      # clocks per microsecond: 5 us steps, bands are 40 clocks wide or more


async def cec_setup(dut, bus_kw=None, **ini_kw):
    """The design's stand-in is a CecInitiator ("a"); "b" is the rival. The line is mirrored on drive[6]."""
    await start(dut)
    line = OpenDrainLine(dut.clk, observers=[in_bit(dut, "drive", 6)])
    line.pull("a", 0)
    bus = CecBus(dut.clk, line, CEC_US, **(bus_kw or {}))
    task = cocotb.start_soon(bus.run())
    return bus, CecInitiator(dut.clk, line, CEC_US, "a", **ini_kw), CecInitiator(dut.clk, line, CEC_US, "b"), line


async def cec_done(dut, bus):
    await ClockCycles(dut.clk, 1000)      # past the longest bit: an unfinished frame is logged
    bus.stop()
    await ClockCycles(dut.clk, 3)


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_cec_wire_timing(dut):
    """By hand, at 5 us per clock: header 0x40 (initiator 4, destination 0) as a poll. Low widths 3.7 ms (740
    clocks), then 0 1 0 0 0 0 0 0, EOM 1, ACK pulled to a 0 by the follower; edges 4.5 ms then 2.4 ms apart."""
    assert cec_header(4, 0) == 0x40 and cec_block_bits(0x41, False) == [0, 1, 0, 0, 0, 0, 0, 1, 0, 1]
    bus, a, _, _ = await cec_setup(dut)
    levels = []

    async def record():
        while True:
            await FallingEdge(dut.clk)
            levels.append((int(dut.sense.value) >> 6) & 1)
    rec = cocotb.start_soon(record())
    assert await a.send([0x40]) == "ok"
    await cec_done(dut, bus)
    rec.cancel()
    falls = [i for i in range(1, len(levels)) if levels[i - 1] and not levels[i]]
    lows = [levels.index(1, f) - f for f in falls]
    want = [740] + [300, 120] + [300] * 6 + [120, 300]
    assert len(lows) == 11 and all(abs(x - y) <= 2 for x, y in zip(lows, want)), lows
    gaps = [y - x for x, y in zip(falls, falls[1:])]
    assert all(abs(x - y) <= 2 for x, y in zip(gaps, [900] + [480] * 9)), gaps
    assert bus.log == [("ok", b"\x40")] and bus.violations == [], (bus.log, bus.violations)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_cec_frames(dut):
    """Directed and broadcast frames, a refused block (the frame stops there; retried after 3 free bits), a poll of
    an absent address, and an ACK at both ends of 0-350 us."""
    for ack_us in (0, 350):
        bus, a, _, _ = await cec_setup(dut, bus_kw={"ack_us": ack_us, "refuse": (4,)})
        assert await a.send([0x40, 0x44, 0xA5]) == "ok"
        assert await a.send([0x40, 0x82], free_bits=7) == "nack"
        assert await a.send([0x40, 0x82], free_bits=3) == "ok"
        assert await a.send([0x4F, 0x36], free_bits=7) == "ok"
        assert await a.send([0x45], free_bits=7) == "nack"
        await cec_done(dut, bus)
        assert bus.log == [("ok", b"\x40\x44\xa5"), ("nack", b"\x40\x82"), ("ok", b"\x40\x82"),
                           ("ok", b"\x4f\x36"), ("nack", b"\x45")], bus.log
        assert bus.violations == [], bus.violations
    bus, a, _, _ = await cec_setup(dut, bus_kw={"refuse": (0,)})
    assert await a.send([0x4F, 0x36]) == "nack"      # a refused broadcast block, not the last: the sender stops
    await cec_done(dut, bus)
    assert bus.log == [("nack", b"\x4f")] and bus.violations == [], (bus.log, bus.violations)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_cec_arbitration(dut):
    """Two initiators start together (the rival 0 or 100 us later): the smaller address wins, its frame arrives
    whole, the loser stops inside the bit and sends later. Both directions; equal first bits (4 against 5: decided
    in the 4th bit). A sender that ignores arbitration damages the winner's frame."""
    for offset in (0, 100):
        for mine, theirs in ((0x40, 0x80), (0x80, 0x40), (0x50, 0x40), (0x40, 0x50)):
            bus, a, b, _ = await cec_setup(dut)
            rival = cocotb.start_soon(b.send([theirs, 0x5A], contend=True, offset_us=offset))
            got = await a.send([mine, 0xC3])
            other = await rival
            assert (got, other) == (("ok", "lost") if mine < theirs else ("lost", "ok")), (mine, theirs, got, other)
            first = bytes([mine, 0xC3]) if mine < theirs else bytes([theirs, 0x5A])
            loser = (b, [theirs, 0x5A]) if mine < theirs else (a, [mine, 0xC3])
            assert await loser[0].send(loser[1], free_bits=5) == "ok"
            await cec_done(dut, bus)
            assert bus.log == [("ok", first), ("ok", bytes(loser[1]))] and bus.violations == [], \
                (bus.log, bus.violations)
    bus, a, b, _ = await cec_setup(dut, arbitrate=False)
    rival = cocotb.start_soon(b.send([0x40, 0x5A], contend=True))
    await a.send([0x80, 0xC3])
    await rival
    await cec_done(dut, bus)
    assert ("ok", b"\x40\x5a") not in bus.log, bus.log


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_cec_violations(dut):
    """Each broken timing is reported as itself; values just inside every band are not."""
    for kw in ({"start": (3520, 4320), "one": 420, "zero": 1320, "total": 2070},
               {"start": (3880, 4680), "one": 780, "zero": 1680, "total": 2730}):
        bus, a, _, _ = await cec_setup(dut, **kw)
        await a.send([0x40, 0x9B])
        await cec_done(dut, bus)
        assert bus.log == [("ok", b"\x40\x9b")] and bus.violations == [], (kw, bus.violations)
    for kw, what in (({"start": (3400, 4500)}, "start bit low 3400"), ({"start": (4000, 4500)}, "start bit low 4000"),
                     ({"start": (3700, 4200)}, "start bit 4200"), ({"one": 350}, "data bit low 350"),
                     ({"one": 900}, "data bit low 900"), ({"zero": 1200}, "data bit low 1200"),
                     ({"zero": 1800}, "data bit low 1800"), ({"total": 1950}, "bit period 1950")):
        bus, a, _, _ = await cec_setup(dut, **kw)
        await a.send([0x40, 0x9B])
        await cec_done(dut, bus)
        assert any(v.startswith(what) for v in bus.violations), (what, bus.violations)
    # free_bits counts from the end of the last bit; the line rose 0.375 bit (ACK 0) or 0.75 bit (ACK 1) before that
    for data, free, want in (([0x40, 0x82], 6.5, "needs 7"), ([0x80, 0x82], 4.5, "needs 5"),
                             ([0x45], 2, "needs 3")):
        bus, a, _, _ = await cec_setup(dut)
        await a.send([0x45] if want == "needs 3" else [0x40, 0x82])
        await a.send(data, free_bits=free)
        await cec_done(dut, bus)
        assert len(bus.violations) == 1 and bus.violations[0].endswith(want), (want, bus.violations)


# ---- HD44780 character display, 4-bit bus (R162) ----

async def lcd_setup(dut, us=2, lcd_kw=None, **host_kw):
    """The design's stand-in is an LcdHost on plain wires; internal times run at `us` clocks per microsecond."""
    await start(dut)
    w = LcdWires()
    lcd = Lcd(dut.clk, w.get, us=us, **(lcd_kw or {}))
    cocotb.start_soon(lcd.run())
    return lcd, LcdHost(dut.clk, w, lcd, **host_kw), w


async def lcd_done(dut, lcd):
    await ClockCycles(dut.clk, 5)
    lcd.stop()
    await ClockCycles(dut.clk, 2)


@cocotb.test(timeout_time=60, timeout_unit="ms")
async def test_lcd_session(dut):
    """Power-on, two lines of text, read back, a custom character, the address counter's wraps, a decrement; at both
    ends of the read delay and with a display 3 times slower than nominal (the busy flag paces the controller)."""
    for kw in ({}, {"out_delay": 1}, {"slow": 3.0}):
        lcd, h, _ = await lcd_setup(dut, lcd_kw=kw)
        await h.init()
        for b in b"Hello":
            await h.write(b, 1)
        await h.write(0x80 | 0x40)
        for b in b"chip":
            await h.write(b, 1)
        assert (lcd.text(0, 6), lcd.text(1, 5), lcd.on, lcd.two_lines) == (b"Hello ", b"chip ", True, True)
        await h.write(0x80 | 0x01)
        assert [await h.read() for _ in range(3)] == list(b"ell")
        await h.write(0x40 | 0x08)                   # CGRAM, character 1
        for b in (0x15, 0x0A, 0x1F):
            await h.write(b, 1)
        assert bytes(lcd.cgram[8:11]) == b"\x15\x0a\x1f"
        await h.write(0x80 | 0x27)
        await h.write(0x41, 1)
        await h.write(0x42, 1)                       # 0x27 -> 0x40
        assert (lcd.ddram[0x27], lcd.ddram[0x40]) == (0x41, 0x42)
        await h.write(0x04)                          # decrement, from 0x41
        await h.write(0x43, 1)
        await h.write(0x44, 1)
        assert (lcd.ddram[0x41], lcd.ddram[0x40], lcd.ac) == (0x43, 0x44, 0x27)
        await lcd_done(dut, lcd)
        assert lcd.violations == [] and lcd.polls > 50, (kw, lcd.violations, lcd.polls)
        assert lcd.log[:8] == [("nibble", 3)] * 3 + [("nibble", 2), ("ins", 0x28), ("ins", 0x0C), ("ins", 1), ("ins", 6)]


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_lcd_wire_timing(dut):
    """By hand: after a clear, the bus of one status read. E is high 30 clocks; the display drives from the 22nd: BF 1
    and address 0 (nibbles 0x8, 0x0), wrong data before; pulled up to 0xF once E has fallen."""
    lcd, h, w = await lcd_setup(dut)
    await h.init()
    await h.write(0x01)
    seen = []

    async def record():
        while True:
            await FallingEdge(dut.clk)
            seen.append((w.e, lcd.levels()))
    rec = cocotb.start_soon(record())
    await h._pulse(0, 1)
    await h._pulse(0, 1)
    rec.cancel()
    runs = []
    for x in seen:
        if runs and runs[-1][0] == x:
            runs[-1][1] += 1
        else:
            runs.append([x, 1])
    high = [r for r in runs if r[0][0]]
    assert [r[0][1] for r in high if r[1] > 1] == [0x7, 0x8, 0xF, 0x0], runs
    assert all(abs(r[1] - n) <= 1 for r, n in zip([r for r in high if r[1] > 1], (22, 8, 22, 8))), runs
    assert seen[-1] == (0, 0xF) and lcd.violations == [], (seen[-3:], lcd.violations)
    await lcd_done(dut, lcd)


@cocotb.test(timeout_time=30, timeout_unit="ms")
async def test_lcd_violations(dut):
    """Each broken controller is reported as itself; a controller just inside every limit is not."""
    async def session(**kw):
        lcd, h, _ = await lcd_setup(dut, lcd_kw={"initialised": True}, **kw)
        await h.write(0x28)
        for b in b"ab":
            await h.write(b, 1)
        await h.write(0x80)
        got = await h.read()
        await lcd_done(dut, lcd)
        return lcd, got
    lcd, got = await session(setup=4, high=27, low=33, hold=2, d_hold=1, d_setup=12, sample=23)
    assert lcd.violations == [] and got == 0x61, (lcd.violations, got)
    for kw, what in (({"setup": 3}, "RS or RW setup"), ({"high": 26}, "E high 26"), ({"low": 29}, "E cycle 59"),
                     ({"hold": 1, "d_hold": 1}, "RS or RW hold"), ({"d_setup": 11}, "data setup"),
                     ({"d_hold": 0}, "data hold"), ({"release": False}, "contention"),
                     ({"poll": False}, "written while busy")):
        lcd, _ = await session(**kw)
        assert any(v.startswith(what) for v in lcd.violations), (kw, lcd.violations)
    lcd, h, _ = await lcd_setup(dut, lcd_kw={"initialised": True}, sample=21)   # a status read before the data is valid: BF 1 when ready
    await h._wait(200)
    assert await h._pulse(0, 1) == 0xF
    h.sample = 23
    await h._pulse(0, 1)
    assert await h._pulse(0, 1) == 0x0
    await lcd_done(dut, lcd)


@cocotb.test(timeout_time=20, timeout_unit="ms")
async def test_lcd_power_on(dut):
    """Each power-on wait cut short is reported as its own step, and a wrong nibble too; the datasheet's are not."""
    for k, (us_, short) in enumerate(((40000, 39900), (4100, 4000), (100, 50), (37, 0))):
        waits = [40000, 4100, 100, 37]
        waits[k] = short
        lcd, h, _ = await lcd_setup(dut)
        await h.init(waits=waits)
        await lcd_done(dut, lcd)
        assert lcd.violations == [f"power-on step {k + 1} under {us_} us"], (k, lcd.violations)
    lcd, h, _ = await lcd_setup(dut)
    await h._wait(80_010)
    await h._pulse(0, 0, 2)
    await lcd_done(dut, lcd)
    assert lcd.violations == ["power-on step 1: 0x2 instead of 0x3"], lcd.violations


# ---- 1-Wire with the design as the device (R168) ----

async def owh_setup(dut, timing=OWH_NOMINAL, us=4, **slave_attrs):
    """The design's stand-in is R004's OneWireSlave ("ow"); attributes set after construction can break it."""
    await start(dut)
    line = OpenDrainLine(dut.clk)
    slave = OneWireSlave(dut.clk, line, us, hold_us=15)
    slave.hold = 30                     # past the master's latest sample, as real devices do
    for k, v in slave_attrs.items():
        setattr(slave, k, v)
    host = OneWireHost(dut.clk, line, lambda: line._models.get("ow", 0), us, timing)
    task = cocotb.start_soon(slave.serve(timeout_cycles=60_000 * us, idle_us=3000))
    await ClockCycles(dut.clk, 4)
    return host, slave, task, line


@cocotb.test(timeout_time=30, timeout_unit="ms")
async def test_owh_sessions(dut):
    """At the nominal and at both corner timings: ROM read, 8 bytes written and read back with their CRC, no violation."""
    data = [0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x80, 0x55, 0xAA]
    for timing in (OWH_NOMINAL, OWH_FAST, OWH_SLOW):
        host, slave, task, _ = await owh_setup(dut, timing)
        assert await host.reset()
        await host.write(0x33)
        assert list(await host.read(8)) == slave.rom
        assert await host.reset()
        await host.write(0xCC, 0x4E, *data)
        assert await host.reset()
        await host.write(0xCC, 0xBE)
        assert list(await host.read(9)) == data + [crc8(data)], timing
        await host.idle(100)
        assert host.violations == [], (timing, host.violations)
        task.cancel()


@cocotb.test(timeout_time=30, timeout_unit="ms")
async def test_owh_wire_timing(dut):
    """By hand at 4 clocks per us: a reset is low 2000 clocks; a written 0x01 is one low of 24 clocks and seven of
    260, 300 clocks (70 + 5 us) from fall to fall. With nobody on the line there is no presence and 0xFF is read."""
    await start(dut)
    line = OpenDrainLine(dut.clk)
    host = OneWireHost(dut.clk, line, lambda: 0, 4)
    levels = []

    async def record():
        while True:
            await FallingEdge(dut.clk)
            levels.append(line.level())
    rec = cocotb.start_soon(record())
    assert not await host.reset()
    await host.write(0x01)
    assert await host.read(1) == b"\xff"
    rec.cancel()
    levels = [1] + levels
    falls = [k for k in range(1, len(levels)) if levels[k - 1] and not levels[k]]
    lows = [levels.index(1, f) - f for f in falls]
    want = [2000, 24] + [260] * 7 + [12] * 8
    assert len(lows) == len(want) and all(abs(a - b) <= 1 for a, b in zip(lows, want)), lows
    gaps = [b - a for a, b in zip(falls[1:], falls[2:])]
    assert all(abs(g - 300) <= 1 for g in gaps), gaps
    assert host.violations == []


@cocotb.test(timeout_time=30, timeout_unit="ms")
async def test_owh_violations(dut):
    """Each broken device is reported as itself: presence too early, late, short and long, a 0 held too short or too
    long, a 0 that starts late, a pull in a write slot, during a reset and outside any slot."""
    for attrs, what in (({"presence_delay": 10}, "presence starts"), ({"presence_delay": 70}, "presence starts"),
                        ({"presence_len": 50}, "presence lasts"), ({"presence_len": 250}, "presence lasts"),
                        ({"hold": 13}, "a sent 0 ends"), ({"hold": 62}, "a sent 0 lasts")):
        host, slave, task, _ = await owh_setup(dut, **attrs)
        slave.rom = make_rom(0x28, 0)
        await host.reset()
        await host.write(0x33)
        await host.read(1)
        assert len(host.violations) == 1 and host.violations[0].startswith(what), (attrs, host.violations)
        task.cancel()

    async def driven(at_us, len_us, op):
        """A design that pulls once, `at_us` after the operation starts."""
        await start(dut)
        line, drive = OpenDrainLine(dut.clk), [0]
        host = OneWireHost(dut.clk, line, lambda: drive[0], 4)

        async def pull():
            await ClockCycles(dut.clk, round(at_us * 4))
            for v, n in ((1, len_us), (0, 0)):
                drive[0] = v
                line.pull("design", v)
                await ClockCycles(dut.clk, round(n * 4) + 1)
        cocotb.start_soon(pull())
        await op(host)
        return host.violations
    assert await driven(5, 20, lambda h: h.read(1)) == ["a sent 0 starts after the master let go"]
    assert await driven(10, 20, lambda h: h.write(0xFF)) == ["pulls in a write slot"]
    assert await driven(100, 20, lambda h: h.reset()) == ["pulls during the reset pulse"]
    assert await driven(1, 55, lambda h: h.reset()) == []         # a 0 it owed: a reset opens like any slot
    assert await driven(10, 20, lambda h: h.idle(50)) == ["pulls outside any slot"]
