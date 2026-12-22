"""ISO/IEC 7816-3 asynchronous smart card, protocol T=0 (held-out protocol: the design is the interface device,
the reader). Sources for every number are in bench/CHANGELOG.md (R144).

The reader supplies the card's clock (CLK) and reset (RST) and shares one open-drain I/O line with it (pull-up in
the reader: idle high). All of the card's timing counts CLK cycles, so the reader must keep CLK running while it
times the I/O line itself: one elementary time unit (etu) is F / D clock cycles, 372 by default. Cold reset: CLK
runs with RST low for at least 400 clock cycles, then RST goes high, and the card starts its answer-to-reset (ATR)
between 400 and 40000 clock cycles later.

A character is a start bit (low), 8 data bits and a parity bit, one etu each; in the direct convention (TS = 0x3B) a
high level is a 1 and data go least significant bit first, and the parity bit makes the number of 1s in data and
parity even. In T=0 a receiver that finds a parity error pulls I/O low from 10.5 etu after the start edge for 1 to 2
etu (the error signal); the sender looks at the line at 11 etu and, if it is low, sends the character again at least
2 etu after the error signal. Characters start at least 12 etu apart. Two choices no fetched source gives: both
models answer 16 etu after the start of the other side's last character, and a sender gives up after 3 repetitions.

A T=0 command is a 5-byte header (CLA INS P1 P2 P3) from the reader; the card answers with a procedure byte (INS:
send or receive all P3 data bytes) and then a status word SW1 SW2 (0x90 0x00: done).

This is the first held-out protocol in which the design must do two timed things at once: keep CLK running (no
pause: the card counts it) while it sends and samples I/O in units of that clock, and answer a parity error on the
same line inside the character.

SmartCard is the benchmark model (the design is the reader). It is clocked by the CLK pin the design drives (a
rising edge seen at a falling edge of the design clock counts one card clock), reads RST and pulls the shared
`OpenDrainLine`. It records in `violations` anything the reader does against the timing above (RST low too short,
characters under 12 etu apart, also at a change of direction, CLK outside 1-5 MHz or a duty cycle outside 40-60 %, when
`clk_hz` is given) and logs every command in `log`. It holds a 256-byte memory: READ BINARY (INS 0xB0) returns P3
bytes from offset P1 << 8 | P2 (P3 = 0 means 256), UPDATE BINARY (INS 0xD6) writes them; any other INS answers
SW 0x6D 0x00 without a procedure byte. Options: `bad_parity` (indices of the card's characters, counted from the
first ATR character, sent once with a wrong parity bit), `nack` (indices of the reader's characters the card
answers with an error signal once even though their parity is right), `atr_delay` (card clocks from RST high to the
ATR's start edge), `answer_etu` (R156: etu from the reader's last start edge to the card's answer, 16 by default).

Reader is its partner, used by the self-tests and by a design's harness as an independent reference: it drives CLK
(`half` design clocks per half period), RST and the line, activates the card, reads the ATR and runs commands, with
the same parity check, error signal and repetition. Not modelled: inverse convention (TS 0x3F), PPS, T=1, the extra
guard time N, procedure bytes other than INS (INS XOR 0xFF, NULL 0x60), clock stop, voltage classes.
"""
from cocotb.triggers import FallingEdge

DEFAULT_ATR = bytes([0x3B, 0x02, 0x14, 0x50])    # TS direct, T0: no interface bytes, 2 historical bytes
ETU = 372
RST_LOW_MIN = 400                                # card clocks with RST low before RST rises
ATR_MIN, ATR_MAX = 400, 40000                    # card clocks from RST rising to the ATR's first start edge
CHAR_ETU = 12                                    # minimum start-to-start, either direction (the reader is held to it)
TURN_ETU = 16                                    # model choice, not sourced: both models answer 16 etu after the
                                                 # other side's last start (a card may answer later)
MAX_REPEATS = 3                                  # model choice, not sourced: repetitions before a sender gives up


def parity(b: int) -> int:
    """The parity bit for data byte `b`: 1 when `b` has an odd number of 1s, so data and parity hold an even number."""
    return bin(b & 0xFF).count("1") & 1


def char_bits(b: int, bad_parity: bool = False) -> list[int]:
    """Line levels, one per etu, of one character in the direct convention: start, 8 data LSB first, parity."""
    return [0] + [(b >> i) & 1 for i in range(8)] + [parity(b) ^ int(bad_parity)]


class _Reset(Exception):
    pass


class _Port:
    """Character transfer on the shared line, timed in card clocks (`self.t`, counted by `_tick`)."""

    def __init__(self, clk, line, name, etu):
        self.clk, self.line, self.name, self.etu = clk, line, name, etu
        self.t = 0                    # card clocks counted
        self.turn = TURN_ETU          # etu from the other side's last start to an answer
        self.last_start = {"me": -10**9, "other": -10**9}
        self.repeats = 0              # characters sent again after an error signal
        self.signalled = 0            # error signals given

    async def _tick(self) -> None:
        raise NotImplementedError

    async def _until(self, t: int) -> None:
        while self.t < t:
            await self._tick()

    async def send_char(self, b: int, bad_parity: bool = False) -> bool:
        """Send one character (again after each error signal, up to MAX_REPEATS times); True if it was taken."""
        for attempt in range(MAX_REPEATS + 1):
            await self._until(max(self.last_start["me"] + CHAR_ETU * self.etu,
                                  self.last_start["other"] + self.turn * self.etu))
            t0 = self.t
            self.last_start["me"] = t0
            for k, v in enumerate(char_bits(b, bad_parity and attempt == 0)):
                self.line.pull(self.name, 1 - v)
                await self._until(t0 + (k + 1) * self.etu)
            self.line.pull(self.name, 0)                       # released at 10 etu
            await self._until(t0 + 11 * self.etu)
            if self.line.level():
                return True
            self.repeats += 1
            while not self.line.level():                       # the error signal
                await self._tick()
            await self._until(self.t + 2 * self.etu)
        return False

    async def recv_char(self, nack: bool = False, timeout: int | None = None):
        """Wait for a start edge (None after `timeout` card clocks), sample each bit in its middle, and give the
        error signal on a parity error (or when `nack`); return the byte once a character arrives whole."""
        while True:
            end = None if timeout is None else self.t + timeout
            while self.line.level():
                if end is not None and self.t >= end:
                    return None
                await self._tick()
            t0 = self.t
            self.last_start["other"] = t0
            bits = []
            for k in range(10):
                await self._until(t0 + k * self.etu + self.etu // 2)
                bits.append(self.line.level())
            b = sum(bits[1 + i] << i for i in range(8))
            if bits[0] == 0 and bits[9] == parity(b) and not nack:
                await self._until(t0 + 11 * self.etu)              # past the sender's check
                return b
            await self._until(t0 + 10 * self.etu + self.etu // 2)  # error signal from 10.5 etu, for 1 etu
            self.line.pull(self.name, 1)
            self.signalled += 1
            await self._until(self.t + self.etu)
            self.line.pull(self.name, 0)
            nack = False


class SmartCard(_Port):
    def __init__(self, clk, get_cclk, get_rst, line, atr: bytes = DEFAULT_ATR, atr_delay: int = 1000,
                 etu: int = ETU, bad_parity=(), nack=(), clk_hz: float | None = None, name: str = "card",
                 answer_etu: int = TURN_ETU):
        super().__init__(clk, line, name, etu)
        assert CHAR_ETU <= answer_etu <= 9600, "a card answers within the work waiting time (9600 etu by default)"
        self.turn = answer_etu
        self.get_cclk, self.get_rst = get_cclk, get_rst
        self.atr, self.atr_delay, self.clk_hz = bytes(atr), atr_delay, clk_hz
        self.bad_parity, self.nack = set(bad_parity), set(nack)
        self.memory = bytearray((i * 7 + 3) & 0xFF for i in range(256))
        self.log: list[tuple] = []
        self.violations: list[str] = []
        self.atr_sent = 0
        self._prev, self._rst_prev, self._dclk = 0, 0, 0
        self._rise, self._fall, self._sent, self._rcvd = None, None, 0, 0
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def _violation(self, what: str) -> None:
        if what not in self.violations:
            self.violations.append(what)

    async def _tick(self) -> None:
        """Advance one card clock (a rising CLK edge); check the clock's frequency and duty cycle; raise _Reset when
        RST falls."""
        while True:
            await FallingEdge(self.clk)
            if self._stopped:
                raise _Reset()
            self._dclk += 1
            v, rst = self.get_cclk(), self.get_rst()
            if self._rst_prev and not rst:
                self._rst_prev = rst
                raise _Reset()
            self._rst_prev = rst
            if v and not self._prev:
                if self.clk_hz and self._rise is not None:
                    period = self._dclk - self._rise
                    f = self.clk_hz / period
                    if not 1e6 <= f <= 5e6:
                        self._violation(f"CLK {f / 1e6:.3f} MHz")
                    if self._fall is not None and not 0.4 <= (self._fall - self._rise) / period <= 0.6:
                        self._violation("CLK duty cycle")
                self._rise = self._dclk
                self._prev = v
                self.t += 1
                return
            if self._prev and not v:
                self._fall = self._dclk
            self._prev = v

    async def run(self) -> None:
        """Serve the reader until stop(); a falling RST starts a new activation (warm reset)."""
        while not self._stopped:
            try:
                await self._session()
            except _Reset:
                self.line.pull(self.name, 0)
                if not self._stopped:
                    self.log.append(("reset",))

    async def _session(self) -> None:
        while self.get_rst():                                  # wait for RST low (a reset)
            await self._tick()
        low_from = self.t
        while not self.get_rst():
            await self._tick()
        if self.t - low_from < RST_LOW_MIN:
            self._violation(f"RST low {self.t - low_from} clocks")
        self.last_start = {"me": -10**9, "other": -10**9}
        await self._until(self.t + self.atr_delay)
        for b in self.atr:
            await self._send(b)
        self.atr_sent += 1
        self.log.append(("atr", self.atr))
        while True:
            header = bytes([await self._recv() for _ in range(5)])
            cla, ins, p1, p2, p3 = header
            n = p3 or 256
            off = (p1 << 8 | p2) & 0xFF
            if ins == 0xB0:
                await self._send(ins)
                data = bytes(self.memory[(off + i) & 0xFF] for i in range(n))
                for b in data:
                    await self._send(b)
                self.log.append(("read", header, data))
            elif ins == 0xD6:
                await self._send(ins)
                data = bytes([await self._recv() for _ in range(n)])
                for i, b in enumerate(data):
                    self.memory[(off + i) & 0xFF] = b
                self.log.append(("update", header, data))
            else:
                await self._send(0x6D)
                await self._send(0x00)
                self.log.append(("unknown", header))
                continue
            await self._send(0x90)
            await self._send(0x00)

    async def _send(self, b: int) -> None:
        self.line.pull(self.name, 0)
        if not await self.send_char(b, self._sent in self.bad_parity):
            self.log.append(("gave up", self._sent, b))
        self._sent += 1

    async def _recv(self) -> int:
        start_me, start_other = self.last_start["me"], self.last_start["other"]
        b = await self.recv_char(self._rcvd in self.nack)
        first = self.last_start["other"]
        if first - start_me < CHAR_ETU * self.etu and start_other < start_me:
            self._violation("reader turned the line round under 12 etu")
        elif start_other > start_me and first - start_other < CHAR_ETU * self.etu:
            self._violation("reader characters under 12 etu apart")
        self._rcvd += 1
        return b


class Reader(_Port):
    """The reference interface device: drives CLK (`half` design clocks high, then low), RST and the line."""

    def __init__(self, clk, set_cclk, set_rst, line, half: int = 8, etu: int = ETU, bad_parity=(), nack=(),
                 name: str = "reader"):
        super().__init__(clk, line, name, etu)
        self.set_cclk, self.set_rst, self.half = set_cclk, set_rst, half
        self.bad_parity, self.nack = set(bad_parity), set(nack)
        self._sent, self._rcvd = 0, 0

    async def _tick(self) -> None:
        self.set_cclk(1)
        for _ in range(self.half):
            await FallingEdge(self.clk)
        self.set_cclk(0)
        for _ in range(self.half):
            await FallingEdge(self.clk)
        self.t += 1

    async def activate(self, rst_low: int = 500, timeout: int = ATR_MAX + 2000):
        """Cold reset: RST low for `rst_low` card clocks with CLK running, RST high, read the ATR (TS then T0's
        historical bytes; no interface bytes are modelled). Returns the ATR, or None if none starts in time."""
        self.set_rst(0)
        self.line.pull(self.name, 0)
        await self._until(self.t + rst_low)
        self.set_rst(1)
        self.last_start = {"me": -10**9, "other": -10**9}
        ts = await self._recv(timeout)
        if ts is None:
            return None
        t0 = await self._recv()
        return bytes([ts, t0] + [await self._recv() for _ in range(t0 & 0x0F)])

    async def command(self, header: bytes, data: bytes = b""):
        """One T=0 command; returns (data received, SW1 SW2)."""
        for b in header:
            await self._send(b)
        ins, n = header[1], header[4] or 256
        proc = await self._recv()
        if proc != ins:
            return b"", bytes([proc, await self._recv()])
        if data:
            for b in data:
                await self._send(b)
            got = b""
        else:
            got = bytes([await self._recv() for _ in range(n)])
        return got, bytes([await self._recv(), await self._recv()])

    async def _send(self, b: int) -> None:
        await self.send_char(b, self._sent in self.bad_parity)
        self._sent += 1

    async def _recv(self, timeout=None):
        b = await self.recv_char(self._rcvd in self.nack, timeout)
        if b is not None:
            self._rcvd += 1
        return b
