"""Manchester-coded serial models (held-out protocol), timed in clock cycles of the design clock.

Manchester coding puts a transition in the middle of every bit, so the receiver recovers the clock from the data.
Convention (IEEE 802.3): a 1 is low then high (a rising edge at mid-bit), a 0 is high then low (a falling edge at
mid-bit); when two equal bits follow each other the line also changes at the boundary between them.

Frame: the line idles low. A frame is a start bit 1 (its mid-bit rising edge is the first edge, which the receiver
synchronises on), then 8-bit bytes, LSB first, then the line returns to idle low (a 1 as the last bit ends with a
falling edge at its boundary). A frame ends when a mid-bit window passes with no edge and the line is low.

ManchesterSink is the benchmark model for a design that transmits: it re-times on every mid-bit edge (so a sender a
few percent off the nominal rate passes), allows boundary edges, and raises AssertionError on an edge outside both
windows, a missing mid-bit edge (the line left high) or a frame that is not a whole number of bytes. The window is
`tol` clocks either side of the expected time (default an eighth of a bit, a quarter of a half bit).
ManchesterSource drives a design that receives; its rate and the timing of one chosen edge are parameters, so the
self-tests can also play broken senders.
"""
from cocotb.triggers import FallingEdge


def manchester_bits(data) -> list[int]:
    """Start bit, then each byte LSB first."""
    bits = [1]
    for byte in data:
        bits += [(byte >> i) & 1 for i in range(8)]
    return bits


class ManchesterSink:
    def __init__(self, clk, get_line, cpb: int, tol: int | None = None, name: str = "manchester"):
        assert cpb >= 8
        self.clk, self.get, self.cpb, self.name = clk, get_line, cpb, name
        self.tol = tol if tol is not None else cpb // 8

    async def receive(self, timeout_cycles: int) -> list[int]:
        """Decode one frame; return its bytes."""
        n = 0
        assert self.get() == 0, f"{self.name}: line must idle low"
        while self.get() == 0:  # the start bit's mid-bit rising edge
            await FallingEdge(self.clk)
            n += 1
            if n > timeout_cycles:
                raise TimeoutError(f"{self.name}: no frame")
        bits: list[int] = []
        t, last_mid, level = 0, 0, 1  # t counts clocks since the start bit's mid-bit edge
        while True:
            await FallingEdge(self.clk)
            t += 1
            v = self.get()
            since = t - last_mid
            if v != level:
                level = v
                if abs(since - self.cpb) <= self.tol:          # mid-bit edge: one data bit, and re-time
                    bits.append(v)
                    last_mid = t
                elif abs(since - self.cpb // 2) <= self.tol:   # boundary edge between equal bits
                    pass
                else:
                    raise AssertionError(f"{self.name}: edge {since - self.cpb} clocks from the mid-bit time of bit "
                                         f"{len(bits)} (window +-{self.tol})")
            elif since > self.cpb + self.tol:                  # a mid-bit window passed with no edge
                assert level == 0, f"{self.name}: missing mid-bit edge after bit {len(bits)} (line left high)"
                break
        assert bits and len(bits) % 8 == 0, f"{self.name}: frame of {len(bits)} data bits is not whole bytes"
        return [sum(bits[8 * k + i] << i for i in range(8)) for k in range(len(bits) // 8)]


class ManchesterSource:
    """Drives `set_line`. `cpb` may be fractional (a sender off the nominal rate); `skew` = (bit index, clocks) moves
    that bit's mid-bit edge (bit 0 is the start bit); `extra_bits` appends raw bits (a frame that is not whole bytes)."""

    def __init__(self, clk, set_line, cpb: float, skew=None, extra_bits=()):
        self.clk, self.set, self.cpb, self.skew, self.extra = clk, set_line, cpb, skew, list(extra_bits)
        self.set(0)

    async def send(self, data, idle_bits: int = 3) -> None:
        bits = manchester_bits(data) + self.extra
        t, now = 0.0, 0
        for k, b in enumerate(bits):
            mid = t + self.cpb / 2 + (self.skew[1] if self.skew and self.skew[0] == k else 0)
            end = t + self.cpb
            for level, until in ((1 - b, mid), (b, end)):
                self.set(level)
                while now < round(until):
                    await FallingEdge(self.clk)
                    now += 1
            t = end
        self.set(0)
        for _ in range(int(idle_bits * self.cpb)):
            await FallingEdge(self.clk)
