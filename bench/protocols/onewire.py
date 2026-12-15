"""1-Wire models (held-out protocol), timed in clock cycles of the design clock.

1-Wire is one open-drain line with a pull-up (`i2c.OpenDrainLine`). The master starts every time slot by pulling
the line low; how long it stays low carries the bit. All timing is given in microseconds of standard speed and
scaled by `us`, the number of design clocks per microsecond (60 at 60 MHz; the self-tests use 2 or 3 to run fast).

  reset:     master low >= 480 us, releases; slave waits 15-60 us, pulls low 60-240 us (presence);
             the master leaves the line alone for >= 480 us after its release.
  write 1:   master low < 15 us, slot >= 60 us, recovery >= 1 us high before the next slot.
  write 0:   master low 60-120 us.
  read:      master low >= 1 us and releases; a slave sending 0 holds the line low until 15 us after the falling
             edge; the master must sample before then.

OneWireSlave  is the benchmark model: the design is the 1-Wire master, the model is one device with a 64-bit ROM
              (family, 48-bit serial, CRC-8) and an 8-byte scratchpad. It sees the line once per design clock (on
              its falling edge) and judges every slot by the width of its low pulse, so a pulse in a forbidden band
              is an error rather than a guess. It raises AssertionError on a protocol or timing error.
OneWireMaster is its partner, used by the self-tests; its timings are parameters so it can play broken masters.

Commands the slave understands after a reset:
  ROM:       0x33 Read ROM (slave sends 8 bytes), 0xCC Skip ROM, 0x55 Match ROM (master sends 8 bytes),
             0xF0 Search ROM (per bit: slave sends bit, then its complement; master writes the direction).
  function:  0x4E Write Scratchpad (master sends up to 8 bytes), 0xBE Read Scratchpad (slave sends 8 bytes + CRC).
The slave logs every event in `log`: ("reset",), ("rom", cmd), ("match", ok), ("search", done), ("func", cmd),
("write", byte), ("read", byte), ("unknown", cmd).
"""
from cocotb.triggers import FallingEdge

from bench.protocols.i2c import OpenDrainLine

# Standard-speed limits in microseconds.
RESET_MIN = 480       # master reset low, and master's wait after releasing it
WRITE1_MAX = 15       # write-1 low must be shorter than this
WRITE0_MIN, WRITE0_MAX = 60, 120
SLOT_MIN = 60         # falling edge to falling edge, minus recovery
RECOVERY_MIN = 1


def crc8(data) -> int:
    """Dallas/Maxim CRC-8 (x^8 + x^5 + x^4 + 1, LSB first), used for the ROM and the scratchpad."""
    crc = 0
    for byte in data:
        for _ in range(8):
            mix = (crc ^ byte) & 1
            crc >>= 1
            if mix:
                crc ^= 0x8C
            byte >>= 1
    return crc


def make_rom(family: int, serial: int) -> list[int]:
    body = [family & 0xFF] + [(serial >> (8 * i)) & 0xFF for i in range(6)]
    return body + [crc8(body)]


class OneWireSlave:
    def __init__(self, clk, line: OpenDrainLine, us: int, rom=None, presence_delay_us: int = 30,
                 presence_us: int = 120, hold_us: int = 15, name: str = "ow"):
        assert us >= 2, "us >= 2 so that 1 us limits are at least 2 clocks"
        assert 15 <= presence_delay_us <= 60 and 60 <= presence_us <= 240 and 1 <= hold_us <= 15
        self.clk, self.line, self.us, self.name = clk, line, us, name
        self.rom = list(rom) if rom is not None else make_rom(0x28, 0x0000_1234_5678)
        assert len(self.rom) == 8 and crc8(self.rom[:7]) == self.rom[7], "ROM CRC must be valid"
        self.presence_delay, self.presence_len, self.hold = presence_delay_us, presence_us, hold_us
        self.scratch = [0] * 8
        self.log: list[tuple] = []

    # -- logical layer: a generator that yields ("w",) to receive a bit, or ("r", bit) to send one.
    def _rx_byte(self):
        v = 0
        for i in range(8):
            v |= (yield ("w",)) << i
        return v

    def _tx_byte(self, v):
        for i in range(8):
            yield ("r", (v >> i) & 1)

    def _device(self):
        cmd = yield from self._rx_byte()
        self.log.append(("rom", cmd))
        if cmd == 0x33:
            for b in self.rom:
                yield from self._tx_byte(b)
        elif cmd == 0xCC:
            pass
        elif cmd == 0x55:
            got = []
            for _ in range(8):
                got.append((yield from self._rx_byte()))
            ok = got == self.rom
            self.log.append(("match", ok))
            if not ok:
                return
        elif cmd == 0xF0:
            for i in range(64):
                b = (self.rom[i // 8] >> (i % 8)) & 1
                yield ("r", b)
                yield ("r", 1 - b)
                if (yield ("w",)) != b:
                    self.log.append(("search", False))
                    return
            self.log.append(("search", True))
        else:
            self.log.append(("unknown", cmd))
            return
        fcmd = yield from self._rx_byte()
        self.log.append(("func", fcmd))
        if fcmd == 0x4E:
            for i in range(8):
                b = yield from self._rx_byte()
                self.scratch[i] = b
                self.log.append(("write", b))
        elif fcmd == 0xBE:
            for b in self.scratch + [crc8(self.scratch)]:
                yield from self._tx_byte(b)
                self.log.append(("read", b))
        else:
            self.log.append(("unknown", fcmd))

    # -- slot layer
    async def serve(self, timeout_cycles: int, idle_us: int = 1000) -> list[tuple]:
        """Follow the line. Returns the log once the line has stayed high for `idle_us` after at least one reset
        (a legal master never idles that long inside a transfer here); raises TimeoutError after timeout_cycles."""
        us = self.us
        dev = None          # logical-layer generator, None = ignore slots until the next reset
        req = None          # what the current/next slot means to the slave
        cyc = 0
        low_since = None    # cycle the line last fell (master slot start)
        high_since = -10**9  # cycle the line last rose (long ago: the first fall needs no recovery)
        last_fall = None    # previous slot's falling edge
        reset_rise = None   # cycle the last reset pulse ended (presence window runs from here)
        pres_on = pres_off = None
        my_pull_until = None
        seen_reset = False
        presenting = False  # our presence pulse is on the line: a fall then is not the master's
        prev = self.line.level()
        self.line.pull(self.name, 0)

        def advance(value=None):
            nonlocal dev, req
            try:
                req = dev.send(value) if value is not None else next(dev)
            except StopIteration:
                dev, req = None, None

        while True:
            await FallingEdge(self.clk)
            cyc += 1
            if cyc > timeout_cycles:
                raise TimeoutError(f"1-Wire: no end of traffic within {timeout_cycles} cycles")

            # Our own scheduled pulls: presence and read-0 hold.
            if pres_on is not None and cyc == pres_on:
                self.line.pull(self.name, 1)
                presenting = True
            if pres_off is not None and cyc == pres_off:
                self.line.pull(self.name, 0)
                pres_on = pres_off = None
                presenting = False
                # The line may stay low: other devices' presence pulses can be longer. A master that talks inside
                # the presence window is caught by the 480 us check on its next slot.
            if my_pull_until is not None and cyc == my_pull_until:
                self.line.pull(self.name, 0)
                my_pull_until = None  # if the master is still low, the rising edge below judges it

            lvl = self.line.level()
            if prev == 1 and lvl == 0 and not presenting:
                # The master starts a slot (or a reset).
                assert cyc - high_since >= RECOVERY_MIN * us, (
                    f"1-Wire: only {cyc - high_since} clocks high before this slot (recovery >= {RECOVERY_MIN} us)")
                if reset_rise is not None:
                    assert cyc - reset_rise >= RESET_MIN * us, (
                        f"1-Wire: slot {(cyc - reset_rise) / us:.0f} us after reset; master must wait "
                        f">= {RESET_MIN} us for the presence window")
                    reset_rise = None
                elif last_fall is not None and seen_reset:
                    assert cyc - last_fall >= (SLOT_MIN + RECOVERY_MIN) * us, (
                        f"1-Wire: slots {(cyc - last_fall) / us:.0f} us apart (need >= {SLOT_MIN + RECOVERY_MIN})")
                low_since = last_fall = cyc
                if req is not None and req[0] == "r" and req[1] == 0:
                    self.line.pull(self.name, 1)
                    # The line fell one clock before we saw it: hold until hold_us after the master's edge.
                    my_pull_until = cyc + self.hold * us - 1

            elif prev == 0 and lvl == 1 and low_since is not None:
                # End of a master low pulse.
                t = cyc - low_since
                low_since = None
                high_since = cyc
                if t >= RESET_MIN * us:
                    self.log.append(("reset",))
                    seen_reset = True
                    reset_rise = cyc
                    last_fall = None
                    pres_on = cyc + self.presence_delay * us
                    pres_off = pres_on + self.presence_len * us
                    dev = self._device()
                    advance()
                elif t > WRITE0_MAX * us:
                    raise AssertionError(f"1-Wire: {t / us:.1f} us low pulse is neither a slot nor a reset")
                elif req is None:
                    pass  # not addressed: ignore well-formed slots until the next reset
                elif req[0] == "w":
                    if t < WRITE1_MAX * us:
                        advance(1)
                    elif t >= WRITE0_MIN * us:
                        advance(0)
                    else:
                        raise AssertionError(
                            f"1-Wire: write slot low for {t / us:.1f} us, between write-1 (< {WRITE1_MAX}) and "
                            f"write-0 (>= {WRITE0_MIN}): ambiguous")
                else:  # a read slot: the master must let go before the slave does (hold_us after the edge).
                    # One clock of slack: with several devices on the line, the one sending 0 may be seen to
                    # release a clock late, depending on the order the models run in. All devices on one line are
                    # assumed to use the same hold_us.
                    assert t <= self.hold * us, (
                        f"1-Wire: master held a read slot low {t / us:.1f} us (must release before {self.hold} us "
                        f"and sample before the slave lets go)")
                    advance(0)  # the generator ignores the value sent back for a read
            prev = lvl

            if seen_reset and lvl == 1 and pres_off is None and low_since is None and cyc - high_since >= idle_us * us:
                return self.log


class OneWireMaster:
    """Bit-level 1-Wire master. set_low(1) pulls the line low; get_line() reads it back, like a design would.
    Every timing (in microseconds) is a parameter so the self-tests can build broken masters."""

    def __init__(self, clk, set_low, get_line, us: int, reset_us: int = 500, presence_sample_us: int = 70,
                 write1_us: int = 6, write0_us: int = 65, read_low_us: int = 2, sample_us: int = 10,
                 slot_us: int = 70, recovery_us: int = 3, after_reset_us: int = 500):
        self.clk, self.set_low, self.get_line, self.us = clk, set_low, get_line, us
        self.reset_us, self.presence_sample_us, self.after_reset_us = reset_us, presence_sample_us, after_reset_us
        self.write1_us, self.write0_us, self.read_low_us, self.sample_us = write1_us, write0_us, read_low_us, sample_us
        self.slot_us, self.recovery_us = slot_us, recovery_us
        self.set_low(0)

    async def _wait_us(self, t: float) -> None:
        for _ in range(int(round(t * self.us))):
            await FallingEdge(self.clk)

    async def reset(self) -> bool:
        """Reset pulse; returns True if a device answered with a presence pulse."""
        self.set_low(1)
        await self._wait_us(self.reset_us)
        self.set_low(0)
        await self._wait_us(self.presence_sample_us)
        present = self.get_line() == 0
        await self._wait_us(self.after_reset_us - self.presence_sample_us)
        return present

    async def write_bit(self, b: int) -> None:
        low = self.write1_us if b else self.write0_us
        self.set_low(1)
        await self._wait_us(low)
        self.set_low(0)
        await self._wait_us(max(self.slot_us - low, 0) + self.recovery_us)

    async def read_bit(self) -> int:
        self.set_low(1)
        await self._wait_us(self.read_low_us)
        self.set_low(0)
        await self._wait_us(self.sample_us - self.read_low_us)
        v = self.get_line()
        await self._wait_us(self.slot_us - self.sample_us + self.recovery_us)
        return v

    async def write_byte(self, v: int) -> None:
        for i in range(8):
            await self.write_bit((v >> i) & 1)

    async def read_byte(self) -> int:
        v = 0
        for i in range(8):
            v |= (await self.read_bit()) << i
        return v

    async def search(self, max_devices: int = 8) -> list[list[int]]:
        """Search ROM over every device on the line (Maxim's algorithm); returns the ROMs found, as byte lists."""
        found = []
        last_discrepancy = -1
        rom_bits = [0] * 64
        while len(found) < max_devices:
            if not await self.reset():
                break
            await self.write_byte(0xF0)
            last_zero = -1
            for i in range(64):
                a = await self.read_bit()
                b = await self.read_bit()
                if a == 1 and b == 1:
                    return found  # nobody left on the line
                if a != b:
                    d = a
                elif i < last_discrepancy:
                    d = rom_bits[i]
                else:
                    d = 1 if i == last_discrepancy else 0
                if a == 0 and b == 0 and d == 0:
                    last_zero = i
                rom_bits[i] = d
                await self.write_bit(d)
            found.append([sum(rom_bits[8 * k + j] << j for j in range(8)) for k in range(8)])
            last_discrepancy = last_zero
            if last_discrepancy < 0:
                break
        return found
