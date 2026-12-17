"""MDIO models (held-out protocol, IEEE 802.3 clause 22 management), timed in clock cycles of the design clock.

MDIO manages Ethernet PHYs over two lines: MDC, a clock always driven by the station (the host side), and MDIO, one
bidirectional data line with a pull-up that station and PHY take turns to drive. Bits go MSB first and are sampled
on MDC rising edges. A frame:

  preamble  32 x 1 (station)
  ST        0 1
  OP        1 0 = read, 0 1 = write
  PHYAD     5 bits, REGAD 5 bits
  TA        write: 1 0 from the station; read: the station releases MDIO for both bits, the PHY drives 0 in the
            second (the first is Z: the pull-up reads 1)
  DATA      16 bits: the station's on a write; the PHY's on a read (changed just after each MDC rise, so the station
            samples it at the next rise); the PHY releases MDIO after the last one
  idle      MDIO released (1) between frames

MdioPhy is the benchmark model: the design is the station, the model one PHY at address `phyad` with 32 16-bit
registers (2 and 3, the PHY identifier, read-only; others read back what was written; unknown ones read 0). Frames
to another address are ignored (a read then sees the pull-up: 0xFFFF). It logs every frame to its address as
(op, regad, data) in `log` and raises AssertionError on a station error, phrased on the wire (L8): a preamble of
fewer than 32 ones before ST, a bad ST or OP, a write TA that is not 1 0, MDIO changing in the clock before an MDC
rise (setup) or within `hold` clocks after it while the station drives, MDC high or low for fewer than `min_half`
clocks (802.3: 160 ns, 10 clocks at 60 MHz), and the station driving MDIO while the PHY does (contention: it did not
release MDIO for a read's TA or data). `out_delay` delays every PHY drive and release by that many clocks after the
MDC rise it saw (a real PHY's output delay, up to 300 ns). Not modelled: preamble suppression, clause 45 frames,
several PHYs on one bus.
MdioStation is its partner, used by the self-tests; parameters make it a broken station. The line is
`swd.SwdLine` (push-pull from either side, pull-up when neither drives): `host` is the station, `target` the PHY.
"""
from cocotb.triggers import FallingEdge

from bench.protocols.swd import SwdLine as MdioLine  # noqa: F401  (re-exported for harnesses)

PHY_ID = (0x0022, 0x1622)


class MdioPhy:
    def __init__(self, clk, get_mdc, line, phyad: int = 1, hold: int = 1, min_half: int = 10, out_delay: int = 0,
                 name: str = "mdio"):
        self.clk, self.get_mdc, self.line, self.name = clk, get_mdc, line, name
        self.phyad, self.hold, self.min_half, self.out_delay = phyad, hold, min_half, out_delay
        self.regs = {0: 0x1140, 1: 0x7949, 2: PHY_ID[0], 3: PHY_ID[1]}
        self.log: list[tuple] = []
        self._pending: list[list] = []
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def _err(self, msg: str) -> None:
        raise AssertionError(f"{self.name}: {msg}")

    def _out(self, oe: int, v: int) -> None:
        if self.out_delay:
            self._pending.append([self.out_delay, (oe, v)])
        else:
            self.line.target(oe, v)

    async def run(self) -> None:
        proto = self._protocol()
        next(proto)
        prev, phase = self.get_mdc(), 0
        prev_lvl, hold_left, hold_v = self.line.level(), 0, 0
        while not self._stopped:
            await FallingEdge(self.clk)
            for p in self._pending:
                p[0] -= 1
                if p[0] == 0:
                    self.line.target(*p[1])
            self._pending = [p for p in self._pending if p[0] > 0]
            if self.line.target_oe() and self.line.host_oe():
                self._err("contention: the station drove MDIO while the PHY did (no release for a read)")
            lvl = self.line.level()
            if hold_left:
                if self.line.host_oe() and lvl != hold_v:
                    self._err(f"MDIO changed within {self.hold} clocks after MDC rose (hold)")
                hold_left -= 1
            c = self.get_mdc()
            phase += 1
            if c != prev:
                if phase < self.min_half and prev in (0, 1) and getattr(self, "_seen_edge", False):
                    self._err(f"MDC {'high' if prev else 'low'} for {phase} clocks (minimum {self.min_half})")
                self._seen_edge = True
                phase = 0
                if c:
                    if self.line.host_oe() and lvl != prev_lvl:
                        self._err("MDIO changed in the clock before MDC rose (setup)")
                    if self.line.host_oe():
                        hold_left, hold_v = self.hold, lvl
                    proto.send(lvl)
            prev, prev_lvl = c, lvl

    def _protocol(self):
        """A generator fed one MDIO level per MDC rising edge."""
        ones = 0
        while True:
            v = yield
            if v:
                ones += 1
                continue
            # a 0 after the ones: ST's first bit
            if ones < 32:
                self._err(f"preamble of {ones} ones before ST (minimum 32)")
            ones = 0
            if (yield) != 1:
                self._err("ST is not 0 1")
            op = ((yield) << 1) | (yield)
            if op not in (1, 2):
                self._err(f"OP {op:02b} (want 10 = read or 01 = write)")
            bits = []
            for _ in range(10):
                bits.append((yield))
            phyad = int("".join(map(str, bits[:5])), 2)
            regad = int("".join(map(str, bits[5:])), 2)
            mine = phyad == self.phyad
            if op == 2:  # read
                yield                                  # TA bit 1: the station has released MDIO (Z)
                if mine:
                    self._out(1, 0)                    # TA bit 2: the PHY drives 0, sampled at the next rise
                    value = self.regs.get(regad, 0)
                yield
                for k in range(16):                    # each data bit is driven after a rise for the next one
                    if mine:
                        self._out(1, (value >> (15 - k)) & 1)
                    yield
                if mine:
                    self._out(0, 1)                    # released after the last data bit was sampled
                    self.log.append(("read", regad, value))
            else:
                ta = [(yield), (yield)]
                if ta != [1, 0]:
                    self._err(f"write TA {ta[0]} {ta[1]} (want 1 0)")
                data = 0
                for _ in range(16):
                    data = (data << 1) | (yield)
                if mine:
                    if regad not in (2, 3):
                        self.regs[regad] = data
                    self.log.append(("write", regad, data))


class MdioStation:
    """Partner model for the self-tests: drives MDC through `set_mdc` and MDIO through the line's host side, with MDC
    `half` clocks high and low; MDIO is changed in the middle of the low phase and sampled in the last clock before
    MDC rises. Broken-station options: `preamble` (number of ones), `ta` for writes, `release` False keeps driving
    during a read's TA and data."""

    def __init__(self, clk, set_mdc, line, half: int = 12):
        self.clk, self.set_mdc, self.line, self.half = clk, set_mdc, line, half
        set_mdc(0)

    async def _cycle(self, out=None):
        """One MDC cycle: set MDIO (None = release) in the middle of the low phase, rise, read, fall."""
        lo1 = self.half // 2
        for _ in range(lo1):
            await FallingEdge(self.clk)
        if out is None:
            self.line.host(0, 1)
        else:
            self.line.host(1, out)
        for _ in range(self.half - lo1):
            await FallingEdge(self.clk)
        v = self.line.level()
        self.set_mdc(1)
        for _ in range(self.half):
            await FallingEdge(self.clk)
        self.set_mdc(0)
        return v

    async def frame(self, op: str, phyad: int, regad: int, data: int = 0, preamble: int = 32, ta=(1, 0),
                    release: bool = True) -> int:
        bits = [1] * preamble + [0, 1] + ([1, 0] if op == "read" else [0, 1])
        bits += [(phyad >> (4 - k)) & 1 for k in range(5)] + [(regad >> (4 - k)) & 1 for k in range(5)]
        for b in bits:
            await self._cycle(b)
        if op == "write":
            for b in list(ta) + [(data >> (15 - k)) & 1 for k in range(16)]:
                await self._cycle(b)
            await self._cycle(None)
            return data
        # read: TA (released), then 16 bits sampled at the rises after the PHY changed them
        drive = None if release else 1
        self.ta1 = await self._cycle(drive)       # TA bit 1 (Z: the pull-up)
        self.ta2 = await self._cycle(drive)       # TA bit 2: the PHY's 0
        value = 0
        for _ in range(16):
            value = (value << 1) | await self._cycle(drive)
        await self._cycle(None)
        return value
