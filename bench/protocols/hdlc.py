"""HDLC bit-synchronous framing on an NRZI line (held-out protocol: the framing AX.25 uses at baseband), timed in
clock cycles of the design clock. Sources for every number are in bench/CHANGELOG.md (R138).

A frame is a run of octets, each sent least significant bit first, ending in a 16-bit frame check sequence (FCS).
Frames are delimited by a flag, the octet 0x7E (01111110), which may close one frame and open the next. So that no
flag appears inside a frame, the sender inserts a 0 after every five consecutive 1s of the frame (bit stuffing) and
the receiver removes it. Seven or more consecutive 1s are an abort: the frame in progress is discarded. On the line
each bit is coded NRZI: a 0 is a change of level, a 1 is no change, so the receiver reads a bit from the *change*
between two samples, never from a level. Stuffing bounds the run of a level inside a frame to 6 bit times (a flag's
is 7), which lets a receiver recover the bit clock from the edges.

The FCS is CRC-16 with the polynomial x^16 + x^12 + x^5 + 1, the register preset to 0xFFFF, data shifted least
significant bit first (reflected polynomial 0x8408); the sender transmits its ones complement, low octet first, and a
receiver running the same register over the frame and its FCS ends on 0xF0B8 for a good frame.

This is the first held-out protocol coded NRZI and the first whose frames are delimited by a bit pattern found
in-stream (the receiver needs three outcomes of a run of 1s: a stuffed 0 after five, a flag after six, an abort at
seven).

HdlcSender is the benchmark model: it drives the line (the design is the receiver). HdlcReceiver is its partner, used
by the self-tests and by a design's harness as an independent reference: it samples the line at every falling clock
edge, re-times its bit clock on every edge (a sample half a bit after each edge, then one per bit), decodes NRZI,
removes stuffed 0s, and sorts each frame into `frames` as (status, octets including the FCS) with status "ok",
"fcs" (the FCS does not check), "align" (not a whole number of octets), "short" (fewer than 4 octets: under 2 octets
before the FCS) or "abort" (seven 1s before the closing flag). Back-to-back flags and idle (all 1s, no edges) report
nothing. It raises nothing: like a real receiver it reports (and a design would discard) what it saw.
Not modelled: address and control fields (every frame is reported), 32-bit FCS, shared-zero flags.
"""
from cocotb.triggers import FallingEdge

FLAG = 0x7E
GOOD_FCS = 0xF0B8
MIN_OCTETS = 4


def fcs16(data: bytes, crc: int = 0xFFFF) -> int:
    """The FCS-16 register after `data` (reflected polynomial 0x8408, preset 0xFFFF, no complement here)."""
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc


def with_fcs(body: bytes) -> bytes:
    """The frame's octets: `body`, then the ones complement of its FCS, low octet first."""
    c = fcs16(bytes(body)) ^ 0xFFFF
    return bytes(body) + bytes([c & 0xFF, c >> 8])


def octet_bits(b: int) -> list[int]:
    """One octet, least significant bit first."""
    return [(b >> i) & 1 for i in range(8)]


FLAG_BITS = octet_bits(FLAG)          # 0 1 1 1 1 1 1 0


def stuff(bits) -> list[int]:
    """Insert a 0 after every five consecutive 1s."""
    out, ones = [], 0
    for b in bits:
        out.append(b)
        ones = ones + 1 if b else 0
        if ones == 5:
            out.append(0)
            ones = 0
    return out


def frame_bits(frame: bytes, extra_zeros: int = 0) -> list[int]:
    """The stuffed bits of one frame's octets (FCS included); `extra_zeros` 0 bits appended before stuffing (a frame
    that is not a whole number of octets)."""
    bits = [b for o in frame for b in octet_bits(o)] + [0] * extra_zeros
    return stuff(bits)


def line_bits(frames, open_flags: int = 2, flags_between: int = 1, close_flags: int = 1, lead_ones: int = 16,
              trail_ones: int = 16, abort=(), bad_fcs=(), extra_zeros=None) -> list[int]:
    """The bit stream before NRZI: idle 1s, `open_flags` flags, each frame followed by `flags_between` flags (1: the
    closing flag of one opens the next), `close_flags` after the last, idle 1s. Frames in `abort` stop half way and
    send fifteen 1s (AX.25 3.10; a receiver aborts at seven); frames in `bad_fcs` have their last FCS bit flipped; `extra_zeros[f]` misaligns frame f."""
    bits = [1] * lead_ones + FLAG_BITS * open_flags
    for f, frame in enumerate(frames):
        frame = bytearray(frame)
        if f in set(bad_fcs):
            frame[-1] ^= 0x80
        fb = frame_bits(bytes(frame), (extra_zeros or {}).get(f, 0))
        if f in set(abort):
            fb = fb[:len(fb) // 2] + [1] * 15
        bits += fb + FLAG_BITS * (flags_between if f < len(frames) - 1 else close_flags)
    return bits + [1] * trail_ones


def nrzi(bits, level: int = 1) -> list[int]:
    """NRZI levels: a 0 changes the level, a 1 keeps it. `level` is the line before the first bit (idle: 1)."""
    out = []
    for b in bits:
        if b == 0:
            level ^= 1
        out.append(level)
    return out


class HdlcSender:
    """Drives `set_line` (idle 1) at `cpb` clocks per bit (may be fractional)."""

    def __init__(self, clk, set_line, cpb: float):
        self.clk, self.set, self.cpb = clk, set_line, cpb
        self.set(1)

    async def send(self, frames, align: bool = True, **line_kw) -> None:
        """Send `frames` (octet strings with their FCS: build them with `with_fcs`); `line_kw` as `line_bits`. Every
        level changes on a falling clock edge, the first included (C34); times are rounded from a running time."""
        await self.send_levels(nrzi(line_bits(frames, **line_kw)), align)

    async def send_levels(self, levels, align: bool = True) -> None:
        if align:
            await FallingEdge(self.clk)
        t, now = 0.0, 0
        for v in levels:
            self.set(v)
            t += self.cpb
            while now < round(t):
                await FallingEdge(self.clk)
                now += 1
        self.set(1)


class HdlcReceiver:
    """Watches `get_line`; call `run()` as a task, `stop()` when done. `cpb` clocks per bit (the receiver's own
    rate; the sender's may differ: every edge re-times the sample point)."""

    def __init__(self, clk, get_line, cpb: float, name: str = "hdlc"):
        self.clk, self.get, self.cpb, self.name = clk, get_line, cpb, name
        self.frames: list[tuple[str, bytes]] = []
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    async def run(self) -> None:
        await FallingEdge(self.clk)
        t, prev = 0, self.get()
        last, nxt = prev, None
        self._ones, self._data, self._open = 0, [], False
        while not self._stopped:
            await FallingEdge(self.clk)
            t += 1
            v = self.get()
            if v != prev:
                nxt = t + self.cpb / 2           # an edge: sample half a bit later
                prev = v
            if nxt is not None and t >= nxt:
                self._bit(1 if v == last else 0)
                last = v
                nxt += self.cpb

    def _bit(self, b: int) -> None:
        if b:
            self._ones += 1
            self._data.append(1)
            if self._ones >= 7:                  # abort (or idle): drop the frame in progress
                content = self._data[:-7] if self._ones == 7 else []
                if self._open and content:
                    self.frames.append(("abort", self._octets(content)))
                self._open, self._data = False, []
            return
        if self._ones == 5:                      # a stuffed 0
            self._ones = 0
            return
        if self._ones == 6:                      # a flag: 0 111111 0
            content = self._data[:-7]
            if self._open and content:
                self._end(content)
            self._open, self._data, self._ones = True, [], 0
            return
        self._ones = 0
        self._data.append(0)

    @staticmethod
    def _octets(bits) -> bytes:
        return bytes(sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, len(bits) - 7, 8))

    def _end(self, bits) -> None:
        octets = self._octets(bits)
        if len(bits) % 8:
            status = "align"
        elif len(octets) < MIN_OCTETS:
            status = "short"
        elif fcs16(octets) != GOOD_FCS:
            status = "fcs"
        else:
            status = "ok"
        self.frames.append((status, octets))
