"""Modbus RTU models (held-out protocol: Modbus over a serial line, RTU mode), timed in clock cycles of the design
clock. Sources for every number are in bench/CHANGELOG.md (R132).

Modbus RTU sends a frame as a burst of UART characters on one line (RS-485, idle high). Each character is 11 bits:
a start bit (0), 8 data bits LSB first, a parity bit (even by default; with no parity a second stop bit takes its
place) and a stop bit (1). A frame is an address byte, a function code, data and a CRC-16 (low byte first). There is
no start or end marker: frames are delimited by *silence*. A silent interval of at least 3.5 character times
separates frames; inside a frame, a silent interval of more than 1.5 character times between two characters makes
the frame incomplete, and the receiver discards it. Above 19200 baud the two times are fixed (750 us and 1750 us)
instead of scaling with the bit time.

This is the first held-out protocol whose frames end on silence on one line, with a maximum gap inside a frame.

ModbusMaster is the benchmark model: it drives the line (the design is the receiver). ModbusReceiver is its partner,
used by the self-tests and by a design's harness as an independent reference: it samples the line at every falling
clock edge, decodes characters at their bit middles, ends a frame after t3.5 of silence, and sorts each frame into
`frames` as (status, bytes) with status "ok", "parity" (a character's parity bit is wrong), "crc" (the CRC-16 does
not match), "incomplete" (a gap of more than t1.5 inside it) or "framing" (a stop bit read as 0). It raises
nothing: like a real receiver it reports (and a design would discard) what it saw, and a test compares.
Not modelled: ASCII mode, the 2-wire bus's electrical layer, the address filter (every frame is reported).
"""
from cocotb.triggers import FallingEdge

CHAR_BITS = 11


def crc16(data: bytes) -> int:
    """CRC-16/MODBUS: reflected polynomial 0xA001 (0x8005), initial value 0xFFFF, no final XOR."""
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def rtu_frame(address: int, function: int, data: bytes = b"") -> bytes:
    """Address, function code, data, then the CRC low byte first."""
    body = bytes([address, function]) + bytes(data)
    c = crc16(body)
    return body + bytes([c & 0xFF, c >> 8])


def char_bits(byte: int, parity: str = "even") -> list[int]:
    """The 11 bits of one character on the wire: start, 8 data bits LSB first, parity (or a 2nd stop bit), stop."""
    data = [(byte >> i) & 1 for i in range(8)]
    ones = sum(data)
    p = {"even": ones & 1, "odd": 1 - (ones & 1), "none": 1}[parity]
    return [0] + data + [p, 1]


class ModbusMaster:
    """Drives `set_line` (idle 1) at `cpb` clocks per bit (may be fractional). Options that make it a broken or unusual
    sender: `parity` ("even", "odd", "none"), `bad_parity` and `gaps` per frame (dicts: character index -> extra idle
    clocks before that character, or a parity flip), `bad_crc` (frame indices whose last CRC byte is off by one)."""

    def __init__(self, clk, set_line, cpb: float, parity: str = "even"):
        self.clk, self.set, self.cpb, self.parity = clk, set_line, cpb, parity
        self.set(1)

    async def send(self, frames, frame_gap: float, char_gap: float = 0.0, gaps=None, bad_parity=None,
                   bad_crc=(), align: bool = True) -> None:
        """frames: list of byte strings, sent as given (build them with `rtu_frame`). `frame_gap`: idle clocks after
        each frame; `char_gap`: idle clocks between characters inside a frame; `gaps[f]` / `bad_parity[f]`: per frame,
        character index -> extra idle clocks before it / a flipped parity bit. Every level changes on a falling clock
        edge, the first included (C34); times are rounded from a running time."""
        if align:
            await FallingEdge(self.clk)
        t, now = 0.0, 0
        for f, frame in enumerate(frames):
            frame = bytearray(frame)
            if f in set(bad_crc):
                frame[-1] ^= 1
            for k, byte in enumerate(frame):
                extra = (gaps or {}).get(f, {}).get(k, 0) + (char_gap if k else 0)
                t += extra
                bits = char_bits(byte, self.parity)
                if k in (bad_parity or {}).get(f, set()):
                    bits[9] ^= 1
                for b in bits:
                    self.set(1)
                    while now < round(t):
                        await FallingEdge(self.clk)
                        now += 1
                    self.set(b)
                    t += self.cpb
                    while now < round(t):
                        await FallingEdge(self.clk)
                        now += 1
            self.set(1)
            t += frame_gap
            while now < round(t):
                await FallingEdge(self.clk)
                now += 1


class ModbusReceiver:
    """Watches `get_line`; call `run()` as a task, `stop()` when done. `cpb` clocks per bit; `t15` and `t35` the two
    silences in clocks (defaults: 1.5 and 3.5 character times; above 19200 baud pass the fixed 750 us and 1750 us). Frames go to `frames` as (status, bytes)."""

    def __init__(self, clk, get_line, cpb: float, parity: str = "even", t15: float | None = None,
                 t35: float | None = None, name: str = "modbus"):
        self.clk, self.get, self.cpb, self.parity, self.name = clk, get_line, cpb, parity, name
        self.t15 = t15 if t15 is not None else 1.5 * CHAR_BITS * cpb
        self.t35 = t35 if t35 is not None else 3.5 * CHAR_BITS * cpb
        self.frames: list[tuple[str, bytes]] = []
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    async def run(self) -> None:
        buf, status, idle_since, t = bytearray(), "ok", 0, 0
        while not self._stopped:
            await FallingEdge(self.clk)
            t += 1
            if self.get() == 1:
                if buf and t - idle_since >= self.t35:
                    self._end(buf, status)
                    buf, status = bytearray(), "ok"
                continue
            # a start bit: was the silence before it too long for the frame in progress?
            if buf and t - idle_since > self.t15 and status == "ok":
                status = "incomplete"
            start = t
            bits = []
            for i in range(CHAR_BITS - 1):          # sample start, data, parity at their middles; then the stop bit
                target = start + round((i + 0.5) * self.cpb)
                while t < target:
                    await FallingEdge(self.clk)
                    t += 1
                bits.append(self.get())
            target = start + round((CHAR_BITS - 0.5) * self.cpb)
            while t < target:
                await FallingEdge(self.clk)
                t += 1
            stop = self.get()
            if bits[0] != 0:
                continue                             # a glitch, not a start bit
            byte = sum(b << i for i, b in enumerate(bits[1:9]))
            if bits[9] != char_bits(byte, self.parity)[9] and status == "ok":
                status = "parity"
            if stop != 1 and status == "ok":
                status = "framing"
            buf.append(byte)
            idle_since = start + round(CHAR_BITS * self.cpb)   # silence counts from the end of the stop bit
        if buf:
            self._end(buf, status)

    def _end(self, buf: bytearray, status: str) -> None:
        frame = bytes(buf)
        if status == "ok" and (len(frame) < 4 or crc16(frame[:-2]) != frame[-2] | (frame[-1] << 8)):
            status = "crc"
        self.frames.append((status, frame))
