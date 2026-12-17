"""DMX512 models (held-out protocol), timed in clock cycles of the design clock.

DMX512 (ANSI E1.11) is a one-way stream of packets on an RS-485 line that idles high (mark). Each packet is a break
(the line low for at least 88 us), a mark after break (high for at least 8 us), then up to 513 slots: slot 0 is the
start code (0x00 for dimmer data), slots 1-512 the channel levels. A slot is UART 8N2 at 250 kbaud: a start bit (low),
8 data bits LSB first, two stop bits (high), 4 us per bit (+-2 %). Any time between slots and between packets is mark.

DmxMonitor is the benchmark model: the design is the transmitter (a lighting controller). `run()` records the line
once per clock; `packets()` decodes the recording and returns the packets (each a list of slot values, start code
first), raising AssertionError on a transmitter error, phrased on the wire (L8): a low that is longer than a slot's
9 low bits but shorter than a break, a mark after break shorter than `mab_us`, a slot before the first break, a start
bit that is not low at its middle, stop bits that are not both high, an edge inside a slot off the bit grid (more
than 2 % of its distance from the slot's start edge, plus 2 clocks), more than 513 slots, and a slot cut off by the
end of the recording. The line must be high before the first break (the harness models the RS-485 idle bias: an
undriven line reads high). Not checked: the 1 s upper limits on the break, mark times and refresh period.
DmxSender is its partner, used by the self-tests; parameters make it a broken transmitter.
"""
from cocotb.triggers import FallingEdge


class DmxMonitor:
    def __init__(self, clk, get_line, us: int = 60, cpb: float = 240, break_us: float = 88, mab_us: float = 8,
                 tol: float = 0.02, name: str = "dmx"):
        self.clk, self.get_line, self.name = clk, get_line, name
        self.us, self.cpb, self.tol = us, cpb, tol
        self.brk, self.mab = break_us * us, mab_us * us
        self.samples: list[int] = []
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    async def run(self) -> None:
        while not self._stopped:
            await FallingEdge(self.clk)
            self.samples.append(self.get_line())

    def _err(self, msg: str) -> None:
        raise AssertionError(f"{self.name}: {msg}")

    @staticmethod
    def _run_len(s, i, v):
        j = i
        while j < len(s) and s[j] == v:
            j += 1
        return j - i

    def packets(self) -> list[list[int]]:
        s, cpb, tol = self.samples, self.cpb, self.tol
        n = len(s)
        i = next((k for k, v in enumerate(s) if v == 1), n)  # wait for the idle mark
        out, cur = [], None
        slot_low_max = 9 * cpb * (1 + tol) + 2
        while True:
            j = next((k for k in range(i, n) if s[k] == 0), None)
            if j is None:
                break
            low = self._run_len(s, j, 0)
            if j + low == n:
                break  # the recording ends inside a low: undecided
            if low >= self.brk:
                if cur is not None:
                    out.append(cur)
                k = j + low
                mab = self._run_len(s, k, 1)
                if k + mab < n and mab < self.mab:
                    self._err(f"mark after break of {mab / self.us:.2f} us (minimum {self.mab / self.us:g} us)")
                cur, i = [], k + mab
                continue
            if low > slot_low_max:
                self._err(f"low of {low / self.us:.2f} us: longer than a slot's 9 low bits, shorter than a break "
                          f"({self.brk / self.us:g} us)")
            if cur is None:
                self._err("slot before the first break")
            if j + int(10.5 * cpb) >= n:
                self._err("slot cut off by the end of the recording")
            bits = [s[j + int((k + 0.5) * cpb)] for k in range(11)]
            if bits[0] != 0:
                self._err(f"slot {len(cur)}: start bit not low at its middle")
            if bits[9] != 1 or bits[10] != 1:
                self._err(f"slot {len(cur)}: stop bits {bits[9]} {bits[10]} (want 1 1)")
            for p in range(j + 1, j + int(10.5 * cpb)):
                if s[p] != s[p - 1]:
                    d = p - j
                    if abs(d - round(d / cpb) * cpb) > tol * d + 2:
                        self._err(f"slot {len(cur)}: edge {d} clocks after the start edge is off the bit grid "
                                  f"({cpb:g} clocks per bit +-{tol:.0%})")
            cur.append(sum(b << k for k, b in enumerate(bits[1:9])))
            if len(cur) > 513:
                self._err("more than 513 slots in a packet")
            i = j + int(10.5 * cpb)
        if cur is not None:
            out.append(cur)
        return out


class DmxSender:
    """Partner model for the self-tests: drives the line through `set_line` (1 = mark). `cpb` may be fractional
    (an off-rate sender); `stop_bits` 1 makes a broken framing; break and mark times are in microseconds."""

    def __init__(self, clk, set_line, us: int = 60, cpb: float = 240):
        self.clk, self.set_line, self.us, self.cpb = clk, set_line, us, cpb
        set_line(1)

    async def _hold(self, v: int, clocks: int) -> None:
        self.set_line(v)
        for _ in range(max(int(round(clocks)), 0)):
            await FallingEdge(self.clk)

    async def send_packet(self, slots, break_us: float = 100, mab_us: float = 12, mtbs_us: float = 0,
                          stop_bits: int = 2, no_break: bool = False) -> None:
        if not no_break:
            await self._hold(0, break_us * self.us)
            await self._hold(1, mab_us * self.us)
        t = 0.0
        for v in slots:
            bits = [0] + [(v >> b) & 1 for b in range(8)] + [1] * stop_bits
            start = t
            for k, b in enumerate(bits):
                edge = start + (k + 1) * self.cpb
                await self._hold(b, round(edge) - round(t))
                t = edge
            if mtbs_us:
                await self._hold(1, mtbs_us * self.us)
        self.set_line(1)

    async def idle(self, us: float) -> None:
        await self._hold(1, us * self.us)
