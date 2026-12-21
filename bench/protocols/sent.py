"""SENT models (held-out protocol, SAE J2716 "Single Edge Nibble Transmission"), timed in clock cycles of the design
clock. Sources for every number are in bench/CHANGELOG.md (R120).

SENT is a one-wire, one-way protocol from a sensor to a receiver (an ECU). The line idles high; the sensor sends a
frame as a train of low-going pulses, and information is carried only by the time between successive **falling**
edges, counted in clock ticks of the sensor (nominal 3 us; the sensor's clock may be off by up to 20 %, so the
receiver must measure the tick from each frame). Each pulse is low for a fixed number of ticks (`low_ticks`, at least
4) and high for the rest. A frame is:
  sync        56 ticks (it sets the receiver's tick: tick = sync length / 56)
  status      one nibble, 12 + n ticks for value n (0-15), so 12-27 ticks
  data        `n_data` nibbles (6 here), each 12-27 ticks
  CRC         one nibble over the data nibbles (not the status): CRC-4, polynomial x^4 + x^3 + x^2 + 1, seed 0101
  pause       optional, one more pulse of 12-768 ticks
The falling edge that ends the CRC (or pause) nibble is the next frame's sync edge; after the last frame the sensor
sends one closing low pulse so the last nibble can be measured.

SentSensor is the benchmark model: it drives the line (the design is the receiver). `tick` may be fractional (a sensor
clock off nominal); `drift` lengthens or shortens the tick per frame (a clock that moves between frames).
SentReceiver is its partner, used by the self-tests and by a design's harness as an independent reference: it times
falling edges, takes the tick from each sync pulse, and raises AssertionError on a frame a SENT receiver must reject,
phrased on the wire (L8): a nibble interval outside 12-27 ticks, a sync pulse differing from the previous one by more
than 1/64, a low pulse shorter than 4 ticks, a CRC mismatch. Decoded frames go to `frames` as (status, [data...]).
Not modelled: the serial messages carried in the status nibble's bits 2-3 over many frames, the legacy CRC as a
receiver option (only as the sensor's `crc="legacy"`, to show a receiver can tell them apart), analog edge shapes.
"""
from cocotb.triggers import FallingEdge

SYNC_TICKS = 56
POLY = 0x1D  # x^4 + x^3 + x^2 + 1


def _crc_table() -> list[int]:
    """T[i] = (i * x^4) mod POLY, the 16-entry table the vendors' CRC-4 descriptions use."""
    table = []
    for i in range(16):
        v = i << 4
        for b in range(7, 3, -1):
            if v & (1 << b):
                v ^= POLY << (b - 4)
        table.append(v & 0xF)
    return table


CRC_TABLE = _crc_table()


def crc4(nibbles, seed: int = 0b0101, legacy: bool = False) -> int:
    """SENT CRC-4 over the data nibbles: crc = T[crc] ^ n per nibble, then (the recommended form, J2716 since 2008)
    one more step with a zero nibble; `legacy` leaves that step out."""
    crc = seed
    for n in nibbles:
        crc = CRC_TABLE[crc] ^ (n & 0xF)
    if not legacy:
        crc = CRC_TABLE[crc]
    return crc


def frame_ticks(status: int, data, crc: int | None = None, pause: int | None = None) -> list[int]:
    """The intervals of one frame in ticks, falling edge to falling edge: sync, status, data..., CRC[, pause]."""
    if crc is None:
        crc = crc4(data)
    ticks = [SYNC_TICKS, 12 + status] + [12 + d for d in data] + [12 + crc]
    if pause is not None:
        ticks.append(pause)
    return ticks


class SentSensor:
    """Drives `set_line` (idle 1). `tick` in clocks per tick (may be fractional). Options that make it a broken or
    unusual sensor: `low_ticks` (the low part of every pulse), `drift` (tick change per frame, in clocks),
    `crc="legacy"`, `bad_crc` (frame indices whose CRC nibble is off by one), `sync_ticks` (the sync length)."""

    def __init__(self, clk, set_line, tick: float, low_ticks: int = 5, drift: float = 0.0, crc: str = "recommended",
                 bad_crc=(), sync_ticks: int = SYNC_TICKS):
        self.clk, self.set, self.tick, self.low, self.drift = clk, set_line, tick, low_ticks, drift
        self.legacy, self.bad_crc, self.sync_ticks = crc == "legacy", set(bad_crc), sync_ticks
        self.set(1)

    async def _hold(self, level: int, clocks: int) -> None:
        self.set(level)
        for _ in range(clocks):
            await FallingEdge(self.clk)

    async def send(self, frames, pause: int | None = None, idle_ticks: int = 20, align: bool = False) -> None:
        """frames: list of (status, [data nibbles]). Every interval is rounded to whole clocks from a running time, so
        a fractional tick spreads its error instead of piling it up.

        `align` (R126): wait for a falling clock edge before the first level, so every segment, the first included,
        starts on a falling edge. Without it the first level is set at once and every later one at a falling edge,
        so a send started just after a rising edge has a first low segment one clock short for a design that samples
        on rising edges (found in R121). The default keeps the original behaviour."""
        if align:
            await FallingEdge(self.clk)
        t, now = 0.0, 0
        tick = self.tick
        for k, (status, data) in enumerate(frames):
            c = crc4(data, legacy=self.legacy) ^ (1 if k in self.bad_crc else 0)
            ticks = frame_ticks(status, data, c, pause)
            ticks[0] = self.sync_ticks
            for n in ticks:
                low_end, end = t + self.low * tick, t + n * tick
                await self._hold(0, round(low_end) - now)
                now = round(low_end)
                await self._hold(1, round(end) - now)
                now = round(end)
                t = end
            tick += self.drift
        # closing pulse: its falling edge ends the last nibble
        await self._hold(0, round(t + self.low * tick) - now)
        await self._hold(1, int(idle_ticks * tick))


class SentReceiver:
    """Watches `get_line`; call `run()` as a task, `stop()` when done. Frames of `n_data` data nibbles."""

    def __init__(self, clk, get_line, n_data: int = 6, pause: bool = False, name: str = "sent"):
        self.clk, self.get, self.n_data, self.pause, self.name = clk, get_line, n_data, pause, name
        self.frames: list[tuple[int, list[int]]] = []
        self.ticks: list[float] = []  # the tick measured from each sync pulse, in clocks
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def _err(self, msg: str) -> None:
        raise AssertionError(f"{self.name}: {msg}")

    async def run(self) -> None:
        prev, t = self.get(), 0
        last_fall = low_start = None
        intervals: list[int] = []
        while not self._stopped:
            await FallingEdge(self.clk)
            t += 1
            v = self.get()
            if prev == 1 and v == 0:
                if last_fall is not None:
                    intervals.append(t - last_fall)
                last_fall, low_start = t, t
                self._decode(intervals)
            elif prev == 0 and v == 1 and low_start is not None and self.ticks:
                low = (t - low_start) / self.ticks[-1]
                if low < 3.5:
                    self._err(f"low pulse of {t - low_start} clocks = {low:.2f} ticks (at least 4)")
            prev = v

    def _decode(self, iv: list[int]) -> None:
        """Called at every falling edge with the intervals so far; consumes a frame once it is complete."""
        per_frame = 2 + self.n_data + 1 + (1 if self.pause else 0)
        if not iv:
            return
        if len(iv) == 1:
            # the first interval is a sync pulse; it sets the tick
            tick = iv[0] / SYNC_TICKS
            if self.ticks and abs(tick - self.ticks[-1]) > self.ticks[-1] / 64:
                self._err(f"sync pulse of {iv[0]} clocks differs from the previous "
                          f"{round(self.ticks[-1] * SYNC_TICKS)} by more than 1/64")
            self.ticks.append(tick)
            return
        if len(iv) < per_frame:
            n = iv[-1] / self.ticks[-1]
            if len(iv) <= 2 + self.n_data and not (11.5 <= n < 27.5):
                self._err(f"nibble {len(iv) - 1} of frame {len(self.frames)}: {iv[-1]} clocks = {n:.2f} ticks "
                          f"(12-27)")
            return
        tick = self.ticks[-1]
        nib = [round(x / tick) - 12 for x in iv[1:2 + self.n_data + 1]]
        for k, n in enumerate(nib):
            if not 0 <= n <= 15:
                self._err(f"nibble {k + 1} of frame {len(self.frames)}: {iv[1 + k]} clocks = "
                          f"{iv[1 + k] / tick:.2f} ticks (12-27)")
        status, data, c = nib[0], nib[1:1 + self.n_data], nib[-1]
        if c != crc4(data):
            self._err(f"CRC nibble {c} of frame {len(self.frames)}, expected {crc4(data)} for data {data}")
        self.frames.append((status, data))
        iv.clear()  # the next interval measured is the next frame's sync pulse
