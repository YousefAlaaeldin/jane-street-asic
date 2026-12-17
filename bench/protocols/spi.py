"""SPI models, timed in clock cycles of the design clock.

SpiSlave  is the benchmark model: the design is the SPI master, the model plays the peripheral. It watches SCLK, CS
          and MOSI on every falling edge of the design clock (so it also works on the gate-level netlist) and drives
          MISO. It raises AssertionError on a protocol error, which is what makes a wrong mode fail a test.
          `out_delay` (clocks, default 0, added R060) applies every MISO change that many clocks after the edge (or CS
          fall) the slave saw, as a real peripheral's output delay (C21).
SpiMaster is its partner, used by the self-tests and by designs that act as an SPI slave.

Modes: mode = CPOL * 2 + CPHA. CPOL is the idle level of SCLK. The leading edge is the first SCLK edge after CS falls,
the trailing edge the second.
  CPHA=0: data is valid before the leading edge; both sides sample on leading edges and shift on trailing edges.
  CPHA=1: both sides shift on leading edges and sample on trailing edges.
CS is active low.
"""
from cocotb.triggers import FallingEdge

# The slave sees the pins once per design clock (on its falling edge). It samples MOSI as it was just before the
# sampling SCLK edge and checks it did not change on that edge, so a design must hold MOSI for at least one clock
# around the edge, as real SPI peripherals need.


def _bits_of(words, bits: int, msb_first: bool):
    for w in words:
        order = range(bits - 1, -1, -1) if msb_first else range(bits)
        for i in order:
            yield (w >> i) & 1


def _pack(bitlist, bits: int, msb_first: bool):
    words = []
    for k in range(0, len(bitlist), bits):
        chunk = bitlist[k:k + bits]
        if not msb_first:
            chunk = chunk[::-1]
        w = 0
        for b in chunk:
            w = (w << 1) | b
        words.append(w)
    return words


class SpiSlave:
    def __init__(self, clk, get_sclk, get_mosi, get_cs, set_miso, mode: int = 0, bits: int = 8,
                 msb_first: bool = True, idle_miso: int = 1, out_delay: int = 0):
        assert mode in (0, 1, 2, 3)
        self.out_delay = out_delay
        self.clk = clk
        self.get_sclk, self.get_mosi, self.get_cs, self.set_miso = get_sclk, get_mosi, get_cs, set_miso
        self.cpol, self.cpha = mode >> 1, mode & 1
        self.bits, self.msb_first, self.idle = bits, msb_first, idle_miso
        self.set_miso(idle_miso)

    async def transaction(self, miso_words=(), timeout_cycles: int | None = None) -> list[int]:
        """Serve one CS-low frame. Shifts out `miso_words` (then idle_miso bits), returns the MOSI words received."""
        waited = 0
        while self.get_cs() == 1:
            await FallingEdge(self.clk)
            waited += 1
            if timeout_cycles is not None and waited > timeout_cycles:
                raise TimeoutError("SPI: CS never went low")
        assert self.get_sclk() == self.cpol, f"SPI: SCLK={self.get_sclk()} when CS fell, expected CPOL={self.cpol}"

        out = _bits_of(miso_words, self.bits, self.msb_first)

        pending = []  # [clocks left, MISO level] while out_delay > 0

        def shift_out():
            v = next(out, self.idle)
            if self.out_delay:
                pending.append([self.out_delay, v])
            else:
                self.set_miso(v)

        if self.cpha == 0:
            shift_out()  # first bit must be valid before the leading edge
        received = []
        prev = self.cpol
        mosi_before = self.get_mosi()
        while True:
            await FallingEdge(self.clk)
            for p in pending:
                p[0] -= 1
                if p[0] == 0:
                    self.set_miso(p[1])
            pending[:] = [p for p in pending if p[0] > 0]
            s = self.get_sclk()
            mosi_now = self.get_mosi()
            if s != prev:
                leading = s != self.cpol
                if leading == (self.cpha == 0):
                    # Sample the value held up to the edge, and require it to still hold at the edge: a master that
                    # changes MOSI on the sampling edge (a hold violation, usually the wrong CPHA) must fail.
                    assert mosi_now == mosi_before, (
                        f"SPI: MOSI changed on bit {len(received)}'s sampling edge (hold violation or wrong CPHA)")
                    received.append(mosi_before)
                else:
                    shift_out()
                prev = s
            mosi_before = mosi_now
            if self.get_cs() == 1:
                break
        self.set_miso(self.idle)
        assert prev == self.cpol, f"SPI: CS rose with SCLK={prev}, expected CPOL={self.cpol}"
        assert received, "SPI: empty frame (CS pulsed low with no clock)"
        assert len(received) % self.bits == 0, f"SPI: frame of {len(received)} bits is not a multiple of {self.bits}"
        return _pack(received, self.bits, self.msb_first)


class SpiMaster:
    def __init__(self, clk, set_sclk, set_mosi, set_cs, get_miso, mode: int = 0, half_period: int = 4,
                 bits: int = 8, msb_first: bool = True):
        assert mode in (0, 1, 2, 3) and half_period >= 1
        self.clk = clk
        self.set_sclk, self.set_mosi, self.set_cs, self.get_miso = set_sclk, set_mosi, set_cs, get_miso
        self.cpol, self.cpha = mode >> 1, mode & 1
        self.half, self.bits, self.msb_first = half_period, bits, msb_first
        self.set_cs(1)
        self.set_sclk(self.cpol)
        self.set_mosi(0)

    async def _wait(self, n: int):
        for _ in range(n):
            await FallingEdge(self.clk)

    async def transfer(self, mosi_words) -> list[int]:
        """One CS-low frame: send `mosi_words`, return the MISO words read back."""
        self.set_cs(0)
        await self._wait(self.half)
        received = []
        for b in _bits_of(mosi_words, self.bits, self.msb_first):
            if self.cpha == 0:
                self.set_mosi(b)
                await self._wait(self.half)
                received.append(self.get_miso())
                self.set_sclk(1 - self.cpol)
                await self._wait(self.half)
                self.set_sclk(self.cpol)
            else:
                self.set_sclk(1 - self.cpol)
                self.set_mosi(b)
                await self._wait(self.half)
                received.append(self.get_miso())
                self.set_sclk(self.cpol)
                await self._wait(self.half)
        await self._wait(self.half)
        self.set_cs(1)
        await self._wait(self.half)
        return _pack(received, self.bits, self.msb_first)
