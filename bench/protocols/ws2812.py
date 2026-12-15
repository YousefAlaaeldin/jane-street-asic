"""WS2812 / NeoPixel models (held-out protocol), timed in clock cycles of the design clock.

One wire, driven push-pull by the controller (the design), no clock. Every bit starts with a rising edge; how long
the line stays high carries the bit, and a long low gap latches the data into the LEDs. Limits follow the WS2812B
datasheet (+-150 ns on each time, bit period 1.25 us +- 600 ns), given in nanoseconds and scaled by `mhz`, the number
of design clocks per microsecond (60 at 60 MHz; the self-tests also use 20 to run fast).

  0 bit:   high 250-550 ns (T0H 400 +- 150), then low
  1 bit:   high 650-950 ns (T1H 800 +- 150), then low
  period:  rising edge to rising edge 650-1850 ns inside a frame; low >= 300 ns between bits (T1L 450 - 150)
  reset:   low >= 50 us (`reset_us`; some WS2812B batches need 280 us) latches the frame

Each LED takes the first 24 bits it sees after a reset (green, red, blue, MSB first) and forwards the rest down the
chain, so bits fill the LEDs in order and bits beyond the last LED fall off the end.

Ws2812Chain  is the benchmark model: a chain of `n` LEDs watching the design's data pin once per design clock (on
             its falling edge). A high time between the 0 and 1 bands, outside both, a gap that is neither a bit gap
             nor a reset, or a frame that does not end on a pixel boundary raises AssertionError with the reason.
Ws2812Driver is its partner, used by the self-tests; every timing is a parameter so it can play broken drivers.
"""
from cocotb.triggers import FallingEdge

T0H_MIN, T0H_MAX = 250, 550   # ns
T1H_MIN, T1H_MAX = 650, 950
PERIOD_MIN, PERIOD_MAX = 650, 1850
LOW_MIN = 300
RESET_US = 50


class Ws2812Chain:
    def __init__(self, clk, get_line, mhz: float, n: int = 3, reset_us: float = RESET_US, name: str = "ws2812"):
        assert mhz >= 10, "mhz >= 10 so that the 100 ns gap between the 0 and 1 bands spans at least one clock"
        self.clk, self.get_line, self.mhz, self.n, self.name = clk, get_line, mhz, n, name
        self.reset_cycles = reset_us * mhz
        self.pixels = [(0, 0, 0)] * n   # what each LED shows, (r, g, b)
        self.frames: list[list[tuple[int, int, int]]] = []  # self.pixels after each latch
        self.overflow: list[int] = []   # per latched frame: bits that fell off the end of the chain

    def _ns(self, cycles: int) -> float:
        return cycles * 1000.0 / self.mhz

    async def serve(self, timeout_cycles: int, frames: int = 1) -> list[list[tuple[int, int, int]]]:
        """Follow the line until `frames` frames have latched; returns self.frames. Raises TimeoutError after
        timeout_cycles."""
        cyc = 0
        prev = self.get_line()
        assert prev == 0, f"{self.name}: data line must idle low"
        rise = None          # cycle of the current bit's rising edge
        fall = None          # cycle of the last falling edge
        bits: list[int] = []  # bits of the frame in progress
        latched = len(self.frames)
        while len(self.frames) - latched < frames:
            await FallingEdge(self.clk)
            cyc += 1
            if cyc > timeout_cycles:
                raise TimeoutError(f"{self.name}: {frames} frame(s) not latched within {timeout_cycles} cycles")
            lvl = self.get_line()
            if prev == 0 and lvl == 1:
                if fall is not None and bits:
                    low = self._ns(cyc - fall)
                    period = self._ns(cyc - rise)
                    assert low >= LOW_MIN, f"{self.name}: low for only {low:.0f} ns between bits (>= {LOW_MIN})"
                    assert period <= PERIOD_MAX, (
                        f"{self.name}: low gap of {low / 1000:.2f} us is neither a bit gap (period <= "
                        f"{PERIOD_MAX} ns) nor a reset (>= {self.reset_cycles / self.mhz:.0f} us)")
                    assert period >= PERIOD_MIN, f"{self.name}: bit period {period:.0f} ns (>= {PERIOD_MIN})"
                rise = cyc
            elif prev == 1 and lvl == 0:
                high = self._ns(cyc - rise)
                if T0H_MIN <= high <= T0H_MAX:
                    bits.append(0)
                elif T1H_MIN <= high <= T1H_MAX:
                    bits.append(1)
                elif T0H_MAX < high < T1H_MIN:
                    raise AssertionError(f"{self.name}: high for {high:.0f} ns, between a 0 (<= {T0H_MAX}) and a "
                                         f"1 (>= {T1H_MIN}): ambiguous")
                else:
                    raise AssertionError(f"{self.name}: high for {high:.0f} ns is neither a 0 ({T0H_MIN}-{T0H_MAX}) "
                                         f"nor a 1 ({T1H_MIN}-{T1H_MAX})")
                fall = cyc
            elif lvl == 0 and fall is not None and bits:
                # A gap too long for a bit must go on to a reset; if it ends early the period rule above fires.
                if cyc - fall >= self.reset_cycles:
                    self._latch(bits)
                    bits = []
                    fall = None
            prev = lvl
            if lvl == 1 and rise is not None and self._ns(cyc - rise) > T1H_MAX + 1000:
                raise AssertionError(f"{self.name}: line high for over {T1H_MAX + 1000} ns")
        return self.frames

    def _latch(self, bits: list[int]) -> None:
        assert len(bits) % 24 == 0, (
            f"{self.name}: frame of {len(bits)} bits does not end on a pixel boundary (24 bits per LED)")
        words = [sum(b << (23 - i) for i, b in enumerate(bits[k:k + 24])) for k in range(0, len(bits), 24)]
        for i, w in enumerate(words[:self.n]):
            g, r, b = (w >> 16) & 0xFF, (w >> 8) & 0xFF, w & 0xFF
            self.pixels[i] = (r, g, b)
        self.frames.append(list(self.pixels))
        self.overflow.append(max(len(bits) - 24 * self.n, 0))


class Ws2812Driver:
    """WS2812 controller. set_line(v) drives the data pin. Timings in ns (reset in us) are parameters so the
    self-tests can build broken drivers; `order` is the byte order sent on the wire."""

    def __init__(self, clk, set_line, mhz: float, t0h_ns: float = 400, t1h_ns: float = 800,
                 period_ns: float = 1250, reset_us: float = 60, order: str = "grb"):
        self.clk, self.set_line, self.mhz = clk, set_line, mhz
        self.t0h, self.t1h, self.period, self.reset_us, self.order = t0h_ns, t1h_ns, period_ns, reset_us, order
        self.set_line(0)

    async def _wait_ns(self, t: float) -> None:
        for _ in range(int(round(t * self.mhz / 1000.0))):
            await FallingEdge(self.clk)

    async def send_bits(self, bits) -> None:
        for b in bits:
            high = self.t1h if b else self.t0h
            self.set_line(1)
            await self._wait_ns(high)
            self.set_line(0)
            await self._wait_ns(self.period - high)

    async def latch(self) -> None:
        self.set_line(0)
        await self._wait_ns(self.reset_us * 1000)

    async def send(self, pixels) -> None:
        """pixels: list of (r, g, b). Sends every pixel, then the reset gap that latches them."""
        bits = []
        for r, g, b in pixels:
            c = {"r": r, "g": g, "b": b}
            for ch in self.order:
                bits += [(c[ch] >> (7 - i)) & 1 for i in range(8)]
        await self.send_bits(bits)
        await self.latch()
