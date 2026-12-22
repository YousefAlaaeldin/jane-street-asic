"""HD44780 character display on its 4-bit parallel bus (held-out protocol: the design is the controller, the MPU side).
Sources for every number are in bench/CHANGELOG.md (R162).

Seven lines: D4-D7 (bidirectional, pulled up inside the display), RS (0 instruction, 1 data), RW (1 read) and E. The
display takes RS and RW at E's rising edge and written data at its falling edge; on a read it drives D4-D7 while E is
high. A byte is two E pulses, high nibble first. While it works on an instruction the display is busy: only the busy
flag may be read (RS 0, RW 1: BF on D7 of the first nibble, then the address counter), and the next instruction must
wait until it is 0. After power-on the display is taken to be in no known state: it needs the datasheet's
"initializing by instruction": 40 ms, function set 0x3 as a single pulse, 4.1 ms, 0x3, 100 us, 0x3, then 0x2 (4-bit
bus), each a single pulse and before BF can be read.

This is the first held-out protocol with a parallel bus: four data pins and two control pins that must be stable
around a strobe, and a data bus that both sides drive in turn.

Lcd is the benchmark model. `get_pins()` returns (E, RS, RW, D4-D7 value, D4-D7 direction mask) of the design; the
model resolves the bus (`levels()`) and gives it to `set_levels` once a clock. Bus times are design clocks at 60 MHz,
rounded up, for a 2.7-4.5 V supply; internal times are microseconds scaled by `us` clocks per microsecond.
  ddram, cgram    the memories; text(line, n) reads the display's text
  log             ("ins", byte), ("data", byte), ("read", byte), ("nibble", value) for single pulses; status reads
                  are counted in `polls`
  violations      each kind once: bus timing, contention, undriven data, access while busy, power-on waits
`out_delay` is the read data delay in clocks (22, the maximum, by default): before it the bus shows wrong data. `slow`
multiplies the execution times; `initialised` skips the power-on sequence (the bus is already 4 bits wide). Not modelled: display shift, cursor and font (accepted, no effect), rise and fall times.
LcdHost is its partner and reference: it drives the same pins through an LcdWires; its timings are parameters, so it
can also play broken controllers.
"""
from cocotb.triggers import FallingEdge

T_AS, T_AH, T_PW, T_CYC = 4, 2, 27, 60           # RS, RW before / after E; E high; E rise to rise
T_DSW, T_H, T_DDR, T_DHR = 12, 1, 22, 1          # write data before / after E falls; read data delay, hold
EXEC_US, EXEC_LONG_US = 37, 1520                 # execution times (clear and home take the long one)
POWER_US, WAIT1_US, WAIT2_US = 40000, 4100, 100


class LcdWires:
    """The controller's side of the bus as plain values (for LcdHost)."""

    def __init__(self):
        self.e = self.rs = self.rw = self.d = self.doe = 0

    def get(self):
        return self.e, self.rs, self.rw, self.d, self.doe


class Lcd:
    def __init__(self, clk, get_pins, set_levels=None, us: float = 60, out_delay: int = T_DDR, slow: float = 1.0,
                 initialised: bool = False):
        self.clk, self.get_pins, self.set_levels = clk, get_pins, set_levels
        self.us, self.out_delay, self.slow = us, out_delay, slow
        self.ddram, self.cgram = bytearray(b" " * 128), bytearray(64)
        self.ac, self.in_cgram, self.inc, self.two_lines = 0, False, 1, False
        self.four_bit, self.stage, self.on = initialised, 0, False
        self.log: list[tuple] = []
        self.violations: list[str] = []
        self.polls = 0
        self._t = 0
        self._ready = 0                    # clock at which the display is ready again
        self._stage_t = 0
        self._hi = None                    # first nibble of a write
        self._out = None                   # nibble driven now (None: released)
        self._second = None                # second nibble of a read
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def text(self, line: int, n: int) -> bytes:
        return bytes(self.ddram[0x40 * line:0x40 * line + n])

    def levels(self) -> int:
        _, _, _, d, oe = self.get_pins()
        lcd = 15 if self._out is None else self._out
        return (d & oe) | (lcd & ~oe & 15)

    def busy(self) -> bool:
        return self._t < self._ready

    def _bad(self, what: str) -> None:
        if what not in self.violations:
            self.violations.append(what)

    async def run(self) -> None:
        e0, rs0, rw0, _, _ = self.get_pins()
        d0 = None
        ctl_age = d_age = rise = 10**6      # clocks since RS/RW, the driven data and E's rise last changed
        fall, value, wrote = 10**6, None, False
        while not self._stopped:
            await FallingEdge(self.clk)
            self._t += 1
            e, rs, rw, d, oe = self.get_pins()
            data = (d & oe, oe)
            ctl_age, d_age, rise, fall = ctl_age + 1, d_age + 1, rise + 1, fall + 1
            if (rs, rw) != (rs0, rw0):
                if e and e0:
                    self._bad("RS or RW changed while E was high")
                elif fall < T_AH or (e0 and not e):
                    self._bad("RS or RW hold")
                ctl_age = 0
            if data != d0:
                if wrote and fall < T_H or (e0 and not e and not rw0):
                    self._bad("data hold")
                d_age = 0
            if e and not e0:
                if ctl_age < T_AS:
                    self._bad("RS or RW setup")
                if rise < T_CYC:
                    self._bad(f"E cycle {rise} clocks")
                rise, wrote = 0, False
                value = self._read_nibble(rs) if rw else None
            if e and rw and value is not None:
                self._out = value if rise >= self.out_delay else value ^ 15
                if oe:
                    self._bad("contention: the controller drives the bus during a read")
            if e0 and not e:
                if rise < T_PW:
                    self._bad(f"E high {rise} clocks")
                fall = 0
                if not rw0:
                    wrote = True
                    if oe != 15:
                        self._bad("data not driven on a write")
                    if d_age < T_DSW:
                        self._bad("data setup")
                    self._write_nibble(rs0, d & 15)
            if not e and fall >= T_DHR:
                self._out = None
            if self.set_levels:
                self.set_levels(self.levels())
            e0, rs0, rw0, d0 = e, rs, rw, data

    # ---- what the pulses mean

    def _read_nibble(self, rs: int) -> int:
        if not self.four_bit:
            self._bad("read before the 4-bit bus is set")
            return 15
        if self._hi is not None:
            self._bad("read between the two nibbles of a write")
            self._hi = None
        if self._second is not None:
            v, self._second = self._second, None
            return v
        if rs:
            if self.busy():
                self._bad("data read while busy")
            mem, a = (self.cgram, self.ac & 63) if self.in_cgram else (self.ddram, self.ac)
            b = mem[a]
            self.log.append(("read", b))
            self._step()
            self._start(EXEC_US)
        else:
            self.polls += 1
            b = int(self.busy()) << 7 | self.ac
        self._second = b & 15
        return b >> 4

    def _write_nibble(self, rs: int, v: int) -> None:
        if self._second is not None:
            self._bad("write between the two nibbles of a read")
            self._second = None
        if not self.four_bit:
            self.log.append(("nibble", v))
            self._power_on(rs, v)
            return
        if self._hi is None:
            self._hi = (rs, v)
            if self.busy():
                self._bad("written while busy")
            return
        (rs1, hi), self._hi = self._hi, None
        if rs1 != rs:
            self._bad("RS differs between the two nibbles")
        b = hi << 4 | v
        self.log.append(("data" if rs else "ins", b))
        if rs:
            if self.in_cgram:
                self.cgram[self.ac & 63] = b
            else:
                self.ddram[self.ac] = b
            self._step()
            self._start(EXEC_US)
        else:
            self._instruction(b)

    def _power_on(self, rs: int, v: int) -> None:
        need = {0: POWER_US, 1: WAIT1_US, 2: WAIT2_US, 3: EXEC_US}[self.stage]
        if self._t - self._stage_t < need * self.us:
            self._bad(f"power-on step {self.stage + 1} under {need} us")
        want = 2 if self.stage == 3 else 3
        if rs or v != want:
            self._bad(f"power-on step {self.stage + 1}: {v:#x} instead of {want:#x}")
            return
        self._stage_t = self._t
        if self.stage == 3:
            self.four_bit = True
            self._start(EXEC_US)
        else:
            self.stage += 1

    def _start(self, us_: float) -> None:
        self._ready = self._t + round(us_ * self.slow * self.us)

    def _step(self) -> None:
        a = self.ac + self.inc
        if self.in_cgram:
            self.ac = a & 63
        elif self.two_lines:
            self.ac = {0x28: 0x40, 0x68: 0, -1: 0x67, 0x3F: 0x27}.get(a, a)
        else:
            self.ac = {0x50: 0, -1: 0x4F}.get(a, a)

    def _instruction(self, b: int) -> None:
        long = b < 4
        if b & 0x80:
            self.ac, self.in_cgram = b & 0x7F, False
        elif b & 0x40:
            self.ac, self.in_cgram = b & 0x3F, True
        elif b & 0x20:
            if b & 0x10:
                self._bad("function set back to the 8-bit bus")
            self.two_lines = bool(b & 8)
        elif b & 0x10:
            pass                                            # cursor or display shift: not modelled
        elif b & 8:
            self.on = bool(b & 4)
        elif b & 4:
            self.inc = 1 if b & 2 else -1
        elif b:
            self.ac, self.in_cgram = 0, False
            if b == 1:
                self.ddram[:] = b" " * 128
                self.inc = 1
        self._start(EXEC_LONG_US if long else EXEC_US)


class LcdHost:
    def __init__(self, clk, wires: LcdWires, lcd: Lcd, setup: int = 5, high: int = 30, low: int = 30, hold: int = 3,
                 d_hold: int = 3, d_setup: int | None = None, sample: int = 26, release: bool = True, poll: bool = True):
        self.clk, self.w, self.lcd = clk, wires, lcd
        self.setup, self.high, self.low, self.hold, self.d_hold = setup, high, low, hold, d_hold
        self.d_setup, self.sample, self.release, self.poll = d_setup, sample, release, poll

    async def _wait(self, n: int) -> None:
        for _ in range(n):
            await FallingEdge(self.clk)

    async def _pulse(self, rs: int, rw: int, v: int = 0) -> int:
        """One E pulse with the bus settled `setup` clocks before; returns the bus at `sample` clocks after E rose."""
        w = self.w
        w.rs, w.rw = rs, rw
        late = not rw and self.d_setup is not None
        if rw:
            w.d, w.doe = 0, 0 if self.release else 15       # a controller that keeps driving drives 0
        else:
            w.d, w.doe = (v ^ 15 if late else v), 15
        await self._wait(self.setup)
        w.e = 1
        got = 0
        for k in range(self.high):
            if late and k == self.high - self.d_setup:
                w.d = v
            await FallingEdge(self.clk)
            if k == self.sample - 1:
                got = self.lcd.levels()
        w.e = 0
        await self._wait(min(self.hold, self.d_hold))
        if self.d_hold <= self.hold:
            w.doe = 0
            await self._wait(self.hold - self.d_hold)
            w.rs, w.rw = 0, 0
        else:
            w.rs, w.rw = 1 - rs, rw
            await self._wait(self.d_hold - self.hold)
            w.doe = 0
        await self._wait(max(0, self.low - max(self.hold, self.d_hold) - self.setup))
        return got

    async def ready(self) -> None:
        for _ in range(2000 if self.poll else 0):
            hi = await self._pulse(0, 1)
            await self._pulse(0, 1)
            if not hi & 8:
                return
        assert not self.poll, "the display stays busy"

    async def write(self, b: int, rs: int = 0) -> None:
        await self.ready()
        await self._pulse(rs, 0, b >> 4)
        await self._pulse(rs, 0, b & 15)

    async def read(self) -> int:
        await self.ready()
        hi = await self._pulse(1, 1)
        return hi << 4 | await self._pulse(1, 1)

    async def init(self, waits=(POWER_US, WAIT1_US, WAIT2_US, EXEC_US)) -> None:
        """Power-on, then 4-bit bus, two lines, display on, clear, increment."""
        for us_, v in zip(waits, (3, 3, 3, 2)):
            await self._wait(round(us_ * self.lcd.us) + 5)
            await self._pulse(0, 0, v)
        for b in (0x28, 0x0C, 0x01, 0x06):
            await self.write(b)
