"""I2C models, timed in clock cycles of the design clock.

I2C lines are open-drain: anyone may pull a line low, nobody drives it high, and a pull-up makes it high otherwise.
`OpenDrainLine` resolves one line (wired-AND) from every party that can pull it and feeds the result back to the
design's input pin.

I2cSlave  is the benchmark model: the design is the I2C master, the model is a small register-pointer memory (like
          an EEPROM). It sees the lines once per design clock (on its falling edge), so it also works on the
          gate-level netlist. It ACKs its own address and every written byte, NACKs other addresses, can stretch the
          clock after every ACK bit, and handles repeated START. It raises AssertionError on a protocol error.
I2cMaster is its partner, used by the self-tests and by designs that act as an I2C slave.

Transfers the slave understands:
  write:            START, addr+W, ptr, data...                  STOP   (mem[ptr++] = data)
  read:             START, addr+R, data...                       STOP   (data = mem[ptr++], master ACKs all but last)
  write then read:  START, addr+W, ptr, repeated START, addr+R, data..., STOP
The slave logs every event in `log`: ("start",), ("restart",), ("addr", a, "W"|"R", acked), ("write", byte),
("read", byte, master_acked), ("stop",).
"""
from cocotb.triggers import FallingEdge


class OpenDrainLine:
    """One open-drain line with a pull-up.

    pullers:   callables returning 1 while that party pulls the line low (e.g. the design's output enable with a
               0 output; see `design_puller`).
    observers: setters that receive the resolved level (e.g. in_bit(dut, "uio_in", k) for the design's input).
    Models pull the line directly with `pull(owner, low)`. Run `run()` (e.g. cocotb.start_soon(line.run()); end it with `stop()`) so that changes made by
    the design reach the observers every clock.
    """

    def __init__(self, clk, pullers=(), observers=()):
        self.clk = clk
        self.pullers = list(pullers)
        self.observers = list(observers)
        self._models: dict[str, int] = {}
        self._stopped = False

    def stop(self) -> None:
        """End run() at its next clock, so a finished test leaves no task driving the observers."""
        self._stopped = True

    def level(self) -> int:
        design = [p() for p in self.pullers]    # every puller is asked every time, so its own checks run (R078)
        if any(self._models.values()):
            return 0
        return 0 if any(design) else 1

    def pull(self, owner: str, low: int) -> None:
        self._models[owner] = 1 if low else 0
        self._push()

    def _push(self) -> None:
        v = self.level()
        for obs in self.observers:
            obs(v)

    async def run(self) -> None:
        while not self._stopped:
            self._push()
            await FallingEdge(self.clk)


def design_puller(get_out, get_oe):
    """Puller for a design pin with an output enable: it pulls low when enabled and driving 0.
    Open-drain discipline (R064 in both designs' harnesses, moved here in the R078 review): a design must never turn
    its driver on with value 1, which would fight a party pulling the line low; the puller raises AssertionError the
    first time the line resolves while that is so."""
    def puller():
        if get_oe() == 1 and get_out() == 1:
            raise AssertionError("open-drain pin driven high (driver on with value 1)")
        return 1 if (get_oe() == 1 and get_out() == 0) else 0
    return puller


class I2cSlave:
    def __init__(self, clk, sda: OpenDrainLine, scl: OpenDrainLine, address: int = 0x50, stretch: int = 0,
                 mem=None, name: str = "slave", valid_delay: int = 0):
        """`valid_delay` (R084): clocks after SCL falls before the slave's new SDA value (ACK, read data, release)
        appears; 0 = at once. The spec's data valid time t_VD;DAT is at most 3.45 us in standard mode (207 clocks at
        60 MHz) and 0.9 us in fast mode (54); a master must keep SCL low long enough (t_LOW >= t_VD;DAT + t_SU;DAT),
        so SCL rising while the slave's change is still on its way is an error."""
        assert 0 <= address < 128 and stretch >= 0 and valid_delay >= 0
        self.clk, self.sda, self.scl = clk, sda, scl
        self.valid_delay = valid_delay
        self._low = 0
        self._pending = None  # (low, clocks left) of a delayed SDA change
        self.address, self.stretch, self.name = address, stretch, name
        self.mem = list(mem) if mem is not None else [(i * 7 + 3) & 0xFF for i in range(256)]
        assert len(self.mem) == 256
        self.ptr = 0
        self.log: list[tuple] = []

    def _drive_sda(self, low: int) -> None:
        self._pending = None
        self._low = low
        self.sda.pull(self.name, low)

    def _next_sda(self, low: int) -> None:
        """Change SDA after a falling SCL edge, `valid_delay` clocks later (the last call in a clock wins)."""
        if not self.valid_delay:
            self._drive_sda(low)
        elif low == self._low:
            self._pending = None
        else:
            self._pending = (low, self.valid_delay)

    async def serve(self, stops: int = 1, timeout_cycles: int | None = None) -> list[tuple]:
        """Follow the bus until `stops` STOP conditions have been seen; return the event log."""
        phase = "idle"      # idle | addr | write | read | ignore
        bits = 0            # rising SCL edges seen in the current byte (9 = ACK bit done)
        shift = 0
        first_write = True  # the first byte written after addr+W sets the pointer
        master_ack = 0
        stretch_left = 0
        seen_stops = 0
        cycles = 0
        prev_scl, prev_sda = self.scl.level(), self.sda.level()
        self._drive_sda(0)
        self.scl.pull(self.name, 0)

        def mid_byte() -> bool:
            # A START or STOP happens while SCL is high, i.e. during a clock already counted as the first bit of a
            # new byte (bits == 1). From the second bit on it is inside a byte: a bus error.
            return phase in ("addr", "write", "read") and bits > 1

        while True:
            await FallingEdge(self.clk)
            cycles += 1
            if timeout_cycles is not None and cycles > timeout_cycles:
                raise TimeoutError(f"I2C: only {seen_stops} of {stops} STOPs within {timeout_cycles} cycles")
            if stretch_left:
                stretch_left -= 1
                if stretch_left == 0:
                    self.scl.pull(self.name, 0)
            if self._pending:
                low, left = self._pending
                if left <= 1:
                    self._drive_sda(low)
                else:
                    self._pending = (low, left - 1)
            scl, sda = self.scl.level(), self.sda.level()

            if prev_scl == 1 and scl == 1 and sda != prev_sda:
                # SDA moved while SCL was high: a START or a STOP.
                assert not mid_byte(), (
                    f"I2C: {'START' if sda == 0 else 'STOP'} after {bits - 1} bits of a byte "
                    "(SDA must only change while SCL is low)")
                self._drive_sda(0)
                if sda == 0:
                    self.log.append(("restart",) if phase != "idle" else ("start",))
                    phase, bits, shift = "addr", 0, 0
                else:
                    self.log.append(("stop",))
                    phase = "idle"
                    seen_stops += 1
                    if seen_stops >= stops:
                        return self.log

            elif prev_scl == 0 and scl == 1:
                # Rising SCL: the sampling edge. Sample the value held before the edge and require it to hold.
                assert not self._pending, (
                    f"I2C: SCL rose before the slave's data was valid ({phase}, bit {bits}): SCL low shorter "
                    f"than the slave's data valid time of {self.valid_delay} clocks")
                assert sda == prev_sda, (
                    f"I2C: SDA changed on the clock SCL rose ({phase}, bit {bits}): setup/hold violation")
                if phase in ("addr", "write"):
                    if bits < 8:
                        shift = (shift << 1) | sda
                    bits += 1
                elif phase == "read":
                    if bits == 8:
                        master_ack = 1 if sda == 0 else 0
                    bits += 1

            elif prev_scl == 1 and scl == 0:
                # Falling SCL: the slave changes SDA only now, while SCL is low.
                if phase in ("addr", "write") and bits == 8:
                    if phase == "addr":
                        a, rw = shift >> 1, shift & 1
                        match = a == self.address
                        self.log.append(("addr", a, "R" if rw else "W", match))
                        self._addr_rw = rw
                        self._match = match
                        self._next_sda(1 if match else 0)
                    else:
                        self.log.append(("write", shift))
                        if first_write:
                            self.ptr = shift
                            first_write = False
                        else:
                            self.mem[self.ptr] = shift
                            self.ptr = (self.ptr + 1) & 0xFF
                        self._next_sda(1)
                elif phase in ("addr", "write") and bits == 9:
                    self._next_sda(0)
                    if phase == "addr":
                        if not self._match:
                            phase = "ignore"
                        elif self._addr_rw:
                            phase = "read"
                            self._next_sda(1 - ((self.mem[self.ptr] >> 7) & 1))
                        else:
                            phase = "write"
                            first_write = True
                    bits, shift = 0, 0
                    if phase != "ignore":
                        stretch_left = self._start_stretch()
                elif phase == "read":
                    byte = self.mem[self.ptr]
                    if 1 <= bits <= 7:
                        self._next_sda(1 - ((byte >> (7 - bits)) & 1))
                    elif bits == 8:
                        self._next_sda(0)  # release for the master's ACK
                    elif bits == 9:
                        self.log.append(("read", byte, master_ack))
                        self.ptr = (self.ptr + 1) & 0xFF
                        bits = 0
                        if master_ack:
                            self._next_sda(1 - ((self.mem[self.ptr] >> 7) & 1))
                        else:
                            phase = "ignore"
                        if phase != "ignore":
                            stretch_left = self._start_stretch()

            prev_scl, prev_sda = scl, sda

    def _start_stretch(self) -> int:
        """Hold SCL low for `stretch` clocks after an ACK bit (not after a NACK). Returns the clocks to hold."""
        if self.stretch:
            self.scl.pull(self.name, 1)
        return self.stretch


class I2cMaster:
    """Bit-level I2C master. Pulls lines with set_sda_low / set_scl_low (1 = pull low) and reads them back with
    get_sda / get_scl, like a design would. With honor_stretch=False it ignores clock stretching (a broken master,
    for negative tests)."""

    def __init__(self, clk, set_sda_low, set_scl_low, get_sda, get_scl, half_period: int = 4,
                 honor_stretch: bool = True, timeout_cycles: int = 10_000):
        assert half_period >= 2
        self.clk = clk
        self.set_sda_low, self.set_scl_low, self.get_sda, self.get_scl = set_sda_low, set_scl_low, get_sda, get_scl
        self.half, self.honor, self.timeout = half_period, honor_stretch, timeout_cycles
        self.set_sda_low(0)
        self.set_scl_low(0)
        self._scl_low = False

    async def _wait(self, n: int) -> None:
        for _ in range(n):
            await FallingEdge(self.clk)

    async def _scl_high(self) -> None:
        self.set_scl_low(0)
        self._scl_low = False
        if self.honor:
            waited = 0
            await FallingEdge(self.clk)
            while self.get_scl() == 0:
                await FallingEdge(self.clk)
                waited += 1
                assert waited < self.timeout, "I2C master: SCL held low forever"
        await self._wait(self.half)

    async def _scl_low_(self) -> None:
        self.set_scl_low(1)
        self._scl_low = True

    async def start(self) -> None:
        if self._scl_low:  # repeated START: bring both lines high first
            self.set_sda_low(0)
            await self._wait(self.half)
            await self._scl_high()
        self.set_sda_low(1)
        await self._wait(self.half)
        await self._scl_low_()
        await self._wait(self.half)

    async def stop(self) -> None:
        self.set_sda_low(1)
        await self._wait(self.half)
        await self._scl_high()
        self.set_sda_low(0)
        await self._wait(self.half)

    async def write_bit(self, b: int) -> None:
        self.set_sda_low(1 - b)
        await self._wait(self.half)
        await self._scl_high()
        await self._scl_low_()

    async def read_bit(self) -> int:
        self.set_sda_low(0)
        await self._wait(self.half)
        await self._scl_high()
        v = self.get_sda()
        await self._scl_low_()
        return v

    async def write_byte(self, byte: int) -> bool:
        """Send 8 bits MSB first; return True if the slave ACKed."""
        for i in range(7, -1, -1):
            await self.write_bit((byte >> i) & 1)
        return await self.read_bit() == 0

    async def read_byte(self, ack: bool) -> int:
        v = 0
        for _ in range(8):
            v = (v << 1) | await self.read_bit()
        await self.write_bit(0 if ack else 1)
        return v

    async def write(self, addr: int, data) -> list[bool]:
        await self.start()
        acks = [await self.write_byte(addr << 1)]
        if acks[0]:
            for b in data:
                acks.append(await self.write_byte(b))
        await self.stop()
        return acks

    async def write_read(self, addr: int, wdata, n: int) -> tuple[list[bool], list[int]]:
        """Write `wdata` (usually the register pointer), repeated START, read `n` bytes. Returns (acks, data)."""
        await self.start()
        acks = [await self.write_byte(addr << 1)]
        for b in wdata:
            acks.append(await self.write_byte(b))
        await self.start()
        acks.append(await self.write_byte((addr << 1) | 1))
        data = [await self.read_byte(ack=i < n - 1) for i in range(n)]
        await self.stop()
        return acks, data
