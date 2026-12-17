"""SWD (Arm Serial Wire Debug) models (held-out protocol), timed in clock cycles of the design clock.

SWD has two lines: SWCLK, always driven by the host, and SWDIO, one bidirectional data line that host and target take
turns to drive, with a pull-up for the turnaround cycles in which neither drives. Bits go LSB first. The target
samples the host's bits on SWCLK rising edges and changes its own bits just after a rising edge, so a host reads a
target bit before the next rising edge. Every transaction (ADIv5):

  request  8 bits from the host: start 1, APnDP, RnW, A[2], A[3], parity (even, over those 4), stop 0, park 1
  turnaround 1 cycle (the host releases SWDIO)
  ACK      3 bits from the target: OK = 1 0 0, WAIT = 0 1 0, FAULT = 0 0 1 (on the wire, in order)
  read OK: 32 data bits and their parity (even) from the target, then a turnaround
  write OK: a turnaround, then 32 data bits and their parity from the host
  WAIT or FAULT: a turnaround, no data phase (the host retries a WAIT; a FAULT stays until ABORT clears it)

A line reset is at least 50 cycles with SWDIO high followed by an idle cycle (SWDIO low); the first request after it
must read DPIDR. Idle cycles between transactions are clocked with SWDIO low.

SwdTarget is the benchmark model: the design is the host (a debug probe), the model a debug port with DPIDR
(`idcode`), CTRL/STAT (power-up requests at bits 28 and 30 are acknowledged at bits 29 and 31; STICKYERR at bit 5),
SELECT, RDBUFF, ABORT (bit 2 clears STICKYERR) and an access port of plain registers addressed by SELECT[7:4] and
A[3:2]. AP reads are posted, as in ADIv5: an AP read returns the previous AP read's value, and RDBUFF the last one.
`acks` scripts the answers to the next AP accesses (e.g. [WAIT, WAIT, FAULT]); after a FAULT every AP access and
every DP access except reading DPIDR or CTRL/STAT and writing ABORT is answered FAULT until ABORT clears it.
Before its first line reset the target ignores the line and does not reply (the host reads ACK 1 1 1 from the
pull-up). It logs every transaction as (rnw, apndp, addr, data, ack) in `log` (data None without a data phase) and
raises AssertionError on a host error, phrased on the wire (L8): a first request after a line reset that is not a
DPIDR read, a bad start, stop, park or parity bit, a write data parity error, SWDIO changing within `hold` design
clocks after SWCLK rose while the host drives it, and the host driving SWDIO while the target does (contention, a
missing turnaround). `out_delay` (default 0, added R057) delays every drive and release of SWDIO by that many
clocks after the target sees SWCLK rise, as a real target's output delay does (C21). JTAG-to-SWD switching and the JTAG port are not modelled (the target speaks SWD only).
SwdHost is its partner, used by the self-tests; flags make it a broken host.
"""
from cocotb.triggers import FallingEdge

OK, WAIT, FAULT = 1, 2, 4


def parity(value: int) -> int:
    """Even parity: the bit that makes the count of ones in value + parity even."""
    return bin(value).count("1") & 1


class SwdLine:
    """SWDIO: either side drives it push-pull; when neither does, the pull-up makes it 1.

    For a design, `design_oe` and `design_out` are callables reading its output enable and output bit, and
    `observers` setters that receive the resolved level (the design's input). Run `run()` so the design's changes
    reach the observers every clock; end it with `stop()`. Models drive with `host(oe, v)` and `target(oe, v)`.
    """

    def __init__(self, clk, design_oe=None, design_out=None, observers=()):
        self.clk, self.design_oe, self.design_out = clk, design_oe, design_out
        self.observers = list(observers)
        self._host = (0, 1)
        self._target = (0, 1)
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def host_oe(self) -> int:
        return self.design_oe() if self.design_oe else self._host[0]

    def target_oe(self) -> int:
        return self._target[0]

    def level(self) -> int:
        if self._target[0]:
            return self._target[1]
        if self.host_oe():
            return self.design_out() if self.design_out else self._host[1]
        return 1

    def host(self, oe: int, v: int = 1) -> None:
        self._host = (oe, v)
        self._push()

    def target(self, oe: int, v: int = 1) -> None:
        self._target = (oe, v)
        self._push()

    def _push(self) -> None:
        v = self.level()
        for obs in self.observers:
            obs(v)

    async def run(self) -> None:
        while not self._stopped:
            self._push()
            await FallingEdge(self.clk)


class SwdTarget:
    def __init__(self, clk, get_swclk, line: SwdLine, idcode: int = 0x2BA01477, hold: int = 1,
                 name: str = "swd", out_delay: int = 0):
        self.clk, self.get_clk, self.line, self.name = clk, get_swclk, line, name
        self.idcode, self.hold = idcode, hold
        self.acks: list[int] = []
        self.log: list[tuple] = []
        self.line_resets = 0
        self.ctrl = self.select = 0
        self.sticky = False
        self.ap: dict[tuple[int, int], int] = {}
        self.posted = self.last_read = 0
        self.out_delay = out_delay  # clocks from the SWCLK rise it sees to its SWDIO drive or release (R057, C21)
        self._pending: list[list] = []  # [clocks left, (oe, level)]
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def _err(self, msg: str) -> None:
        raise AssertionError(f"{self.name}: {msg}")

    async def run(self) -> None:
        proto = self._protocol()
        next(proto)
        prev, hold_left, hold_v = self.get_clk(), 0, 0
        while not self._stopped:
            await FallingEdge(self.clk)
            for p in self._pending:
                p[0] -= 1
                if p[0] == 0:
                    self.line.target(*p[1])
            self._pending = [p for p in self._pending if p[0] > 0]
            if self.line.target_oe() and self.line.host_oe():
                self._err("contention: the host drove SWDIO while the target did (missing turnaround)")
            if hold_left:
                if self.line.host_oe() and self.line.level() != hold_v:
                    self._err(f"SWDIO changed within {self.hold} clocks after SWCLK rose (hold)")
                hold_left -= 1
            c = self.get_clk()
            if c and not prev:
                v = self.line.level()
                if self.line.host_oe():
                    hold_left, hold_v = self.hold, v
                proto.send(v)
            prev = c

    def _out(self, oe: int, v: int) -> None:
        if self.out_delay:
            self._pending.append([self.out_delay, (oe, v)])
        else:
            self.line.target(oe, v)

    def _drive(self, v: int) -> None:
        self._out(1, v)

    def _release(self) -> None:
        self._out(0, 1)

    def _ack(self, apndp: int, rnw: int, addr: int) -> int:
        if not apndp:
            allowed = (rnw and addr in (0, 4)) or (not rnw and addr == 0)
            return FAULT if self.sticky and not allowed else OK
        if self.sticky:
            return FAULT
        a = self.acks.pop(0) if self.acks else OK
        if a == FAULT:
            self.sticky = True
        return a

    def _read(self, apndp: int, addr: int) -> int:
        if apndp:
            v, self.posted = self.posted, self.ap.get((self.select & 0xF0, addr), 0)
        elif addr == 0:
            v = self.idcode
        elif addr == 4:
            req = self.ctrl & 0x50000000
            v = req | (req << 1) | (int(self.sticky) << 5)
        elif addr == 8:
            v = self.last_read  # RESEND
        else:
            v = self.posted  # RDBUFF
        self.last_read = v
        return v

    def _write(self, apndp: int, addr: int, data: int) -> None:
        if apndp:
            self.ap[(self.select & 0xF0, addr)] = data
        elif addr == 0:
            if data & 0x4:
                self.sticky = False  # ABORT.STKERRCLR
        elif addr == 4:
            self.ctrl = data
        elif addr == 8:
            self.select = data

    def _protocol(self):
        """A generator fed one SWDIO level per SWCLK rising edge."""
        reset = need_idr = False
        ones = 0
        while True:
            v = yield
            if not reset:  # before the first line reset the target ignores the line (it does not reply)
                if v:
                    ones += 1
                else:
                    if ones >= 50:
                        reset = need_idr = True
                        self.line_resets += 1
                    ones = 0
                continue
            if v == 0:
                continue  # idle
            bits = [1]
            while len(bits) < 8:
                bits.append((yield))
            if bits == [1] * 8:  # a line reset, or nothing valid
                ones = 8
                while (yield) == 1:
                    ones += 1
                if ones < 50:
                    self._err(f"malformed request: {ones} ones, not a line reset (at least 50)")
                need_idr = True
                self.line_resets += 1
                continue
            _, apndp, rnw, a2, a3, par, stop, park = bits
            if stop != 0 or park != 1:
                self._err(f"request stop/park bits {stop}/{park} (want 0/1)")
            if par != apndp ^ rnw ^ a2 ^ a3:
                self._err("request parity error")
            addr = (a2 << 2) | (a3 << 3)
            if need_idr and not (apndp == 0 and rnw == 1 and addr == 0):
                self._err("the first request after a line reset must read DPIDR")
            yield  # turnaround edge
            ack = self._ack(apndp, rnw, addr)
            for i in range(3):
                self._drive((ack >> i) & 1)
                yield
            data = None
            if ack == OK and rnw:
                data = self._read(apndp, addr)
                for i in range(32):
                    self._drive((data >> i) & 1)
                    yield
                self._drive(parity(data))
                yield
                self._release()
                yield  # turnaround edge
                if apndp == 0 and addr == 0:
                    need_idr = False
            else:
                self._release()
                yield  # turnaround edge
                if ack == OK:
                    data = 0
                    for i in range(32):
                        data |= (yield) << i
                    if (yield) != parity(data):
                        self._err(f"write data parity error (data {data:#010x})")
                    self._write(apndp, addr, data)
            self.log.append((rnw, apndp, addr, data, ack))


class SwdHost:
    """Partner model for the self-tests: drives SWCLK through `set_swclk` with `half` clocks per phase and SWDIO
    through `line`. Broken-host flags: bad_req_parity, bad_data_parity, no_turnaround (keeps driving into the ACK),
    glitch_cycle (inverts SWDIO 2 clocks after SWCLK rises in that cycle, counted from the host's first cycle)."""

    def __init__(self, clk, set_swclk, line: SwdLine, half: int = 4, bad_req_parity=False, bad_data_parity=False,
                 no_turnaround=False, glitch_cycle=None):
        assert half >= 3
        self.clk, self.set_clk, self.line, self.half = clk, set_swclk, line, half
        self.bad_req_parity, self.bad_data_parity = bad_req_parity, bad_data_parity
        self.no_turnaround, self.glitch_cycle = no_turnaround, glitch_cycle
        self.n = 0
        set_swclk(0)

    async def _ticks(self, n: int) -> None:
        for _ in range(n):
            await FallingEdge(self.clk)

    async def _cycle(self, out=None) -> int:
        """One SWCLK cycle, low then high; drives `out` (None: released) and returns SWDIO just before it rises."""
        if out is None:
            self.line.host(0)
        else:
            self.line.host(1, out)
        await self._ticks(self.half)
        v = self.line.level()
        self.set_clk(1)
        if self.glitch_cycle == self.n and out is not None:
            await self._ticks(2)
            self.line.host(1, 1 - out)
            await self._ticks(self.half - 2)
        else:
            await self._ticks(self.half)
        self.set_clk(0)
        self.n += 1
        return v

    async def line_reset(self, ones: int = 56, idle: int = 2) -> None:
        for _ in range(ones):
            await self._cycle(1)
        await self.idle(idle)

    async def idle(self, n: int) -> None:
        for _ in range(n):
            await self._cycle(0)

    async def transfer(self, apndp: int, rnw: int, addr: int, data: int = 0):
        """One transaction; returns (ack, read data or None)."""
        a2, a3 = (addr >> 2) & 1, (addr >> 3) & 1
        p = apndp ^ rnw ^ a2 ^ a3 ^ int(self.bad_req_parity)
        for b in (1, apndp, rnw, a2, a3, p, 0, 1):
            await self._cycle(b)
        await self._cycle(1 if self.no_turnaround else None)  # turnaround
        bits = [await self._cycle(1 if self.no_turnaround else None) for _ in range(3)]
        ack = bits[0] | (bits[1] << 1) | (bits[2] << 2)
        if ack == OK and rnw:
            bits = [await self._cycle(None) for _ in range(33)]
            value = sum(b << i for i, b in enumerate(bits[:32]))
            await self._cycle(None)  # turnaround
            assert bits[32] == parity(value), "host: read data parity error"
            return ack, value
        await self._cycle(None)  # turnaround
        if ack == OK:
            for i in range(32):
                await self._cycle((data >> i) & 1)
            await self._cycle(parity(data) ^ int(self.bad_data_parity))
        return ack, None

    async def retry(self, apndp: int, rnw: int, addr: int, data: int = 0, tries: int = 10):
        """Repeat a transaction while the target answers WAIT; returns (ack, data, number of WAITs)."""
        for waits in range(tries):
            ack, value = await self.transfer(apndp, rnw, addr, data)
            if ack != WAIT:
                return ack, value, waits
        return WAIT, None, tries
