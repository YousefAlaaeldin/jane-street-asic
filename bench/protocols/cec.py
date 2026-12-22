"""HDMI CEC, the one-wire Consumer Electronics Control bus (held-out protocol: the design is an initiator that shares
the bus with other initiators). Sources for every number are in bench/CHANGELOG.md (R156).

One open-drain line with a pull-up (idle high). A bit starts with a falling edge; its value is the width of the low:
a 1 is low 0.6 ms (0.4-0.8), a 0 is low 1.5 ms (1.3-1.7), and bits are 2.4 ms apart (2.05-2.75), falling edge to
falling edge. A frame is a start bit (low 3.7 ms +-0.2, 4.5 ms +-0.2 to the next edge), then 1 to 16 blocks of 10
bits: 8 data bits MSB first, EOM (1 on the last block) and ACK. The first block is the header: the initiator's
address, then the destination's (15: broadcast). A header alone is a poll.

ACK is sent by the initiator as a 1 and read back: the addressed follower turns it into a 0 by pulling the line low
within 0.35 ms of the falling edge and holding it until 1.5 ms. In a broadcast nobody pulls, unless to refuse.
The initiator reads the line at 1.05 ms +-0.2 after a bit's falling edge.

Arbitration: an initiator that sends a 1 in the initiator address (the header's first 4 bits) and reads a 0 has lost:
it lets go of the line at once and leaves the bus to the other, whose frame goes on undamaged. The smaller address
wins. Before a start bit the line must have been free: 7 bit periods after the initiator's own successful frame, 5
after another's (or a lost arbitration), 3 before it sends a failed frame again.

This is the first held-out protocol in which the design must check its own output while it sends, and withdraw inside
the bit when another sender wins.

CecBus is the benchmark model: a follower at `address` that ACKs, judges every edge and logs every frame.
  log         ("ok" | "nack" | "cut", bytes): complete and acknowledged; complete or stopped at a refused block;
              ended before EOM for another reason
  violations  what an initiator did against the timing above (each kind once)
  refuse      indices of blocks (counted over all frames) to refuse once; ack_us: delay of the ACK's low (0-350)
CecInitiator is its partner and reference: it sends with the same rules, and plays the rival. `contend=True` starts
its frame when it sees another start bit begin (`offset_us` later), so both arbitrate. `send` returns "ok", "nack" or
"lost". Its timings are parameters, so it can also play broken initiators. All times are microseconds scaled by `us`
clocks per microsecond. Not modelled: a follower's low-drive error pulse (3.6 ms), and rise and fall times.
"""
from cocotb.triggers import FallingEdge

START_LOW, START_TOTAL = (3500, 3700, 3900), (4300, 4500, 4700)       # min, nominal, max
ZERO_LOW, ONE_LOW, BIT_TOTAL = (1300, 1500, 1700), (400, 600, 800), (2050, 2400, 2750)
SAMPLE = 1050
ACK_MAX = 350
FREE_RETRY, FREE_NEW, FREE_SAME = 3, 5, 7                              # bit periods of free line before a start
BROADCAST = 15


def header(initiator: int, destination: int) -> int:
    return (initiator & 15) << 4 | (destination & 15)


def block_bits(b: int, eom: bool) -> list[int]:
    """The 10 bits of a block as the initiator sends them (ACK as a 1)."""
    return [(b >> (7 - i)) & 1 for i in range(8)] + [int(eom), 1]


class CecBus:
    def __init__(self, clk, line, us: float, address: int = 0, refuse=(), ack_us: int = 100, name: str = "follower"):
        assert 0 <= ack_us <= ACK_MAX
        self.clk, self.line, self.us, self.address, self.name = clk, line, us, address, name
        self.refuse, self.ack_us = set(refuse), ack_us
        self.log: list[tuple] = []
        self.violations: list[str] = []
        self.free_us: list[float] = []        # line-high time before each start bit
        self._blocks = 0
        self._last = None                     # (initiator, ok) of the last frame
        self._t = 0                           # clocks
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def _bad(self, what: str) -> None:
        if what not in self.violations:
            self.violations.append(what)

    def _check(self, what: str, clocks: int, band) -> None:
        if not band[0] <= clocks / self.us <= band[2]:
            self._bad(f"{what} {clocks / self.us:.0f} us")

    async def _run_level(self, level: int, limit: int | None = None):
        """Clocks until the line leaves `level`; None if it is still there after `limit` clocks."""
        n = 0
        while self.line.level() == level:
            if self._stopped or (limit is not None and n >= limit):
                return None
            await FallingEdge(self.clk)
            self._t += 1
            n += 1
        return n

    async def run(self) -> None:
        high = await self._run_level(1)
        first = True
        while not self._stopped and high is not None:
            self.free_us.append(high / self.us)
            blocks, state, tail = await self._frame()
            if self._stopped:
                return
            if state != "noise":
                src = blocks[0] >> 4 if blocks else None
                need = FREE_NEW
                if not first and self._last and src == self._last[0]:
                    need = FREE_SAME if self._last[1] else FREE_RETRY
                if not first and src is not None and self.free_us[-1] < need * BIT_TOTAL[1]:
                    self._bad(f"free time {self.free_us[-1] / BIT_TOTAL[1]:.2f} bits, needs {need}")
                self.log.append((state, bytes(blocks)))
                self._last = (src, state == "ok")
                first = False
            rest = await self._run_level(1)
            high = None if rest is None else tail + rest

    async def _bit(self, pull: bool) -> int:
        """The low of one bit, in clocks from its falling edge; with `pull` the follower makes it a 0 (ACK)."""
        if pull:
            n = round(self.ack_us * self.us)
            for _ in range(n):
                await FallingEdge(self.clk)
                self._t += 1
            self.line.pull(self.name, 1)
            for _ in range(round(ZERO_LOW[1] * self.us) - n):
                await FallingEdge(self.clk)
                self._t += 1
            self.line.pull(self.name, 0)
            low = round(ZERO_LOW[1] * self.us) + (await self._run_level(0) or 0)
        else:
            low = await self._run_level(0) or 0
        return low

    async def _frame(self):
        """From a falling edge: (blocks, state, clocks the line has been high at the return)."""
        low = await self._run_level(0)
        if low is None:
            return [], "noise", 0
        self._check("start bit low", low, START_LOW)
        limit = round(START_TOTAL[2] * self.us) - low + 1
        high = await self._run_level(1, limit)
        if high is None:
            self._bad("start bit without a frame")
            return [], "cut", limit
        self._check("start bit", low + high, START_TOTAL)
        blocks, dest, refused = [], None, False
        while True:
            bits = []
            for k in range(10):
                pull = False
                if k == 9:
                    b = int("".join(map(str, bits[:8])), 2)
                    if dest is None:
                        dest = b & 15
                    refuse = self._blocks in self.refuse
                    self._blocks += 1
                    mine = dest == self.address
                    pull = refuse if dest == BROADCAST else mine and not refuse
                    refused = refused or (refuse if dest == BROADCAST else not pull)
                low = await self._bit(pull)
                if self._stopped:
                    return blocks, "noise", 0
                if pull:
                    self._check("ACK low", low, ZERO_LOW)       # an initiator that holds its own low past it
                elif ONE_LOW[0] <= low / self.us <= ONE_LOW[2]:
                    bits.append(1)
                elif ZERO_LOW[0] <= low / self.us <= ZERO_LOW[2] and k < 9:
                    bits.append(0)
                else:
                    self._bad(f"{'ACK' if k == 9 else 'data'} bit low {low / self.us:.0f} us")
                    bits.append(int(low / self.us < SAMPLE))
                limit = round(BIT_TOTAL[2] * self.us) - low + 1
                if k == 9:
                    blocks.append(b)
                    if bits[8]:
                        return blocks, "nack" if refused else "ok", 0
                high = await self._run_level(1, max(limit, 1))
                if high is None:
                    return blocks, "nack" if refused else "cut", max(limit, 1)
                self._check("bit period", low + high, BIT_TOTAL)
            if len(blocks) == 16:
                self._bad("more than 16 blocks")


class CecInitiator:
    def __init__(self, clk, line, us: float, name: str = "initiator", start=(3700, 4500), one: int = 600,
                 zero: int = 1500, total: int = 2400, arbitrate: bool = True):
        self.clk, self.line, self.us, self.name = clk, line, us, name
        self.start, self.one, self.zero, self.total, self.arbitrate = start, one, zero, total, arbitrate
        self._high = 0

    async def _wait(self, n: int) -> None:
        for _ in range(n):
            await FallingEdge(self.clk)

    def _n(self, us_: float) -> int:
        return round(us_ * self.us)

    async def _bit(self, low: int, total: int, sample: bool = False):
        """Pull `low`, release, read the line at SAMPLE if asked; a read 0 with `sample` returns at once."""
        self.line.pull(self.name, 1)
        await self._wait(self._n(low))
        self.line.pull(self.name, 0)
        if not sample:
            await self._wait(self._n(total) - self._n(low))
            return 1
        await self._wait(self._n(SAMPLE) - self._n(low))
        return self.line.level()

    async def send(self, data, free_bits: float = FREE_NEW, contend: bool = False, offset_us: float = 0) -> str:
        """Wait for `free_bits` bit periods of high line (or, with `contend`, for another's start bit), send."""
        n = 0
        while (self.line.level() == 1) if contend else (n < self._n(free_bits * BIT_TOTAL[1])):
            await FallingEdge(self.clk)
            n = n + 1 if self.line.level() else 0
        if contend:
            await self._wait(self._n(offset_us))
        await self._bit(*self.start)
        broadcast = data[0] & 15 == BROADCAST
        for i, b in enumerate(data):
            for k, v in enumerate(block_bits(b, i == len(data) - 1)):
                check = k == 9 or (i == 0 and k < 4 and v == 1 and self.arbitrate)
                got = await self._bit(self.one if v else self.zero, self.total, check)
                if check and k < 9 and got == 0:
                    return "lost"                              # the line is already released
                if check:
                    await self._wait(self._n(self.total) - self._n(SAMPLE))
            if got != int(broadcast):
                return "nack"
        return "ok"
