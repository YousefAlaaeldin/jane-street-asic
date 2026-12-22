"""1-Wire bus master and judge (held-out protocol: the design **is the device**, a DS18B20-like thermometer).
Sources for every number are in bench/CHANGELOG.md (R168). The master-side model of R004 is `onewire.py`.

The bus master owns every edge that starts something, and the design answers on the same line inside times it does not
control: it tells three pulse lengths apart (a 1 is low 1-15 us, a 0 low 60-120, a reset low 480 or more), announces
itself after a reset (presence: low for 60-240 us, starting 15-60 us after the line rises), and sends a 0 by pulling
the line low inside the slot the master has just opened, soon enough for the master's sample and gone before the
slot ends. Bytes go LSB first. After a reset the master sends a ROM command (0xCC skip, 0x33 read ROM, 0x55 match ROM
with 8 bytes), then a function command (0xBE read scratchpad: 9 bytes; 0x4E write scratchpad: 3 bytes).

This is the first held-out protocol in which the design plays the addressed device of a bus with commands.

OneWireHost is the benchmark model. `get_dev()` is 1 while the design pulls the line low; the model judges that drive
alone, so its own pulls hide nothing. All times are microseconds scaled by `us` clocks per microsecond.
  violations   each kind once: the presence pulse's start and length, a pull late in a reset, in a write slot or
               outside any slot, a sent 0 that starts after the master let go, ends before 15 us or after 60
The master's own timing is a MasterTiming; FAST and SLOW are its corners, and the design must follow every one.
Its partner is `onewire.OneWireSlave` (it plays the design in the self-tests). Not modelled: overdrive speed, parasite
power, Search ROM and the alarm search.
"""
from dataclasses import dataclass

from cocotb.triggers import FallingEdge

PRES_START, PRES_LEN = (15, 60), (60, 240)
HOLD_MIN, HOLD_MAX = 15, 60


@dataclass
class MasterTiming:
    reset: float = 500          # reset low (480 or more)
    after: float = 500          # from the reset's end to the first slot (480 or more)
    one: float = 6              # low of a written 1 (1 to 15)
    zero: float = 65            # low of a written 0 (60 to 120)
    read: float = 3             # low that opens a read slot (1 or more)
    sample: float = 13          # read sample after the falling edge (at most 15)
    slot: float = 70            # slot length (60 to 120)
    recovery: float = 5         # high between slots (1 or more)


NOMINAL = MasterTiming()
FAST = MasterTiming(reset=480, after=480, one=1, zero=60, read=1, sample=12, slot=60, recovery=1)
SLOW = MasterTiming(reset=960, after=1500, one=14.5, zero=119, read=10, sample=14.5, slot=120, recovery=50)


class OneWireHost:
    def __init__(self, clk, line, get_dev, us: float, timing: MasterTiming = NOMINAL, name: str = "master"):
        self.clk, self.line, self.get_dev, self.us, self.t, self.name = clk, line, get_dev, us, timing, name
        self.violations: list[str] = []
        self.gap_us = 0.0                    # extra high time before the next slot
        line.pull(name, 0)

    def _bad(self, what: str) -> None:
        if what not in self.violations:
            self.violations.append(what)

    async def _run(self, until_us: float, dev: list, start: int = 0) -> int:
        """Clocks from `start` to `until_us` after the phase's origin; `dev` gets the design's drive each clock."""
        n = round(until_us * self.us)
        for _ in range(n - start):
            await FallingEdge(self.clk)
            dev.append(self.get_dev())
        return max(n, start)

    @staticmethod
    def _pulses(dev: list) -> list[tuple[int, int]]:
        """(first clock, length) of each run of 1s."""
        out, k = [], 0
        while k < len(dev):
            if dev[k]:
                j = k
                while j < len(dev) and dev[j]:
                    j += 1
                out.append((k, j - k))
                k = j
            else:
                k += 1
        return out

    async def reset(self) -> bool:
        """Reset pulse; True if a presence pulse was there. The design may not pull once the low is longer than a slot."""
        dev: list = []
        self.line.pull(self.name, 1)
        await self._run(self.t.reset, dev)
        if any(dev[round(HOLD_MAX * self.us) + 1:]):       # before that it may be a 0 it owed: a reset opens as a slot
            self._bad("pulls during the reset pulse")
        self.line.pull(self.name, 0)
        dev = []
        await self._run(self.t.after, dev)
        pulses = self._pulses(dev)
        if len(pulses) > 1:
            self._bad("more than one presence pulse")
        for at, n in pulses[:1]:
            if not PRES_START[0] <= at / self.us <= PRES_START[1]:
                self._bad(f"presence starts {at / self.us:.0f} us after the reset")
            if not PRES_LEN[0] <= n / self.us <= PRES_LEN[1]:
                self._bad(f"presence lasts {n / self.us:.0f} us")
        return bool(pulses)

    async def _slot(self, low: float, sample: float | None = None):
        """One slot; returns the line at `sample` (None: a write slot)."""
        dev, got = [], None
        self.line.pull(self.name, 1)
        k = await self._run(low, dev)
        self.line.pull(self.name, 0)
        if sample is not None:
            k = await self._run(sample, dev, k)
            got = self.line.level()
        await self._run(max(self.t.slot, low) + self.t.recovery + self.gap_us, dev, k)
        self.gap_us = 0.0
        pulses = self._pulses(dev)
        if sample is None:
            if pulses:
                self._bad("pulls in a write slot")
        elif pulses:
            at, n = pulses[0]
            if len(pulses) > 1:
                self._bad("pulls twice in a read slot")
            if at > low * self.us:
                self._bad("a sent 0 starts after the master let go")
            if (at + n) / self.us < HOLD_MIN:
                self._bad(f"a sent 0 ends {(at + n) / self.us:.0f} us into the slot")
            if (at + n) / self.us > HOLD_MAX:
                self._bad(f"a sent 0 lasts {(at + n) / self.us:.0f} us into the slot")
        return got

    async def write(self, *data: int) -> None:
        for b in data:
            for i in range(8):
                await self._slot(self.t.one if b >> i & 1 else self.t.zero)

    async def read(self, n: int) -> bytes:
        out = []
        for _ in range(n):
            v = 0
            for i in range(8):
                v |= (await self._slot(self.t.read, self.t.sample)) << i
            out.append(v)
        return bytes(out)

    async def idle(self, t_us: float) -> None:
        dev: list = []
        await self._run(t_us, dev)
        if any(dev):
            self._bad("pulls outside any slot")
