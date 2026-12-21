"""Wiegand models (held-out protocol: the reader interface of access-control systems), timed in clock cycles of the
design clock, scaled by `us` clocks per microsecond. Sources for every number are in bench/CHANGELOG.md (R126).

Wiegand is a one-way, two-wire interface from a card reader to an access panel. Both wires, DATA0 and DATA1, idle
high (pulled up). The reader sends each bit as one low pulse on one wire: a pulse on DATA0 is a 0, a pulse on DATA1 is
a 1; never both at once. Pulses are short (PULSE_US) and far apart (INTERVAL_US); a frame has no start or stop
marker and no length field: the panel knows a frame has ended when neither wire has pulsed for a while
(FRAME_GAP_US), and then checks its bit count and parity. The usual frame is 26 bits (the H10301 format): an even
parity bit over the next 12 bits, an 8-bit facility code and a 16-bit card number (both MSB first), and an odd parity
bit over the 12 bits before it.

This is the first held-out protocol that asks the design to tell *which of two lines* moved, and to end a frame on
silence rather than on a count or a marker.

WiegandReader is the benchmark model: it drives both lines (the design is the panel). WiegandPanel is its partner,
used by the self-tests and by a design's harness as an independent reference: it samples both lines at every falling
clock edge and raises AssertionError, phrased on the wire (L8), on a pulse shorter or longer than allowed, pulses
closer than the minimum interval, both lines low at once, a frame of the wrong length, or a parity error. Decoded
frames go to `frames` as bit lists (MSB first); `h10301_decode` turns a 26-bit frame into (facility, card).
Not modelled: formats other than H10301 beyond the bit count (a panel may be told `n_bits`), reader LED and beeper
lines, the 5 V levels and cable effects.
"""
from cocotb.triggers import FallingEdge

PULSE_US = 50          # nominal low time of one bit (Baltech's default; 100 is as common)
PULSE_MIN_US = 20      # shortest low pulse a panel accepts
PULSE_MAX_US = 100     # longest
INTERVAL_US = 1000     # nominal time from one pulse's falling edge to the next
INTERVAL_MIN_US = 200  # shortest
INTERVAL_MAX_US = 20000  # longest inside a frame
FRAME_GAP_US = 25000   # silence that ends a frame: no standard value (ours: longer than the 20 ms maximum interval)


def h10301_bits(facility: int, card: int) -> list[int]:
    """The 26 bits of an H10301 frame, in wire order: even parity over bits 1-12, facility code (8 bits, MSB first),
    card number (16 bits, MSB first), odd parity over bits 13-24."""
    assert 0 <= facility < 256 and 0 <= card < 65536
    body = [(facility >> (7 - i)) & 1 for i in range(8)] + [(card >> (15 - i)) & 1 for i in range(16)]
    even = sum(body[:12]) & 1           # makes bits 0-12 hold an even number of 1s
    odd = 1 - (sum(body[12:]) & 1)      # makes bits 13-25 hold an odd number of 1s
    return [even] + body + [odd]


def h10301_decode(bits: list[int]) -> tuple[int, int]:
    """(facility, card) from 26 wire bits; AssertionError on a wrong length or parity."""
    assert len(bits) == 26, f"{len(bits)} bits, H10301 has 26"
    assert sum(bits[:13]) % 2 == 0, f"even parity over bits 0-12 fails: {bits[:13]}"
    assert sum(bits[13:]) % 2 == 1, f"odd parity over bits 13-25 fails: {bits[13:]}"
    facility = int("".join(map(str, bits[1:9])), 2)
    card = int("".join(map(str, bits[9:25])), 2)
    return facility, card


class WiegandReader:
    """Drives `set_d0` and `set_d1` (idle 1). `us` clocks per microsecond. Options that make it a broken or unusual
    reader: `pulse_us`, `interval_us` (may be fractional), `both_low` (bit indices sent on both lines at once)."""

    def __init__(self, clk, set_d0, set_d1, us: float, pulse_us: float = PULSE_US, interval_us: float = INTERVAL_US,
                 both_low=()):
        self.clk, self.set0, self.set1, self.us = clk, set_d0, set_d1, us
        self.pulse_us, self.interval_us, self.both_low = pulse_us, interval_us, set(both_low)
        self.set0(1)
        self.set1(1)

    async def _wait(self, clocks: int) -> None:
        for _ in range(clocks):
            await FallingEdge(self.clk)

    async def send(self, bits, gap_us: float = FRAME_GAP_US) -> None:
        """One frame of `bits` (wire order), then `gap_us` of silence so a panel ends the frame. Every level changes
        on a falling clock edge, the first included (C34). Times are rounded to whole clocks from a running time."""
        await FallingEdge(self.clk)
        t, now = 0.0, 0
        for k, b in enumerate(bits):
            low_end, end = t + self.pulse_us * self.us, t + self.interval_us * self.us
            if b == 0 or k in self.both_low:
                self.set0(0)
            if b == 1 or k in self.both_low:
                self.set1(0)
            await self._wait(round(low_end) - now)
            now = round(low_end)
            self.set0(1)
            self.set1(1)
            if k < len(bits) - 1:
                await self._wait(round(end) - now)
                now = round(end)
                t = end
        await self._wait(round(gap_us * self.us))


class WiegandPanel:
    """Watches `get_d0` and `get_d1`; call `run()` as a task, `stop()` when done. `n_bits` is the frame length the
    panel expects (26: H10301). Every limit is a parameter, in microseconds."""

    def __init__(self, clk, get_d0, get_d1, us: float, n_bits: int = 26, pulse_min_us: float = PULSE_MIN_US,
                 pulse_max_us: float = PULSE_MAX_US, interval_min_us: float = INTERVAL_MIN_US,
                 frame_gap_us: float = FRAME_GAP_US, name: str = "wiegand"):
        self.clk, self.get0, self.get1, self.us, self.n_bits, self.name = clk, get_d0, get_d1, us, n_bits, name
        self.pulse_min, self.pulse_max = pulse_min_us * us, pulse_max_us * us
        self.interval_min, self.frame_gap = interval_min_us * us, frame_gap_us * us
        self.frames: list[list[int]] = []
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def _err(self, msg: str) -> None:
        raise AssertionError(f"{self.name}: {msg}")

    def _end_frame(self, bits: list[int]) -> None:
        if len(bits) != self.n_bits:
            self._err(f"frame of {len(bits)} bits ended by {self.frame_gap / self.us:.0f} us of silence "
                      f"(expected {self.n_bits})")
        if self.n_bits == 26:
            try:
                h10301_decode(bits)
            except AssertionError as e:
                self._err(f"frame {len(self.frames)}: {e}")
        self.frames.append(list(bits))

    async def run(self) -> None:
        p0, p1, t = self.get0(), self.get1(), 0
        bits: list[int] = []
        fall = None            # time of the current pulse's falling edge
        last_fall = None       # time of the previous pulse's falling edge
        line = None            # which line the current pulse is on
        while not self._stopped:
            await FallingEdge(self.clk)
            t += 1
            v0, v1 = self.get0(), self.get1()
            if v0 == 0 and v1 == 0:
                self._err(f"DATA0 and DATA1 both low at bit {len(bits)}")
            for k, (p, v) in enumerate(((p0, v0), (p1, v1))):
                if p == 1 and v == 0:                       # a pulse starts on line k
                    if last_fall is not None and t - last_fall < self.interval_min:
                        self._err(f"pulses {t - last_fall} clocks = {(t - last_fall) / self.us:.1f} us apart at bit "
                                  f"{len(bits)} (at least {self.interval_min / self.us:.0f} us)")
                    fall, last_fall, line = t, t, k
                elif p == 0 and v == 1 and fall is not None and line == k:   # it ends
                    w = t - fall
                    if not self.pulse_min <= w <= self.pulse_max:
                        self._err(f"DATA{k} pulse of {w} clocks = {w / self.us:.1f} us at bit {len(bits)} "
                                  f"({self.pulse_min / self.us:.0f}-{self.pulse_max / self.us:.0f} us)")
                    bits.append(k)
                    fall = None
            p0, p1 = v0, v1
            if bits and fall is None and t - last_fall >= self.frame_gap:
                self._end_frame(bits)
                bits, last_fall = [], None
